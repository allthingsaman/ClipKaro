"""Memes for decorated gaming clips (CK-010), read only. ClipKaro's repo holds none of them.

    python run.py memes --feeling fail            # what fits that feeling
    python run.py memes --words "kya hua"         # ... and these words first

Two places, in this order:
1. EditKaro's library: the folder in settings.json "meme_library" (or CLIPKARO_MEME_LIBRARY); empty: EditKaro's
   own place (~/.cache/editkaro) when its list is there. A folder holds things.json or library.db.
2. Your own: memes/<feeling>/<file> (git-ignored), the file's name saying what it is.
"""
import argparse
import json
import os
import re
import sqlite3
from pathlib import Path

from .common import ROOT, settings

MINE = ROOT / 'memes'
EDITKARO = Path.home() / '.cache' / 'editkaro'
VIDEO_EXT = ('.mp4', '.mov', '.webm', '.mkv', '.m4v')
PICTURE_EXT = ('.png', '.jpg', '.jpeg', '.webp', '.gif')
SHOWN = ('full', 'sticker')          # kinds that can be put on the picture ('clip', green screen: not yet)


def library_folder(cfg=None):
    """The folder of EditKaro's library, or None."""
    cfg = settings() if cfg is None else cfg
    said = os.environ.get('CLIPKARO_MEME_LIBRARY') or cfg.get('meme_library')
    folder = Path(said).expanduser() if said else EDITKARO
    return folder if (folder / 'things.json').exists() or (folder / 'library.db').exists() else None


def _library_rows(folder):
    if (folder / 'things.json').exists():
        return json.loads((folder / 'things.json').read_text(encoding='utf-8'))
    db = sqlite3.connect(f'{(folder / "library.db").resolve().as_uri()}?mode=ro', uri=True)
    try:
        return [dict(json.loads(row), state=state) for row, state in db.execute('select row, state from fun_things')]
    except sqlite3.Error:
        return []
    finally:
        db.close()


def _own_rows(mine):
    out = []
    for f in sorted(mine.glob('*/*')) if mine.is_dir() else []:
        ext = f.suffix.lower()
        if ext not in VIDEO_EXT + PICTURE_EXT:
            continue
        out.append({'id': f.stem, 'kind': 'sticker' if ext in ('.png', '.gif', '.webp') else 'full',
                    'feeling': f.parent.name.lower(), 'what': f.stem.replace('-', ' ').replace('_', ' '), 'tags': [],
                    'path_here': str(f.resolve())})
    return out


def items(cfg=None, mine=None):
    """Every row that can be used, the library's first, each with 'path_here' (its file on this computer).
    Left out: a row marked gone or whose file is missing, and every row the library marks as a politician (no
    meme or meme sound of one is ever offered or used)."""
    folder = library_folder(cfg)
    out = []
    for r in _library_rows(folder) if folder else []:
        if r.get('state') == 'gone' or 'politician' in (r.get('tags') or []):
            continue
        rel = r.get('file') or str(r.get('path') or '').replace('\\', '/').partition('/editkaro/')[2]
        f = folder / rel if rel else None
        if f and f.is_file():
            out.append(dict(r, path_here=str(f.resolve())))
    return out + _own_rows(Path(mine) if mine else MINE)


def get(item, rows=None, cfg=None):
    """The row for a mark's "item": an id, or a file's path. None when there is none."""
    rows = items(cfg) if rows is None else rows
    hit = next((r for r in rows if r['id'] == item), None)
    if hit:
        return hit
    f = Path(str(item)).expanduser()
    if str(item) and f.is_file() and f.suffix.lower() in VIDEO_EXT + PICTURE_EXT:
        return {'id': f.stem, 'kind': 'sticker' if f.suffix.lower() in ('.png', '.gif') else 'full',
                'path_here': str(f.resolve())}
    return None


def credit(row):
    """What the posting texts must say for a library thing, or None: its licence's own credit line, else (for a
    piece of a film or show) its name. ("licence" | "piece", text)."""
    if not row:
        return None
    if row.get('credit'):
        return ['licence', ' '.join(str(row['credit']).split())]
    if row.get('kind') in ('full', 'clip'):
        name = str(row.get('film') or row.get('from') or '').strip()
        if name and '://' not in name:
            return ['piece', name]
    return None


def offer(rows, feeling=None, words='', used=(), kinds=SHOWN):
    """The rows that fit, best first: what this video already used, then the most words in common."""
    said = set(re.findall(r'\w+', words.lower()))

    def score(r):
        about = ' '.join([r.get('what') or '', r.get('words') or '', r.get('use') or '', *(r.get('tags') or [])])
        return (r['id'] in used, len(said & set(re.findall(r'\w+', about.lower()))), r.get('popular') or 0)
    fit = [r for r in rows if r.get('kind') in kinds and (not feeling or r.get('feeling') == feeling)]
    if said and not feeling:
        fit = [r for r in fit if score(r)[1] or r['id'] in used]
    return sorted(fit, key=score, reverse=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--feeling', default=None)
    ap.add_argument('--words', default='', help='what was said at the moment')
    ap.add_argument('--kind', default=None, help='full, sticker or sound')
    ap.add_argument('--limit', type=int, default=20)
    a = ap.parse_args()
    rows = items()
    if not rows:
        print('no memes: set "meme_library" in settings.json to EditKaro\'s library, or put files in memes/<feeling>/')
        return
    for r in offer(rows, a.feeling, a.words, kinds=(a.kind,) if a.kind else SHOWN)[:a.limit]:
        print(f"{r['id']}  [{r.get('kind')}, {r.get('feeling')}, {r.get('s') or '-'} s]  {(r.get('what') or '')[:150]}")


if __name__ == '__main__':
    main()
