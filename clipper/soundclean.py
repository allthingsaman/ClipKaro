"""Voice cleaning and noise removal (CK-004, v3.3): two optional cleaners for the clips' sound.

    voice cleaning   ("voice cleaning", edit --voice-cleaning): Sidon rebuilds the voice as clean, studio-like
                     speech. It also fixes a far, "robotic" voice, such as a laptop's own microphone.
    noise removal    ("noise removal", edit --noise-removal): DPDFNet-8 takes the noise and the game sound down
                     and keeps the voice as it was recorded. Light and fast.

Both are off unless asked for (settings.json "sound_cleanup": "off"). A model is downloaded the first time its
cleaner is asked for, into ~/.cache/clipkaro/models/ (CLIPKARO_CACHE), and kept: Sidon 493 MB, DPDFNet 15 MB.

The cleaned voice goes under the clip's own sound, which stays in the mix 12 dB quieter (settings
"sound_cleanup_keep_db": 12; null or --keep-db off: the cleaned voice alone), so the game, laughs and crashes are
still heard. Only the clips' sound is cleaned: the words are written down from the original sound (cleaning first
made speech recognition worse in 2025-26 studies).

Sidon (sarulab-speech/sidon-v0.1, MIT; the ONNX export soniqo/Sidon-ONNX, fp16) follows the official steps of
Sidon's sidon_restore.py: peak 0.9, a 50 Hz high-pass, 16 kHz, 1.5 s of silence after; per piece the w2v-BERT 2.0
filterbank (80 bins, Kaldi style, normalised per bin, frames stacked in pairs) of the piece padded by 160 samples
each side; the predictor's features (the previous piece's last frame in front) to the DAC decoder, 48 kHz out, its
last 960 samples dropped. Its memory grows fast with the piece's length (measured on the owner's laptop, 21 Dec
2026: 6 s 1.5 GB, 12 s 1.8 GB, 20 s 2.3 GB, 30 s 3.3 GB, 45 s 5.9 GB, 75 s over 10.6 GB), and pieces over 20 s
clean no better, so the piece is the longest of 20/16/12/9/6 s that fits the free memory, checked before each clip,
with 1 GB left free. When even 6 s doesn't fit, that clip gets noise removal instead.

DPDFNet (Ceva, Apache-2.0) runs with EditKaro's steps (editkaro/voice.py, the owner's pick by ear on 25 Nov 2026):
clipped peaks repaired, -6 dB, then the model frame by frame. Both run with onnxruntime and numpy, on the processor.
"""
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import numpy as np

VOICE, NOISE, OFF = 'voice_cleaning', 'noise_removal', 'off'
NAMES = {VOICE: 'voice cleaning (Sidon)', NOISE: 'noise removal (DPDFNet-8)'}
KEEP_DB = 12.0                 # the clip's own sound under the cleaned voice, this many dB quieter
SR = 48000

CACHE = Path(os.environ.get('CLIPKARO_CACHE', Path.home() / '.cache' / 'clipkaro')) / 'models'
_HF = 'https://huggingface.co'
MODELS = {   # name -> [(url, file, bytes, sha256)]: fixed versions (checked 2026-12-21)
    'dpdfnet': [(f'{_HF}/Ceva-IP/DPDFNet/resolve/dd6818d00f50c836fed43a6243ebe49116de5964/onnx/dpdfnet8_48khz_hr.onnx',
                 'dpdfnet8_48khz_hr.onnx', 14857107,
                 '7b3afbb260a08fe9af3d16e3bda992971be1e7e951d1dee7c2d235f5c43f5631')],
    'sidon': [(f'{_HF}/soniqo/Sidon-ONNX/resolve/a6dce244cbcd0361ef79c030e246e6f9671770c1/fp16/sidon-predictor.onnx',
               'sidon-v0.1-fp16/sidon-predictor.onnx', 387515203,
               'bbfebb1ea059fb74ec702602df86707e8196d0b6b746aaf7bdec82cbf093d0da'),
              (f'{_HF}/soniqo/Sidon-ONNX/resolve/a6dce244cbcd0361ef79c030e246e6f9671770c1/fp16/sidon-vocoder.onnx',
               'sidon-v0.1-fp16/sidon-vocoder.onnx', 105055596,
               'b2598f7fae8913ee42a4ddedc4bb50ccd76f15546ec1f93520c19187f4a33644')],
}
LABEL = {'dpdfnet': 'the noise removal model DPDFNet-8 (15 MB)', 'sidon': 'the voice cleaning model Sidon (493 MB)'}

# Sidon's memory (GB, peak, 4 threads, fp16 on the processor; 9 and 16 s between the measured points)
SIDON_NEED_GB = ((6, 1.5), (9, 1.7), (12, 1.9), (16, 2.1), (20, 2.3))
SAFETY = 1.25                  # the measured need times this ...
RESERVE_GB = 1.0               # ... and this much left free (the owner's rule: keep 1 GB free)
DEFAULT_PIECE = 12             # when the free memory can't be read

DPDF_PRE_GAIN_DB = -6.0        # room for the repaired peaks (EditKaro)


class SoundCleanError(Exception):
    pass


# ---------------------------------------------------------------- choices

def choice(value):
    """settings / kit.json value -> VOICE, NOISE or OFF (anything unknown counts as off)."""
    v = str(value or OFF).strip().lower().replace(' ', '_').replace('-', '_')
    return {'voice_cleaning': VOICE, 'voice': VOICE, 'sidon': VOICE,
            'noise_removal': NOISE, 'noise': NOISE, 'dpdfnet': NOISE}.get(v, OFF)


def keep_db(value):
    """settings / kit.json / --keep-db value -> dB (float) or None (the cleaned voice alone)."""
    if value is None or (isinstance(value, str) and value.strip().lower() in ('off', 'none', 'null', '')):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return KEEP_DB
    return abs(v)


def free_memory_gb():
    """Free memory in GB (Linux, Windows and Mac: common.free_memory_gb), or None when it can't be read."""
    from .common import free_memory_gb as free
    return free()


def sidon_piece(free_gb):
    """Seconds per Sidon piece for this much free memory: the longest that fits, None when even 6 s doesn't."""
    if free_gb is None:
        return DEFAULT_PIECE
    for seconds, need in reversed(SIDON_NEED_GB):
        if need * SAFETY + RESERVE_GB <= free_gb:
            return seconds
    return None


def threads():
    """Processor threads for Sidon: up to 4, one core left free; 2 while a live stream runs (OBS needs the rest)."""
    cores = os.cpu_count() or 2
    return max(1, min(2 if os.environ.get('CLIPKARO_LIVE') else 4, cores - 1))


# ---------------------------------------------------------------- downloads (first use only)

def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def model_files(name, say=print):
    """Paths of a model's files, downloading them the first time (checked with sha256). SoundCleanError if not."""
    files = MODELS[name]
    paths = [CACHE / rel for _, rel, _, _ in files]
    if all(p.exists() and p.stat().st_size == size for p, (_, _, size, _) in zip(paths, files)):
        return paths
    need = sum(size for (_, _, size, _), p in zip(files, paths) if not (p.exists() and p.stat().st_size == size))
    CACHE.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(CACHE).free
    if free < need + (1 << 30):
        raise SoundCleanError(f'{LABEL[name]} needs {need / 1e6:.0f} MB of disk and 1 GB to spare; '
                              f'{free / 1e9:.1f} GB free in {CACHE}')
    say(f'   downloading {LABEL[name]}: first time only, kept in {CACHE} ...')
    for (url, rel, size, sha), path in zip(files, paths):
        if path.exists() and path.stat().st_size == size:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + '.part')
        for attempt in range(1, 4):
            try:
                with urllib.request.urlopen(url, timeout=60) as r, open(tmp, 'wb') as f:
                    got, shown = 0, 0
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                        got += len(chunk)
                        if size > 50e6 and got - shown >= 100e6:
                            say(f'      {got / 1e6:.0f} of {size / 1e6:.0f} MB')
                            shown = got
                if tmp.stat().st_size != size or _sha256(tmp) != sha:
                    raise ValueError('the file came out different from the one expected')
                tmp.replace(path)
                break
            except Exception as e:
                tmp.unlink(missing_ok=True)
                say(f'   ! download failed ({type(e).__name__}: {str(e)[:80]}); retry {attempt}/3')
                time.sleep(3 * attempt)
        else:
            raise SoundCleanError(f'could not download {LABEL[name]} (check the internet connection)')
    return paths


def _session(path, n_threads):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.log_severity_level = 3              # Sidon's decoder prints harmless constant-folding warnings
    so.intra_op_num_threads = n_threads
    so.inter_op_num_threads = 1
    so.enable_cpu_mem_arena = False        # memory back after each piece
    return ort.InferenceSession(str(path), sess_options=so, providers=['CPUExecutionProvider'])


# ---------------------------------------------------------------- reading sound

def read_sound(path, rate, af=None):
    """A file's sound, mono float32 at `rate` (af: an ffmpeg filter before the resampling)."""
    chain = (af + ',' if af else '') + f'aresample={rate}'
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vn', '-ac', '1', '-af', chain, '-ar', str(rate),
                        '-f', 'f32le', '-'], capture_output=True)
    if r.returncode != 0:
        raise SoundCleanError(f'could not read the sound of {Path(path).name}')
    return np.frombuffer(r.stdout, np.float32).copy()


# ---------------------------------------------------------------- noise removal: DPDFNet-8 (EditKaro's steps)

def vorbis_window(n):
    i = np.arange(n)
    s = np.sin(0.5 * np.pi * (i + 0.5) / (n / 2))
    return np.sin(0.5 * np.pi * s * s).astype(np.float32)


def stft(x, n, hop, win):
    """[frames, n/2+1] complex: centred frames, the edges mirrored (as librosa's stft with center=True)."""
    xp = np.pad(x, n // 2, mode='reflect')
    frames = 1 + (len(xp) - n) // hop
    idx = np.arange(n)[None, :] + hop * np.arange(frames)[:, None]
    return np.fft.rfft(xp[idx] * win[None, :], axis=1).astype(np.complex64)


def istft(spec, n, hop, win):
    """The inverse of stft (overlap-add, divided by the window's summed square), centre padding removed."""
    frames = spec.shape[0]
    y = np.zeros(n + hop * (frames - 1), np.float64)
    wss = np.zeros_like(y)
    blocks = np.fft.irfft(spec, n=n, axis=1) * win[None, :]
    w2 = win.astype(np.float64) ** 2
    for t in range(frames):
        y[t * hop:t * hop + n] += blocks[t]
        wss[t * hop:t * hop + n] += w2
    ok = wss > 1e-8
    y[ok] /= wss[ok]
    return y[n // 2:len(y) - n // 2].astype(np.float32)


def dpdfnet(x, sess):
    """48 kHz mono float32 in (peaks repaired, -6 dB), the noise removed out (the same length)."""
    meta = sess.get_modelmeta().custom_metadata_map
    state = np.zeros(int(meta['state_size']), np.float32)
    ne, ns = int(meta['erb_norm_state_size']), int(meta['spec_norm_state_size'])
    state[:ne] = [float(v) for v in meta['erb_norm_init'].split(',')]
    state[ne:ne + ns] = [float(v) for v in meta['spec_norm_init'].split(',')]
    ins, outs = sess.get_inputs(), sess.get_outputs()
    n = int((ins[0].shape[-2] - 1) * 2)                     # the window: 20 ms (960 at 48 kHz)
    hop, win = n // 2, vorbis_window(n)
    spec = stft(np.pad(np.asarray(x, np.float32), (0, n)), n, hop, win)
    noisy = np.stack([spec.real, spec.imag], -1)[None].astype(np.float32)        # [1, T, F, 2]
    out = np.empty_like(noisy)
    for t in range(noisy.shape[1]):
        out[:, t:t + 1], state = sess.run([outs[0].name, outs[1].name],
                                          {ins[0].name: noisy[:, t:t + 1], ins[1].name: state})
    y = istft(out[0, ..., 0] + 1j * out[0, ..., 1], n, hop, win)
    y = np.concatenate([y[2 * n:], np.zeros(2 * n, np.float32)])                  # the model's delay
    return y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))


# ---------------------------------------------------------------- voice cleaning: Sidon

SIDON_SR = 16000
SIDON_TAIL = 24000             # samples of silence after the sound (official)
SIDON_PAD = 160                # samples before and after each piece, for the filterbank (official)
MIN_LAST_PIECE = 2.0           # a last piece shorter than this (s) joins the one before


def _mel_banks(n_bins=80, n_fft=512, sr=SIDON_SR, low=20.0, high=None):
    """Kaldi's triangular mel filters (torchaudio.compliance.kaldi.get_mel_banks), [n_bins, n_fft/2 + 1]."""
    high = high or sr / 2
    mel = lambda f: 1127.0 * np.log(1.0 + np.asarray(f, np.float64) / 700.0)
    lo, hi = mel(low), mel(high)
    delta = (hi - lo) / (n_bins + 1)
    left = lo + np.arange(n_bins)[:, None] * delta
    centre, right = left + delta, left + 2 * delta
    m = mel(sr / n_fft * np.arange(n_fft // 2))[None, :]
    banks = np.maximum(0.0, np.minimum((m - left) / (centre - left), (right - m) / (right - centre)))
    return np.pad(banks, ((0, 0), (0, 1)))                  # the Nyquist bin gets nothing (as torchaudio)


_BANKS = None


def fbank(x):
    """80-bin log mel filterbank, Kaldi style (torchaudio.compliance.kaldi.fbank with Sidon's settings: 25 ms
    frames, 10 ms hop, no dither, DC removed, pre-emphasis 0.97, Povey window, power spectrum, snip edges)."""
    global _BANKS
    if _BANKS is None:
        _BANKS = _mel_banks()
    size, hop = 400, 160
    x = np.asarray(x, np.float64) * 32768.0                # Kaldi counts in 16-bit steps
    if len(x) < size:
        x = np.pad(x, (0, size - len(x)))
    n = 1 + (len(x) - size) // hop
    frames = x[np.arange(size)[None, :] + hop * np.arange(n)[:, None]]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames = frames - 0.97 * np.concatenate([frames[:, :1], frames[:, :-1]], axis=1)
    frames = frames * (np.hanning(size) ** 0.85)[None, :]
    power = np.abs(np.fft.rfft(frames, n=512, axis=1)) ** 2
    return np.log(np.maximum(power @ _BANKS.T, np.finfo(np.float32).eps))


def sidon_features(piece):
    """The predictor's input for one piece (16 kHz): [1, frames/2, 160], normalised per bin, frames in pairs."""
    f = fbank(np.pad(piece, (SIDON_PAD, SIDON_PAD)))
    f = (f - f.mean(axis=0, keepdims=True)) / np.sqrt(f.var(axis=0, ddof=1, keepdims=True) + 1e-7)
    if len(f) % 2:                                          # an even count, the extra frame 1.0 (as Sidon's own)
        f = np.concatenate([f, np.ones((1, f.shape[1]))])
    return f.reshape(1, len(f) // 2, f.shape[1] * 2).astype(np.float32)


def pieces(n_samples, piece_s, sr=SIDON_SR):
    """[(a, b)] sample ranges of at most piece_s seconds; a last one shorter than MIN_LAST_PIECE joins the one before."""
    size = int(piece_s * sr)
    out = [(a, min(a + size, n_samples)) for a in range(0, n_samples, size)]
    if len(out) > 1 and (out[-1][1] - out[-1][0]) < MIN_LAST_PIECE * sr:
        out[-2:] = [(out[-2][0], out[-1][1])]
    return out


def sidon(x16, predictor, vocoder, piece_s):
    """16 kHz mono (high-passed at 50 Hz) in, the rebuilt voice at 48 kHz out (3x the length)."""
    peak = float(np.max(np.abs(x16))) if len(x16) else 0.0
    x = (0.9 * x16 / peak) if peak > 0 else np.asarray(x16, np.float32)
    target = len(x) * SR // SIDON_SR
    x = np.pad(x, (0, SIDON_TAIL)).astype(np.float32)
    out, last = [], None
    for a, b in pieces(len(x), piece_s):
        feats = predictor.run(None, {'input_features': sidon_features(x[a:b])})[0]
        if last is not None:
            feats = np.concatenate([last, feats], axis=1)
        out.append(vocoder.run(None, {'features': feats.astype(np.float32)})[0].reshape(-1)[:-960])
        last = feats[:, -1:]
    y = np.concatenate(out) if out else np.zeros(0, np.float32)
    return (y[:target] if len(y) >= target else np.pad(y, (0, target - len(y)))).astype(np.float32)


def lag_ms(ref, y, sr=SR, most=20):
    """How many ms y runs behind ref (their loudness curves, 1 ms steps); 0 when unsure."""
    hop = sr // 1000
    n = min(len(ref), len(y)) // hop
    if n < 200:
        return 0
    env = lambda s: np.sqrt((s[:n * hop].astype(np.float64).reshape(n, hop) ** 2).mean(1))
    r, q = env(ref), env(y)
    r, q = r - r.mean(), q - q.mean()
    score = {k: float(np.dot(r[max(0, -k):n - max(0, k)], q[max(0, k):n - max(0, -k)]))
             for k in range(-most, most + 1)}
    return max(score, key=score.get)


def shift(y, ms, sr=SR):
    """y moved `ms` earlier (negative: later), the same length."""
    s = int(abs(ms) * sr / 1000)
    if not s:
        return y
    return np.concatenate([y[s:], np.zeros(s, np.float32)]) if ms > 0 else np.concatenate([np.zeros(s, np.float32), y[:-s]])


# ---------------------------------------------------------------- one clip

def voice_rms(x, words, sr=SR):
    """The voice's loudness: the median power over the clip's words (longer than 0.15 s), else the whole clip."""
    spans = [(w['s'], w['e']) for w in words or [] if w.get('e', 0) - w.get('s', 0) > 0.15]
    e = [float(np.mean(x[int(a * sr):int(b * sr)].astype(np.float64) ** 2)) for a, b in spans
         if int(b * sr) - int(a * sr) > 0.05 * sr]
    if not e:
        e = [float(np.mean(x.astype(np.float64) ** 2))] if len(x) else [0.0]
    return float(np.sqrt(np.median(e)))


class Cleaner:
    """Loads a model once and cleans clip after clip (the edit's main process, one clip at a time)."""

    def __init__(self, say=print):
        self.say = say
        self.sessions = {}

    def _get(self, name):
        if name not in self.sessions:
            paths = model_files(name, self.say)
            if name == 'sidon':
                n = threads()
                self.sessions[name] = (_session(paths[0], n), _session(paths[1], n))
            else:
                self.sessions[name] = _session(paths[0], 1)
        return self.sessions[name]

    def clean(self, clip_mp4, words, how):
        """The cleaned voice of one clip (48 kHz mono float32, as loud as the voice was, in step with the clip),
        and what was done: {'how', 'piece_s', 'seconds', 'note'}."""
        t0 = time.time()
        note = None
        piece = None
        if how == VOICE:
            free = free_memory_gb()
            piece = sidon_piece(free)
            if piece is None:
                note = (f'only {free:.1f} GB of memory free (voice cleaning needs about '
                        f'{SIDON_NEED_GB[0][1] * SAFETY + RESERVE_GB:.1f} GB): noise removal instead')
                how = NOISE
        original = read_sound(clip_mp4, SR)
        if how == VOICE:
            predictor, vocoder = self._get('sidon')
            y = sidon(read_sound(clip_mp4, SIDON_SR, 'highpass=f=50'), predictor, vocoder, piece)
            y = shift(y, lag_ms(original, y))
        else:
            x = read_sound(clip_mp4, SR, f'adeclip,volume={DPDF_PRE_GAIN_DB}dB')
            y = dpdfnet(x, self._get('dpdfnet'))
        n = len(original)
        y = y[:n] if len(y) >= n else np.pad(y, (0, n - len(y)))
        after = voice_rms(y, words)
        if after > 1e-7:
            y = y * (voice_rms(original, words) / after)
        return y.astype(np.float32), {'how': how, 'piece_s': piece, 'seconds': round(time.time() - t0, 1),
                                      'note': note}


def _sig(clip_mp4, how):
    st = Path(clip_mp4).stat()
    return f'{st.st_size}-{int(st.st_mtime)}-{how}-{MODELS["sidon" if how == VOICE else "dpdfnet"][0][3][:12]}'


def prepare(jobs, work, say=print):
    """Clean the sound of every job that asks for it (job['sound'] VOICE or NOISE), one clip at a time, before the
    renders. Sets job['voice'] to the cleaned voice (.work/sound/<clip>.<how>.wav), kept while the clip file stays
    the same. A clip whose cleaning fails keeps its own sound (a '!' line says why)."""
    import soundfile as sf
    todo = [j for j in jobs if choice(j.get('sound')) != OFF]
    if not todo:
        return
    sdir = Path(work) / 'sound'
    sdir.mkdir(parents=True, exist_ok=True)
    book_path = sdir / 'sound.json'
    try:
        book = json.loads(book_path.read_text(encoding='utf-8')) if book_path.exists() else {}
    except (ValueError, OSError):
        book = {}
    cleaner = Cleaner(say)
    for j in todo:
        how = choice(j['sound'])
        meta = json.loads(Path(j['meta']).read_text(encoding='utf-8'))
        clip_mp4 = Path(j['clips_dir']) / meta['file']
        name = meta['name']
        old = book.get(name) or {}
        wav = sdir / f'{name}.{how}.wav'
        if old.get('done') == how and old.get('sig') == _sig(clip_mp4, how) and wav.exists():   # a fallback tries again
            j['voice'] = str(wav)
            continue
        try:
            y, info = cleaner.clean(clip_mp4, meta.get('words'), how)
        except SoundCleanError as e:
            say(f'   ! clip {meta["id"]}: {e}. It keeps its own sound.')
            continue
        except Exception as e:                      # a cleaner must never stop the edit
            say(f'   ! clip {meta["id"]}: the sound could not be cleaned ({type(e).__name__}: {str(e)[:120]}). '
                f'It keeps its own sound.')
            continue
        wav = sdir / f'{name}.{info["how"]}.wav'
        sf.write(str(wav), y, SR, subtype='FLOAT')
        book[name] = {'asked': how, 'done': info['how'], 'sig': _sig(clip_mp4, how), 'piece_s': info['piece_s'],
                      'seconds': info['seconds']}
        book_path.write_text(json.dumps(book, indent=1), encoding='utf-8')
        j['voice'] = str(wav)
        extra = f', {info["piece_s"]} s pieces' if info['piece_s'] else ''
        say(f'   clip {meta["id"]}: {NAMES[info["how"]]} in {info["seconds"]:.0f} s{extra}'
            + (f' ({info["note"]})' if info['note'] else ''))
