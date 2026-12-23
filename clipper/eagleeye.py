"""Eagle Eye (CK-005, v3.4): ClipKaro watches the video, not only hears it.

    python run.py eagle <project>           the picture scan (no Claude usage; `parts` says when to start it)
    python run.py eagle <project> --redo    scan again
    python run.py eagle <project> --show    the moments it would show the helpers (needs the scan)

Why: picking started from the words. On the owner's laptop-mic GTA 6 stream (20 Dec 2026) two scenes where
Lucia saves Jason had almost no words from him: on the dock (she drags him to a boat, a police car explodes)
and in the ambulance (an injection; he moved on the webcam as if he got the energy too, without a word). Neither
became a clip until he asked: the readers saw one small frame every 10 seconds next to the words, nothing looked
at the webcam for reactions, and the critic read only words ("26 s pass with no words to explain").

How:
1. **The picture scan** (`scan`): every 0.25 s, how much the picture changes (the webcam left out), how much the
   webcam moves (inside its box) and how bright it is, at 192x108 grey. The video is read in 10-minute pieces by
   the processor and, with an NVIDIA card, by the graphics card's video decoder at the same time (on the owner's
   laptop: 18x and 12x realtime, so a 2.5-hour stream in about 5 minutes, while the readers read). Break screens
   are skipped. Saved in frames/eagle-scan.npz.
2. **The moments** (`moments`): code can't tell meaning (on that stream 114 loud moments and 92 silent webcam jumps
   looked alike to it), so it only points. Two lists, each ranked within the video: (a) loud AND busy on screen
   while the streamer says little (the sound's jump plus the picture's change, against both the stream's usual
   gameplay and the 2 minutes around it); (b) the webcam moving far more than in the minutes around while the
   streamer is quiet (a silent reaction). About one moment per 2.5 minutes of real video, a quarter of them webcam
   ones, none near a spot the readers already named. On top of those (CK-006, `marks`): the gunfire, explosions and
   crashes `fetch` heard in the sound (cues.json "bursts"). A long fight is loud from start to end, so nothing in it
   jumps: on the same stream the hospital shootout (52:59-56:27, no words) ranked 117th of 254 and was never shown,
   with two gunfire marks inside it. At most a third more moments; the lists above keep their places.
3. **The helpers look** (`packets`, from `run.py zoom`): three moments per picture sheet, each as a row of 7 frames
   one every 3 s, so the `clipkaro-eventfinder` helpers check many moments for little usage (frames/eagle-NN.jpg,
   frames/eagle-batch-NN.txt). Their "clip" answers become events like the readers' (frames/events.json), and
   `run.py events` turns them into clips.
4. **The critic sees** (clipper/critic.py): a clip idea with few words from the streamer gets a strip of 8 frames
   in the critic's packet, so it is judged on what is seen.

When (the owner's rules, 21 Dec 2026): on by itself for gameplay and live streams in standard and deep mode; only
when named ("eagle eye") in quick mode and on every other video, in any mode; never in live clipping. settings.json
"eagle_eye": "auto" (that), "on" (every video, every mode) or "off"; "no eagle eye" in the message turns it off
for that video (`parts --eagle-eye yes|no` records the message's word). "eagle_eye_marks": false leaves out the gunfire,
explosion and crash moments (v3.4's lists only).
"""
import argparse
import os
import queue
import subprocess
import threading
import time

import numpy as np

from .common import fmt_ts, load_json, project_dir, save_json, settings

SCAN_V = 1                 # bump when the scan changes, so old scans are redone
FPS = 4                    # picture steps per second
W, H = 192, 108            # the size the picture is read at (grey)
CHUNK_S = 600              # seconds per piece of video a reader takes
CAM_INNER = (0.15, 0.85)   # the part of the webcam box measured (inside a round webcam: no game at its corners)
BLACK = 16                 # a mean brightness below this is a black screen
LOCAL_S = 60               # "the minutes around": this many seconds on each side
MIN_PER_MOMENT = 2.5       # about one moment per this many minutes of real video
CAM_SHARE = 4              # a quarter of the moments are webcam ones (when there is a webcam)
APART_S = 20               # moments (and reader spots) at least this far apart
MARK_SHARE = 3             # gunfire / explosion / crash marks: at most a third of the moments above, on top of them
MARK_AFTER = 3             # a mark's row centres this many seconds after it starts: 9 s before it to 9 s after
QUIET_TALK = 0.3           # a webcam moment needs the streamer quiet: talking at most this share of the seconds
ROW_FRAMES, ROW_STEP, ROW_BEFORE = 7, 3.0, 12.0   # a moment's row: 7 frames, one every 3 s, from 12 s before
CAM_STEP, CAM_BEFORE = 1.5, 7.5                   # a webcam moment's row: one every 1.5 s (a jolt lasts 1-2 s: at
                                                  # 3 s apart the injection reaction looked like "a small smile")
ROWS_PER_SHEET = 3
PER_BATCH = 30             # moments per eventfinder helper
STRIP_FRAMES = 8           # the critic's frame strip of a clip with few words
STRIP_MAX = 12             # at most this many strips per critic round
FEW_WORDS = 0.35           # "few words": the streamer talks less than this share of the clip's time


# ---------------------------------------------------------------- when it runs

def _wish(project):
    return (project or {}).get('wish') or {}


def forced(project, cfg=None):
    """True when Eagle Eye was asked for (the message, or settings.json "on"): frame sheets then run on any video."""
    cfg = settings() if cfg is None else cfg
    w = _wish(project).get('eagle_eye')
    if w is not None:
        return bool(w)
    return str(cfg.get('eagle_eye', 'auto')).lower() == 'on'


def mode(project, cfg=None):
    """(on, why) for this video."""
    cfg = settings() if cfg is None else cfg
    if os.environ.get('CLIPKARO_LIVE'):
        return False, 'never in live clipping (the graphics card belongs to OBS)'
    w = _wish(project).get('eagle_eye')
    if w is False:
        return False, 'the user said "no eagle eye"'
    if w is True:
        return True, 'the user asked for it'
    s = str(cfg.get('eagle_eye', 'auto')).lower()
    if s == 'off':
        return False, 'off in settings.json ("eagle_eye": "off")'
    if s == 'on':
        return True, 'on in settings.json ("eagle_eye": "on")'
    wish = _wish(project)
    if wish.get('mode') == 'quick' and not wish.get('deep'):
        return False, 'quick mode; say "eagle eye" to use it'
    from . import watch
    ok, why = watch.wanted(project, cfg)
    if ok:
        return True, why
    return False, f'{why}; say "eagle eye" to use it'


# ---------------------------------------------------------------- the picture scan

def _files(pdir):
    f = pdir / 'frames'
    return f / 'eagle-scan.npz', f / 'eagle-scan.progress'


def _masks(cam, src_w, src_h):
    """(game mask, webcam slice or None) at W x H."""
    keep = np.ones((H, W), bool)
    if not cam:
        return keep, None
    sx, sy = W / src_w, H / src_h
    x0, y0 = int(cam['x'] * sx), int(cam['y'] * sy)
    x1, y1 = int((cam['x'] + cam['w']) * sx) + 1, int((cam['y'] + cam['h']) * sy) + 1
    keep[max(0, y0 - 1):y1 + 1, max(0, x0 - 1):x1 + 1] = False
    a, b = CAM_INNER
    inner = (slice(int((cam['y'] + cam['h'] * a) * sy), max(int((cam['y'] + cam['h'] * b) * sy), int((cam['y'] + cam['h'] * a) * sy) + 1)),
             slice(int((cam['x'] + cam['w'] * a) * sx), max(int((cam['x'] + cam['w'] * b) * sx), int((cam['x'] + cam['w'] * a) * sx) + 1)))
    return keep, inner


def measure(frames, keep, inner):
    """frames: (k, H, W) grey -> (game change, webcam change, brightness), one value per frame (the first frame's
    changes are NaN: nothing before it)."""
    k = len(frames)
    game, camc = np.full(k, np.nan, np.float32), np.full(k, np.nan, np.float32)
    bright = np.zeros(k, np.float32)
    for a in range(0, k, 240):                # a minute at a time: little memory (two readers at once)
        f = frames[max(0, a - 1):a + 240].astype(np.int16)
        bright[a:a + 240] = f[1 if a else 0:].reshape(len(f) - (1 if a else 0), -1).mean(1)
        if len(f) > 1:
            d = np.abs(f[1:] - f[:-1])
            game[max(1, a):a + 240] = d[:, keep].mean(1)
            if inner is not None:
                camc[max(1, a):a + 240] = d[:, inner[0], inner[1]].mean((1, 2))
    return game, camc, bright


def _gpu_ok():
    try:
        from .card import allowed
        from .gpu import cuda_device_count
        if cuda_device_count() <= 0 or not allowed():
            return False
        out = subprocess.run(['ffmpeg', '-hide_banner', '-hwaccels'], capture_output=True, text=True, timeout=20).stdout
        return 'cuda' in out.split()
    except Exception:
        return False


def _read_chunk(video, a, length, gpu, threads):
    cmd = ['ffmpeg', '-v', 'error', '-nostdin']
    cmd += ['-hwaccel', 'cuda'] if gpu else ['-threads', str(threads), '-skip_loop_filter', 'all', '-flags2', 'fast']
    cmd += ['-ss', f'{a:.3f}', '-t', f'{length:.3f}', '-i', str(video), '-an', '-sn',
            '-vf', f'fps={FPS},scale={W}:{H}:flags=area,format=gray', '-f', 'rawvideo', '-']
    out = subprocess.run(cmd, capture_output=True, timeout=max(600, length * 4))
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode('utf-8', 'replace').strip()[-300:] or f'ffmpeg exit {out.returncode}')
    n = len(out.stdout) // (W * H)
    return np.frombuffer(out.stdout, np.uint8, count=n * W * H).reshape(n, H, W)


def _signature(video, project):
    st = os.stat(video)
    from .watch import cam_box
    return {'v': SCAN_V, 'video': os.path.basename(str(video)), 'size': st.st_size, 'cam': cam_box(project)}


def scan_ready(pdir, project):
    f, _ = _files(pdir)
    if not f.exists():
        return False
    try:
        with np.load(f, allow_pickle=False) as z:
            import json
            meta = json.loads(str(z['meta']))
    except Exception:
        return False
    from .watch import _video
    try:
        return meta == _signature(_video(pdir, project), project)
    except (Exception, SystemExit):
        return meta.get('v') == SCAN_V


def scan_running(pdir):
    """True while another `run.py eagle` scans this video (its progress file was touched in the last minute)."""
    _, prog = _files(pdir)
    try:
        return time.time() - prog.stat().st_mtime < 60 and not (load_json(prog) or {}).get('done')
    except OSError:
        return False


def wait_for_scan(pdir, quiet=False):
    _, prog = _files(pdir)
    said = 0.0
    while scan_running(pdir):
        p = load_json(prog) or {}
        if not quiet and time.time() - said > 30:
            print(f"   (eagle eye: waiting for the picture scan, {p.get('share', 0):.0%} done)", flush=True)
            said = time.time()
        time.sleep(3)


def scan(pdir, project=None, quiet=False, redo=False):
    """Scan the whole video (break screens skipped). Returns frames/eagle-scan.npz."""
    project = project or load_json(pdir / 'project.json', {}) or {}
    out, prog = _files(pdir)
    if not redo and scan_ready(pdir, project):
        return out
    from .watch import _video, cam_box
    from .common import probe
    from .kind import active_breaks
    video = _video(pdir, project)
    info = probe(video)
    dur = float(info.get('duration') or project.get('duration') or 0)
    src_w, src_h = int(info.get('width') or project.get('width') or 1920), int(info.get('height') or project.get('height') or 1080)
    if dur <= 0:
        raise RuntimeError('the video has no length')
    cam = cam_box(project)
    keep, inner = _masks(cam, src_w, src_h)
    breaks = [(b['start'], b['end']) for b in active_breaks(project)]
    todo = queue.Queue()
    chunks = []
    for a in np.arange(0.0, dur, CHUNK_S):
        b = min(dur, a + CHUNK_S)
        if any(x <= a and b <= y for x, y in breaks):
            continue                       # a piece wholly inside a break screen: nothing to look at
        chunks.append((float(a), float(b)))
    for c in chunks:
        todo.put(c)
    steps = int(np.ceil(dur * FPS)) + 1
    game, camc, bright = (np.full(steps, np.nan, np.float32) for _ in range(3))
    lock = threading.Lock()
    state = {'done': 0.0, 'errors': [], 'gpu_failed': False}
    total = sum(b - a for a, b in chunks) or 1.0
    t0 = time.time()
    out.parent.mkdir(parents=True, exist_ok=True)
    cpu_threads = max(2, (os.cpu_count() or 4) - 2)
    workers = [('cpu', cpu_threads)] + ([('gpu', 0)] if _gpu_ok() else [])
    if not quiet:
        print(f"-> eagle eye: scanning the picture of {fmt_ts(total).split('.')[0]} of video "
              f"({' + '.join('the graphics card' if w == 'gpu' else 'the processor' for w, _ in workers)}; "
              'no Claude usage) ...', flush=True)

    def work(kind, threads):
        while True:
            try:
                a, b = todo.get_nowait()
            except queue.Empty:
                return
            try:
                fr = _read_chunk(video, a, b - a, kind == 'gpu', threads)
            except Exception as e:
                if kind == 'gpu':                 # the graphics card can't: the processor takes its pieces
                    state['gpu_failed'] = True
                    todo.put((a, b))
                    return
                state['errors'].append(f'{fmt_ts(a)}: {e}')
                continue
            g, c, br = measure(fr, keep, inner)
            i0 = int(round(a * FPS))
            n = min(len(g), steps - i0)
            with lock:
                game[i0:i0 + n], camc[i0:i0 + n], bright[i0:i0 + n] = g[:n], c[:n], br[:n]
                state['done'] += b - a
                share = state['done'] / total
                save_json(prog, {'share': round(share, 3), 'done': False, 'started': t0})
            if not quiet:
                print(f'   eagle eye: {share:.0%} ({time.time() - t0:.0f} s)', flush=True)

    save_json(prog, {'share': 0.0, 'done': False, 'started': t0})
    ts = [threading.Thread(target=work, args=w, daemon=True) for w in workers]
    for t in ts:
        t.start()
    while any(t.is_alive() for t in ts):
        for t in ts:
            t.join(timeout=20)
        try:
            os.utime(prog)                    # the heartbeat: `zoom` waits while this file stays fresh
        except OSError:
            pass
    if state['gpu_failed'] and not todo.empty():
        work('cpu', cpu_threads)              # the graphics card gave up after the processor's thread finished
    if state['errors'] and not quiet:
        print(f"   ! eagle eye: {len(state['errors'])} piece(s) could not be read: {state['errors'][0]}")
    import json
    np.savez_compressed(out, game=game, cam=camc, bright=bright, fps=np.array(FPS),
                        meta=np.array(json.dumps(_signature(video, project))))
    save_json(prog, {'share': 1.0, 'done': True, 'seconds': round(time.time() - t0, 1)})
    if not quiet:
        print(f'-> eagle eye: picture scanned in {time.time() - t0:.0f} s', flush=True)
    return out


# ---------------------------------------------------------------- the moments

def _rolling_median(x, half, mask):
    """The median of x over [i - half, i + half], counting only the seconds where mask holds."""
    n = len(x)
    out = np.zeros(n, np.float32)
    for i in range(n):
        a, b = max(0, i - half), min(n, i + half + 1)
        seg = x[a:b][mask[a:b]]
        out[i] = np.median(seg) if len(seg) else 0.0
    return out


def _window_max(x, half):
    n = len(x)
    return np.array([x[max(0, i - half):i + half + 1].max() if n else 0 for i in range(n)], np.float32)


def _rank(x, mask):
    """0..1: where each second stands among the video's real seconds."""
    r = np.zeros(len(x), np.float32)
    idx = np.where(mask)[0]
    if len(idx) > 1:
        order = np.argsort(x[idx], kind='stable')
        r[idx[order]] = np.linspace(0, 1, len(idx))
    return r


def talk_seconds(pdir, n):
    """1 for each second in which the streamer talks (the main voice when voices.json knows it, else any word)."""
    talk = np.zeros(n, np.float32)
    v = load_json(pdir / 'transcript' / 'voices.json') or {}
    if v.get('lines') and v.get('main') is not None:
        for s, e, who, *_ in v['lines']:
            if who == v['main']:
                talk[max(0, int(s)):min(n, int(e) + 1)] = 1
        return talk
    words = load_json(pdir / 'transcript' / 'words.json') or []
    words = words.get('words', []) if isinstance(words, dict) else words
    for w in words:
        if not w.get('unsure'):
            talk[max(0, int(w['s'])):min(n, int(w['e']) + 1)] = 1
    return talk


def signals(pdir, project, arrays=None):
    """Per second of the video: the scores the moments are picked from (a dict of arrays)."""
    if arrays is None:
        with np.load(_files(pdir)[0], allow_pickle=False) as z:
            arrays = {k: z[k] for k in ('game', 'cam', 'bright')}
    g4, c4, b4 = (np.asarray(arrays[k], np.float32) for k in ('game', 'cam', 'bright'))
    n = len(g4) // FPS
    if n < 10:
        return None
    per = lambda x: x[:n * FPS].reshape(n, FPS)                                  # noqa: E731
    import warnings
    with warnings.catch_warnings(), np.errstate(all='ignore'):
        warnings.simplefilter('ignore', RuntimeWarning)                           # seconds never scanned (breaks)
        g = np.nanmean(per(g4), 1)
        c2 = np.convolve(np.nan_to_num(c4, nan=0.0), [0.5, 0.5], 'same')       # held for half a second
        cam = per(c2).max(1)
        bright = np.nanmean(per(b4), 1)
    from .kind import active_breaks
    valid = ~np.isnan(g) & ~np.isnan(bright) & (np.nan_to_num(bright) >= BLACK)
    for br in active_breaks(project):
        valid[max(0, int(br['start'])):min(n, int(np.ceil(br['end'])))] = False
    g = np.nan_to_num(g)
    if valid.sum() < 10:
        return None
    g5 = np.array([np.median(g[max(0, i - 2):i + 3]) for i in range(n)], np.float32)   # a scene cut alone is no action
    usual = max(float(np.median(g5[valid])), 0.5)
    loc = np.maximum(_rolling_median(g, LOCAL_S, valid), 0.5)
    busy = np.convolve(np.maximum(g5 / usual, g5 / loc), np.ones(5) / 5, 'same')
    has_cam = not np.isnan(c4).all()
    if has_cam:
        cl = np.maximum(_rolling_median(cam, LOCAL_S, valid), 0.6)
        jump = cam / cl
        cam_move = np.convolve(np.clip(jump - 2, 0, 40), np.ones(8), 'same')
    else:
        jump = cam_move = np.zeros(n, np.float32)
    try:
        from .watch import loudness
        loud = np.asarray(loudness(pdir), np.float32)
    except Exception:
        loud = np.zeros(n, np.float32)
    loud = np.pad(loud, (0, max(0, n - len(loud))))[:n]
    talk = talk_seconds(pdir, n)
    quiet = 1 - np.convolve(talk, np.ones(11) / 11, 'same')
    sound = _rank(_window_max(np.maximum(loud, 0), 6), valid)
    seen = _rank(_window_max(busy, 6), valid)
    action = (sound + seen) * (0.6 + 0.4 * quiet)
    reaction = _rank(_window_max(cam_move, 6), valid) * (quiet >= 1 - QUIET_TALK) if has_cam else np.zeros(n, np.float32)
    return {'n': n, 'valid': valid, 'action': action, 'reaction': reaction, 'busy': busy, 'loud': loud,
            'jump': jump, 'talk': talk, 'quiet': quiet, 'has_cam': has_cam}


def _pick(score, valid, taken, k, align=lambda t: t):
    """Up to k (second found, second shown) with the highest score; the seconds shown APART_S apart and from
    `taken` (reader spots, earlier picks)."""
    out = []
    for t in np.argsort(-score, kind='stable'):
        if len(out) >= k or score[t] <= 0:
            break
        if not valid[t]:
            continue
        at = int(align(int(t)))
        if any(abs(at - x) < APART_S for x in taken + [y for _, y in out]):
            continue
        out.append((int(t), at))
    return out


def _why(sig, t, kind):
    a, b = max(0, t - 6), t + 7
    bits = []
    if kind == 'webcam':
        bits.append(f"the webcam moves {float(sig['jump'][a:b].max()):.0f}x more than in the minutes around")
    else:
        if float(sig['loud'][a:b].max()) >= 6:
            bits.append(f"the sound jumps {float(sig['loud'][a:b].max()):.0f} dB")
        bits.append(f"the picture is {float(sig['busy'][a:b].max()):.1f}x as busy as usual")
    return 'Eagle Eye: ' + ', '.join(bits + [_talk_note(sig, t)])


def _talk_note(sig, t):
    talk = float(sig['talk'][max(0, t - 10):t + 11].mean())
    return 'the streamer is quiet' if talk < 0.1 else f'the streamer talks {talk:.0%} of the time'


def marks(pdir, sig, taken, k):
    """Up to k moments at the gunfire, explosions and crashes heard in the sound (transcript/cues.json "bursts":
    [start, end, kind, strength]), the surest first, APART_S from each other and from `taken`; none in a break
    screen. [] without marks (sound.py keeps only the clearest, and talk over the game can hide them)."""
    bursts = (load_json(pdir / 'transcript' / 'cues.json') or {}).get('bursts') or []
    out, taken = [], list(taken)
    for b in sorted(bursts, key=lambda b: (-(b[3] if len(b) > 3 else 0), b[0])):
        if len(out) >= k:
            break
        t = int(b[0])
        at = min(sig['n'] - 1, t + MARK_AFTER)
        if not (0 <= t < sig['n'] and sig['valid'][t]) or any(abs(at - x) < APART_S for x in taken):
            continue
        taken.append(at)
        out.append({'at': float(at), 'where': 'game', 'why': _mark_why(sig, t, b[2]), 'by': 'eagle'})
    return out


def _mark_why(sig, t, kind):
    said = {'explosion': 'an explosion', 'crash': 'a crash'}.get(kind, kind)
    return f'Eagle Eye: {said} in the sound at {fmt_ts(t).split(".")[0]}, {_talk_note(sig, t)}'


def moments(pdir, project, reader_spots=(), sig=None, cfg=None):
    """The moments to show the helpers: [{'at', 'where', 'why', 'by': 'eagle'}], in time order."""
    sig = sig or signals(pdir, project)
    if not sig:
        return []
    usable_min = float(sig['valid'].sum()) / 60
    cap = max(4, int(round(usable_min / MIN_PER_MOMENT)))
    taken = [int(round(float(s['at']))) for s in reader_spots]
    cam_k = cap // CAM_SHARE if sig['has_cam'] else 0
    cams = _pick(sig['reaction'], sig['valid'], taken, cam_k, lambda t: _onset(sig, t))
    acts = _pick(sig['action'], sig['valid'], taken + [at for _, at in cams], cap - len(cams), lambda t: _peak(sig, t))
    out = [{'at': float(at), 'where': 'webcam', 'why': _why(sig, t, 'webcam'), 'by': 'eagle'} for t, at in cams]
    out += [{'at': float(at), 'where': 'game', 'why': _why(sig, t, 'game'), 'by': 'eagle'} for t, at in acts]
    if (settings() if cfg is None else cfg).get('eagle_eye_marks', True):
        out += marks(pdir, sig, taken + [int(m['at']) for m in out], max(1, cap // MARK_SHARE))
    return sorted(out, key=lambda m: m['at'])


def _onset(sig, t, before=14, after=8, back=20):
    """Where a webcam moment's row should centre: 4 s after its movement starts. The start: from the strongest
    second near t, back through the seconds that still move (at least 3x the minutes around, gaps of up to 2 s),
    at most 20 s (on the GTA stream the reaction came in two bursts, 11 s apart: the first one counts)."""
    a, b = max(0, t - before), min(sig['n'], t + after + 1)
    j = sig['jump']
    if b <= a or float(j[a:b].max()) < 3:
        return t
    start = p = a + int(np.argmax(j[a:b]))
    gap = 0
    for x in range(p - 1, max(-1, p - back - 1), -1):
        if j[x] >= 3:
            start, gap = x, 0
        else:
            gap += 1
            if gap > 2:
                break
    return min(sig['n'] - 1, start + 4)


def _peak(sig, t, half=6):
    """A game moment centres on its strongest second near t (the loudest and busiest)."""
    a, b = max(0, t - half), min(sig['n'], t + half + 1)
    score = np.maximum(sig['loud'][a:b], 0) / 10 + sig['busy'][a:b]
    return a + int(np.argmax(score)) if len(score) else t


# ---------------------------------------------------------------- the helpers' sheets and packets

def row_times(m):
    """(first frame's second, seconds between frames) of a moment's row."""
    step, before = (CAM_STEP, CAM_BEFORE) if m['where'] == 'webcam' else (ROW_STEP, ROW_BEFORE)
    return max(0.0, m['at'] - before), step


def _inset(cam, where, h=140):
    """The webcam inset's size: for a webcam moment big and in its own shape (a round webcam stays round), else
    the frame sheets' usual small one. `h`: its height in a 320x180 tile."""
    from .watch import INSET
    if where != 'webcam' or not cam:
        return INSET[where]
    return int(min(h * 11 // 7, h * cam['w'] / max(1, cam['h']))) // 2 * 2, h


def _row(pdir, project, m, video, tmp):
    """The 7 frames of one moment as tiles [(path, label, loud, word, laugh)]."""
    from .watch import _tile_filter, cam_box
    t0, step = row_times(m)
    for old in tmp.glob('r*.jpg'):
        old.unlink()
    span = step * ROW_FRAMES                   # one step more than the frames need: ffmpeg's fps filter rounds
    cam = cam_box(project)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-nostdin', '-ss', f'{t0:.3f}', '-i', str(video), '-t', f'{span:g}',
                    '-vf', f'fps=1/{step:g},{_tile_filter(None, cam, _inset(cam, m["where"]))}', '-q:v', '4',
                    str(tmp / 'r%02d.jpg')], check=True)
    tiles = []
    for p in sorted(tmp.glob('r*.jpg'))[:ROW_FRAMES]:
        t = t0 + (int(p.stem[1:]) - 1) * step
        label = fmt_ts(t).split('.')[0] if step >= 1 and float(t).is_integer() else f'{int(t // 60)}:{t % 60:04.1f}'
        tiles.append((p, label, False, '', False))
    if tiles:
        tiles[0] = (tiles[0][0], f"#{m['n']} {tiles[0][1]}", False, '', False)
    while tiles and len(tiles) < ROW_FRAMES:                  # the video ends: keep the rows lined up
        tiles.append((None, '', False, '', False))
    return tiles


def packets(pdir, project, spots, first_n, quiet=False):
    """Eagle Eye sheets and packets for `spots` (numbered from first_n): frames/eagle-batch-NN.txt."""
    from .watch import _video, compose, transcript_near
    import shutil
    video = _video(pdir, project)
    fdir = pdir / 'frames'
    tmp = fdir / '.eagle'
    tmp.mkdir(parents=True, exist_ok=True)
    out = []
    for b in range(0, len(spots), PER_BATCH):
        k = b // PER_BATCH + 1
        part = spots[b:b + PER_BATCH]
        rows = [f'# ClipKaro Eagle Eye, packet {k}: "{project.get("title") or pdir.name}". Instructions: '
                f'.claude/agents/clipkaro-eventfinder.md (its "Eagle Eye packets" part). Write frames/eagle-batch-{k:02d}.json.',
                '# These moments were found by the picture, the sound and the webcam, not by the words: many are nothing '
                '(walking, a menu, a loading screen, someone shifting in the chair). Each is a ROW of 7 frames on a sheet '
                'with 3 rows ("#N" on its first frame): one every 3 s for a game moment, one every 1.5 s for a webcam '
                'moment (its webcam drawn big).', '']
        for s0 in range(0, len(part), ROWS_PER_SHEET):
            group = part[s0:s0 + ROWS_PER_SHEET]
            tiles = []
            for i, m in enumerate(group):
                m['n'] = first_n + b + s0 + i
                row = _row(pdir, project, m, video, tmp)
                kept = tmp / f"row-{m['n']}"
                kept.mkdir(exist_ok=True)
                fixed = []
                for p, label, *rest in row:                     # the next row's ffmpeg reuses the file names
                    if p is None:
                        fixed.append((None, label, *rest))
                        continue
                    q = kept / p.name
                    shutil.copy2(p, q)
                    fixed.append((q, label, *rest))
                tiles += fixed
            blank = tmp / 'none.jpg'                            # no file: compose leaves that tile black
            sheet = compose([t if t[0] is not None else (blank, *t[1:]) for t in tiles],
                            fdir / f"eagle-{first_n + b + s0:03d}.jpg", cols=ROW_FRAMES) \
                if any(t[0] is not None for t in tiles) else None
            for r, m in enumerate(group, 1):
                t0, step = row_times(m)
                rows += ['=' * 90, f"## SPOT {m['n']} at {fmt_ts(m['at']).split('.')[0]} ({m['at']:.1f} s), {m['where']}",
                         m['why'],
                         (f'sheet: {sheet.relative_to(pdir)}, row {r} (7 frames, one every {step:g} s, '
                          f'{t0:.1f}-{t0 + step * (ROW_FRAMES - 1):.1f} s; the webcam enlarged in the corner)'
                          if sheet else 'sheet: none (no frames there: past the end?)'),
                         'what is said around it (seconds in the video):'] + transcript_near(pdir, m['at'] - 15, m['at'] + 15)
                rows.append('')
        f = fdir / f'eagle-batch-{k:02d}.txt'
        f.write_text('\n'.join(rows) + '\n', encoding='utf-8')
        out.append(f)
        if not quiet:
            print(f'   eagle eye: {min(len(spots), b + PER_BATCH)} of {len(spots)} moment(s) on sheets', flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


# ---------------------------------------------------------------- the critic's frame strips

def few_words(pdir, ranges, talk=None):
    """True when the streamer talks less than FEW_WORDS of the clip's time."""
    if talk is None:
        talk = talk_seconds(pdir, int(max(b for _, b in ranges)) + 2)
    tot = sum(b - a for a, b in ranges)
    said = sum(float(talk[int(a):int(np.ceil(b))].sum()) for a, b in ranges)
    return tot > 0 and said / tot < FEW_WORDS


def strip(pdir, project, ranges, out, video=None):
    """8 frames spread over the clip (its pieces in their order): one sheet, 4 across and 2 down."""
    from .watch import _tile_filter, _video, cam_box, compose
    video = video or _video(pdir, project)
    cam = cam_box(project)
    inset = _inset(cam, 'webcam', 100)         # in its own shape and bigger, yet the game still shows around it
    tot = sum(b - a for a, b in ranges)
    times, off = [], 0.0                       # (second in the video, second in the clip)
    marks = [(k + 0.5) * tot / STRIP_FRAMES for k in range(STRIP_FRAMES)]
    for a, b in ranges:
        times += [(a + x - off, x) for x in marks if off <= x < off + (b - a)]
        off += b - a
    tmp = out.parent / '.strip'
    tmp.mkdir(parents=True, exist_ok=True)
    tiles = []
    for i, (t, at) in enumerate(times):
        p = tmp / f'{out.stem}-{i}.jpg'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-nostdin', '-ss', f'{t:.2f}', '-i', str(video), '-frames:v', '1',
                        '-vf', _tile_filter(None, cam, inset), '-q:v', '4', str(p)], check=False)
        if p.exists():
            tiles.append((p, f'{int(at // 60)}:{int(at % 60):02d}', False, '', False))   # the time in the clip
    sheet = compose(tiles, out, cols=4)
    for p, *_ in tiles:
        try:
            p.unlink()
        except OSError:
            pass
    return sheet


def strips_for(pdir, project, ideas, cdir):
    """{idea index: strip path relative to the project} for the ideas with few words (at most STRIP_MAX, the fewest
    words first). Empty when Eagle Eye is off for this video."""
    if not mode(project)[0]:
        return {}
    import hashlib
    end = max((b for x in ideas for _, b in x['ranges']), default=0)
    talk = talk_seconds(pdir, int(end) + 2)
    share = []
    for i, x in enumerate(ideas):
        tot = sum(b - a for a, b in x['ranges'])
        said = sum(float(talk[int(a):int(np.ceil(b))].sum()) for a, b in x['ranges'])
        if tot > 0 and said / tot < FEW_WORDS:
            share.append((said / tot, i))
    out = {}
    try:
        from .watch import _video
        video = _video(pdir, project)
    except (Exception, SystemExit):
        return {}
    (cdir / 'frames').mkdir(parents=True, exist_ok=True)
    for _, i in sorted(share)[:STRIP_MAX]:
        token = hashlib.sha1(repr(ideas[i]['ranges']).encode()).hexdigest()[:8]
        f = cdir / 'frames' / f'f-{token}.jpg'
        if f.exists() or strip(pdir, project, ideas[i]['ranges'], f, video):
            out[i] = f.relative_to(pdir.parent.parent).as_posix()
    used = {v.rsplit('/', 1)[-1] for v in out.values()}
    for old in (cdir / 'frames').glob('f-*.jpg'):       # strips of earlier rounds no packet points at any more
        if old.name not in used:
            old.unlink(missing_ok=True)
    return out


# ---------------------------------------------------------------- the command

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project')
    ap.add_argument('--redo', action='store_true', help='scan again')
    ap.add_argument('--show', action='store_true', help='list the moments it would show the helpers')
    a = ap.parse_args()
    pdir = project_dir(a.project)
    project = load_json(pdir / 'project.json', {}) or {}
    on, why = mode(project)
    if not on and not a.show:
        print(f'-> eagle eye: off ({why})')
        return
    if scan_running(pdir) and not a.redo:
        print('-> eagle eye: a scan of this video is already running; waiting for it')
        wait_for_scan(pdir)
    scan(pdir, project, redo=a.redo)
    if a.show:
        spots = load_json(pdir / 'frames' / 'spots.json') or []
        ms = moments(pdir, project, [s for s in spots if s.get('by') != 'eagle'])
        print(f'-> eagle eye: {len(ms)} moment(s) for the helpers:')
        for m in ms:
            print(f"   {fmt_ts(m['at']).split('.')[0]:>8}  {m['where']:6s}  {m['why']}")
        return
    print(f'next: `python run.py zoom {pdir.name}` (after `topics`) shows these moments to the eventfinder helpers too')


if __name__ == '__main__':
    main()
