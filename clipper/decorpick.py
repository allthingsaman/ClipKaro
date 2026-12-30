"""Picking what to add to gaming and entertainment clips (CK-010). Code narrows, one helper chooses, another checks.

    python run.py decor <project>                 does the next step (run it again after each helper)
    python run.py decor <project> --redo          choose again (all clips, or --clips 2,4)
    python run.py decor <project> --wish no       "no decoration" / "plain clips" for this video (yes: add it)
    python run.py decor <project> --entertainment yes --why "gameplay, my own recording"

1. From the cut clips it takes the few moments of each worth a look (a WASTED screen, a mood sound, something seen on
   screen, a laugh, a jump in the sound, a big move in the webcam, the end of a thought), and for each what the rules
   of decor.py allow there. It writes decor/packet.txt and decor/sheet-NN.jpg for ONE clipkaro-decor helper, which
   answers decor/picks.json. "Nothing" is the normal answer.
2. The picks become clips.json "decor" marks; decor/check-NN.jpg shows each one, before and with the addition, for
   one fresh clipkaro-decor-check helper, which answers decor/check.json with what to take out.
3. What it takes out is gone. Then `edit` draws what is left.
"""
import argparse
import re
import string
import subprocess

import cv2
import numpy as np

from . import decor as decorlib
from . import memes as memeslib
from .common import H, W, die, load_json, project_dir, save_json, settings
from .facecam import TOP_H

PER_CLIP, STRONG = 2, 4          # moments offered per clip; a third only when it is this strong
NEAR = 2.5                       # moments closer than this are one
LATE = 3.6                       # an addition starts at most this long after its moment ("don't start late")
FEELINGS = ('fail', 'shock', 'funny', 'sarcasm', 'confused', 'awkward', 'win', 'fear', 'angry', 'sad', 'hype', 'wait')
PER_FEELING = 5
TILE = (216, 384)                # a frame on the picking sheet
SMALL = (162, 288)               # ... on the check sheet
ROOM = (2.5, 2.0, 1.5, 1.0, 0.5)


def happenings(pdir, clip, meta, clip_times, seen=()):
    """[(second of the clip, strength, what it is)] where something happens. `seen`: the clip file's own measures."""
    out = []
    g = load_json(pdir / 'transcript' / 'gameover.json') or {}
    for a, _, title, *_ in g.get('screens') or []:
        out += [(t, 5, f'the game shows {title}') for t in clip_times(a + 0.5, meta)]
    for m in clip.get('sfx') or []:
        out += [(t, 4, f'a "{m[1]}" sound was put here') for t in clip_times(float(m[0]), meta)]
    for e in load_json(pdir / 'frames' / 'events.json') or []:
        if e.get('event_at') is not None:
            out += [(t, 3, f"on screen: {str(e.get('why') or e.get('title') or '')[:110]}")
                    for t in clip_times(float(e['event_at']), meta)]
    cues = load_json(pdir / 'transcript' / 'cues.json') or {}
    for a, *_ in cues.get('laughter') or []:
        out += [(t, 3, 'laughter') for t in clip_times(float(a), meta)]
    out += list(seen)
    words = [w for w in meta.get('words') or [] if not w.get('game')]
    for w, nxt in zip(words, words[1:] + [None]):
        gap = (nxt['s'] if nxt else meta['duration']) - w['e']
        if gap >= (1.2 if nxt else 1.0) and str(w['w']).rstrip().endswith(('.', '?', '!', '।')):
            out.append((w['e'], 1, 'he stops talking'))
    return [(round(float(t), 2), s, what) for t, s, what in out if 0.3 <= t <= meta['duration'] - 0.5]


def measure(video, meta):
    """Jumps in the sound and big moves in the webcam of a cut clip: [(second, strength, what)], at most two each."""
    out = []
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(video), '-vn', '-ac', '1', '-ar', '8000',
                          '-f', 's16le', '-'], capture_output=True).stdout
    a = np.frombuffer(raw[:len(raw) // 2 * 2], np.int16).astype(np.float32)
    n = 2000                                                       # a quarter second
    if len(a) >= n * 8:
        rms = np.sqrt((a[:len(a) // n * n].reshape(-1, n) ** 2).mean(axis=1))
        jump = np.array([rms[i] - rms[max(0, i - 4):i].mean() if i else 0 for i in range(len(rms))])
        out += [(i / 4, 2, 'the sound jumps') for i in _peaks(jump, max(rms.mean() * 0.8, 1.0))]
    if meta.get('layout') == 'facecam':
        y = 0 if meta.get('facecam_order') == 'face_top' else TOP_H
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(video), '-an', '-vf',
                              f'crop={W}:{H - TOP_H}:0:{y},fps=4,scale=54:36,format=gray', '-f', 'rawvideo', '-'],
                             capture_output=True).stdout
        f = np.frombuffer(raw[:len(raw) // 1944 * 1944], np.uint8).reshape(-1, 1944).astype(np.float32)
        if len(f) >= 8:
            move = np.concatenate([[0], np.abs(np.diff(f, axis=0)).mean(axis=1)])
            out += [(i / 4, 2, 'he moves a lot in the webcam') for i in _peaks(move, np.median(move) * 2.5 + 2)]
    return out


def _peaks(values, floor, most=2, apart=12):
    """The indexes of the highest values over floor, `apart` or more from each other."""
    got = []
    for i in np.argsort(values)[::-1]:
        if values[i] < floor or len(got) == most:
            break
        if all(abs(int(i) - j) >= apart for j in got):
            got.append(int(i))
    return sorted(got)


def merge(found):
    """Moments close together become one: the strongest's second and strength, every reason."""
    out = []
    for t, s, what in sorted(found, key=lambda x: (-x[1], x[0])):
        near = next((m for m in out if abs(m['t'] - t) < NEAR), None)
        if not near:
            out.append({'t': t, 's': s, 'what': [what]})
        elif what not in near['what'] and len(near['what']) < 3:
            near['what'].append(what)
    best = sorted(out, key=lambda m: (-m['s'], -len(m['what']), m['t']))
    return best[:PER_CLIP] + [m for m in best[PER_CLIP:PER_CLIP + 1] if m['s'] >= STRONG]


def places(t, meta, clip_times, events, face):
    """{kind: [start in clip seconds, longest length there]}: what the rules allow after the moment at t."""
    src = decorlib.clip_to_source(t, meta)
    out = {}
    for kind in ('face', 'grey', 'meme', 'freeze', 'joke'):
        if kind == 'face' and not face:
            continue
        for step in range(int((LATE - 1.0) * 10) + 1):
            at = t + 1.0 + step / 10
            lengths = ROOM if kind in decorlib.QUIET else (decorlib.DEFAULT_LEN[kind],)
            room = next((n for n in lengths if n >= decorlib.LIMITS[kind][0] and _fits(
                {'kind': kind, 'at': decorlib.clip_to_source(at, meta), 'after': src, 'len': n, 'why': '-'},
                at, meta, clip_times, events)), None)
            if room:
                out[kind] = [round(at, 2), room]
                break
    return out


def _fits(mark, at, meta, clip_times, events):
    good, _ = decorlib.check([mark], meta, clip_times, events)
    return any(abs(m['t0'] - at) < 0.2 for m in good)


def lines_of(meta):
    """The clip's words as short timed lines (a new line at a sentence end or a pause)."""
    out, cur = [], []
    words = meta.get('words') or []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if not nxt or nxt['s'] - w['e'] > 0.6 or str(w['w']).rstrip().endswith(('.', '?', '!', '।')) or len(cur) > 13:
            voice = '(game voice) ' if cur[0].get('game') else ''
            out.append(f"[{cur[0]['s']:.1f}-{w['e']:.1f}] {voice}" + ' '.join(str(x['w']) for x in cur))
            cur = []
    return out


def said_too(rows, words):
    """Memes whose own words repeat at least two longer words said at a moment (a meme says again what he said)."""
    said = {w for w in re.findall(r'\w+', words.lower()) if len(w) > 3}
    hit = []
    for r in rows:
        if r.get('kind') in memeslib.SHOWN:
            n = len(said & set(re.findall(r'\w+', str(r.get('words') or '').lower())))
            if n >= 2:
                hit.append((n, r.get('popular') or 0, r['id']))
    return [i for _, _, i in sorted(hit, reverse=True)[:2]]


def _line(r):
    heard = str(r.get('words') or '').strip()
    return (f"  {r['id']} | {r.get('s') or '-'} s{' | sticker' if r.get('kind') == 'sticker' else ''}"
            + (f' | says "{heard[:70]}"' if heard else '') + f" | {str(r.get('what') or '')[:80]}")


def legend(rows, more=()):
    """The memes to choose from, a few per feeling (and those a moment's words point at), once for the whole
    packet."""
    out, listed = [], set()
    for feeling in FEELINGS:
        best = memeslib.offer(rows, feeling)[:PER_FEELING]
        if best:
            out += [f'{feeling}:', *map(_line, best)]
            listed.update(r['id'] for r in best)
    extra = [r for r in rows if r['id'] in set(more) - listed]
    if extra:
        out += ['with words like something said:', *map(_line, extra)]
    return out


def _frames(video, times, size):
    cap = cv2.VideoCapture(str(video))
    out = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000)
        ok, f = cap.read()
        out.append(cv2.resize(f, size) if ok else np.zeros((size[1], size[0], 3), np.uint8))
    cap.release()
    return out


def _row(title, frames, times):
    """One row of a sheet: its id and the frames, each with its second."""
    for f, t in zip(frames, times):
        cv2.rectangle(f, (0, f.shape[0] - 18), (62, f.shape[0]), (0, 0, 0), -1)
        cv2.putText(f, f'{t:.1f}s', (4, f.shape[0] - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1,
                    cv2.LINE_AA)
    body = np.hstack(frames)
    head = np.zeros((30, body.shape[1], 3), np.uint8)
    cv2.putText(head, title, (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 215, 255), 2, cv2.LINE_AA)
    out = np.vstack([head, body])
    return cv2.copyMakeBorder(out, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=(255, 255, 255))


def _sheets(rows, folder, name, cols, per_sheet):
    """Write rows as <name>-NN.jpg, `cols` side by side. Returns the files' names."""
    from .common import imwrite
    for old in folder.glob(f'{name}-*.jpg'):
        old.unlink()
    out = []
    for k in range(0, len(rows), per_sheet):
        part = rows[k:k + per_sheet]
        part += [np.zeros_like(part[0])] * (-len(part) % cols)
        grid = np.vstack([np.hstack(part[i:i + cols]) for i in range(0, len(part), cols)])
        f = folder / f'{name}-{k // per_sheet + 1:02d}.jpg'
        imwrite(f, grid, [cv2.IMWRITE_JPEG_QUALITY, 82])
        out.append(f.name)
    return out


def clip_metas(pdir):
    out = {}
    for f in sorted((pdir / 'clips').glob('*.json')) if (pdir / 'clips').is_dir() else []:
        m = load_json(f)
        if m and m.get('id') is not None and (pdir / 'clips' / m['file']).exists():
            out[int(m['id'])] = m
    return out


def clips_by_id(picks):
    return {int(c.get('id', k)): c for k, c in enumerate(picks.get('clips', []), 1)}


def make_packet(pdir, project, cfg, clip_times, want=None, redo=False):
    """Step 1. -> (the state, or None when there is nothing to look at)."""
    picks = load_json(pdir / 'clips.json', {}) or {}
    metas = clip_metas(pdir)
    if not metas:
        die(f'no cut clips yet. Run: python run.py cut {pdir.name}')
    todo = [(cid, c) for cid, c in clips_by_id(picks).items()
            if cid in metas and (not want or cid in want) and (redo or 'decor' not in c)]
    if not todo:
        return None
    folder = pdir / 'decor'
    folder.mkdir(exist_ok=True)
    rows = memeslib.items(cfg)
    face = bool(project.get('facecam') or cfg.get('facecam'))
    state = {'stage': 'pick', 'clips': [], 'moments': {}}
    text, tiles, more = [], [], []
    for cid, clip in todo:
        meta = metas[cid]
        video = pdir / 'clips' / meta['file']
        state['clips'].append(cid)
        if not decorlib.clip_allowed(project, meta)[0]:
            continue
        events = [float(s[0]) for s in clip.get('sfx') or []]
        found = happenings(pdir, clip, meta, clip_times, measure(video, meta))
        mine = []
        for m in sorted(merge(found), key=lambda m: m['t']):
            can = places(m['t'], meta, clip_times, events, face and meta.get('layout') == 'facecam')
            if not rows:
                can.pop('meme', None)
            if can:
                mine.append((m, can))
        if not mine:
            continue
        text += ['', f"## clip {cid}: {clip.get('title')} ({meta['duration']:.1f} s)", *lines_of(meta)]
        for letter, (m, can) in zip(string.ascii_lowercase, mine):
            mid = f'{cid}{letter}'
            state['moments'][mid] = {'clip': cid, 'after': round(decorlib.clip_to_source(m['t'], meta), 3),
                                     'can': {k: [round(decorlib.clip_to_source(v[0], meta), 3), v[1]]
                                             for k, v in can.items()}}
            at = min(v[0] for v in can.values())
            times = [max(0.0, m['t'] - 0.3), min(meta['duration'] - 0.1, m['t'] + 0.7),
                     min(meta['duration'] - 0.1, at + 0.4)]
            tiles.append(_row(mid, _frames(video, times, TILE), times))
            alike = said_too(rows, ' '.join(str(w['w']) for w in meta.get('words') or []
                                            if m['t'] - 6 <= w['s'] <= m['t'] + 1)) if 'meme' in can else []
            more += alike
            offers = ', '.join(f'{k} at {v[0]:.1f}' + (f' (up to {v[1]:g} s)' if k in decorlib.QUIET else '')
                               for k, v in can.items())
            text += [f"  {mid} (sheet {(len(tiles) - 1) // 8 + 1}) at {m['t']:.1f} s: {'; '.join(m['what'])}",
                     f'      can take: {offers}' + (f'; same words: {", ".join(alike)}' if alike else '')]
    if state['moments']:
        sheets = _sheets(tiles, folder, 'sheet', 2, 8)
        head = [f'# Clips to look at: {len(todo)}. Moments: {len(state["moments"])}. The video: {project.get("title")}',
                'Your instructions: .claude/agents/clipkaro-decor.md',
                f'Sheets (read them all in one go): {", ".join(f"output/{pdir.name}/decor/{s}" for s in sheets)}',
                f'Answer in: output/{pdir.name}/decor/picks.json', '']
        memes = legend(rows, more)
        head += ['# Memes (id | seconds | about). Only these ids, or none.', *memes] if memes else \
            ['# No memes on this computer: the large face, the frozen or grey moment and the drawn joke only.']
        (folder / 'packet.txt').write_text('\n'.join(head + text) + '\n', encoding='utf-8')
    for name in ('picks.json', 'check.json'):
        (folder / name).unlink(missing_ok=True)
    return state


def marks_of(answer, state, rows, layouts):
    """The helper's picks -> ({clip: [marks]}, lines about the refused ones)."""
    out, notes, used = {}, [], {}
    seen = set()
    for p in (answer.get('picks') if isinstance(answer, dict) else answer) or []:
        mid = str(p.get('id') or '')
        m = state['moments'].get(mid)
        kind = p.get('kind')
        if not m or mid in seen:
            notes.append(f'{mid or "?"}: not a moment of the packet (or named twice)')
            continue
        if kind in (None, 'nothing'):
            continue
        if kind not in m['can']:
            notes.append(f'{mid}: "{kind}" can\'t go there ({", ".join(m["can"])})')
            continue
        at, room = m['can'][kind]
        mark = {'at': at, 'after': m['after'], 'kind': kind, 'why': str(p.get('why') or '').strip()}
        length = float(p.get('len') or decorlib.DEFAULT_LEN[kind])
        if kind == 'meme':
            row = memeslib.get(p.get('item'), rows)
            if not row or row.get('kind') not in memeslib.SHOWN:
                notes.append(f'{mid}: no meme "{p.get("item")}"')
                continue
            if used.get(row['id'], 0) >= 2:
                notes.append(f'{mid}: the meme "{row["id"]}" is used twice already')
                continue
            whole = float(row.get('s') or length)
            length = min(float(p.get('len') or whole), decorlib.LIMITS['meme'][1])
            if room < min(length, whole) * 0.8:
                notes.append(f'{mid}: "{row["id"]}" needs {min(length, whole):.1f} s, only {room:g} s are quiet there')
                continue
            used[row['id']] = used.get(row['id'], 0) + 1
            mark.update(item=row['id'], sound=p.get('sound') or ('own' if row.get('sound') else 'none'),
                        where=p.get('where') or ('game' if layouts.get(m['clip']) == 'facecam' else 'full'))
        else:
            if p.get('sound'):
                mark['sound'] = p['sound']
            if kind == 'joke':
                mark['text'] = str(p.get('text') or '').strip()
        mark['len'] = round(min(length, room) if kind in decorlib.QUIET else length, 2)
        seen.add(mid)
        out.setdefault(m['clip'], []).append(mark)
    return out, notes


def apply_picks(pdir, project, cfg, state, clip_times, answer):
    """Step 2: the picks into clips.json, only what the rules let through, and the check sheets."""
    picks = load_json(pdir / 'clips.json', {}) or {}
    metas, byid = clip_metas(pdir), clips_by_id(picks)
    rows = memeslib.items(cfg)
    marks, notes = marks_of(answer, state, rows, {k: v.get('layout') for k, v in metas.items()})
    added, text, tiles = {}, [], []
    folder = pdir / 'decor'
    for cid in state['clips']:
        clip, meta = byid.get(cid), metas.get(cid)
        if clip is None or meta is None:
            continue
        clip['decor'] = sorted(marks.get(cid, []), key=lambda x: x['at'])      # [] = looked at, nothing added
        if not clip['decor']:
            continue
        video = pdir / 'clips' / meta['file']
        src = _source(pdir, project)
        said = []
        things, _ = decorlib.plan(project, clip, meta, clip_times, cfg, src, said.append, pdir.name)
        notes += [f'clip {cid}: ' + x.strip(' !') for x in said if x.lstrip().startswith('!')]
        ok = [(t['kind'], t['at']) for t in things]
        clip['decor'] = [m for m in clip['decor'] if (m['kind'], m['at']) in ok]
        if not things:
            continue
        painter = decorlib.Painter(things, int(meta.get('fps') or 30))
        text += ['', f"## clip {cid}: {clip.get('title')}", *lines_of(meta)]
        for n, t in enumerate(things, 1):
            tid = f'{cid}.{n}'
            added[tid] = {'clip': cid, 'at': t['at'], 'kind': t['kind']}
            f0, f1 = (int(round(t[k] * painter.fps)) for k in ('t0', 't1'))
            shown = [max(0, f0 - int(painter.fps * 0.3)), f0 + min(int(painter.fps * 0.4), f1 - f0 - 1), f1 - 2]
            frames = _frames(video, [f / painter.fps for f in shown], (W, H))
            painter.held = None
            if t['kind'] == 'freeze':
                painter.draw(_frames(video, [t['t0']], (W, H))[0], f0)
            frames = [cv2.resize(painter.draw(x, f) if f0 <= f < f1 else x, SMALL) for x, f in zip(frames, shown)]
            tiles.append(_row(tid, frames, [f / painter.fps for f in shown]))
            what = t['kind'] + (f" \"{t.get('item') or t.get('text') or ''}\"" if t['kind'] in ('meme', 'joke') else '')
            about = next((str(r.get('what') or '')[:160] for r in rows if r['id'] == t.get('item')), '')
            text += [f"  {tid} (sheet {(len(tiles) - 1) // 12 + 1}): {what} from {t['t0']:.1f} to {t['t1']:.1f} s"
                     + (f', sound "{t["sound"]}"' if t.get('sound') not in (None, 'none') else '')
                     + (f'\n      the meme: {about}' if about else '')]
    save_json(pdir / 'clips.json', picks)
    state.update(stage='check' if added else 'done', added=added, refused=notes)
    if added:
        sheets = _sheets(tiles, folder, 'check', 3, 12)
        head = [f'# {len(added)} added thing(s) to check. Your instructions: .claude/agents/clipkaro-decor-check.md',
                f'Sheets (read them all in one go): {", ".join(f"output/{pdir.name}/decor/{s}" for s in sheets)}',
                'Each row: before it, with it, near its end. Captions and emojis are drawn later (captions sit on the '
                'line between face and game).', f'Answer in: output/{pdir.name}/decor/check.json']
        (folder / 'check.txt').write_text('\n'.join(head + text) + '\n', encoding='utf-8')
    return state


def _source(pdir, project):
    from .kind import _video_file
    return _video_file(pdir, project)


def apply_check(pdir, state, answer):
    """Step 3: what the second look takes out goes."""
    picks = load_json(pdir / 'clips.json', {}) or {}
    byid = clips_by_id(picks)
    dropped = []
    for d in (answer.get('drop') if isinstance(answer, dict) else answer) or []:
        a = state['added'].pop(str(d.get('id') or ''), None)
        if not a or a['clip'] not in byid:
            continue
        clip = byid[a['clip']]
        clip['decor'] = [m for m in clip.get('decor') or [] if (m['kind'], m['at']) != (a['kind'], a['at'])]
        dropped.append(f"{d['id']} ({a['kind']}): {d.get('why') or ''}")
    save_json(pdir / 'clips.json', picks)
    state.update(stage='done', dropped=dropped)
    return state


def report(state):
    added = state.get('added') or {}
    kinds = [a['kind'] for a in added.values()]
    n = len({a['clip'] for a in added.values()})
    print(f"-> decoration: {n} of {len(state['clips'])} clip(s) got something"
          + (': ' + ', '.join(f'{kinds.count(k)} {k}' for k in sorted(set(kinds))) if kinds else ''))
    for line in state.get('dropped') or []:
        print(f'   taken out by the second look: {line}')
    for line in state.get('refused') or []:
        print(f'   not added: {line}')
    ids = sorted({a['clip'] for a in added.values()})
    if ids:
        print(f"   draw it: python run.py edit <project> --clips {','.join(map(str, ids))} (or edit every clip)")


def main():
    from .edit import clip_times
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project')
    ap.add_argument('--clips', default=None)
    ap.add_argument('--redo', action='store_true', help='choose again for clips already looked at')
    ap.add_argument('--wish', choices=['yes', 'no'], default=None,
                    help='what the user said for this video: "no decoration" / "plain clips" (no), or asked for it (yes)')
    ap.add_argument('--entertainment', choices=['yes', 'no'], default=None,
                    help='say this video is (or is not) gameplay or entertainment; with --why')
    ap.add_argument('--why', default='', help='one line, for --entertainment')
    a = ap.parse_args()
    pdir = project_dir(a.project)
    project = load_json(pdir / 'project.json', {}) or {}
    cfg = settings()
    if a.wish or a.entertainment:
        if a.entertainment:
            if a.entertainment == 'yes' and not a.why.strip():
                die('--entertainment yes needs --why "..." (what kind of video it is)')
            project['entertainment'] = a.entertainment == 'yes'
            project['entertainment_why'] = a.why.strip()
        if a.wish:
            project['wish'] = {**(project.get('wish') or {}), 'decorate': a.wish == 'yes'}
        save_json(pdir / 'project.json', project)
        print('-> noted for this video')
    ok, why = decorlib.allowed(project, cfg, pdir.name, picking=True)
    if not ok:
        print(f'-> decoration: none ({why})')
        if 'only gameplay' in why and project.get('entertainment') is None:
            print('   If this is gameplay, or an unscripted stream where the person reacts to funny videos (never a '
                  f'podcast, talk, review or tutorial): python run.py decor {pdir.name} --entertainment yes --why "..."')
        return
    folder = pdir / 'decor'
    state = load_json(folder / 'state.json') or {}
    want = {int(x) for x in a.clips.split(',')} if a.clips else None
    stage = None if a.redo else state.get('stage')
    if stage == 'pick':
        answer = load_json(folder / 'picks.json')
        if answer is None:
            return ask('clipkaro-decor', pdir, 'packet.txt', 'picks.json')
        state = apply_picks(pdir, project, cfg, state, clip_times, answer)
        save_json(folder / 'state.json', state)
        return ask('clipkaro-decor-check', pdir, 'check.txt', 'check.json') if state['stage'] == 'check' \
            else report(state)
    if stage == 'check':
        answer = load_json(folder / 'check.json')
        if answer is None:
            return ask('clipkaro-decor-check', pdir, 'check.txt', 'check.json')
        state = apply_check(pdir, state, answer)
        save_json(folder / 'state.json', state)
        return report(state)
    state = make_packet(pdir, project, cfg, clip_times, want, a.redo)
    if state is None:
        print('-> decoration: every clip has been looked at already (choose again: --redo)')
        return
    folder.mkdir(exist_ok=True)
    if not memeslib.items(cfg):
        print('-> no memes here (only the large face and the other effects): put pictures or short videos in '
              'memes/fail/, memes/funny/ ..., or set "meme_library" to EditKaro\'s library')
    if not state['moments']:                        # nothing anywhere: still remember the clips as looked at
        state = apply_picks(pdir, project, cfg, state, clip_times, {'picks': []})
        save_json(folder / 'state.json', state)
        return report(state)
    save_json(folder / 'state.json', state)
    print(f"-> {len(state['moments'])} moment(s) in {len(state['clips'])} clip(s) to look at")
    ask('clipkaro-decor', pdir, 'packet.txt', 'picks.json')


def ask(helper, pdir, packet, answer):
    print(f'-> start ONE {helper} helper with the prompt "output/{pdir.name}/decor/{packet}", '
          f'then run this again (it reads decor/{answer})')


if __name__ == '__main__':
    main()
