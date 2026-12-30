"""Gameplay / screen recordings with a webcam overlay ("facecam").

`cut` stacks them into 9:16: the cam enlarged on top over a blurred copy of the game, the middle of the
gameplay below (cropped to fill the width, so it stays tall), and captions on the line between the two
(see `edit`). That is the order "face_top" (the default, CK-009): the apps write the title and the channel's
name over the bottom of a Short or Reel, so the face is clear on top. "game_top" turns the two around, as
before (settings.json "facecam_order", or `cut --order game-top`).

The cam is found automatically: a small face that stays in the same spot near the side of the frame
in most sampled frames, unlike game characters or a presenter in a normal video. A round cam is
traced exactly (Hough circle) and drawn round; otherwise a box around the face is used. If it ever
picks the wrong spot, set the box yourself in settings.json, in fractions of the frame:
    "facecam": {"x": 0.80, "y": 0.35, "w": 0.19, "h": 0.34, "shape": "circle"}
"""
import cv2
import numpy as np

from .common import H, W, imwrite, open_video, settings
from .reframe import _detector, _faces

TOP_H = 1150                 # gameplay panel height (of 1920); the cam panel gets the rest
ORDERS = ('face_top', 'game_top')     # which of the two is on top
CAP_GAP = 10                 # the caption line sits just inside the lower picture's side of the seam in game_top,
                             # the upper one's in face_top: this far from it
CAM_MARGINS = {'left': 50, 'right': 50, 'top': 50, 'bottom': 30}   # free space kept around the cam in its
                             # panel; the top one keeps the captions clear (the owner's choice, 2026-11-21; it was
                             # 60/60/90/30). settings.json "facecam_margins" changes them
CAMERA_SHAPES = (16 / 9, 4 / 3)       # width / height of a webcam picture on a stream
TALL_CAM = 0.8               # a rectangular cam box taller than this x its width is taller than 4:3: maybe game in it
EDGE_MIN, EDGE_RATIO = 4.0, 2.5         # a cam border: at least this mean brightness step, and this many times the area's median


def _sample(video, duration, n=24):
    cap = open_video(video)
    out = []
    for k in range(n):
        cap.set(cv2.CAP_PROP_POS_MSEC, duration * (k + 0.5) / n * 1000)
        ok, frame = cap.read()
        if ok:
            out.append(frame)
    cap.release()
    return out


def _faces_px(frame):
    scale = 640 / frame.shape[1]
    small = cv2.resize(frame, (640, int(frame.shape[0] * scale)))
    return [((x + w / 2) / scale, (y + h / 2) / scale, h / scale) for x, y, w, h in _faces(small)]


def _circle(frames, cx, cy, fh, src_w, src_h):
    """Median circle around the face (a round cam), or None."""
    found = []
    r0, r1 = int(0.9 * fh), int(2.4 * fh)
    pad = r1 + 10
    x0, y0 = max(0, int(cx - pad)), max(0, int(cy - pad))
    x1, y1 = min(src_w, int(cx + pad)), min(src_h, int(cy + pad))
    for f in frames:
        roi = cv2.medianBlur(cv2.cvtColor(f[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), 5)
        c = cv2.HoughCircles(roi, cv2.HOUGH_GRADIENT, dp=1.2, minDist=10 * r1, param1=120, param2=40,
                             minRadius=r0, maxRadius=r1)
        if c is None:
            continue
        for x, y, r in c[0]:
            if np.hypot(x + x0 - cx, y + y0 - cy) < 0.6 * fh:
                found.append((x + x0, y + y0, r))
                break
    if len(found) < max(2, len(frames) // 3):
        return None
    return [float(v) for v in np.median(np.array(found), axis=0)]


def detect(video, duration, src_w, src_h, framed=False):
    """{'x','y','w','h' (px), 'shape': 'circle'|'rect'} for a webcam overlay, or None. `framed`: also look for a
    rectangular cam with two or three people in it (framed_box), only for a video already known as gameplay or a
    stream (kind.stream_hint): a podcast recorded in boxes is never taken for one."""
    frames = _sample(video, duration)
    if len(frames) < 6:
        return None
    per_frame = [_faces_px(f) for f in frames]
    tol = 0.03 * src_w
    best, best_hits = None, []
    for faces in per_frame:
        for c in faces:
            hits = []
            for i, fs in enumerate(per_frame):
                near = [f for f in fs if abs(f[0] - c[0]) < tol and abs(f[1] - c[1]) < tol]
                if near:
                    hits.append((i, near[0]))
            if len(hits) > len(best_hits):
                best, best_hits = c, hits
    if not best or len(best_hits) < max(4, 0.5 * len(frames)):
        return framed_box(frames, per_frame, src_w, src_h) if framed else None
    cx, cy, fh = (float(v) for v in np.median(np.array([h[1] for h in best_hits]), axis=0))
    # a cam overlay is small and sits towards a side; a presenter's face in a normal video isn't both
    if fh > 0.2 * src_h or 0.28 * src_w < cx < 0.72 * src_w:
        return framed_box(frames, per_frame, src_w, src_h) if framed else None
    circle = _circle([frames[i] for i, _ in best_hits], cx, cy, fh, src_w, src_h)
    if circle:
        x, y, r = circle
        r += 3                                      # keep the cam's own ring/border
        return {'x': x - r, 'y': y - r, 'w': 2 * r, 'h': 2 * r, 'shape': 'circle'}
    bh = min(src_h, 3.0 * fh)                       # a typical rectangular cam around the face
    bw = min(src_w, bh * 4 / 3)
    return {'x': cx - bw / 2, 'y': cy - bh * 0.45, 'w': bw, 'h': bh, 'shape': 'rect'}


def _edge(profile, lo, hi):
    """The strongest edge in profile[lo:hi] (an index), when it clearly stands out there, else None."""
    lo, hi = max(0, int(lo)), min(len(profile), int(hi))
    if hi - lo < 5:
        return None
    seg = profile[lo:hi]
    k = int(np.argmax(seg))
    if seg[k] < EDGE_MIN or seg[k] < EDGE_RATIO * float(np.median(seg)):
        return None
    return lo + k


def framed_box(frames, per_frame, src_w, src_h):
    """A rectangular cam with one or more people in it (two friends side by side, v2.7), or None.

    The faces in such a cam move around and look down, so no single face sits in one spot often enough for
    `detect`. Instead: the small faces near one side, counted together, show where the cam is; its fixed
    border (an edge in the same place in every frame while the game around it changes) gives the exact box.
    At least two of its borders must be found, so a normal video with people near a side is never taken for
    a cam (tested on a GTA 6 Twitch stream: a 462x260 cam with two people, found to the pixel)."""
    small = [(i, f) for i, fs in enumerate(per_frame) for f in fs
             if f[2] < 0.2 * src_h and not 0.28 * src_w < f[0] < 0.72 * src_w]
    best = None
    for left in (True, False):
        pts = [(i, f) for i, f in small if (f[0] < src_w / 2) == left]
        if not pts:
            continue
        ymed = float(np.median([f[1] for _, f in pts]))
        band = [(i, f) for i, f in pts if abs(f[1] - ymed) < 0.08 * src_h]
        seen = {i for i, _ in band}
        if best is None or len(seen) > len(best[1]):
            best = (left, seen, band)
    if not best or len(best[1]) < max(4, 0.35 * len(frames)):
        return None
    left, _, band = best
    xs, ys = [f[0] for _, f in band], [f[1] for _, f in band]
    fh = float(np.median([f[2] for _, f in band]))
    rx0, rx1 = min(xs) - 1.6 * fh, max(xs) + 1.6 * fh            # a rough box around the faces
    ry0, ry1 = min(ys) - 1.4 * fh, max(ys) + 2.2 * fh
    gx = gy = None                                              # mean edge strength over the frames
    for f in frames:
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
        ex, ey = np.abs(np.diff(g, axis=1)), np.abs(np.diff(g, axis=0))
        gx, gy = (ex, ey) if gx is None else (gx + ex, gy + ey)
    gx, gy = gx / len(frames), gy / len(frames)
    yb0, yb1 = int(max(0, ry0)), int(min(src_h, ry1))
    cols = gx[yb0:yb1].mean(axis=0)                             # a vertical border: strong all along its height
    if left:
        inner = _edge(cols, max(xs) + 0.3 * fh, rx1 + fh)
        outer = _edge(cols, rx0 - fh, min(xs) - 0.3 * fh)
        x0, x1 = (outer + 1 if outer is not None else max(0.0, rx0)), (inner + 1 if inner is not None else rx1)
    else:
        inner = _edge(cols, rx0 - fh, min(xs) - 0.3 * fh)
        outer = _edge(cols, max(xs) + 0.3 * fh, rx1 + fh)
        x0, x1 = (inner + 1 if inner is not None else rx0), (outer + 1 if outer is not None else min(src_w, rx1))
    xa, xb = int(max(0, x0)), int(min(src_w, x1))
    rows = gy[:, xa:xb].mean(axis=1) if xb - xa > 10 else np.zeros(src_h - 1)
    top = _edge(rows, ry0 - fh, min(ys) - 0.5 * fh)
    bottom = _edge(rows, max(ys) + 0.8 * fh, ry1 + fh)
    y0 = top + 1 if top is not None else max(0.0, ry0)
    y1 = bottom + 1 if bottom is not None else min(src_h, ry1)
    if sum(e is not None for e in (inner, top, bottom)) < 2:    # no fixed box: not a cam overlay
        return None
    y0, y1 = camera_shape(rows, x1 - x0, y0, y1, top is not None, bottom is not None, (min(ys), max(ys)))
    w, h = x1 - x0, y1 - y0
    if not (0.08 * src_w <= w <= 0.45 * src_w and 0.1 * src_h <= h <= 0.6 * src_h):
        return None
    return {'x': float(x0), 'y': float(y0), 'w': float(w), 'h': float(h), 'shape': 'rect'}


def camera_shape(rows, w, y0, y1, top_sure, bottom_sure, faces=None):
    """(y0, y1) of a cam box, made a webcam's shape when it came out too tall.

    A webcam picture on a stream is 16:9 or 4:3. The border search can take a fixed edge of the game (a menu
    line, a HUD bar) below or above the cam for its border when the faces sit near the cam's edge: on a GTA 6
    stream a 454x260 cam came out 454x459, half of it game picture, and the layout shrank the faces to fit. When
    the box is taller than 4:3, look for the cam's real border where those shapes put it, measured from a border
    that was found (`rows`: mean brightness step per row over the sampled frames), and only beyond every face
    (`faces`: the lowest and highest face centre), so a shelf or a desk line in the room is never taken for it.
    No such border (a square or tall cam, or no fixed edge there): unchanged, and `cut` warns with a picture."""
    if y1 - y0 <= TALL_CAM * w:
        return y0, y1
    lo, hi = faces if faces else (y0, y1)
    tol = max(4.0, 0.03 * w)
    for r in CAMERA_SHAPES:
        want = w / r
        if top_sure:
            e = _edge(rows, y0 + want - 1 - tol, y0 + want - 1 + tol)
            if e is not None and e + 1 > hi:
                return y0, e + 1
        if bottom_sure:
            e = _edge(rows, y1 - want - 1 - tol, y1 - want - 1 + tol)
            if e is not None and e + 1 < lo:
                return e + 1, y1
    return y0, y1


def is_tall(cam):
    """A rectangular cam box taller than a 4:3 camera picture: it may hold game picture too."""
    return cam.get('shape') == 'rect' and cam['h'] > TALL_CAM * cam['w']


def box_sheet(video, cam, at, out):
    """One frame of the video at `at` seconds with the cam box drawn on it (to check a doubtful box by eye)."""
    import subprocess
    out.parent.mkdir(parents=True, exist_ok=True)
    box = f"drawbox=x={int(cam['x'])}:y={int(cam['y'])}:w={int(cam['w'])}:h={int(cam['h'])}:color=red:t=6"
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{max(0.0, at):.2f}', '-i', str(video), '-frames:v', '1',
                    '-vf', f'{box},scale=960:-2', str(out)], check=False)
    return out


def margins(value=None):
    """The free space around the cam: settings.json "facecam_margins" ({"left", "right", "top", "bottom"} in pixels
    of the 1080x1920 clip, or a list in that order), anything missing or not a number from CAM_MARGINS."""
    m = dict(CAM_MARGINS)
    if isinstance(value, (list, tuple)):
        value = dict(zip(('left', 'right', 'top', 'bottom'), value))
    if isinstance(value, dict):
        for k in m:
            v = value.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 300:
                m[k] = int(v)
    return m


def order_name(value):
    """'face_top' or 'game_top' from a setting or a saved value ("game-top", "Game Top"), else None."""
    name = str(value or '').strip().lower().replace('-', '_').replace(' ', '_')
    return name if name in ORDERS else None


def from_settings(box, src_w, src_h):
    """settings.json "facecam" (fractions of the frame) -> px box."""
    return {'x': box['x'] * src_w, 'y': box['y'] * src_h, 'w': box['w'] * src_w, 'h': box['h'] * src_h,
            'shape': box.get('shape', 'rect')}


def clamp(cam, src_w, src_h):
    x, y = max(0, int(cam['x'])), max(0, int(cam['y']))
    w, h = min(src_w - x, int(cam['w'])) // 2 * 2, min(src_h - y, int(cam['h'])) // 2 * 2
    return {**cam, 'x': x, 'y': y, 'w': w, 'h': h}


def geometry(cam, src_w, src_h, margin=None, order='game_top'):
    """Where everything goes in the 1080x1920 frame. The cam grows evenly (never stretched) until one side reaches
    the free space kept around it (`margin`, see margins()), and sits in the middle of that room: a 16:9 cam fills
    the width, a round or 4:3 one the height.

    `order` "face_top": the cam's panel is the top one. The margins turn around with it ("top" is the one towards
    the seam, "bottom" the one at the outer edge), and a cam that doesn't fill the height sits near the seam, away
    from the apps' buttons at the top."""
    m = margin or CAM_MARGINS
    bot_h = H - TOP_H
    gw = min(src_w, int(src_h * W / TOP_H) // 2 * 2)          # gameplay crop, full height
    gx = (src_w - gw) // 2
    if cam['x'] < gx + gw and cam['x'] + cam['w'] > gx:       # don't show the cam twice
        right = cam['x'] + cam['w'] / 2 > src_w / 2
        gx = max(0, min(int(cam['x']) - gw, gx)) if right else min(src_w - gw, max(int(cam['x'] + cam['w']), gx))
    gx = gx // 2 * 2
    room_w, room_h = W - m['left'] - m['right'], bot_h - m['top'] - m['bottom']
    s = min(room_w / cam['w'], room_h / cam['h'])
    cw, ch = int(cam['w'] * s) // 2 * 2, int(cam['h'] * s) // 2 * 2
    face_top = order == 'face_top'
    return {'gx': gx, 'gw': gw, 'bot_h': bot_h, 'cam_w': cw, 'cam_h': ch, 'order': 'face_top' if face_top else 'game_top',
            'cam_x': m['left'] + (room_w - cw) // 2,
            'cam_y': bot_h - m['top'] - ch if face_top else m['top'] + (room_h - ch) // 2,
            'caption_y': bot_h - CAP_GAP if face_top else TOP_H + CAP_GAP}


def mask_png(path, w, h):
    """Round mask for a round cam (white circle, anti-aliased edge)."""
    m = np.zeros((h, w), np.uint8)
    cv2.ellipse(m, (w // 2, h // 2), (w // 2 - 1, h // 2 - 1), 0, 0, 360, 255, -1, lineType=cv2.LINE_AA)
    imwrite(path, m)
    return path


def background(bot_h, blur=None):
    """The filters that make the blurred, darker background behind the webcam from the whole picture. settings.json
    "webcam_blur": "fast" blurs a quarter-size picture and enlarges it (the same look at about a quarter of the
    work: this was the slowest thing in cut, CK-008), "full" blurs at full size, as before."""
    blur = str(blur or settings().get('webcam_blur') or 'fast').strip().lower()
    if blur == 'full':
        return (f'scale={W}:{bot_h}:force_original_aspect_ratio=increase,crop={W}:{bot_h},'
                f'boxblur=30:3,eq=brightness=-0.12')
    w, h = W // 4, bot_h // 4 // 2 * 2
    return (f'scale={w}:{h}:force_original_aspect_ratio=increase:flags=bilinear,crop={w}:{h},'
            f'boxblur=7:3,eq=brightness=-0.12,scale={W}:{bot_h}:flags=bilinear')


def filter_chain(inp, label, cam, g, src_w, src_h, fps, mask_label=None, segments=None, blur=None):
    """ffmpeg filter: one range of input `inp` -> stacked 1080x1920 [label]. `segments`: the webcam's framings in this
    range, [(t0, t1, cam box)] in seconds from its start (CK-002): each part of the webcam picture gets its own crop,
    and they play one after the other (an instant switch)."""
    p = f'{label}_'
    bot_h = g['bot_h']

    def crop_of(c):
        return f"crop={c['w']}:{c['h']}:{c['x']}:{c['y']},scale={g['cam_w']}:{g['cam_h']}:flags=lanczos"
    segments = [x for x in segments or [] if x[1] - x[0] > 0.02]
    if len(segments) == 1:
        cam, segments = segments[0][2], []
    cam_crop = crop_of(cam)
    parts = [
        f"[{inp}]{'setpts=PTS-STARTPTS,' if segments else ''}split=3[{p}g][{p}b][{p}c]",
        f"[{p}g]crop={g['gw']}:{src_h}:{g['gx']}:0,scale={W}:{TOP_H}:flags=lanczos,setsar=1[{p}top]",
        f'[{p}b]{background(bot_h, blur)},setsar=1[{p}bg]',
    ]
    if mask_label:
        parts.append(f'[{p}c]{cam_crop},format=rgba[{p}cam0]')
        parts.append(f'[{p}cam0][{mask_label}]alphamerge[{p}cam]')
    elif segments:
        n = len(segments)
        parts.append(f'[{p}c]split={n}' + ''.join(f'[{p}c{i}]' for i in range(n)))
        for i, (t0, t1, c) in enumerate(segments):
            cut = ':'.join(([f'start={t0:.4f}'] if i else []) + ([f'end={t1:.4f}'] if i < n - 1 else []))
            parts.append(f'[{p}c{i}]trim={cut},setpts=PTS-STARTPTS,{crop_of(c)},setsar=1[{p}s{i}]')
        parts.append(''.join(f'[{p}s{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=0[{p}cam]')
    else:
        parts.append(f'[{p}c]{cam_crop},setsar=1[{p}cam]')
    parts.append(f"[{p}bg][{p}cam]overlay={g['cam_x']}:{g['cam_y']}:shortest=1[{p}bot]")
    upper, lower = ('bot', 'top') if g.get('order') == 'face_top' else ('top', 'bot')   # [..bot] is the cam's panel
    parts.append(f'[{p}{upper}][{p}{lower}]vstack=inputs=2,setsar=1,fps={fps},format=yuv420p[{label}]')
    return ';'.join(parts)


# Webcam zoom (CK-001, CK-002; v3.2): when the people sit to one side of the camera, the webcam shows empty room
# and the faces stay small. The webcam picture is then zoomed in around everyone in it, in the webcam's own shape, so
# the webcam keeps its place and size in the clip. The framing follows the people: when they move, it switches at once
# to a new crop (at a jump cut when there is one, else at a pause between words), and holds each framing a few seconds
# so it never twitches. Code only, no Claude: a few seconds per clip.
ZOOM_MIN = 1.05              # less than this isn't worth a crop: the whole webcam there
ZOOM_SURE = 0.85             # only faces the finder is this sure of: a picture on the wall scored 0.74, real faces
                             # 0.90-0.95 (his stream, 19 Dec 2026)
ROOM_SIDE, ROOM_TOP, ROOM_BOTTOM = 0.5, 0.3, 0.2    # room that must stay around the faces, in face heights: hair
                             # and chin; the chest shows when the webcam's shape leaves room for it, and a cut
                             # shoulder is fine (the owner: "more cropped, more zoom", 19 Dec 2026)
MEMORY_S = 3.0               # a face lost for a moment (a turned head) stays where it was last or next seen
TURNED = 0.5                 # ... with this much more room at each side (face heights): a turned head reaches
                             # further than the face did (the back of the head was cut on his stream)
SWITCH = 0.08                # a new framing when the box it needs changes by this much of the webcam's width
HOLD_S = 4.0                 # every framing holds at least this long: no twitching
SNAP_CUT_S, SNAP_GAP_S = 1.5, 1.0    # a switch moves to a jump cut this close, else to a pause between words this close
CHECK_ZOOM = 1.2             # the quick check once per video (CK-003): the clips zoom only when the webcam would
                             # need at least this at most moments; a well-framed webcam stays whole, at no cost
CHECK_SAMPLES = 15           # moments of the whole video it looks at (about 4 seconds in all)


def clean_faces(faces_per_sample):
    """(faces per sample, the usual face height), with faces of an odd size and faces seen only once left out, or
    (None, None) when faces are seen in too few samples. A face box is (x, y, w, h) in webcam pixels."""
    seen = [f for f in faces_per_sample if f]
    if not seen or len(seen) < max(2, len(faces_per_sample) / 3):
        return None, None
    ref = float(np.median([b[3] for f in seen for b in f]))
    sized = [[b for b in f if 0.55 * ref <= b[3] <= 1.8 * ref] for f in faces_per_sample]
    centre = [(b[0] + b[2] / 2, b[1] + b[3] / 2) for f in sized for b in f]

    def twice(b):
        cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
        return sum(1 for qx, qy in centre if abs(qx - cx) < 0.6 * ref and abs(qy - cy) < 0.6 * ref) >= 2
    kept = [[b for b in f if twice(b)] for f in sized]
    return (kept, ref) if any(kept) else (None, None)


def with_memory(faces_per_sample, times, ref, memory=MEMORY_S):
    """Each sample's faces plus anyone seen within `memory` seconds before or after whose face is lost in it (the
    nearest sighting), so a turned head is not cropped out. When a sample has fewer faces than the clip usually has
    (someone ducked or looked away for long), the nearest sighting counts however long ago."""
    counts = [len(f) for f in faces_per_sample]
    usual = max((n for n in set(counts) if counts.count(n) >= 0.3 * len(counts)), default=0)
    out = []
    for i, faces in enumerate(faces_per_sample):
        have = list(faces)
        reach = memory if len(have) >= usual else float('inf')
        for _, j in sorted((abs(times[j] - times[i]), j) for j in range(len(times))
                           if j != i and abs(times[j] - times[i]) <= reach):
            for b in faces_per_sample[j]:
                if all(abs(b[0] + b[2] / 2 - h[0] - h[2] / 2) > 1.2 * ref for h in have):
                    have.append((b[0] - TURNED * ref, b[1], b[2] + 2 * TURNED * ref, b[3]))
        out.append(have)
    return out


def shape_fit(x0, y0, x1, y1, cam_w, cam_h):
    """A box (x0, y0, x1, y1) grown to the webcam's own shape and kept inside it; the whole webcam when it can't be
    smaller."""
    shape = cam_w / cam_h
    bw, bh = x1 - x0, max(1e-6, y1 - y0)
    if bw / bh < shape:                       # wider, around the middle ...
        x0, bw = (x0 + x1) / 2 - bh * shape / 2, bh * shape
    else:                                     # ... or taller, mostly downwards (the room above the heads is kept)
        y0, bh = y0 - 0.3 * (bw / shape - bh), bw / shape
    if bw >= cam_w or bh >= cam_h:
        return (0.0, 0.0, float(cam_w), float(cam_h))
    x0, y0 = min(max(0.0, x0), cam_w - bw), min(max(0.0, y0), cam_h - bh)
    return (x0, y0, x0 + bw, y0 + bh)


def need_box(faces, ref, cam_w, cam_h):
    """The box everyone in `faces` needs, cut at the webcam's edges first (no room is counted where there is no
    picture), in the webcam's shape; None without faces."""
    if not faces:
        return None
    return shape_fit(max(0.0, min(b[0] for b in faces) - ROOM_SIDE * ref),
                     max(0.0, min(b[1] for b in faces) - ROOM_TOP * ref),
                     min(float(cam_w), max(b[0] + b[2] for b in faces) + ROOM_SIDE * ref),
                     min(float(cam_h), max(b[1] + b[3] for b in faces) + ROOM_BOTTOM * ref), cam_w, cam_h)


def union_box(boxes, cam_w, cam_h):
    """One box around all `boxes`. With 5 or more, the most extreme tenth on each side is left out: a moment of
    leaning out doesn't loosen a whole framing (the owner wants it tight)."""
    bs = [b for b in boxes if b]
    if not bs:
        return None
    if len(bs) < 5:
        return shape_fit(min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs),
                         cam_w, cam_h)
    a = np.array(bs)
    return shape_fit(float(np.percentile(a[:, 0], 10)), float(np.percentile(a[:, 1], 10)),
                     float(np.percentile(a[:, 2], 90)), float(np.percentile(a[:, 3], 90)), cam_w, cam_h)


def _differ(a, b, cam_w):
    return max(abs((a[2] - a[0]) - (b[2] - b[0])), abs((a[0] + a[2]) / 2 - (b[0] + b[2]) / 2),
               abs(a[1] - b[1])) / cam_w


def framings(samples, cam_w, cam_h, end, cuts=(), gaps=()):
    """The framings of one clip: [(t0, t1, box)] on the clip's own clock (0 to `end` seconds), or [] for no zoom.
    `samples`: [(t, needed box or None)] in time order; `cuts`: the clip's jump cuts and joins; `gaps`: the middles
    of its pauses between words. A framing's box covers every moment in it, so nobody is cut off inside it."""
    have = [i for i, (_, b) in enumerate(samples) if b]
    if not have:
        return []
    boxes = [b or samples[min(have, key=lambda j: abs(j - i))][1] for i, (_, b) in enumerate(samples)]
    times = [t for t, _ in samples]
    starts = [0]
    for j in range(1, len(samples)):
        s0 = starts[-1]
        mid = (times[j - 1] + times[j]) / 2
        since = (times[s0 - 1] + times[s0]) / 2 if s0 else 0.0          # when the current framing began
        if mid - since < HOLD_S or end - mid < HOLD_S:
            continue
        cur = union_box(boxes[s0:j], cam_w, cam_h)
        ahead = union_box([b for t, b in zip(times[j:], boxes[j:]) if t - times[j] < HOLD_S], cam_w, cam_h)
        if _differ(ahead, cur, cam_w) >= SWITCH or _differ(union_box([cur, boxes[j]], cam_w, cam_h), cur, cam_w) >= SWITCH:
            starts.append(j)
    bounds = [0.0]
    for j in starts[1:]:
        t = (times[j - 1] + times[j]) / 2
        near = [c for c in cuts if abs(c - t) <= SNAP_CUT_S] or [g for g in gaps if abs(g - t) <= SNAP_GAP_S]
        snapped = min(near, key=lambda c: abs(c - t)) if near else t
        if snapped - bounds[-1] >= 0.7 * HOLD_S and end - snapped >= 0.7 * HOLD_S:
            t = snapped
        if t - bounds[-1] >= 0.5 * HOLD_S:
            bounds.append(t)
    bounds.append(float(end))
    out = []
    for t0, t1 in zip(bounds, bounds[1:]):
        inside = [b for t, b in zip(times, boxes) if t0 <= t < t1] or \
            [boxes[min(range(len(times)), key=lambda i: abs(times[i] - (t0 + t1) / 2))]]
        box = union_box(inside, cam_w, cam_h)
        if out and _differ(out[-1][2], box, cam_w) < SWITCH:         # about the same: one framing
            box = union_box([out[-1][2], box], cam_w, cam_h)
            out[-1] = (out[-1][0], t1, box)
        else:
            out.append((t0, t1, box))
    out = [(t0, t1, b if cam_w / (b[2] - b[0]) >= ZOOM_MIN else (0.0, 0.0, float(cam_w), float(cam_h)))
           for t0, t1, b in out]
    if all(b[2] - b[0] >= cam_w - 0.5 for _, _, b in out):
        return []
    return out


def fit_box(box, cam):
    """A box [x, y, w, h] in video pixels (a clip's own "cam_zoom") grown to the webcam's shape, inside the webcam."""
    x, y, w, h = (float(v) for v in box)
    x0, y0, x1, y1 = shape_fit(x - cam['x'], y - cam['y'], x - cam['x'] + w, y - cam['y'] + h, cam['w'], cam['h'])
    return _cam_box(cam, (x0, y0, x1, y1))


def _cam_box(cam, box):
    x0, y0, x1, y1 = box
    w, h = int(x1 - x0) // 2 * 2, int(y1 - y0) // 2 * 2
    return {**cam, 'x': int(cam['x'] + x0), 'y': int(cam['y'] + y0), 'w': w, 'h': h,
            'zoom': round(cam['w'] / max(1, w), 2)}


def _sure_faces(cap, t, cam):
    """(sure faces in the webcam at second t, in webcam pixels; the webcam picture), or (None, None)."""
    cx, cy, cw, ch = int(cam['x']), int(cam['y']), int(cam['w']), int(cam['h'])
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, frame = cap.read()
    crop = frame[cy:cy + ch, cx:cx + cw] if ok else None
    if crop is None or crop.size == 0:
        return None, None
    scale = 640 / cw
    small = cv2.resize(crop, (640, int(ch * scale)))
    _, faces = _detector(small.shape[1], small.shape[0]).detect(small)
    return [tuple(float(v) / scale for v in r[:4]) for r in (faces if faces is not None else [])
            if r[-1] >= ZOOM_SURE and r[2] >= 18], crop


def video_check(video, cam, duration, skip=(), n=CHECK_SAMPLES):
    """The quick check once per video (CK-003): the zoom the webcam would need at most moments (the middle value of
    `n` moments spread over the video, break screens in `skip` left out), or None when faces are seen too rarely to
    tell. ClipKaro zooms the clips only when it is CHECK_ZOOM or more."""
    if cam.get('shape') == 'circle' or not duration:
        return None
    times = [duration * (0.05 + 0.9 * (k + 0.5) / n) for k in range(n)]
    times = [t for t in times if not any(a <= t <= b for a, b, *_ in skip or ())]
    cap = open_video(video)
    found = [f for f in (_sure_faces(cap, t, cam)[0] for t in times) if f is not None]
    cap.release()
    return needed_zoom(found, int(cam['w']), int(cam['h']))


def needed_zoom(faces_per_sample, cam_w, cam_h):
    """The zoom the webcam needs at most of these moments (their middle value), or None without enough faces."""
    faces, ref = clean_faces(faces_per_sample)
    if faces is None:
        return None
    zooms = [cam_w / (b[2] - b[0]) for b in (need_box(f, ref, cam_w, cam_h) for f in faces) if b]
    return round(float(np.median(zooms)), 2) if zooms else None


def clip_framings(video, cam, pieces, gaps=(), sheet=None):
    """The webcam framings of one clip: [(t0, t1, cam box)] on the clip's clock, or None for the whole webcam.
    `pieces`: the clip's pieces in the order they play, [(start, end)] in video seconds; `gaps`: the middles of its
    pauses between words, on the clip's clock. Faces are looked for about every second of every piece. `sheet`:
    where to save every framing's webcam picture with its box, side by side, to check by eye."""
    if cam.get('shape') == 'circle' or not pieces:
        return None
    cw, ch = int(cam['w']), int(cam['h'])
    cap = open_video(video)
    times, found, pics, cuts, t_out = [], [], [], [], 0.0
    for start, end in pieces:
        dur = max(0.0, end - start)
        m = max(1, int(round(dur)))
        for i in range(m):
            rel = dur * (i + 0.5) / m
            faces, crop = _sure_faces(cap, start + rel, cam)
            if faces is None:
                continue
            times.append(t_out + rel)
            found.append(faces)
            pics.append(crop)
        t_out += dur
        cuts.append(t_out)
    cap.release()
    faces, ref = clean_faces(found)
    if faces is None:
        return None
    faces = with_memory(faces, times, ref)
    out = framings([(t, need_box(f, ref, cw, ch)) for t, f in zip(times, faces)], cw, ch, t_out, cuts[:-1], gaps)
    if not out:
        return None
    if sheet is not None:
        tiles = []
        for t0, t1, (x0, y0, x1, y1) in out:
            pic = pics[min(range(len(times)), key=lambda i: abs(times[i] - (t0 + t1) / 2))].copy()
            cv2.rectangle(pic, (int(x0), int(y0)), (int(x1) - 1, int(y1) - 1), (0, 220, 0), 2)
            cv2.putText(pic, f'{t0:.1f}s  {cw / (x1 - x0):.2f}x', (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 0, 255), 2)
            tiles.append(pic)
        sheet.parent.mkdir(parents=True, exist_ok=True)
        imwrite(sheet, np.hstack(tiles))
    return [(t0, t1, _cam_box(cam, b)) for t0, t1, b in out]
