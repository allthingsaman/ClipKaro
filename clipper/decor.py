"""Decorated gaming clips (CK-010): a meme, his face large, a frozen or grey moment, rarely a drawn joke.

Only for gameplay and entertainment (kind.fun_ok; allowed() adds the setting, the user's word, the mode and live
clipping). The marks are picked by `run.py decor` (decorpick.py) and are in clips.json, per clip:

    "decor": [{"at": 1193.9, "after": 1189.6, "kind": "face", "len": 1.2, "why": "he reacts to the fail"}]

    at      the second in the video (as in the transcript) where it starts
    after   the second of the thing it answers: what happens, or the end of the sentence
    kind    "meme" | "face" | "freeze" | "grey" | "joke"
    why     in one line; a mark without it is refused
    len     seconds (LIMITS)
    item    meme: its id in the library, or a file
    from    meme: seconds into it to start at (a long one: only its best part)
    where   meme: "game" (over the game, the face stays) or "full"
    text    joke: the one line on the card
    sound   a mood of sounds/ ("fail", "shock" ...), "own" (the meme's), a library sound's id, or nothing
    off     true: switched off (the review Studio); it can be switched on again

No mark is the normal answer. The rules here are about place and time, never about how many. Nothing here
changes a clip's length, its captions or its sound but for the sounds the marks name.
"""
import re
import subprocess

import cv2
import numpy as np

from . import kind as kindlib
from . import memes as memeslib
from .layout import CAP_H
from . import sfx as sfxlib
from .common import ASSETS, H, W, imread
from .facecam import TOP_H

LIMITS = {'meme': (0.2, 2.5), 'face': (0.7, 2.0), 'freeze': (0.4, 1.5), 'grey': (1.5, 2.5), 'joke': (1.0, 2.5)}
DEFAULT_LEN = {'meme': 1.5, 'face': 1.2, 'freeze': 0.8, 'grey': 2.0, 'joke': 1.8}
QUIET = ('meme', 'freeze', 'joke')  # these never run over his words
COVERS = ('meme', 'face', 'joke')   # these hide the emojis while they are up
EVENT_HOLD = 1.0                    # the second in which something happens stays as it is
GAP = 0.3                           # between two added things
FACE_D, FACE_Y = 1080, 1100         # the large face with the words above it: its circle's width and centre line
FACE_HIGH = 800                     # words on this line or higher (face on top: 760) only meet the circle's top
FACE_TOP, FACE_END = 100, 1760      # a circle moved off the words still stays between these lines
SOUND_GAIN = {'own': -8.0, 'sound': -10.0}


LIVE_PIECE = re.compile(r'^live-.+-p\d+$')      # a live session's piece (live.py names them so)


def allowed(project, cfg, name='', picking=False):
    """(may this video get added things?, why not). `picking`: choosing new marks, which basic mode only does when
    the message asked. Marks already there are drawn in any mode."""
    p, cfg = project or {}, cfg or {}
    wish = p.get('wish') or {}
    said = wish.get('decorate')
    if LIVE_PIECE.match(str(name or p.get('slug') or '')):
        return False, 'never in live clipping: those clips are posted without anyone looking first'
    if said is False:
        return False, 'plain clips were asked for this video'
    if said is None and str(cfg.get('decorate', 'auto')).lower() == 'off':
        return False, 'settings.json "decorate" is "off"'
    if picking and said is None and wish.get('mode') == 'quick' and not wish.get('deep'):
        return False, 'basic mode adds nothing unless the message asks for decoration'
    if not kindlib.fun_ok(p):
        return False, 'only gameplay and entertainment videos get it (project.json "entertainment")'
    return True, ''


def clip_allowed(project, meta):
    """A clip from a talking stretch of a game stream (Twitch's "Just Chatting") gets nothing."""
    if (project or {}).get('entertainment') is not True and kindlib.in_talk_chapter(project, meta.get('parts')):
        return False, 'this clip is from a talking part of the stream (not a game)'
    return True, ''


def clip_to_source(t, meta):
    """A second of the clip -> the second of the video playing then."""
    at = 0.0
    for a, b in meta.get('parts', []):
        if t < at + (b - a) + 1e-6:
            return a + max(0.0, t - at)
        at += b - a
    return meta['parts'][-1][1]


def check(marks, meta, clip_times, events=()):
    """The marks that may be drawn, as [{t0, t1, kind, ...}] in clip seconds, and a line for every refused one.
    `clip_times`: edit.clip_times. `events`: more source seconds in which something happens (the mood sounds)."""
    out, notes = [], []
    marks = [m for m in marks or [] if isinstance(m, dict) and not m.get('off')]
    happens = [float(m['after']) for m in marks if m.get('after') is not None] + [float(e) for e in events]
    held = [c for t in happens for c in clip_times(t, meta)]
    words = meta.get('words') or []
    timed = []
    for m in marks:
        what = f"decor \"{m.get('kind')}\" at {m.get('at')}"
        k = m.get('kind')
        if k not in LIMITS:
            notes.append(f'{what}: not a kind ({", ".join(LIMITS)})')
        elif not str(m.get('why') or '').strip():
            notes.append(f'{what}: no "why"')
        elif m.get('at') is None or m.get('after') is None:
            notes.append(f'{what}: needs "at" (where it starts) and "after" (what it answers), in video seconds')
        elif not clip_times(float(m['at']), meta):
            notes.append(f'{what}: that second is not in the clip')
        else:
            lo, hi = LIMITS[k]
            length = min(hi, max(lo, float(m.get('len') or DEFAULT_LEN[k])))
            for t0 in clip_times(float(m['at']), meta):
                timed.append((t0, dict(m, t0=round(t0, 3), t1=round(t0 + length, 3))))
    for t0, m in sorted(timed, key=lambda x: x[0]):
        t1, k = m['t1'], m['kind']
        what = f'decor "{k}" at {m["at"]}'
        after = [c for c in clip_times(float(m['after']), meta) if c <= t0]
        said = [w for w in words if not (k != 'freeze' and w.get('game'))]
        before = max((w for w in said if w['s'] < t0), key=lambda w: w['e'], default=None)
        if t1 > meta['duration'] + 1e-6:
            notes.append(f'{what}: runs past the end of the clip')
        elif not after:
            notes.append(f'{what}: starts before what it answers')
        elif any(t0 < e + EVENT_HOLD - 1e-3 and t1 > e - 0.1 for e in held):
            notes.append(f'{what}: covers the second in which something happens')
        elif out and t0 < out[-1]['t1'] + GAP:
            notes.append(f'{what}: two added things at once')
        elif k in QUIET and any(w['s'] < t1 - 0.1 and w['e'] > t0 + 0.1 for w in said):
            notes.append(f'{what}: runs over words being said')
        elif k in ('meme', 'joke') and before and t0 - before['e'] < 0.6 \
                and not str(before['w']).rstrip().endswith(('.', '?', '!', '।')):
            notes.append(f'{what}: starts in the middle of a sentence')
        else:
            out.append(m)
    return out, notes


def _cue(m, row, rows, at):
    """The sound of one mark, as a cue for the mix, or None."""
    name = str(m.get('sound') or '')
    if not name or name == 'none':
        return None
    if name == 'own':
        r, gain, start = row, SOUND_GAIN['own'], float(m.get('start') or 0)
        long = m['t1'] - m['t0']
    else:
        r = next((x for x in rows if x['id'] == name and x.get('kind') == 'sound'), None)
        if not r:
            it = sfxlib.pick(name, None, set(), salt=f"decor:{m['at']}")
            if not it:
                return None
            return {'file': it['file'], 'path': it.get('path'), 'role': 'decor', 'offset': it['start'],
                    'length': round(min(it['length'], sfxlib.MAX_LEN), 3), 'at': round(at, 3),
                    'gain_db': sfxlib.GAIN.get(name, -14), 'norm_db': it.get('norm_db', 0)}
        gain, start = SOUND_GAIN['sound'], float(r.get('from_s') or 0)
        long = min(float(r.get('s') or sfxlib.MAX_LEN), sfxlib.MAX_LEN)
    if not r or not r.get('sound', True):
        return None
    return {'file': r['id'], 'path': r['path_here'], 'role': 'decor', 'offset': round(start, 3),
            'length': round(long, 3), 'at': round(at, 3), 'gain_db': gain, 'norm_db': r.get('norm_db', 0)}


def face_spot(lines):
    """(centre line, width) of the large face, so that no words cross it. lines: the centre lines of the words
    shown while it is up. Words high up leave it where it is (FACE_Y, FACE_D); words lower down get the larger
    of the two circles that fit wholly above or wholly below them."""
    if max(lines) <= FACE_HIGH:
        return FACE_Y, FACE_D
    bottom = min(lines) - CAP_H // 2 - 10
    top = max(lines) + CAP_H // 2 + 10
    above, below = min(FACE_D, bottom - FACE_TOP), min(FACE_D, FACE_END - top)
    d = max(above, below) // 2 * 2
    return (bottom - d // 2 if above >= below else top + d // 2), d


def plan(project, picked, meta, clip_times, cfg, video=None, say=print, name='', captions=None, line=None):
    """(things to draw, sound cues) for one clip. Both empty without marks, or when the video may not have them.
    captions, line: the edit's caption groups and their usual centre line (else the clip's own)."""
    marks = [m for m in picked.get('decor') or [] if isinstance(m, dict) and not m.get('off')]
    if not marks:
        return [], []
    ok, why = allowed(project, cfg, name)
    if ok:
        ok, why = clip_allowed(project, meta)
    if not ok:
        say(f'   ! decor refused: {why}')
        return [], []
    events = [s[0] for s in picked.get('sfx') or [] if isinstance(s, (list, tuple)) and s]
    good, notes = check(marks, meta, clip_times, events)
    rows = memeslib.items(cfg) if any(m['kind'] == 'meme' or m.get('sound') for m in good) else []
    out, cues = [], []
    for m in good:
        row = None
        if m['kind'] == 'meme':
            row = memeslib.get(m.get('item'), rows)
            if not row or row.get('kind') not in memeslib.SHOWN:
                notes.append(f'decor "meme" at {m["at"]}: no meme "{m.get("item")}" to show')
                continue
            m.update(file=row['path_here'], picture=row['kind'],
                     start=float(row.get('in') or 0) + float(m.get('from') or 0))
        if m['kind'] == 'face':
            cam = project.get('facecam') or cfg.get('facecam')
            if not cam or not video:
                notes.append(f'decor "face" at {m["at"]}: no webcam or no video to take it from')
                continue
            m.update(cam=cam, video=str(video), start=clip_to_source(m['t0'], meta))
            usual = line or meta.get('caption_y') or 1270
            shown = [g.get('y', usual) for g in captions or [] if g['start'] < m['t1'] and g['end'] > m['t0']]
            m['face_y'], m['face_d'] = face_spot(shown or [usual])
        if m['kind'] == 'joke' and not str(m.get('text') or '').strip():
            notes.append(f'decor "joke" at {m["at"]}: no "text"')
            continue
        cue = _cue(m, row, rows, m['t0'])
        heard = next((x for x in rows if x['id'] == m.get('sound') and x.get('kind') == 'sound'), None) if cue else None
        creds = [c for c in (memeslib.credit(row), memeslib.credit(heard)) if c]
        if creds:
            m['credits'] = creds                     # post.py adds them to the posting texts
        if cue:
            cues.append(cue)
        elif str(m.get('sound') or 'none') != 'none':
            notes.append(f'decor "{m["kind"]}" at {m["at"]}: no sound "{m["sound"]}" (shown without one)')
        m['game_y'] = H - TOP_H if meta.get('facecam_order') == 'face_top' else 0
        m['game_h'] = TOP_H if meta.get('layout') == 'facecam' else H
        out.append(m)
    for n in notes:
        say(f'   ! {n}')
    for m in out:
        say(f"   decor {m['kind']} {m['t0']:.1f}-{m['t1']:.1f}s" + (f" {m.get('item')}" if m.get('item') else ''))
    return out, cues


# ---------------- drawing ----------------

def _video_frames(path, start, length, fps, vf):
    """The frames of a stretch of a video, filtered by vf (which ends in a fixed size)."""
    probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                            'stream=width,height', '-of', 'csv=p=0', str(path)], capture_output=True, text=True)
    w, h = (int(x) for x in probe.stdout.strip().split(',')[:2])
    size = [s for s in vf.split(',') if s.startswith('scale=')]
    if size:
        w, h = (int(x) for x in size[-1][6:].split(':')[:2])
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{start:.3f}', '-t', f'{length:.3f}', '-i', str(path),
                          '-vf', f'fps={fps},{vf}', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'],
                         capture_output=True, check=True).stdout
    n = w * h * 3
    return [np.frombuffer(raw[i:i + n], np.uint8).reshape(h, w, 3) for i in range(0, len(raw) - n + 1, n)]


def _even(x):
    return max(2, int(round(x / 2)) * 2)


def fit(picture, w, h):
    """picture whole inside w x h, over a blurred darker copy of itself."""
    ph, pw = picture.shape[:2]
    s = max(w / pw, h / ph)
    big = cv2.resize(picture, (max(w, int(pw * s + 1)), max(h, int(ph * s + 1))))
    x, y = (big.shape[1] - w) // 2, (big.shape[0] - h) // 2
    back = cv2.resize(cv2.GaussianBlur(cv2.resize(big[y:y + h, x:x + w], (w // 8, h // 8)), (0, 0), 4), (w, h))
    back = (back * 0.55).astype(np.uint8)
    s = min(w / pw, h / ph)
    fw, fh = min(w, int(pw * s)), min(h, int(ph * s))
    front = cv2.resize(picture, (fw, fh), interpolation=cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA)
    x, y = (w - fw) // 2, (h - fh) // 2
    back[y:y + fh, x:x + fw] = front
    return back


def _sticker_frames(path, length, fps, width):
    """A see-through picture, moving or still, as BGRA frames `width` px wide."""
    from PIL import Image, ImageSequence
    with Image.open(path) as im:
        seq, total = [], 0.0
        for fr in ImageSequence.Iterator(im):
            rgba = np.array(fr.convert('RGBA'))
            total += (fr.info.get('duration') or 100) / 1000
            seq.append((total, cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA)))
    out = []
    for f in range(int(round(length * fps))):
        t = (f / fps) % total
        img = next(img for end, img in seq if t < end or end == seq[-1][0])
        h = int(img.shape[0] * width / img.shape[1])
        out.append(cv2.resize(img, (width, h), interpolation=cv2.INTER_LINEAR))
    return out


def square_box(cam_frame):
    """(x, y, side) of the square of a webcam picture that the large face is made from: a square webcam whole; of a
    wide or tall one the square around the person's face (else the middle), so nothing is ever stretched."""
    h, w = cam_frame.shape[:2]
    n = min(h, w)
    if abs(w - h) <= 2:
        return 0, 0, n
    from .reframe import _faces
    faces = _faces(cam_frame)
    cx, cy = w / 2, h * (0.45 if h > w else 0.5)
    if faces:
        x, y, fw, fh = max(faces, key=lambda r: r[2] * r[3])
        cx, cy = x + fw / 2, y + fh / 2
    return int(min(max(cx - n / 2, 0), w - n)), int(min(max(cy - n / 2, 0), h - n)), n


def face_large(cam_frame, box=None, cy=FACE_Y, d=FACE_D):
    """The webcam's square (square_box) filling the picture: a large circle d wide with its centre on line cy
    (face_spot: clear of the captions)."""
    x0, y0, n = box or square_box(cam_frame)
    cam_frame = cam_frame[y0:y0 + n, x0:x0 + n]
    inner = cam_frame[n // 25:n - n // 25, n // 25:n - n // 25]          # inside the webcam's coloured ring
    side = int(inner.shape[0] * 0.66)
    o = (inner.shape[0] - side) // 2
    tall = inner[o:o + side, o + side * 7 // 32:o + side * 25 // 32]
    out = cv2.resize(cv2.resize(tall, (4, 7), interpolation=cv2.INTER_AREA), (W, H), interpolation=cv2.INTER_CUBIC)
    out = (out * 0.45).astype(np.uint8)
    face = cv2.resize(inner, (d, d), interpolation=cv2.INTER_LANCZOS4)
    mask = np.zeros((d, d), np.uint8)
    cv2.circle(mask, (d // 2, d // 2), d // 2 - 2, 255, -1, lineType=cv2.LINE_AA)
    y = cy - d // 2
    x = (W - d) // 2
    a = (mask / 255.0)[:, :, None]
    out[y:y + d, x:x + d] = (out[y:y + d, x:x + d] * (1 - a) + face * a).astype(np.uint8)
    return out


def card(text, width=920):
    """One drawn line on a simple card (BGRA)."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(str(ASSETS / 'fonts' / 'Montserrat-ExtraBold.ttf'), 62)
    lines, cur = [], ''
    for word in str(text).split():
        if cur and font.getlength(f'{cur} {word}') > width - 100:
            lines.append(cur)
            cur = word
        else:
            cur = f'{cur} {word}'.strip()
    lines.append(cur)
    h = 90 + 80 * len(lines)
    img = Image.new('RGBA', (width, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, width - 1, h - 1), 28, fill=(250, 248, 240, 255), outline=(20, 20, 20, 255), width=8)
    for k, line in enumerate(lines):
        d.text((width / 2, 45 + 80 * k + 40), line, font=font, fill=(20, 20, 20, 255), anchor='mm')
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


def over(frame, img, cx, cy):
    """img (BGRA) centred on (cx, cy) of frame."""
    h, w = img.shape[:2]
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    sx, sy = max(0, -x0), max(0, -y0)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(frame.shape[1], x0 + w - sx), min(frame.shape[0], y0 + h - sy)
    out = frame.copy()
    part = img[sy:sy + y1 - y0, sx:sx + x1 - x0]
    a = part[:, :, 3:4].astype(np.float32) / 255.0
    out[y0:y1, x0:x1] = (out[y0:y1, x0:x1] * (1 - a) + part[:, :, :3] * a).astype(np.uint8)
    return out


class Painter:
    """Draws the added things in the frame loop. draw(frame, f) -> the frame to write."""

    def __init__(self, things, fps):
        self.fps = fps
        self.things = [dict(m, f0=int(round(m['t0'] * fps)), f1=int(round(m['t1'] * fps))) for m in things]
        self.held = None

    def at(self, f):
        return next((m for m in self.things if m['f0'] <= f < m['f1']), None)

    def _load(self, m):
        length, fps = m['t1'] - m['t0'], self.fps
        if m['kind'] == 'face':
            c = m['cam']
            vf = (f"crop={_even(c['w'])}:{_even(c['h'])}:{int(c['x'])}:{int(c['y'])},"
                  f"scale={_even(c['w'])}:{_even(c['h'])}")
            frames = _video_frames(m['video'], m['start'], length, fps, vf)
            box = square_box(frames[0]) if frames else None    # one square for the whole moment: no jumping
            return [face_large(x, box, m.get('face_y', FACE_Y), m.get('face_d', FACE_D)) for x in frames]
        if m['kind'] == 'joke':
            return [card(m['text'])]
        if m['picture'] == 'sticker':
            return _sticker_frames(m['file'], length, fps, int(m.get('size') or 620))
        box = (W, H) if m.get('where') == 'full' else (W, m['game_h'])
        if m['file'].lower().endswith(memeslib.PICTURE_EXT):
            return [fit(imread(m['file']), *box)]
        return [fit(x, *box) for x in _video_frames(m['file'], m['start'], length, fps, 'null')]

    def draw(self, frame, f):
        m = self.at(f)
        if not m:
            self.held = None
            return frame
        k, i = m['kind'], f - m['f0']
        if k == 'freeze':
            if self.held is None or i == 0:
                self.held = frame.copy()
            return self.held
        if k == 'grey':
            return cv2.cvtColor(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        if 'frames' not in m:
            m['frames'] = self._load(m)
        if not m['frames']:
            return frame
        pic = m['frames'][min(i, len(m['frames']) - 1)]
        mid = m['game_y'] + m['game_h'] / 2
        if k == 'face':
            out = pic
        elif k == 'joke' or m['picture'] == 'sticker':
            out = over(frame, pic, W / 2, mid)
        elif m.get('where') == 'full':
            out = pic
        else:
            out = frame.copy()
            out[m['game_y']:m['game_y'] + m['game_h']] = pic
        return out
