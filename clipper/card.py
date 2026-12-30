"""The card manager (CK-008): who may use the graphics card, how much of it is free, and what to do when it is busy.

Every heavy step asks here before it uses the card, so a busy card never stops a run:

- `ask()` looks at the free card memory and picks the first way of working that fits it: full, lighter, or the
  processor. When nothing fits now but would on an empty card, it waits first (settings.json "card_wait_min", 15
  minutes for a whole job; 0 = never): an hour on the card beats four on the processor.
- `Speech` is a speech model that survives a card that fills up in the middle: the stretch being heard is heard
  again (lighter, after a wait, or on the processor), everything heard before it is kept, and once the card is
  free again the work moves back to it.
- `video_encoder()` is the one choice of video encoder for every step that makes video (cut, compilations, edit),
  each step with its own quality, tested once a run with the step's own arguments. `clip_encoder()` and
  `with_encoder()` add the fall back to the processor: no room on the card, or an encode that fails on it. It never
  waits: there the processor costs seconds, not hours.

`"device": "cpu"` in settings.json keeps everything off the card. `python run.py gpu` shows what was found.
gpu.py finds the card and its libraries; this file only decides how it is used.
"""
import gc
import os
import subprocess
import time
from collections import namedtuple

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
    'encoder': 400,                                             # a 1080x1920 clip: 295
}
SYSTEM_MB = 200          # never free on an empty card (the driver, the desktop)
CUT_CQ, COMPILE_CQ = 21, 21    # the NVIDIA encoder's quality for cut and compilations (see ENCODERS)
LOOK_S = 20              # while waiting: look at the card this often
SAY_S = 60               # ... and say so this often
BACK_S = 60              # on the processor because the card was busy: look this often whether it is free again
TRIES = 2                # a way of working that fails this often in a row for lack of memory is given up
ENCODER_REST_S = 300     # a card's encoder that failed on TRIES clips in a row is left alone this long, then tried again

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


# Every encoder with its ffmpeg name and its own quality for each step that makes video. The quality levels are
# measured against a perfect (lossless) copy on real gameplay (SSIM, the average and the worst frames, the whole
# picture and the webcam): the card's level is picked so that no clip comes out worse than the processor's. Cut: 23 was
# enough for 12 clips with ffmpeg 7.1, but with 9.0 four of 10 fell below libx264 -crf 17 (rides and a chase, at worst
# 0.9912 against 0.9924), at 22 still one; at 21 none does (files about 1.3x bigger; `edit` encodes them again).
# Compilations: 7 pieces, 23 lost on a fast drive, so 21 (against -crf 15; files about 1.5x bigger); 6 more with ffmpeg
# 9.0: it holds.
# The edit's level: on a 42 s clip SSIM 0.9966 for libx264 -crf 18, 0.9967 at -cq 22 and 0.9960 at -cq 24; files are
# about 1.3x bigger at -cq 23.
# An encoder of another make is one more entry here, and its key in CARD_ENCODERS.
ENCODERS = {
    'x264': {'codec': 'libx264',
             'cut': _x264('fast', 17), 'compile': _x264('veryfast', 15), 'edit': _x264('medium', 18)},
    'nvenc': {'codec': 'h264_nvenc', 'cut': _nvenc(CUT_CQ), 'compile': _nvenc(COMPILE_CQ), 'edit': _nvenc(23)},
    'nvenc simple': {'codec': 'h264_nvenc', 'cut': _nvenc_simple(CUT_CQ), 'compile': _nvenc_simple(COMPILE_CQ),
                     'edit': _nvenc_simple(23)},
}
# the name in settings.json -> its entries above, the best first: the first one the card takes is used. "auto" goes
# through all of them, in this order.
CARD_ENCODERS = {'nvenc': ('nvenc', 'nvenc simple')}
_ENCODER = {}                  # (what was asked for, step) -> the encoder's key, tested once a run
_FAILED = {'row': 0, 'rest': 0.0}      # clips in a row the card's encoder failed on; no clip goes to it before "rest"


def _works(encoder):
    """A test encode of a few frames with a step's real arguments, in the size and format of a clip: the only sure way
    to know. A card can have an encoder and still refuse some of its options, and then every real clip would fail."""
    r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=1080x1920:r=30:d=0.3', *encoder,
                        '-pix_fmt', 'yuv420p', '-f', 'null', '-'], capture_output=True)
    return r.returncode == 0


def encoder_key(cfg, step='edit'):
    """The entry of ENCODERS a step uses, or None: a card's encoder is wanted, but the card has no room for the test
    now (that proves nothing: asked again for the next clip)."""
    want = str(os.environ.get('CLIPKARO_ENCODER') or cfg.get('encoder', 'auto')).lower()
    if (want, step) not in _ENCODER:
        # "device": "cpu" keeps the card out of "auto"; a card encoder named outright is still tried
        tries = [k for keys in CARD_ENCODERS.values() for k in keys] if want == 'auto' and allowed(cfg) \
            else CARD_ENCODERS.get(want, ())
        if tries and not encoder_fits():
            return None
        _ENCODER[want, step] = next((key for key in tries if _works(ENCODERS[key][step])), 'x264')
    return _ENCODER[want, step]


def video_encoder(cfg, step='edit'):
    """(ffmpeg arguments, encoder name) for a step ("cut", "compile", "edit"): settings.json "encoder": auto (the
    card's encoder if a test encode works, else libx264) | nvenc | x264."""
    enc = ENCODERS[encoder_key(cfg, step) or 'x264']
    return enc[step], enc['codec']


def on_card(encoder):
    """True when these encoder arguments are a card's."""
    return ENCODERS['x264']['codec'] not in encoder


def clip_encoder(cfg, say=print, step='edit'):
    """video_encoder's arguments for one clip: the processor's when the card has no room for it right now, or when its
    encoder failed on the last clips."""
    if time.monotonic() < _FAILED['rest']:
        return ENCODERS['x264'][step]
    key = encoder_key(cfg, step)
    if key is None or (key != 'x264' and not encoder_fits()):
        say('   (the graphics card is full: this clip is encoded on the processor)')
        return ENCODERS['x264'][step]
    return ENCODERS[key][step]


def with_encoder(encoder, encode, say=print, step='edit'):
    """encode(encoder arguments) -> True when it worked. One that fails on the card is done again on the processor.
    A card that fails on TRIES clips in a row gets no clips for ENCODER_REST_S: a failed try costs time on every one."""
    if encode(encoder):
        if on_card(encoder):
            _FAILED['row'] = 0
        return True
    if not on_card(encoder):
        return False
    say('   ! the graphics card could not encode this clip: again on the processor')
    if not encode(ENCODERS['x264'][step]):
        return False                                # not the card's fault
    _FAILED['row'] += 1
    if _FAILED['row'] >= TRIES:                     # still counted after the rest: one more failure and it rests again
        _FAILED['rest'] = time.monotonic() + ENCODER_REST_S
        say(f"   ! {_FAILED['row']} clips in a row: the clips of the next {ENCODER_REST_S // 60} minutes are encoded on the "
            'processor, then the card is tried again')
    return True


def encoder_fits():
    """Room on the card for the video encoder now (True too when the memory can't be read: then it is tried)."""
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


def report():
    """What was found and what runs where, in plain lines (`run.py gpu`)."""
    free, total = memory()
    if not allowed():
        return ['the card is switched off in settings.json ("device": "cpu"): everything runs on the processor']
    if free is None:
        return ['its free memory can\'t be read (nvidia-smi is missing): each step simply tries the card, and '
                'moves to the processor when that fails']

    def fits(*names):
        for how, name in zip(('yes', 'yes, in the lighter mode', 'yes, in the lightest mode'), names):
            if NEED_MB[name] <= free:
                return how
        return 'no room for it now' if NEED_MB[names[-1]] <= total - SYSTEM_MB else 'no, the card is too small'
    try:
        wait = float(settings().get('card_wait_min', 15))
    except (TypeError, ValueError):
        wait = 15
    enc = encoder_key(settings())
    encoder = 'no, on the processor' if enc == 'x264' else fits('encoder') + (
        ', in the simpler way older cards take' if enc and enc.endswith('simple') else '')
    return [f'{free} of {total} MB of its memory are free now',
            f"writing down the words, Hindi and Hinglish: {fits('hinglish', 'hinglish light')}",
            f"writing down the words, other languages: "
            f"{fits('turbo batch', 'turbo batch int8', 'turbo batch int8 small')}",
            f"the fast listen of basic mode (Hindi and Hinglish): {fits('quick')}",
            f"careful listening (Hinglish gameplay and streams): {fits('second', 'second light')}",
            f'the video encoder (cut, compilations, edit): {encoder}',
            f'a busy card: the long steps wait up to {wait:g} minutes for it ("card_wait_min"), the encoder never']
