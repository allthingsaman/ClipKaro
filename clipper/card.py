"""The card manager (CK-008): who may use the graphics card, how much of it is free, and what to do when it is busy.

Every heavy step asks here before it uses the card, so a busy card never stops a run:

- `ask()` looks at the free card memory and picks the first way of working that fits it: full, lighter, or the
  processor. When nothing fits now but would on an empty card, it waits first (settings.json "card_wait_min", 15
  minutes for a whole job; 0 = never): an hour on the card beats four on the processor.
- `Speech` is a speech model that survives a card that fills up in the middle: the stretch being heard is heard
  again (lighter, after a wait, or on the processor), everything heard before it is kept, and once the card is
  free again the work moves back to it.
- `video_encoder()` is the one choice of video encoder for every step that makes video (cut, compilations, edit),
  on a card of any make, each step with its own quality, tested once a run with the step's own arguments.
  `clip_encoder()` and `with_encoder()` add the fall back to the processor: no room on the card, or an encode that
  fails on it. It never waits: there the processor costs seconds, not hours. `line()` puts the finished command in the
  form its encoder needs.

`"device": "cpu"` in settings.json keeps everything off the card. `python run.py gpu` shows what was found.
gpu.py finds the card and its libraries; this file only decides how it is used. The words need an NVIDIA card: `ask()`,
`memory()` and `Speech` are about that one only.
"""
import gc
import os
import platform
import re
import subprocess
import sys
import time
from collections import namedtuple
from pathlib import Path

from . import gpu
from .common import settings

# Free card memory (MB) each way of working needs: the highest use seen on a real gameplay stream (RTX 3050 4 GB,
# December 2026, CTranslate2 4.8.5), rounded up. Whisper's own answer to a hard stretch is five guesses at once,
# and on the Hinglish model those alone take 1 GB: "light" makes one guess instead (easy stretches: the same words).
NEED_MB = {
    'hinglish': 3400, 'hinglish light': 2400,                   # seen: 3360, 2284 (and run with 2399 free)
    'quick': 1600,                                              # basic mode's fast listen (CK-011)
    'turbo': 2450, 'turbo int8': 1400,                          # one window at a time (Hindi): 2336, 1312
    'turbo batch': 3000, 'turbo batch int8': 2000, 'turbo batch int8 small': 1450,    # 2912, 1920 (run with 1407 free)
    'second': 2600, 'second light': 2300, 'third': 450,         # careful listening: 2528, 2240, 320
    'encoder': 400,                                             # a 1080x1920 clip: 295 (NVIDIA's encoder)
}
SYSTEM_MB = 200          # never free on an empty card (the driver, the desktop)
CUT_CQ, COMPILE_CQ = 21, 21    # the NVIDIA encoder's quality for cut and compilations (see ENCODERS)
LOOK_S = 20              # while waiting: look at the card this often
SAY_S = 60               # ... and say so this often
BACK_S = 60              # on the processor because the card was busy: look this often whether it is free again
TRIES = 2                # a way of working that fails this often in a row for lack of memory is given up
ENCODER_REST_S = 300     # a card's encoder that failed on TRIES clips in a row is left alone this long, then tried again
SLOW_S = 1.5             # "auto": another make's encoder that needs longer than this for 2 seconds of video is left out
TWO_AT_ONCE = ('h264_nvenc', 'h264_amf')     # with these, `cut` is faster with two clips at once (4 webcam clips: 29 s
#                          instead of 34, and 32 instead of 36); the others are not measured, libx264 fills every core with one

# One way of running a speech model: need None = not known (tried without looking, given up after one failure).
# batch: for the batch mode; extra: ((option, value), ...) that replace the caller's (the lighter way).
Mode = namedtuple('Mode', 'device compute name need batch extra', defaults=(None, 1, ()))


class Busy(Exception):
    """The card stayed busy, and the caller doesn't want this work on the processor."""


def memory():
    """(free, total) memory of the graphics card in MB, or (None, None) when it can't be read. With several
    NVIDIA cards: the biggest, which is the one the speech engine picks first in practice."""
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=memory.free,memory.total', '--format=csv,noheader,nounits'],
                           capture_output=True, text=True, timeout=10)
        cards = [tuple(int(x) for x in line.split(',')) for line in r.stdout.splitlines() if line.strip()]
        return max(cards, key=lambda c: c[1]) if r.returncode == 0 and cards else (None, None)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None, None


def free_mb():
    """Free graphics memory in MB, or None."""
    return memory()[0]


def allowed(cfg=None):
    """False when settings.json says "device": "cpu": then nothing uses the card."""
    cfg = settings() if cfg is None else cfg
    return str(cfg.get('device') or 'auto').lower() != 'cpu'


def is_live():
    """A live stream is running: the card belongs to the streaming program, and clips must go out fast."""
    return bool(os.environ.get('CLIPKARO_LIVE'))


def out_of_memory(e):
    low = str(e).lower()
    return 'out of memory' in low or 'out_of_memory' in low


class Patience:
    """The minutes one job may wait for a busy card, all its waits together."""

    def __init__(self, minutes=None):
        if minutes is None:
            try:
                minutes = 0 if is_live() else float(settings().get('card_wait_min', 15))
            except (TypeError, ValueError):
                minutes = 15
        self.total = self.left = max(0.0, minutes * 60)


def _fits(needs, free):
    return next((i for i, need in needs if need is None or need <= free), None)


def ask(needs, patience=None, say=print):
    """Which way of working fits the free card memory. needs: [(name, MB or None)], the best first -> the name of
    the first that fits, or None: use the processor. Waits (patience) when none fits now but one would on an
    empty card. A card whose memory can't be read is simply tried."""
    if not needs:
        return None
    free, total = memory()
    if free is None:
        return needs[0][0]
    got = _fits(needs, free)
    if got is not None:
        return got
    least = min(need for _, need in needs)
    if least > total - SYSTEM_MB:
        say(f'   the graphics card is too small for this ({total} MB, {least} MB needed): on the processor')
        return None
    if not patience or patience.left <= 0:
        return None
    said = None
    while patience.left > 0:
        waited = patience.total - patience.left
        if said is None or waited - said >= SAY_S:
            say(f'   the graphics card is busy ({free} MB free, {least} MB needed): waiting for it, '
                f'{waited / 60:.0f} of {patience.total / 60:.0f} minutes')
            said = waited
        nap = min(LOOK_S, patience.left)
        time.sleep(nap)
        patience.left -= nap
        free = free_mb()
        got = _fits(needs, free) if free is not None else needs[0][0]
        if got is not None:
            say('   the graphics card has room again')
            return got
    say(f'   the graphics card is still busy after {patience.total / 60:.0f} minutes: not waiting any longer')
    return None


def never_fits(needs):
    """True when no way on the card is left, or not even an empty card has room for the lightest."""
    if not needs:
        return True
    total = memory()[1]
    return total is not None and all(need is not None and need > total - SYSTEM_MB for _, need in needs)


# ---------------- the video encoder ----------------

def _nvenc(cq):
    return ['-c:v', 'h264_nvenc', '-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', str(cq), '-b:v', '0',
            '-spatial-aq', '1', '-temporal-aq', '1', '-bf', '3', '-b_ref_mode', 'middle']


def _nvenc_simple(cq):
    """Without the three things ffmpeg refuses on older NVIDIA cards ("not supported"): temporal AQ, B-frames, and
    B-frames as reference. The same level gives the same picture (10 clips), in files about 1.1x bigger."""
    return ['-c:v', 'h264_nvenc', '-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', str(cq), '-b:v', '0',
            '-spatial-aq', '1', '-bf', '0']


def _x264(preset, crf):
    return ['-c:v', 'libx264', '-preset', preset, '-crf', str(crf)]


def _amf(key, others):
    """AMD's encoder on Windows: a fixed quality number, one for the whole pictures and one for all others. "balanced":
    twice as fast as "quality" and the same picture (0.0001). No B-frames: the small chips have none, so every card
    makes what was measured."""
    return ['-c:v', 'h264_amf', '-quality', 'balanced', '-rc', 'cqp', '-qp_i', str(key), '-qp_p', str(others), '-bf', '0']


def _qsv(q):
    return ['-c:v', 'h264_qsv', '-preset', 'medium', '-global_quality', str(q)]


def _qsv_simple(q):
    """A fixed quality number, for Intel chips without the "intelligent" one."""
    return ['-c:v', 'h264_qsv', '-preset', 'medium', '-q:v', str(q), '-bf', '0']


def _videotoolbox(q):
    """1 to 100, higher is better. Apple Silicon only: ffmpeg refuses it on Intel Macs."""
    return ['-c:v', 'h264_videotoolbox', '-q:v', str(q)]


def _videotoolbox_simple(mbit):
    return ['-c:v', 'h264_videotoolbox', '-b:v', f'{mbit}M']


def _vaapi(q, chip):
    """AMD and Intel on Linux, by the chip's own file. Its pictures must lie on the chip already: see line()."""
    return ['-vaapi_device', chip, '-c:v', 'h264_vaapi', '-rc_mode', 'CQP', '-qp', str(q), '-bf', '0']


def codec_of(encoder):
    """ffmpeg's name of the video encoder in these arguments (or in a whole command)."""
    return encoder[encoder.index('-c:v') + 1]


def _steps(way, levels, *more):
    """An entry of ENCODERS: one way of asking, with a level for cut, compilations and edit."""
    steps = {step: way(q, *more) for step, q in zip(('cut', 'compile', 'edit'), levels)}
    return {'codec': codec_of(steps['cut']), **steps}


# Every encoder with its ffmpeg name and its own quality for each step that makes video. The quality levels are
# measured against a perfect (lossless) copy on real gameplay (SSIM, the average and the worst frames, the whole
# picture and the webcam): the card's level is picked so that no clip comes out worse than the processor's. Cut: 23 was
# enough for 12 clips with ffmpeg 7.1, but with 9.0 four of 10 fell below libx264 -crf 17 (rides and a chase, at worst
# 0.9912 against 0.9924), at 22 still one; at 21 none does (files about 1.3x bigger; `edit` encodes them again).
# Compilations: 7 pieces, 23 lost on a fast drive, so 21 (against -crf 15; files about 1.5x bigger); 6 more with ffmpeg
# 9.0: it holds.
# The edit's level: on a 42 s clip SSIM 0.9966 for libx264 -crf 18, 0.9967 at -cq 22 and 0.9960 at -cq 24; files are
# about 1.3x bigger at -cq 23.
# AMD's levels are measured the same way, on the small chip inside a Ryzen 5 5600H (ffmpeg 9.0; 5 clips, 3 pieces of a
# compilation, 4 for the edit): none below libx264; files 1.5x (cut), 1.8x (compilations) and 1.4x (edit) as big. One
# step higher (16, 18) three of the 5 clips lost by up to 0.0003, in files 1.4x as big.
# NOT TRIED ON A REAL COMPUTER YET: Intel, Apple, and AMD or Intel on Linux. Their numbers are careful guesses from
# ffmpeg's documentation and AMD's results: rather a better picture and a bigger file. Whoever has one: `run.py gpu`.
# An encoder of another make is one more entry here, its name in CARD_ENCODERS and its maker in MAKERS.
ENCODERS = {
    'x264': {'codec': 'libx264',
             'cut': _x264('fast', 17), 'compile': _x264('veryfast', 15), 'edit': _x264('medium', 18)},
    'nvenc': {'codec': 'h264_nvenc', 'cut': _nvenc(CUT_CQ), 'compile': _nvenc(COMPILE_CQ), 'edit': _nvenc(23)},
    'nvenc simple': {'codec': 'h264_nvenc', 'cut': _nvenc_simple(CUT_CQ), 'compile': _nvenc_simple(COMPILE_CQ),
                     'edit': _nvenc_simple(23)},
    'amf': {'codec': 'h264_amf', 'cut': _amf(16, 17), 'compile': _amf(16, 17), 'edit': _amf(17, 19)},
    'videotoolbox': _steps(_videotoolbox, (80, 80, 75)),
    'videotoolbox simple': _steps(_videotoolbox_simple, (20, 40, 16)),   # libx264: at most 11, 21 and 9
    'qsv': _steps(_qsv, (15, 14, 16)),
    'qsv simple': _steps(_qsv_simple, (17, 16, 18)),
}
# the name in settings.json -> its entries above, the best first: the first one the card takes is used. "auto" goes
# through all of them, in this order. (vaapi: one entry for each chip Linux lists, made when it is asked: _ways)
CARD_ENCODERS = {'nvenc': ('nvenc', 'nvenc simple'), 'amf': ('amf',), 'videotoolbox': ('videotoolbox', 'videotoolbox simple'),
                 'qsv': ('qsv', 'qsv simple'), 'vaapi': ()}
NAMES = ('auto', 'x264', *CARD_ENCODERS)               # what "encoder" can be
MAKERS = {'h264_nvenc': 'NVIDIA', 'h264_amf': 'AMD', 'h264_videotoolbox': 'Apple', 'h264_qsv': 'Intel',
          'h264_vaapi': 'AMD or Intel'}
CHIPS_OF_LINUX = Path('/dev/dri')
_ENCODER = {}                  # (what was asked for, step) -> the encoder's key, tested once a run
_FAILED = {}                   # encoder -> (clips in a row it failed on, no clip goes to it before this time)


def line(cmd):
    """A whole ffmpeg command, ready for its encoder: untouched, but for AMD and Intel on Linux (VAAPI). There the
    pictures must be sent to the chip as the last step of their filters: the graph's, whose picture is the first "-map",
    or the plain "-vf", or a filter of its own."""
    if codec_of(cmd) != 'h264_vaapi':
        return cmd
    cmd, send = [str(c) for c in cmd], 'format=nv12,hwupload'
    at = cmd.index('-c:v')
    if '-pix_fmt' in cmd[at:]:                          # it names the pictures the encoder gets: now the chip's own
        k = cmd.index('-pix_fmt', at)
        del cmd[k:k + 2]
    if '-filter_complex' in cmd:
        graph, picture = cmd.index('-filter_complex') + 1, cmd.index('-map') + 1
        cmd[graph] += f';{cmd[picture]}{send}[chip]'
        cmd[picture] = '[chip]'
    elif '-vf' in cmd:
        cmd[cmd.index('-vf') + 1] += f',{send}'
    else:
        cmd[at:at] = ['-vf', send]
    return cmd


def _test(encoder, length):
    """The seconds a test encode of so many seconds of black video takes, in the size and format of a clip, with a
    step's real arguments. None: it doesn't work."""
    began = time.monotonic()
    try:
        r = subprocess.run(line(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=c=black:s=1080x1920:r=30:d={length}',
                                 *encoder, '-pix_fmt', 'yuv420p', '-f', 'null', '-']), capture_output=True)
    except OSError:                                     # no ffmpeg
        return None
    return time.monotonic() - began if r.returncode == 0 else None


def _works(encoder, quick=False):
    """A test encode of a few frames: the only sure way to know. A card can have an encoder and still refuse some of its
    options, and then every real clip would fail.
    quick: 2 seconds of video, and more than SLOW_S for them is a no: a slow chip inside a processor must not make the
    clips slower than the processor alone (about 50 pictures a second on 6 cores, filters included; a fixed limit, not
    measured against this computer's processor). Twice, because a chip that sleeps, or its driver, can need a second or
    two to start."""
    if not quick:
        return _test(encoder, 0.3) is not None
    first = _test(encoder, 2)
    return first is not None and (first <= SLOW_S or (_test(encoder, 2) or 9) <= SLOW_S)


def _ways(name):
    """The entries of ENCODERS behind a name in settings.json, the best first. A Mac has Apple's encoder and no other,
    and nobody else has it."""
    if (name == 'videotoolbox') != (sys.platform == 'darwin'):
        return ()
    if name == 'vaapi':
        chips_ = [str(f).replace('\\', '/') for f in sorted(CHIPS_OF_LINUX.glob('renderD*'))]
        for chip in chips_:
            ENCODERS.setdefault(f'vaapi {chip}', _steps(_vaapi, (17, 16, 18), chip))
        return [f'vaapi {chip}' for chip in chips_]
    return CARD_ENCODERS.get(name, ())


def wanted(cfg):
    """settings.json "encoder", one of NAMES. Another word is told once, also for the programs this one starts, and
    means "auto"."""
    want = str(os.environ.get('CLIPKARO_ENCODER') or cfg.get('encoder') or 'auto').strip().lower()
    if want in NAMES:
        return want
    if os.environ.get('CLIPKARO_ENCODER_TOLD') != want:
        os.environ['CLIPKARO_ENCODER_TOLD'] = want
        print(f'   ! "encoder": "{want}" is not a name ClipKaro knows ({", ".join(NAMES)}): "auto" is used', flush=True)
    return 'auto'


def encoder_key(cfg, step='edit'):
    """The entry of ENCODERS a step uses, or None: NVIDIA's encoder is wanted, but the card has no room for the test
    now (that proves nothing: asked again for the next clip)."""
    want = wanted(cfg)
    if (want, step) not in _ENCODER:
        # "device": "cpu" keeps every card out of "auto"; a card encoder named outright is still tried
        names = (CARD_ENCODERS if allowed(cfg) else ()) if want == 'auto' else (want,)
        got = 'x264'
        for key in (k for name in names for k in _ways(name)):
            if not encoder_fits(key):
                return None
            if _works(ENCODERS[key][step], quick=want == 'auto' and not key.startswith('nvenc')):
                got = key
                break
        _ENCODER[want, step] = got
    return _ENCODER[want, step]


def video_encoder(cfg, step='edit'):
    """(ffmpeg arguments, encoder name) for a step ("cut", "compile", "edit"): settings.json "encoder": auto (the
    first card whose encoder passes a test encode, else libx264) | x264 | one make's (NAMES)."""
    enc = ENCODERS[encoder_key(cfg, step) or 'x264']
    return enc[step], enc['codec']


def on_card(encoder):
    """True when these encoder arguments are a card's."""
    return ENCODERS['x264']['codec'] not in encoder


def two_help(encoder):
    """Are two clips at once faster than one after the other with this encoder?"""
    return codec_of(encoder) in TWO_AT_ONCE


def told(encoder):
    """Where these encoder arguments make the video, in words."""
    return f'the graphics card ({MAKERS[codec_of(encoder)]})' if on_card(encoder) else 'the processor'


def clip_encoder(cfg, say=print, step='edit'):
    """video_encoder's arguments for one clip: the processor's when the card has no room for it right now, or when its
    encoder failed on the last clips (no other card is asked then: a clip costs the processor seconds)."""
    key = encoder_key(cfg, step)
    encoder = ENCODERS[key or 'x264'][step]
    if time.monotonic() < _FAILED.get(codec_of(encoder), (0, 0.0))[1]:
        return ENCODERS['x264'][step]
    if key is None or not encoder_fits(key):
        say('   (the graphics card is full: this clip is encoded on the processor)')
        return ENCODERS['x264'][step]
    return encoder


def with_encoder(encoder, encode, say=print, step='edit'):
    """encode(encoder arguments) -> True when it worked. One that fails on the card is done again on the processor.
    A card that fails on TRIES clips in a row gets no clips for ENCODER_REST_S: a failed try costs time on every one."""
    codec = codec_of(encoder)
    if encode(encoder):
        _FAILED.pop(codec, None)
        return True
    if not on_card(encoder):
        return False
    say('   ! the graphics card could not encode this clip: again on the processor')
    if not encode(ENCODERS['x264'][step]):
        return False                                # not the card's fault
    row = _FAILED.get(codec, (0, 0.0))[0] + 1
    _FAILED[codec] = (row, 0.0)
    if row >= TRIES:                                # still counted after the rest: one more failure and it rests again
        _FAILED[codec] = (row, time.monotonic() + ENCODER_REST_S)
        say(f"   ! {row} clips in a row: the clips of the next {ENCODER_REST_S // 60} minutes are encoded on the "
            'processor, then the card is tried again')
    return True


def encoder_fits(key='nvenc'):
    """Room on the card for this encoder now (True too when the memory can't be read: then it is tried). Only an NVIDIA
    card is asked, and only for its own encoder: how much another make has free is not known, and a chip inside the
    processor uses the computer's memory, whatever small number it calls its own."""
    if not key.startswith('nvenc'):
        return True
    free = free_mb()
    return free is None or free >= NEED_MB['encoder']


class Speech:
    """A speech model (faster-whisper) that carries on when the card is busy or fills up.

    modes: [Mode], the best first; the ones on the card, then one for the processor (or none: `Busy` is raised
    when the card can't be had). cpu_ok(): asked before moving to the processor; False raises Busy too.
    alone: the processor's way when the card turns out to be no use at all (broken, too small) before a word was
    heard: that work never comes back to the card, so a faster model may suit it better.
    announce(mode): told each time a model loads. Its calls (`transcribe`, `batched`, `detect_language`) take
    faster-whisper's own options and return finished lists, so an error shows here and nowhere else; each is
    repeated alone when the card fills up."""

    def __init__(self, modes, patience=None, cpu_ok=None, announce=None, say=None, progress=False,
                 alone=None):
        self.modes = list(modes)
        self.patience = patience or Patience()
        self.cpu_ok = cpu_ok or (lambda: True)
        self.announce = announce or (lambda mode: None)
        self.say = say or (lambda text: print(text, flush=True))
        self.progress = progress         # show a model's download
        self.alone = alone
        self.mode = None                 # the way of working now
        self.model = self.pipe = None
        self.failed = {}                 # mode -> failures in a row
        self.looked = 0.0
        self.used = {}                   # (model name, device) -> calls, for the record

    device = property(lambda self: self.mode.device if self.mode else None)

    # ---- choosing and loading

    def _card(self):
        return [m for m in self.modes if m.device == 'cuda']

    def _pick(self, patience):
        card = self._card()
        i = ask([(k, m.need) for k, m in enumerate(card)], patience, self.say)
        return card[i] if i is not None else None

    def ready(self):
        """Load the model now, so `device` says where the next stretch will run."""
        self.run(lambda: None, count=False)

    def _ready(self):
        """A model is loaded: the one in use, or (first call, after a failure, card free again) a new one."""
        if self.model is not None:
            if self.device == 'cpu' and self._card() and not is_live() and time.monotonic() - self.looked > BACK_S:
                self.looked = time.monotonic()
                back = self._pick(None) if memory()[0] is not None else None
                if back:
                    self.say('   the graphics card is free again: back to it')
                    self.close()
                    self._load(back)
            return
        mode = self._pick(self.patience)
        if mode is None:
            if self.alone and never_fits([(m, m.need) for m in self._card()]):
                self.modes = [self.alone]
            mode = next((m for m in self.modes if m.device == 'cpu'), None)
            if mode is None or not self.cpu_ok():
                raise Busy('the graphics card is busy')
            self.looked = time.monotonic()
        self._load(mode)

    def _load(self, mode):
        self.mode = mode
        self.announce(mode)
        self.model = load_model(mode, self.progress)
        self.alone = None                # a model works: this work stays with it

    def close(self):
        """Give the model's memory back (on the card: right away, not when Python gets to it)."""
        model, self.model, self.pipe = self.model, None, None
        try:
            model.model.unload_model()
        except Exception:
            pass
        del model
        gc.collect()

    # ---- working

    def run(self, work, count=True):
        """work() with a loaded model; done again, and only it, when the card fails."""
        from .models import is_network_error
        while True:
            try:
                self._ready()
                out = work()
            except Busy:
                raise
            except Exception as e:
                if self.device != 'cuda' or is_network_error(e):
                    raise
                self._card_failed(e)
                continue
            if count:
                self.failed.pop(self.mode, None)
                key = (self.mode.name, self.mode.device)
                self.used[key] = self.used.get(key, 0) + 1
            return out

    def _card_failed(self, e):
        msg, hint = gpu.describe_error(e)
        mode = self.mode
        e.__traceback__ = None                      # it keeps the model and its last data alive
        self.close()
        if not out_of_memory(e):                    # the card or its libraries don't work: no use in trying again
            self.say(f'   ! the graphics card failed: {msg}\n     ({hint})\n   -> carrying on with the processor')
            self.modes = [m for m in self.modes if m.device != 'cuda']
            return
        self.failed[mode] = self.failed.get(mode, 0) + 1
        if mode.need is None or self.failed[mode] >= TRIES:
            self.modes = [m for m in self.modes if m != mode]
        self.say('   ! the graphics card is full (another program took its memory): only this stretch is done again')

    def transcribe(self, audio, progress=None, **kw):
        """WhisperModel.transcribe -> ([segments], info). progress(segment) after each one."""
        return self.run(lambda: _all(self.model.transcribe(audio, **{**kw, **dict(self.mode.extra)}), progress))

    def batched(self, audio, progress=None, **kw):
        """BatchedInferencePipeline.transcribe with this mode's batch size -> ([segments], info)."""
        def work():
            if self.pipe is None:
                from faster_whisper import BatchedInferencePipeline
                self.pipe = BatchedInferencePipeline(model=self.model)
            return _all(self.pipe.transcribe(audio, batch_size=self.mode.batch, **kw), progress)
        return self.run(work)

    def detect_language(self, **kw):
        return self.run(lambda: self.model.detect_language(**kw))

    def most_used(self):
        """(model name, device) for the record: the pair that did most of the work."""
        return max(self.used, key=self.used.get) if self.used else (self.mode.name, self.mode.device)


def _all(answer, progress):
    segments, info = answer
    out = []
    for s in segments:
        out.append(s)
        if progress:
            progress(s)
    return out, info


def load_model(mode, progress=False):
    from faster_whisper import WhisperModel
    from .models import model_path
    if mode.device == 'cuda':
        gpu.enable_nvidia_libs()
    model = WhisperModel(model_path(mode.name, progress=progress), device=mode.device, compute_type=mode.compute,
                         cpu_threads=max(1, (os.cpu_count() or 4) - 1))
    if mode.device == 'cuda':                       # missing NVIDIA libraries show here, not in the first stretch
        import numpy as np
        model.detect_language(np.zeros(16000, np.float32))
    return model


# ---------------- python run.py gpu ----------------

def chips():
    """The names of the graphics chips in this computer, as its system lists them. [] when it can't be asked."""
    if os.name == 'nt':                                 # (PCI: not the made-up screens of other programs)
        cmd, name = ['powershell', '-NoProfile', '-NonInteractive', '-Command', 'Get-CimInstance Win32_VideoController | '
                     'Where-Object PNPDeviceID -like "PCI*" | ForEach-Object Name'], r'^(.+)$'
    elif sys.platform == 'darwin':
        cmd, name = ['system_profiler', 'SPDisplaysDataType'], r'Chipset Model: (.+)$'
    else:
        cmd, name = ['lspci'], r'(?:VGA compatible|3D|Display) controller: (.+)$'
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    return [x.strip() for x in re.findall(name, r.stdout, re.M) if x.strip()]


def video_line():
    """Where this computer's videos are made, in one line (install.py says it without an NVIDIA card)."""
    encoder = clip_encoder(settings(), say=lambda text: None)
    return f'your videos are made on {told(encoder)}' + (
        '' if on_card(encoder) else ': no card here has a video encoder ClipKaro can use')


def tried():
    """Every make's encoder, tried now: "NVIDIA works (2 s of video in 0.6 s), AMD works (...), Intel no"."""
    out = []
    for name in (n for n in CARD_ENCODERS if _ways(n)):
        how = 'no'
        for key in _ways(name):
            encoder = ENCODERS[key]['edit']
            if not encoder_fits(key):
                how = 'no room now'
            elif _works(encoder):                       # (it is awake now: the time is the encoder's own)
                how = f"works{', in the simpler way' if key.endswith('simple') else ''}" \
                      f' (2 s of video in {_test(encoder, 2) or 0:.1f} s)'
            if how != 'no':
                break
        out.append(f"{MAKERS['h264_' + name]}{' on Linux' if name == 'vaapi' else ''} {how}")
    return ', '.join(out)


def report(words=True):
    """What was found and what runs where, in plain lines (`run.py gpu`). Also what the owner of a card nobody tried can
    send: no names, no folders. words: the speech model works on the card (an NVIDIA one)."""
    free, total = memory()
    cfg = settings()

    def fits(*names):
        for how, name in zip(('yes', 'yes, in the lighter mode', 'yes, in the lightest mode'), names):
            if NEED_MB[name] <= free:
                return how
        return 'no room for it now' if NEED_MB[names[-1]] <= total - SYSTEM_MB else 'no, the card is too small'
    found = chips()
    lines = [f"graphics chips in this computer: {'; '.join(found) or 'their names could not be read'}"]
    if not allowed(cfg):
        lines.append('the card is switched off in settings.json ("device": "cpu"): only an "encoder" you name there '
                     'still uses it')
    elif not words:
        lines.append('writing down the words, careful listening: on the processor (only an NVIDIA card can do that here)')
    elif free is None:
        lines.append("the card's free memory can't be read (nvidia-smi is missing): each step simply tries the card, and "
                     'moves to the processor when that fails')
    else:
        try:
            wait = float(cfg.get('card_wait_min', 15))
        except (TypeError, ValueError):
            wait = 15
        lines += [f'{free} of {total} MB of the NVIDIA card\'s memory are free now',
                  f"writing down the words, Hindi and Hinglish: {fits('hinglish', 'hinglish light')}",
                  f"writing down the words, other languages: "
                  f"{fits('turbo batch', 'turbo batch int8', 'turbo batch int8 small')}",
                  f"the fast listen of basic mode (Hindi and Hinglish): {fits('quick')}",
                  f"careful listening (Hinglish gameplay and streams): {fits('second', 'second light')}",
                  f'a busy card: the long steps wait up to {wait:g} minutes for it ("card_wait_min"), the videos never']
    key = encoder_key(cfg)
    where = 'no room on the NVIDIA card now: on the processor' if key is None else \
        f"on {told(ENCODERS[key]['edit'])}{', in the simpler way older cards take' if key.endswith('simple') else ''}"
    try:
        out = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True, errors='replace').stdout
        ffmpeg = (out.split() + ['?'] * 3)[2]
    except OSError:
        ffmpeg = 'not found'
    return lines + [f'making the videos (cut, compilations, edit): {where} ("encoder": "{wanted(cfg)}")',
                    f'every video encoder, tried now: {tried()}',
                    f'{platform.platform()}, ffmpeg {ffmpeg}']
