"""Makes the README's demo pictures: the real video on the left (with a timeline of the whole video and
where the clip comes from), the clip ClipKaro made on the right, playing in step; and stills of finished clips.

    .venv/bin/python docs/media/make_demos.py                         (every demo; needs the projects in output/)
    .venv/bin/python docs/media/make_demos.py hook-first compilation  (only these)

The footage here is the owner's own (his explainers, his streams). GIFs are silent, so the burned-in
captions carry the words and short labels say what happens. Made with ffmpeg only (drawtext, palettegen):
about 1-6 MB each. caption-looks needs the clip rendered in each look first (output/zz-looks/<look>.mp4, with
edit --look; that scratch project was deleted after the picture was made).

eagle-eye is from the owner's laptop-mic GTA 6 stream of 20 December 2026 (clip 11 of that project: the
ambulance chase, at his wish a fight in place of the garage laugh of clip 42).

gameplay is from the owner's laptop-mic GTA 6 stream too, with the face on top (CK-009): clip 1 of a copy of
that project in output/zz-face-on-top (the project's small files and links to its source/, then
`cut --clips 1` and `edit --clips 1 --no-sound-cleanup`, so the project's own clips stay as they are).

decorated is from a working copy of the owner's GTA 6 stream in output/zz-decor-phase2 (CK-010): clip 35 with
`run.py decor` marks in edited/, the same clip with `edit --no-decor --out .../plain` next to it.

Kept as they are, made from videos no longer on the laptop: live-clipping (live_demo made it),
gameplay-friends (it shows the webcam below the game, the order before CK-009), and three from public podcasts on YouTube shown as demos (deep-clip, two-people and
captions-clear; the owner's pick for the 3.0 README, with the podcast's names painted out of the GIFs).
"""
import glob
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
FONT = ROOT / 'assets' / 'fonts' / 'Montserrat-ExtraBold.ttf'
BODY = ROOT / 'assets' / 'fonts' / 'Poppins-ExtraBold.ttf'
W, H = 800, 480                     # the GIF (GitHub shows a README about 830 px wide)
SRC_W, SRC_H, SRC_X, SRC_Y = 480, 270, 16, 92
CLIP_W, CLIP_H, CLIP_X = 270, 480, 530
BAR_Y = SRC_Y + SRC_H + 26
BG, ACCENT, GREY = '0x0d1117', '0xFFD60A', '0x30363d'
FPS = 10


def project(tail):
    return Path(glob.glob(str(ROOT / 'output' / f'*{tail}'))[0])


def clip_meta(pdir, cid):
    return json.loads(Path(glob.glob(str(pdir / 'clips' / f'{cid:02d}-*.json'))[0]).read_text(encoding='utf-8'))


def edited(pdir, cid):
    return [f for f in sorted(glob.glob(str(pdir / 'edited' / f'{cid:02d}-*.mp4'))) if '-landscape' not in f][0]


def edited_in(folder, cid):
    return sorted(glob.glob(str(folder / f'{cid:02d}-*.mp4')))[0]


def pieces(meta, t0, t1):
    """The source stretches shown during clip time [t0, t1]: [(source start, length, gif time)]."""
    out, acc = [], 0.0
    for a, b in meta['parts']:
        d = b - a
        lo, hi = max(t0, acc), min(t1, acc + d)
        if hi > lo:
            out.append((a + lo - acc, hi - lo, lo - t0))
        acc += d
    return out


def mmss(s):
    s = int(round(s))
    return f'{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}' if s >= 3600 else f'{s // 60}:{s % 60:02d}'


def esc(path):
    return str(path).replace('\\', '/').replace(':', r'\:')


def text(tmp, name, s, x, y, size=18, color='white', font=FONT, enable=None):
    f = Path(tmp) / f'{name}.txt'
    f.write_text(s, encoding='utf-8')
    e = f":enable='{enable}'" if enable else ''
    return f"drawtext=fontfile='{esc(font)}':textfile='{esc(f)}':x={x}:y={y}:fontsize={size}:fontcolor={color}{e}"


def make(name, pdir, cid, t0, t1, title, credit, labels=(), moments_label=True, colors=128, fps=None,
         windows=None, marks=()):
    """labels: [(gif start, gif end, text)] shown under the timeline. windows: several stretches of the clip
    [(clip start, clip end)] played one after another (t0 and t1 are then ignored). marks: [(source time, text)]
    written above the timeline in place of the clip's moments."""
    meta, project_info = clip_meta(pdir, cid), json.loads((pdir / 'project.json').read_text(encoding='utf-8'))
    src = pdir / 'source' / 'video.mp4'
    total = float(project_info.get('duration') or 1)
    wins = windows or [(t0, t1)]
    ps, at = [], 0.0
    for a, b in wins:
        ps += [(s, d, at + g) for s, d, g in pieces(meta, a, b)]
        at += b - a
    dur = at
    FPS = fps or globals()['FPS']
    with tempfile.TemporaryDirectory() as tmp:
        inputs, chains = [], []
        for k, (a, d, _) in enumerate(ps):
            inputs += ['-ss', f'{a:.3f}', '-t', f'{d:.3f}', '-i', str(src)]
            chains.append(f'[{k}:v]fps={FPS},scale={SRC_W}:{SRC_H}:flags=lanczos,setsar=1[s{k}]')
        n = len(ps)
        for j, (a, b) in enumerate(wins):
            inputs += ['-ss', f'{a:.3f}', '-t', f'{b - a:.3f}', '-i', edited(pdir, cid)]
            chains.append(f'[{n + j}:v]fps={FPS},scale={CLIP_W}:{CLIP_H}:flags=lanczos,setsar=1[c{j}]')
        chains.append(''.join(f'[s{k}]' for k in range(n)) + f'concat=n={n}:v=1:a=0[src]')
        chains.append(''.join(f'[c{j}]' for j in range(len(wins))) + f'concat=n={len(wins)}:v=1:a=0[clip]')
        chains.append(f'color=c={BG}:s={W}x{H}:r={FPS}:d={dur:.3f}[bg]')
        draw = []
        # the timeline of the whole video, the clip's moments on it, and where the left picture is now
        draw.append(f'drawbox=x={SRC_X}:y={BAR_Y}:w={SRC_W}:h=10:color={GREY}:t=fill')
        groups = []
        for a, b in meta['parts']:
            x = SRC_X + int(SRC_W * a / total)
            draw.append(f'drawbox=x={x}:y={BAR_Y}:w={max(3, int(SRC_W * (b - a) / total))}:h=10:color={ACCENT}:t=fill')
            if groups and a - groups[-1][1] < 60:
                groups[-1][1] = b
            else:
                groups.append([a, b])
        pos = f'{ps[-1][0]:.3f}+(t-{ps[-1][2]:.3f})'
        for a, d, g in reversed(ps[:-1]):
            pos = f'if(lt(t,{g + d:.3f}),{a:.3f}+(t-{g:.3f}),{pos})'
        draw.append(f"drawbox=x='{SRC_X}+{SRC_W}*({pos})/{total:.3f}-1':y={BAR_Y - 5}:w=3:h=20:color=white:t=fill")
        draw.append(text(tmp, 'start', '0:00', SRC_X, BAR_Y + 16, 13, '0x8b949e', BODY))
        draw.append(text(tmp, 'end', mmss(total), f'{SRC_X + SRC_W}-tw', BAR_Y + 16, 13, '0x8b949e', BODY))
        for j, (a, s, side) in enumerate(marks):           # our own marks above the bar, left or right of a tick
            x = SRC_X + int(SRC_W * a / total)
            draw.append(f'drawbox=x={x - 1}:y={BAR_Y - 20}:w=2:h=30:color=white:t=fill')
            draw.append(text(tmp, f'k{j}', s, f'{x - 6}-tw' if side == 'left' else x + 6, BAR_Y - 24, 15, ACCENT, BODY))
        if moments_label and not marks:
            for j, (a, b) in enumerate(groups):            # the clip's moments, above the bar
                x = min(max(SRC_X + int(SRC_W * a / total) - 18, SRC_X), SRC_X + SRC_W - 60)
                draw.append(text(tmp, f'm{j}', mmss(a), x, BAR_Y - 22, 15, ACCENT, BODY))
        draw.append(text(tmp, 'title', title, SRC_X, 18, 21))
        draw.append(text(tmp, 'credit', credit, SRC_X, 52, 13, '0x8b949e', BODY))
        draw.append(text(tmp, 'arrow', '→', f'{CLIP_X - 34}', CLIP_H // 2 - 22, 34, ACCENT))
        for j, (a, b, s) in enumerate(labels):
            draw.append(text(tmp, f'l{j}', s, SRC_X, BAR_Y + 44, 19, 'white', FONT, f'between(t,{a:.2f},{b:.2f})'))
        chains.append(f'[bg][src]overlay={SRC_X}:{SRC_Y}[b1]')
        # a little denoise first: film grain and game noise cost most of a GIF's size
        chains.append(f'[b1][clip]overlay={CLIP_X}:0,hqdn3d=2:2:6:6,' + ','.join(draw) + ',split[g1][g2]')
        chains.append(f'[g1]palettegen=max_colors={colors}:stats_mode=diff[pal]')
        chains.append('[g2][pal]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle')
        out = OUT / f'{name}.gif'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains),
                        '-loop', '0', str(out)], check=True)
    print(f'{out.name}: {out.stat().st_size / 1e6:.1f} MB, {dur:.0f} s')
    return out


def live_demo(name, pdir, cid, src_from, title, credit, fps=8, colors=80):
    """Live clipping, as a sped-up picture of how it works: the stream (real footage) with a LIVE badge, OBS's
    10-minute pieces filling up below it, the piece with the moment going through the steps, and the posted
    clip (real ClipKaro output) on the right once it is out. Labelled as sped up: no real live session is shown."""
    dur, show_at = 12.0, 7.0
    moment = float(clip_meta(pdir, cid)['parts'][0][0])
    rate, at_moment = 264.0, 2.3                    # stream seconds per GIF second; when the head passes the moment
    head = f'({moment:.1f}+{rate}*(t-{at_moment}))'
    first = int(moment // 600) * 600 - 600          # the piece before the moment's, then five more
    blocks = [first + 600 * k for k in range(6)]
    bw, gap, bar_y = SRC_W // 6, 4, BAR_Y
    with tempfile.TemporaryDirectory() as tmp:
        inputs = ['-ss', f'{src_from:.3f}', '-t', f'{dur:.3f}', '-i', str(pdir / 'source' / 'video.mp4'),
                  '-t', f'{dur - show_at:.3f}', '-i', edited(pdir, cid)]
        chains = [f'[0:v]fps={fps},scale={SRC_W}:{SRC_H}:flags=lanczos,setsar=1[src]',
                  f'[1:v]fps={fps},scale={CLIP_W}:{CLIP_H}:flags=lanczos,setsar=1,'
                  f'tpad=start_duration={show_at}:color={BG}[clip]',
                  f'color=c={BG}:s={W}x{H}:r={fps}:d={dur:.3f}[bg]',
                  f'[bg][src]overlay={SRC_X}:{SRC_Y}[b1]',
                  f"[b1][clip]overlay={CLIP_X}:0:enable='gte(t,{show_at})'[b2]"]
        draw = [f'drawbox=x={SRC_X + 8}:y={SRC_Y + 8}:w=58:h=22:color=0xd73a49:t=fill',
                text(tmp, 'live', 'LIVE', SRC_X + 19, SRC_Y + 11, 15)]
        for k, b in enumerate(blocks):                  # OBS's pieces: red once finished, a red outline while recording
            x = SRC_X + k * bw
            draw.append(f'drawbox=x={x}:y={bar_y}:w={bw - gap}:h=12:color={GREY}:t=fill')
            draw.append(f"drawbox=x={x}:y={bar_y}:w={bw - gap}:h=12:color=0xd73a49:t=fill:enable='gte({head},{b + 600})'")
            draw.append(f"drawbox=x={x}:y={bar_y}:w={bw - gap}:h=12:color=0xd73a49:t=2:"
                        f"enable='between({head},{b},{b + 600})'")
            draw.append(text(tmp, f'p{k}', mmss(b), x, bar_y + 17, 12, '0x8b949e', BODY))
        k0 = blocks.index(int(moment // 600) * 600)
        mx = SRC_X + k0 * bw + int((bw - gap) * (moment - blocks[k0]) / 600)
        draw += [f"drawbox=x={mx - 1}:y={bar_y - 6}:w=3:h=24:color={ACCENT}:t=fill:enable='gte(t,{at_moment})'",
                 text(tmp, 'mark', 'the moment', max(SRC_X, mx - 34), bar_y - 24, 13, ACCENT, BODY,
                      f'gte(t,{at_moment})'),
                 f"drawbox=x={SRC_X + k0 * bw - 2}:y={bar_y - 2}:w={bw - gap + 4}:h=16:color={ACCENT}:t=2:"
                 f"enable='between(t,3,{show_at})'",
                 f"drawbox=x='{SRC_X}+{SRC_W}*({head}-{blocks[0]})/{600 * len(blocks)}-1':y={bar_y - 5}:w=3:h=22:"
                 f"color=white:t=fill"]
        steps = [(0, 3.0, '1. OBS records your stream in 10-minute pieces'),
                 (3.0, 5.0, '2. ClipKaro writes down the finished piece'),
                 (5.0, show_at, '3. Claude picks the moment, cuts and edits it'),
                 (show_at, dur, '4. Posted, about 20 minutes after the moment')]
        for j, (a, b, s) in enumerate(steps):
            draw.append(text(tmp, f's{j}', s, SRC_X, bar_y + 44, 19, 'white', FONT, f'between(t,{a:.2f},{b:.2f})'))
        draw += [f"drawbox=x={CLIP_X}:y=0:w={CLIP_W}:h={CLIP_H}:color=0x161b22:t=fill:enable='lt(t,{show_at})'",
                 text(tmp, 'wait', 'The next clip\nis on its way ...', f'{CLIP_X}+({CLIP_W}-tw)/2', CLIP_H // 2 - 20, 17,
                      '0x8b949e', BODY, f'lt(t,{show_at})'),
                 f"drawbox=x={CLIP_X}:y=0:w={CLIP_W}:h=30:color={ACCENT}:t=fill:enable='gte(t,{show_at})'",
                 text(tmp, 'posted', 'Posted: Shorts · Reels · Facebook', f'{CLIP_X}+({CLIP_W}-tw)/2', 8, 13, 'black',
                      BODY, f'gte(t,{show_at})'),
                 text(tmp, 'title', title, SRC_X, 18, 21),
                 text(tmp, 'credit', credit, SRC_X, 52, 13, '0x8b949e', BODY),
                 text(tmp, 'arrow', '→', f'{CLIP_X - 34}', CLIP_H // 2 - 22, 34, ACCENT)]
        chains.append('[b2]hqdn3d=2:2:6:6,' + ','.join(draw) + ',split[g1][g2]')
        chains.append(f'[g1]palettegen=max_colors={colors}:stats_mode=diff[pal]')
        chains.append('[g2][pal]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle')
        out = OUT / f'{name}.gif'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains),
                        '-t', f'{dur:.3f}', '-loop', '0', str(out)], check=True)
    print(f'{out.name}: {out.stat().st_size / 1e6:.1f} MB, {dur:.0f} s')
    return out


def clip_only(name, mp4, windows, title, credit, labels=(), colors=72, fps=7):
    """A finished clip on the right with what happens written on the left: for clips from more than one video
    (a compilation), where a single source picture would mislead. windows: [(clip start, clip end)]."""
    dur = sum(b - a for a, b in windows)
    with tempfile.TemporaryDirectory() as tmp:
        inputs, chains = [], []
        for j, (a, b) in enumerate(windows):
            inputs += ['-ss', f'{a:.3f}', '-t', f'{b - a:.3f}', '-i', str(mp4)]
            chains.append(f'[{j}:v]fps={fps},scale={CLIP_W}:{CLIP_H}:flags=lanczos,setsar=1[c{j}]')
        chains.append(''.join(f'[c{j}]' for j in range(len(windows))) + f'concat=n={len(windows)}:v=1:a=0[clip]')
        chains.append(f'color=c={BG}:s={W}x{H}:r={fps}:d={dur:.3f}[bg]')
        draw = [text(tmp, 'title', title, SRC_X, 18, 21), text(tmp, 'credit', credit, SRC_X, 52, 13, '0x8b949e', BODY),
                text(tmp, 'arrow', '→', f'{CLIP_X - 34}', CLIP_H // 2 - 22, 34, ACCENT)]
        for j, (a, b, s) in enumerate(labels):            # each label stays, the one playing now in yellow
            y = SRC_Y + 30 + 40 * j
            draw.append(text(tmp, f'g{j}', s, SRC_X, y, 19, '0x8b949e', FONT, f'not(between(t,{a:.2f},{b:.2f}))'))
            draw.append(text(tmp, f'l{j}', s, SRC_X, y, 19, ACCENT, FONT, f'between(t,{a:.2f},{b:.2f})'))
        chains.append(f'[bg][clip]overlay={CLIP_X}:0,hqdn3d=2:2:6:6,' + ','.join(draw) + ',split[g1][g2]')
        chains.append(f'[g1]palettegen=max_colors={colors}:stats_mode=diff[pal]')
        chains.append('[g2][pal]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle')
        out = OUT / f'{name}.gif'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains),
                        '-loop', '0', str(out)], check=True)
    print(f'{out.name}: {out.stat().st_size / 1e6:.1f} MB, {dur:.0f} s')
    return out


def before_after(name, plain, added, t0, t1, title, credit, labels, fps=8, colors=80, fw=300):
    """The same stretch of one clip twice, side by side and in step: plain on the left, decorated on the right."""
    fh, x0, y0, gap = fw * 16 // 9, 16, 52, 24
    cw, ch = x0 * 2 + fw * 2 + gap, y0 + fh + 46
    with tempfile.TemporaryDirectory() as tmp:
        inputs, chains = [], []
        for k, mp4 in enumerate((plain, added)):
            inputs += ['-ss', f'{t0:.2f}', '-t', f'{t1 - t0:.2f}', '-i', str(mp4)]
            chains.append(f'[{k}:v]fps={fps},scale={fw}:{fh}:flags=lanczos,setsar=1[v{k}]')
        chains.append(f'color=c={BG}:s={cw}x{ch}:r={fps}:d={t1 - t0:.2f}[bg]')
        draw = [text(tmp, 'title', title, x0, 16, 20), text(tmp, 'credit', credit, x0, ch - 20, 13, '0x8b949e', BODY)]
        draw += [text(tmp, f'l{k}', s, x0 + k * (fw + gap), y0 + fh + 6, 15, ACCENT if k else 'white', BODY)
                 for k, s in enumerate(labels)]
        chains.append(f'[bg][v0]overlay={x0}:{y0}[a];[a][v1]overlay={x0 + fw + gap}:{y0},' + ','.join(draw)
                      + ',split[g1][g2]')
        chains.append(f'[g1]palettegen=max_colors={colors}:stats_mode=diff[pal]')
        chains.append('[g2][pal]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle')
        out = OUT / f'{name}.gif'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains),
                        '-loop', '0', str(out)], check=True)
    print(f'{out.name}: {out.stat().st_size / 1e6:.1f} MB, {t1 - t0:.0f} s')
    return out


def still_row(name, frames, title, fh=444, gap=24, x0=16, y0=52):
    """Frames side by side, each with a label under it: [(video file, time, label)]. Wide frames keep their shape."""
    with tempfile.TemporaryDirectory() as tmp:
        inputs, chains, draw, x = [], [], [], x0
        for k, (mp4, t, label) in enumerate(frames):
            inputs += ['-ss', f'{t:.2f}', '-i', str(mp4)]
            chains.append(f'[{k}:v]trim=end_frame=1,setpts=PTS-STARTPTS,scale=-2:{fh},setsar=1[f{k}]')
        sizes = []
        for mp4, t, label in frames:
            w, h = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                   'stream=width,height', '-of', 'csv=p=0', str(mp4)],
                                  capture_output=True, text=True).stdout.strip().split(',')[:2]
            sizes.append(int(round(fh * int(w) / int(h) / 2)) * 2)
        cw = x0 * 2 + sum(sizes) + gap * (len(frames) - 1)
        chains.append(f'color=c={BG}:s={cw}x{y0 + fh + 64}:d=1[bg]')
        cur = 'bg'
        for k, (fw, (mp4, t, label)) in enumerate(zip(sizes, frames)):
            chains.append(f'[{cur}][f{k}]overlay={x}:{y0}[c{k}]')
            draw.append(text(tmp, f'lab{k}', label, x, y0 + fh + 10, 15, 'white', BODY))
            cur, x = f'c{k}', x + fw + gap
        draw.append(text(tmp, 'title', title, x0, 16, 20))
        chains.append(f'[{cur}]' + ','.join(draw))
        out = OUT / f'{name}.png'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(chains),
                        '-frames:v', '1', str(out)], check=True)
    print(f'{out.name}: {out.stat().st_size / 1e3:.0f} KB')
    return out


OWN = "Real ClipKaro output · the owner's own "


def demos():
    """Every demo this script still makes: name -> how to make it. All footage is from the owner's own channels."""
    zeke = project('zz-hf-zeke')
    looks = ROOT / 'output' / 'zz-looks'
    return {
        # the webcam layout: face on top, game below, captions on the line between
        'gameplay': lambda: make(
            'gameplay', project('zz-face-on-top'), 1, 0.0, 10.0, 'Gameplay: your face on top, the game below',
            OWN + 'GTA 6 stream', labels=[(0, 5.0, 'The webcam from the corner, big on top'),
                                          (5.0, 10.0, 'The game below, captions between')], colors=72, fps=7),
        # decorated clips (CK-010): only his own picture turned grey, never a film meme
        'decorated': lambda: before_after(
            'decorated', edited_in(project('zz-decor-phase2') / 'plain', 35),
            edited(project('zz-decor-phase2'), 35), 27.2, 31.4, 'A little extra, where the moment needs it',
            OWN + 'GTA 6 stream', ('plain', 'decorated: a grey moment at the fail')),
        # hook first: the clip opens on its best line, said later, jumps back with a flash, and ends on it again
        'hook-first': lambda: make(
            'hook-first', zeke, 1, 0, 0, 'Hook first: open on the best line',
            OWN + 'anime explainer', windows=[(0.0, 10.0), (39.4, 44.9)], moments_label=False,
            marks=[(198.8, 'story 3:19', 'left'), (241.2, 'hook 4:01', 'right')],
            labels=[(0, 4.7, '1. It opens on the best line, said at 4:01'),
                    (4.7, 10.0, '2. A flash, and back to the story at 3:19'),
                    (10.0, 15.5, '3. The story ends on that line again')], colors=64, fps=6),
        # Eagle Eye (3.4): the ambulance chase, where he hardly talks: Eagle Eye caught his silent grin (58:23),
        # the frame sheets the police car going up in flames (59:03), both in one clip
        'eagle-eye': lambda: make(
            'eagle-eye', project('v2963910360'), 11, 0, 0, 'ClipKaro watches the picture: a police chase',
            OWN + 'GTA 6 stream (laptop mic)', moments_label=False,
            windows=[(6.0, 10.5), (20.0, 29.0), (33.5, 38.5)],
            marks=[(3503.0, 'Eagle Eye 58:23', 'left'), (3542.7, 'blast 59:03', 'right')],
            labels=[(0, 4.5, '1. Eagle Eye: his silent grin, 58:23'),
                    (4.5, 9.0, '2. The police chase the ambulance'),
                    (9.0, 13.5, '3. Jason fires back, sparks fly'),
                    (13.5, 18.5, '4. A police car goes up in flames')], colors=56, fps=5),
        # a compilation from more than one stream
        'compilation': lambda: clip_only(
            'compilation', edited(project('zz-comptest'), 1), [(0.0, 5.5), (10.2, 15.7), (19.3, 24.8)],
            'A compilation: every glitch, from 2 streams', OWN + 'GTA 6 streams with friends',
            labels=[(0, 5.5, 'Glitch 1'), (5.5, 11.0, 'Glitch 2'), (11.0, 16.5, 'Glitch 3, from another stream'),
                    (99, 99, 'Said in one line: "a compilation of'), (99, 99, 'every glitch from my last 4 streams"')]),
        # the wide copy next to the standing clip
        'landscape': lambda: still_row(
            'landscape', [(edited(project('zz-landtest'), 159), 3.0, 'The standing clip (9:16)'),
                          (glob.glob(str(project('zz-landtest') / 'edited' / '159-*-landscape.mp4'))[0], 3.0,
                           '"landscape copy": the same clip, wide (16:9)')],
            'One clip, two shapes', fh=400),
        # the caption looks (made first by edit --look in the scratch project output/zz-looks)
        'caption-looks': lambda: still_row(
            'caption-looks', [(looks / f'{k}.mp4', t, k) for k, t in
                              (('classic', 3.0), ('box', 3.0), ('karaoke', 3.0), ('minimal', 3.0), ('bold', 3.0),
                               ('comic', 3.0), ('hook title', 1.0))],
            'Six caption looks, and a hook title when you ask', fh=360, gap=14),
    }


def main():
    """Makes every demo, or only the ones named. The older ones (see the top of this file) stay as they are."""
    import sys
    every = demos()
    for name in sys.argv[1:] or every:
        every[name]()


if __name__ == '__main__':
    main()
