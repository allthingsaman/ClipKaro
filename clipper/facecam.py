"""Gameplay / screen recordings with a webcam overlay ("facecam").

`cut` stacks them into 9:16: the middle of the gameplay on top (cropped to fill the width, so it
stays tall), the cam enlarged at the bottom over a blurred copy of the game, and captions on the
line between the two (see `edit`).

The cam is found automatically: a small face that stays in the same spot near the side of the frame
in most sampled frames, unlike game characters or a presenter in a normal video. A round cam is
traced exactly (Hough circle) and drawn round; otherwise a box around the face is used. If it ever
picks the wrong spot, set the box yourself in settings.json, in fractions of the frame:
    "facecam": {"x": 0.80, "y": 0.35, "w": 0.19, "h": 0.34, "shape": "circle"}
"""
import cv2
import numpy as np

from .common import H, W, imwrite, open_video
from .reframe import _detector, _faces

TOP_H = 1150                 # gameplay panel height (of 1920); the cam panel gets the rest
CAP_GAP = 10                 # caption line sits just below the seam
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


def from_settings(box, src_w, src_h):
    """settings.json "facecam" (fractions of the frame) -> px box."""
    return {'x': box['x'] * src_w, 'y': box['y'] * src_h, 'w': box['w'] * src_w, 'h': box['h'] * src_h,
            'shape': box.get('shape', 'rect')}


def clamp(cam, src_w, src_h):
    x, y = max(0, int(cam['x'])), max(0, int(cam['y']))
    w, h = min(src_w - x, int(cam['w'])) // 2 * 2, min(src_h - y, int(cam['h'])) // 2 * 2
    return {**cam, 'x': x, 'y': y, 'w': w, 'h': h}


def geometry(cam, src_w, src_h, margin=None):
    """Where everything goes in the 1080x1920 frame. The cam grows evenly (never stretched) until one side reaches
    the free space kept around it (`margin`, see margins()), and sits in the middle of that room: a 16:9 cam fills
    the width, a round or 4:3 one the height."""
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
    return {'gx': gx, 'gw': gw, 'bot_h': bot_h, 'cam_w': cw, 'cam_h': ch,
            'cam_x': m['left'] + (room_w - cw) // 2, 'cam_y': m['top'] + (room_h - ch) // 2,
            'caption_y': TOP_H + CAP_GAP}


def mask_png(path, w, h):
    """Round mask for a round cam (white circle, anti-aliased edge)."""
    m = np.zeros((h, w), np.uint8)
    cv2.ellipse(m, (w // 2, h // 2), (w // 2 - 1, h // 2 - 1), 0, 0, 360, 255, -1, lineType=cv2.LINE_AA)
    imwrite(path, m)
    return path


def filter_chain(inp, label, cam, g, src_w, src_h, fps, mask_label=None):
    """ffmpeg filter: one range of input `inp` -> stacked 1080x1920 [label]."""
    p = f'{label}_'
    bot_h = g['bot_h']
    cam_crop = f"crop={cam['w']}:{cam['h']}:{cam['x']}:{cam['y']},scale={g['cam_w']}:{g['cam_h']}:flags=lanczos"
    parts = [
        f'[{inp}]split=3[{p}g][{p}b][{p}c]',
        f"[{p}g]crop={g['gw']}:{src_h}:{g['gx']}:0,scale={W}:{TOP_H}:flags=lanczos,setsar=1[{p}top]",
        f'[{p}b]scale={W}:{bot_h}:force_original_aspect_ratio=increase,crop={W}:{bot_h},'
        f'boxblur=30:3,eq=brightness=-0.12,setsar=1[{p}bg]',
    ]
    if mask_label:
        parts.append(f'[{p}c]{cam_crop},format=rgba[{p}cam0]')
        parts.append(f'[{p}cam0][{mask_label}]alphamerge[{p}cam]')
    else:
        parts.append(f'[{p}c]{cam_crop},setsar=1[{p}cam]')
    parts.append(f"[{p}bg][{p}cam]overlay={g['cam_x']}:{g['cam_y']}:shortest=1[{p}bot]")
    parts.append(f'[{p}top][{p}bot]vstack=inputs=2,setsar=1,fps={fps},format=yuv420p[{label}]')
    return ';'.join(parts)


# Webcam zoom (CK-001, v3.1.1): when the people sit to one side of the camera, the webcam shows a lot of empty room
# and the faces stay small. Each clip then shows a tighter box around everyone seen in its webcam, in the webcam's own
# shape, so the webcam keeps its place and size in the clip. Code only, no Claude: a few seconds per clip.
ZOOM_MIN = 1.12              # less than this isn't worth a crop: the whole webcam, as before
ZOOM_SURE = 0.85             # only faces the finder is this sure of: a picture on the wall scored 0.74, real faces
                             # 0.90-0.95 (his stream, 19 Dec 2026)
ZOOM_MAX = 1.4               # never more: a webcam on a stream is often small, and more zoom makes it soft
ROOM_SIDE, ROOM_TOP, ROOM_BOTTOM = 0.9, 0.5, 0.8    # room kept around the faces, in face heights: shoulders, hair,
                             # neck and collar (the owner's example crop, 19 Dec 2026, keeps about this much)


def zoom_box(faces_per_sample, cam_w, cam_h):
    """A tighter box (x, y, w, h, zoom) inside a cam_w x cam_h webcam around the faces seen in it, or None when the
    people already fill it (or no face is seen often enough). `faces_per_sample`: for each sampled frame, its face
    boxes (x, y, w, h) in webcam pixels. Faces much smaller or bigger than the usual one (a poster, a picture on
    the wall) and faces seen in only one sample are left out."""
    seen = [f for f in faces_per_sample if f]
    if not seen or len(seen) < max(2, len(faces_per_sample) / 3):
        return None
    ref = float(np.median([b[3] for f in seen for b in f]))
    faces = [b for f in seen for b in f if 0.55 * ref <= b[3] <= 1.8 * ref]
    centre = [(b[0] + b[2] / 2, b[1] + b[3] / 2) for b in faces]
    need = max(2, int(0.2 * len(seen)))
    kept = [b for b, (cx, cy) in zip(faces, centre)
            if sum(1 for qx, qy in centre if abs(qx - cx) < 0.6 * ref and abs(qy - cy) < 0.6 * ref) >= need]
    if not kept:
        return None
    x0 = min(b[0] for b in kept) - ROOM_SIDE * ref
    x1 = max(b[0] + b[2] for b in kept) + ROOM_SIDE * ref
    y0 = min(b[1] for b in kept) - ROOM_TOP * ref
    y1 = max(b[1] + b[3] for b in kept) + ROOM_BOTTOM * ref
    shape = cam_w / cam_h
    bw, bh = x1 - x0, y1 - y0
    if bw / bh < shape:                       # the webcam's own shape: wider ...
        bw = bh * shape
    else:                                     # ... or taller (mostly downwards: the room above the heads is kept)
        y0 -= 0.3 * (bw / shape - bh)
        bh = bw / shape
    if bw > cam_w:
        bw, bh = cam_w, cam_w / shape
    zoom = cam_w / bw
    if zoom < ZOOM_MIN:
        return None
    if zoom > ZOOM_MAX:                       # one far face: zoom in only so far, around the people
        grow_h = cam_w / ZOOM_MAX / shape - bh
        y0 -= 0.3 * grow_h
        bw, bh, zoom = cam_w / ZOOM_MAX, cam_w / ZOOM_MAX / shape, ZOOM_MAX
    cx = (min(b[0] for b in kept) + max(b[0] + b[2] for b in kept)) / 2
    w2, h2 = int(bw) // 2 * 2, int(bh) // 2 * 2
    x = int(min(max(0, cx - bw / 2), cam_w - w2))
    y = int(min(max(0, y0), cam_h - h2))
    return x, y, w2, h2, round(cam_w / w2, 2)


def fit_box(box, cam):
    """A box [x, y, w, h] in video pixels (a clip's own "cam_zoom") grown to the webcam's shape, inside the webcam."""
    x, y, w, h = (float(v) for v in box)
    shape = cam['w'] / cam['h']
    if w / h < shape:
        x, w = x - (h * shape - w) / 2, h * shape
    else:
        y, h = y - (w / shape - h) / 2, w / shape
    w, h = min(w, cam['w']), min(h, cam['h'])
    x = min(max(cam['x'], x), cam['x'] + cam['w'] - w)
    y = min(max(cam['y'], y), cam['y'] + cam['h'] - h)
    return {**cam, 'x': int(x), 'y': int(y), 'w': int(w) // 2 * 2, 'h': int(h) // 2 * 2,
            'zoom': round(cam['w'] / max(1, w), 2)}


def clip_zoom(video, cam, ranges, sheet=None):
    """The zoomed webcam box for one clip (the cam dict with a tighter x, y, w, h and 'zoom'), or None for the whole
    webcam. Looks at the clip's webcam about every 2.5 s (6 to 16 frames). `sheet`: where to save one webcam picture
    with the zoom box drawn on it, to check by eye."""
    if cam.get('shape') == 'circle' or not ranges:
        return None
    total = sum(max(0.0, e - s) for s, e in ranges)
    n = int(min(16, max(6, total / 2.5)))
    times, acc = [], 0.0
    for k in range(n):                        # spread evenly over the clip's pieces
        want = total * (k + 0.5) / n
        for s, e in ranges:
            if want <= acc + (e - s):
                times.append(s + want - acc)
                break
            acc += e - s
        acc = 0.0
    cx, cy, cw, ch = int(cam['x']), int(cam['y']), int(cam['w']), int(cam['h'])
    scale = 640 / cw
    cap = open_video(video)
    found, middle = [], None
    for k, t in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        crop = frame[cy:cy + ch, cx:cx + cw]
        if crop.size == 0:
            continue
        if middle is None or k <= len(times) // 2:
            middle = crop.copy()
        small = cv2.resize(crop, (640, int(ch * scale)))
        _, faces = _detector(small.shape[1], small.shape[0]).detect(small)
        found.append([tuple(float(v) / scale for v in r[:4]) for r in (faces if faces is not None else [])
                      if r[-1] >= ZOOM_SURE and r[2] >= 18])
    cap.release()
    box = zoom_box(found, cw, ch)
    if not box:
        return None
    x, y, w, h, zoom = box
    if sheet is not None and middle is not None:
        sheet.parent.mkdir(parents=True, exist_ok=True)
        cv2.rectangle(middle, (x, y), (x + w - 1, y + h - 1), (0, 220, 0), 2)
        imwrite(sheet, middle)
    return {**cam, 'x': cx + x, 'y': cy + y, 'w': w, 'h': h, 'zoom': zoom}
