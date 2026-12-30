"""Step 4 (optional): a simple, clean edit of each cut clip: smooth zooms, word-by-word captions
in the video's brand colours, and 1-2 subtle whooshes. Loudness normalised for phones.

    python run.py edit <project>                         # every clip, python engine
    python run.py edit <project> --clips 2               # one clip
    python run.py edit <project> --engine remotion       # same edit drawn by Remotion (python install.py --remotion)
    options: --no-zoom  --no-captions  --sfx auto|light|none  --no-upper  --caption-y 1270  --size 96
             --no-credit  --no-logo  --no-outro   (your brand: clipper/brandkit.py, the brand/ folder)
             --brand NAME                         (one of your brands, a folder in brand/; "none": no brand)
             --voice-cleaning | --noise-removal | --no-sound-cleanup   --keep-db 12|off
                                                  (the clips' sound cleaned, only when asked: clipper/soundclean.py)

Writes edited/NN-title.mp4 (+ .srt captions file for platforms that want one).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from . import brand as brandlib
from . import brandkit
from . import card
from . import emoji as emojilib
from . import music as musiclib
from . import layout as layoutlib
from . import plan as planlib
from . import romanize
from . import soundclean
from . import stars as starlib
from .common import ASSETS, H, ROOT, W, die, ffmpeg, has_devanagari, imread, load_json, need, project_dir, save_json, settings
from .sfx import path_of

FONTS = ASSETS / 'fonts'
AAC_RATE = '192k'
LIMIT_DB, MAX_PEAK_DB = -2.0, -1.2    # the limiter's ceiling; the highest true peak allowed after AAC
START_FADE = 0.03                 # seconds: the sound fades in this fast at a clip's very start (not heard)
JUMP_SIZE, JUMP_Y = 50, 250       # the optional "27 MIN LATER" label: size (CSS px) and centre line


# ---------------- shared: audio mix ----------------

def mix_audio(clip_mp4, cues, out_wav, duration, music=None, limit_db=LIMIT_DB, voice=None,
              keep_db=soundclean.KEEP_DB):
    """Voice + SFX cues (+ a music bed, ducked under the voice) -> loudness-normalised stereo wav
    (-14 LUFS, peaks limited to `limit_db`). `voice`: the cleaned voice (a wav, CK-004) in place of the clip's
    sound, with the clip's own sound `keep_db` dB quieter under it (None: the cleaned voice alone)."""
    inputs = ['-i', str(clip_mp4)]
    first = '[0:a]aresample=48000,aformat=channel_layouts=stereo'
    if voice:                                # the last input, after the cues and the music
        vi = len(cues) + 1 + (1 if music else 0)
        first = f'[{vi}:a]aresample=48000,aformat=channel_layouts=stereo'
        if keep_db is not None:              # the game, laughs and crashes stay, quieter
            first = (f'[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=-{abs(keep_db):.1f}dB[orig];'
                     f'{first}[clean];[clean][orig]amix=inputs=2:normalize=0:duration=first')
    chains = [first + ',highpass=f=70,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=2'
              + (',asplit=2[v][vkey]' if music else '[v]')]
    labels = ['[v]']
    if music:                                # the bed: from the track's start, looped if short
        k = len(cues) + 1
        fade_out = max(0.0, duration - 1.2)
        chains.append(f"[{k}:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,aresample=48000,"
                      f"aformat=channel_layouts=stereo,loudnorm=I={musiclib.BED_LUFS}:TP=-6:LRA=11,"
                      f"aresample=48000[mraw];[mraw][vkey]sidechaincompress=threshold=0.03:ratio=4:attack=40:"
                      f"release=400[mduck];[mduck]afade=t=in:d=0.8,afade=t=out:st={fade_out:.3f}:d=1.2[mus]")
        labels.append('[mus]')
    for k, c in enumerate(cues, 1):
        inputs += ['-i', str(path_of(c))]
        delay = int(c['at'] * 1000)
        vol = c['gain_db'] + c.get('norm_db', 0)
        chains.append(f"[{k}:a]atrim=start={c['offset']:.3f}:duration={c['length']:.3f},asetpts=PTS-STARTPTS,"
                      f"aresample=48000,aformat=channel_layouts=stereo,volume={vol:.2f}dB,"
                      f"afade=t=out:st={max(0, c['length'] - 0.06):.3f}:d=0.06,adelay={delay}|{delay}[s{k}]")
        labels.append(f'[s{k}]')
    if music:
        inputs += ['-stream_loop', '-1', '-i', str(music)]
    if voice:
        inputs += ['-i', str(voice)]
    chains.append(''.join(labels) + f'amix=inputs={len(labels)}:normalize=0:duration=first,'
                  f'loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,'
                  # one-pass loudnorm can overshoot its peak target on sharp sounds (game hits, a slammed
                  # table): a limiter at -2 dB keeps every clip under the apps' -1 dB, loudness unchanged
                  f'alimiter=limit={10 ** (limit_db / 20):.4f}:attack=5:release=50:level=false:latency=true,'
                  # a loud sound in the first milliseconds makes the AAC encoder overshoot, whatever the
                  # limiter does (clip 149 of a GTA stream: -0.7 dB at 12 ms with the limit at -4 dB); a 30 ms
                  # fade-in at the very start stops that and is too short to hear
                  f'atrim=0:{duration:.3f},afade=t=in:d={START_FADE}[out]')
    ffmpeg(*inputs, '-filter_complex', ';'.join(chains), '-map', '[out]', '-c:a', 'pcm_s16le', out_wav)


def true_peak(path):
    """The true peak (dBFS) of a file's sound, as the apps measure it, or None."""
    import re
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-af',
                        'ebur128=peak=true:framelog=quiet', '-f', 'null', '-'], capture_output=True, text=True)
    m = re.findall(r'Peak:\s+(-?[\d.]+|-inf) dBFS', r.stderr)
    return float(m[-1]) if m and m[-1] != '-inf' else None


def encode_audio(clip_mp4, cues, out_m4a, duration, music=None, tail=None, voice=None, keep_db=None):
    """The mix as AAC, its true peak under MAX_PEAK_DB. The AAC encoder can add 2-3 dB of peak to harsh,
    clipped sound (a phone mic: a PS5 clip went from -2 dB in the mix to +0.3 dB after encoding), so the
    encoded peak is measured and, when it's too high, the limiter goes that much lower and the mix is
    encoded again (at most 3 tries). The loudness stays at -14 LUFS. `tail`: the outro's sound (a wav),
    joined after the clip's and limited with it. `voice`, `keep_db`: the cleaned voice (mix_audio)."""
    wav, limit = out_m4a.with_suffix('.wav'), LIMIT_DB
    full = out_m4a.with_suffix('.full.wav')
    for _ in range(3):
        mix_audio(clip_mp4, cues, wav, duration, music, limit, voice, keep_db)
        src = wav
        if tail:
            ffmpeg('-i', wav, '-i', tail, '-filter_complex',
                   f'[0:a]afade=t=out:st={max(0.0, duration - 0.025):.3f}:d=0.025[c];[c][1:a]concat=n=2:v=0:a=1,alimiter=limit={10 ** (limit / 20):.4f}:attack=5:release=50:'
                   f'level=false:latency=true[out]', '-map', '[out]', '-c:a', 'pcm_s16le', full)
            src = full
        ffmpeg('-i', src, '-c:a', 'aac', '-b:a', AAC_RATE, out_m4a)
        peak = true_peak(out_m4a)
        if peak is None or peak <= MAX_PEAK_DB:
            break
        limit -= peak - MAX_PEAK_DB + 0.3
    wav.unlink(missing_ok=True)
    full.unlink(missing_ok=True)
    return out_m4a


def write_srt(plan, path):
    def ts(t):
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'
    lines = []
    cues = []
    for g in plan['captions']:
        if g.get('cont') and cues:          # the same caption, continued after a layout switch
            cues[-1][1] = g['end']
        else:
            cues.append([g['start'], g['end'], ' '.join(w['text'] for w in g['words'])])
    for i, (a, b, text) in enumerate(cues, 1):
        lines += [str(i), f"{ts(a)} --> {ts(b)}", text, '']
    Path(path).write_text('\n'.join(lines), encoding='utf-8')


# ---------------- python engine ----------------

def ass_color(hex_rgb, alpha=0):
    r, g, b = brandlib.hex_to_rgb(hex_rgb)
    return f'&H{alpha:02X}{b:02X}{g:02X}{r:02X}'


def css_to_ass_size(px, font_file):
    """libass sizes text by (ascent + descent), CSS by the em box. Convert so both engines match."""
    import struct
    try:
        data = (FONTS / font_file).read_bytes()
        n = struct.unpack('>H', data[4:6])[0]
        tables = {data[12 + 16 * i:16 + 16 * i]: struct.unpack('>I', data[20 + 16 * i:24 + 16 * i])[0]
                  for i in range(n)}
        upm = struct.unpack('>H', data[tables[b'head'] + 18:tables[b'head'] + 20])[0]
        os2 = tables[b'OS/2']
        asc, desc = struct.unpack('>HH', data[os2 + 74:os2 + 78])   # usWinAscent / usWinDescent
        return round(px * (asc + desc) / upm)
    except Exception:
        return round(px * 1.2)


def clip_times(t, meta):
    """A source second -> every second of the clip's clock where it plays (through the cut's pieces, jump
    cuts included). Usually one; two in a clip that plays its opening hook again in its own place (v2.18).
    A moment on the edge of two pieces next to each other counts once."""
    out, at = [], 0.0
    for a, b in meta.get('parts', []):
        if a - 0.05 <= t <= b + 0.05:
            c = round(at + min(max(t, a), b) - a, 3)
            if not out or c - out[-1] > 0.3:
                out.append(c)
        at += b - a
    return out


def mood_marks(marks, meta):
    """clips.json "sfx": [[source seconds, mood], ...] -> [(clip seconds, mood)], through the cut's
    pieces (jump cuts included); a hook played twice gets its sound both times. A mark outside the clip is
    skipped with a note."""
    out = []
    for m in marks or []:
        if not (isinstance(m, (list, tuple)) and len(m) == 2):
            continue
        t, mood = float(m[0]), str(m[1]).lower()
        at = clip_times(t, meta)
        if not at:
            print(f'   ! sfx "{mood}" at {t} s is not inside this clip (source seconds, as in the transcript)')
        out += [(c, mood) for c in at]
    return out


def emoji_times(marks, meta):
    """clips.json "emoji" marks with a source second ([word, "🔥", 10034.1], set in the review studio, v2.10.1)
    -> the same second on the clip's clock, so the emoji goes on the word said then (not on its first time);
    a hook played twice gets it both times (v2.18)."""
    out = []
    for m in marks or []:
        if isinstance(m, (list, tuple)) and len(m) == 3 and isinstance(m[2], (int, float)):
            at = clip_times(float(m[2]), meta)
            if not at:                            # its word was cut out of the clip: the emoji goes too
                print(f'   ! emoji {m[1]} on "{m[0]}" left out: that moment is no longer in the clip')
            out += [[m[0], m[1], c] for c in at]
        else:
            out.append(m)
    return out


def cap_style(st, white, accent, outline):
    """The ASS caption style of the look: an outline (and a soft shadow), or a dark box (box look).
    Karaoke fills from white (SecondaryColour) to the accent (PrimaryColour) as each word is said."""
    primary, secondary = (accent, white) if st.get('karaoke') else (white, white)
    if st.get('box'):
        return (f"Style: Cap,{st['font']},{st['size']},{primary},{secondary},&H50000000,&H50000000,0,0,0,0,100,100,"
                f"{st.get('spacing', 1)},0,3,{st['outline']},0,5,60,60,0,1")
    return (f"Style: Cap,{st['font']},{st['size']},{primary},{secondary},{outline},&H64000000,0,0,0,0,100,100,"
            f"{st.get('spacing', 1)},0,1,{st['outline']},{st.get('shadow', 3)},5,60,60,0,1")


def hook_style(plan):
    """The ASS style of the hook title: the caption font on a box in the accent colour, text in black
    or white, whichever reads better on it."""
    hk = plan.get('hook')
    if not hk:
        return ''
    accent = plan['brand']['accent'].lstrip('#')
    r, g, b = (int(accent[i:i + 2], 16) for i in (0, 2, 4))
    light = 0.2126 * r + 0.7152 * g + 0.0722 * b > 150
    text = '&H00000000' if light else '&H00FFFFFF'
    box = ass_color('#' + accent)
    return (f"Style: Hook,{hk['font']},{css_to_ass_size(hk['size'], hk['font_file'])},{text},{text},{box},{box},"
            f"0,0,0,0,100,100,1,0,3,18,0,5,60,60,0,1")


BROLL_CREDIT_SIZE = 30         # b-roll credit ("Trailer: <channel>"), under the apps' top bar (v2.14)
BROLL_CREDIT_Y = 250
BROLL_CREDIT_Y_LOW = 835       # a "fit" picture shown over the game (face on top, CK-009): just above it


def credit_style(plan):
    """The ASS style of the source credit: small and white with a thin dark outline, at the brand kit's
    opacity (70 %, like the logo)."""
    cr = plan.get('credit')
    if not cr:
        return ''
    see = lambda opacity: f'{round(255 * (1 - opacity)):02X}'          # noqa: E731  (ASS alpha: 00 = solid)
    text, edge, shadow = see(brandkit.OPACITY), see(brandkit.OPACITY * 0.75), see(brandkit.OPACITY * 0.5)
    return (f"Style: Credit,{cr['font']},{css_to_ass_size(cr['size'], cr['font_file'])},&H{text}FFFFFF,"
            f"&H{text}FFFFFF,&H{edge}000000,&H{shadow}000000,0,0,0,0,100,100,0,0,1,2,1,1,0,0,0,1")


def ass_name(stem, tag=''):
    """The captions file's name: the clip's own name when it is plain English letters, as before; otherwise
    an English-letters name, because on Windows the caption library (libass) opens files the old way,
    which fails on Hindi letters."""
    if stem.isascii():
        return f'{stem}{tag}.ass'
    import zlib
    safe = re.sub(r'[^A-Za-z0-9_-]+', '', stem)[:40].strip('-') or 'clip'
    return f'{safe}-{zlib.crc32(stem.encode("utf-8")):08x}{tag}.ass'


def write_ass(plan, path, frame=(W, H), jump_y=JUMP_Y):
    """The captions, hook title, jump labels and credit as an ASS file for a frame of `frame` pixels (the
    standing 1080x1920 clip, or 1920x1080 for a landscape copy, v2.8)."""
    fw, fh = frame
    st, br = dict(plan['caption_style']), plan['brand']
    st['size'] = css_to_ass_size(st['size'], st['font_file'])
    white, accent, outline = ass_color(br['text']), ass_color(br['accent']), ass_color(br['outline'])
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {fw}
PlayResY: {fh}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{cap_style(st, white, accent, outline)}
Style: Jump,{st['font']},{css_to_ass_size(JUMP_SIZE, st['font_file'])},&H00FFFFFF,&H00FFFFFF,&H5A000000,&H5A000000,0,0,0,0,100,100,1,0,3,14,0,5,60,60,0,1
{hook_style(plan)}
{credit_style(plan)}
Style: Broll,{st['font']},{css_to_ass_size(BROLL_CREDIT_SIZE, st['font_file'])},&H20FFFFFF,&H20FFFFFF,&H40000000,&H60000000,0,0,0,0,100,100,0,0,1,2,1,8,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def t(sec):
        cs = int(round(sec * 100))
        h, cs = divmod(cs, 360000)
        m, cs = divmod(cs, 6000)
        s, cs = divmod(cs, 100)
        return f'{h}:{m:02d}:{s:02d}.{cs:02d}'
    events = []
    fps = plan['fps']
    caps = plan['captions']
    # each caption shows one frame early, except where that frame is in the other layout: the
    # second part of a caption cut at a layout switch ('cont'), or one starting right at it ('nolead')
    starts = [g['start'] - (0 if g.get('cont') or g.get('nolead') else 1 / fps) for g in caps]
    for k, g in enumerate(caps):
        g0 = starts[k]
        # end where the next group begins, so two groups never share a frame (was a 1-frame overlap)
        g_end = min(g['end'], starts[k + 1]) if k + 1 < len(caps) else g['end']
        parts = []
        if st.get('karaoke'):               # the whole line at once, filling with the accent as it is said
            lead = max(0, int(round((g['words'][0]['s'] - g0) * 100)))
            parts.append(f'{{\\k{lead}}}' if lead else '')
            for i, w in enumerate(g['words']):
                nxt = g['words'][i + 1]['s'] if i + 1 < len(g['words']) else w['e']
                parts.append(f"{{\\kf{max(1, int(round((nxt - w['s']) * 100)))}}}" +
                             w['text'].replace('{', '(').replace('}', ')'))
            fs = f"\\fs{round(st['size'] * g['scale'])}" if g.get('scale') else ''
            events.append(f"Dialogue: 0,{t(g0)},{t(g_end)},Cap,,0,0,0,,"
                          f"{{\\pos({fw // 2},{g.get('y', st['y'])}){fs}}}" + ''.join(
                              x if k < 2 else ' ' + x for k, x in enumerate(parts)))
            continue
        if not st.get('pop', True):         # minimal: the group fades in, key words in the accent colour
            words = [(f'{{\\1c{accent}}}' if w.get('emph') else '') + w['text'].replace('{', '(').replace('}', ')') +
                     (f'{{\\1c{white}}}' if w.get('emph') else '') for w in g['words']]
            fs = f"\\fs{round(st['size'] * g['scale'])}" if g.get('scale') else ''
            events.append(f"Dialogue: 0,{t(g0)},{t(g_end)},Cap,,0,0,0,,"
                          f"{{\\pos({fw // 2},{g.get('y', st['y'])}){fs}\\fad(80,0)}}" + ' '.join(words))
            continue
        for i, w in enumerate(g['words']):
            a = max(0, int((w['s'] - 1 / fps - g0) * 1000))
            nxt = g['words'][i + 1]['s'] if i + 1 < len(g['words']) else None
            b = int(((nxt if nxt is not None else g['end'] + 1) - g0) * 1000)
            col = accent if w.get('emph') else white
            if w['s'] < g['start'] - 0.01:
                # already spoken when this caption part began (a caption continued after a layout
                # switch): shown at once, no pop
                tag = f'{{\\1c{accent}\\t({b},{b + 1},\\1c{col})}}' if b > 0 else f'{{\\1c{col}}}'
            elif a == 0:
                # the first word: visible from the first frame (hiding it for one frame made every
                # caption blink), then the pop
                tag = (f'{{\\fscy60\\1c{accent}\\t(0,110,0.6,\\fscy100)'
                       f'\\t({b},{b + 1},\\1c{col})}}')
            else:
                # hidden until spoken, then pops up (vertical squash -> full + fade), active word in accent colour
                tag = (f'{{\\alpha&HFF&\\fscy60\\1c{accent}'
                       f'\\t({a},{a + 1},\\alpha&H00&)\\t({a},{a + 110},0.6,\\fscy100)'
                       f'\\t({b},{b + 1},\\1c{col})}}')
            parts.append(tag + w['text'].replace('{', '(').replace('}', ')'))
        fs = f"\\fs{round(st['size'] * g['scale'])}" if g.get('scale') else ''   # shrunk to fit the frame
        tilt = f"\\frz{st['tilt']}" if st.get('tilt') else ''
        text = f"{{\\pos({fw // 2},{g.get('y', st['y'])}){fs}{tilt}}}" + ' '.join(parts)
        events.append(f"Dialogue: 0,{t(g0)},{t(g_end)},Cap,,0,0,0,,{text}")
    hk = plan.get('hook')
    if hk:                                   # the hook title: a box in the upper part, pops in, fades out
        text = '\\N'.join(line.replace('{', '(').replace('}', ')') for line in hk['lines'])
        events.append(f"Dialogue: 2,{t(hk['start'])},{t(hk['end'])},Hook,,0,0,0,,"
                      f"{{\\pos({fw // 2},{hk['y']})\\fad(90,260)\\fscx86\\fscy86\\t(0,170,0.5,\\fscx100\\fscy100)}}{text}")
    if (fw, fh) == (W, H):
        jump_y = plan.get('jump_y', jump_y)  # face on top (CK-009): the label goes under the webcam
    for lb in plan.get('labels', []):        # "27 MIN LATER" at a jump across time (optional)
        events.append(f"Dialogue: 1,{t(lb['start'])},{t(lb['end'])},Jump,,0,0,0,,"
                      f"{{\\pos({fw // 2},{jump_y})\\fad(120,250)}}{lb['text']}")
    cr = plan.get('credit')
    for b in plan.get('broll') or []:        # b-roll (v2.14): its source, small, at the top while it shows
        text = b['credit'].replace('\\', '/').replace('{', '(').replace('}', ')')
        by = BROLL_CREDIT_Y_LOW if b.get('fit') and b.get('low') else BROLL_CREDIT_Y
        events.append(f"Dialogue: 3,{t(b['t0'])},{t(b['t1'])},Broll,,0,0,0,,{{\\pos({fw // 2},{by})}}{text}")
    if cr:                                   # "(C) Channel": in its corner, the whole clip (not the outro)
        text = cr['text'].replace('\\', '/').replace('{', '(').replace('}', ')')
        events.append(f"Dialogue: 3,{t(0)},{t(plan['duration'])},Credit,,0,0,0,,"
                      f"{{\\an{cr.get('an', 1)}\\pos({cr['x']},{cr['y']})}}{text}")
    Path(path).write_text(head + '\n'.join(events) + '\n', encoding='utf-8')


# The NVIDIA encoder, when it works, is 3x faster than libx264 at the same picture quality (measured on a
# 42 s clip: SSIM 0.9966 for libx264 -crf 18, 0.9967 at -cq 22 and 0.9960 at -cq 24, with adaptive
# quantisation and B-frames); files are about 1.3x bigger at -cq 23. Without one, libx264 as before.
X264 = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18']
NVENC = ['-c:v', 'h264_nvenc', '-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', '23', '-b:v', '0',
         '-spatial-aq', '1', '-temporal-aq', '1', '-bf', '3', '-b_ref_mode', 'middle']
_ENCODER = {}


def video_encoder(cfg):
    """(ffmpeg arguments, encoder name): settings.json "encoder": auto (NVIDIA if a test encode works) |
    nvenc | x264."""
    want = str(os.environ.get('CLIPKARO_ENCODER') or cfg.get('encoder', 'auto')).lower()
    if want not in _ENCODER:
        ok = False
        if want == 'nvenc' or (want == 'auto' and card.allowed(cfg)):       # "device": "cpu" keeps the card out
            r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=320x240:r=30:d=0.2',
                                '-c:v', 'h264_nvenc', '-f', 'null', '-'], capture_output=True)
            ok = r.returncode == 0
        _ENCODER[want] = (NVENC, 'h264_nvenc') if ok else (X264, 'libx264')
    return _ENCODER[want]


def on_card(encoder):
    return 'h264_nvenc' in encoder


def clip_encoder(cfg, say=print):
    """video_encoder's arguments for one clip: the processor's when the card has no room for it right now."""
    enc = video_encoder(cfg)[0]
    if on_card(enc) and not card.encoder_fits():
        say('   (the graphics card is full: this clip is encoded on the processor)')
        return X264
    return enc


def with_encoder(encoder, encode, say=print):
    """encode(encoder arguments) -> True when it worked. One that fails on the card is done again on the processor."""
    if encode(encoder):
        return True
    if not on_card(encoder):
        return False
    say('   ! the graphics card could not encode this clip: again on the processor')
    return encode(X264)


def load_emojis(marks):
    """The emoji pictures (BGRA, full size) for the frame loop."""
    out = []
    for e in marks:
        img = imread(e['png'], cv2.IMREAD_UNCHANGED)
        if img is not None and img.shape[2] == 4:
            out.append(dict(e, img=cv2.resize(img, (e['size'], e['size']), interpolation=cv2.INTER_AREA)))
    return out


def draw_emojis(frame, emojis, t):
    """Pops each emoji in (0.6 -> 1.0 in 0.15 s) when its word is said, fades it out at the end."""
    out = None
    for e in emojis:
        if not e['t0'] <= t < e['t1']:
            continue
        k = min(1.0, (t - e['t0']) / 0.15)
        scale = 0.6 + 0.4 * (1 - (1 - k) ** 3)
        fade = min(1.0, (e['t1'] - t) / 0.18)
        n = max(8, int(e['size'] * scale))
        img = cv2.resize(e['img'], (n, n), interpolation=cv2.INTER_AREA)
        x0, y0 = int(e['x'] - n / 2), int(e['y'] - n / 2)
        x1, y1 = min(W, x0 + n), min(H, y0 + n)
        if x0 < 0 or y0 < 0 or x1 <= x0 or y1 <= y0:
            continue
        if out is None:
            out = frame.copy()
        sub = img[:y1 - y0, :x1 - x0]
        alpha = (sub[:, :, 3:4].astype(np.float32) / 255.0) * fade
        roi = out[y0:y1, x0:x1].astype(np.float32)
        out[y0:y1, x0:x1] = (roi * (1 - alpha) + sub[:, :, :3].astype(np.float32) * alpha).astype(np.uint8)
    return frame if out is None else out


def finish_args(plan, vf):
    """(extra inputs, picture arguments) for the encoder: input 0's picture through vf (the captions and the
    credit), plus your logo and outro when there are any (brandkit). Without them, as before."""
    kit = {'logo': plan.get('logo'), 'outro': plan.get('outro')}
    if not (kit['logo'] or kit['outro']):
        return [], ['-vf', vf, '-map', '0:v']
    extra, li, oi = brandkit.inputs(kit)
    graph = brandkit.video_graph(vf, plan['fps'], kit['logo'], kit['outro'], li, oi)
    return extra, ['-filter_complex', graph, '-map', '[v]']


def render_python(clip_mp4, plan, audio, out_mp4, workdir):
    need('ffmpeg')
    if not with_encoder(plan.get('encoder') or video_encoder(settings())[0],
                        lambda enc: _render_python(clip_mp4, plan, audio, out_mp4, workdir, enc)):
        die('python engine: ffmpeg encode failed')


def _render_python(clip_mp4, plan, audio, out_mp4, workdir, encoder):
    """The frame loop, once. -> True when the encoder finished the clip."""
    ass = workdir / ass_name(out_mp4.stem)
    write_ass(plan, ass)
    fonts_rel = os.path.relpath(FONTS, workdir).replace('\\', '/')
    vf = f"ass={ass.name}:fontsdir={fonts_rel}" if plan['captions'] or plan.get('labels') or plan.get('credit') \
        else 'null'
    dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(clip_mp4), '-f', 'rawvideo', '-pix_fmt', 'bgr24',
                            '-r', str(plan['fps']), '-s', f'{W}x{H}', '-'], stdout=subprocess.PIPE)
    tmp = out_mp4.with_suffix('.part.mp4')
    extra, video = finish_args(plan, vf)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}',
                            '-r', str(plan['fps']), '-i', '-', '-i', str(audio), *extra, *video,
                            '-map', '1:a', *encoder,
                            '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-shortest',
                            '-movflags', '+faststart', str(tmp.resolve())],
                           stdin=subprocess.PIPE, cwd=workdir)
    cam = plan['cam']
    size = W * H * 3
    emojis = load_emojis(plan.get('emoji', []))
    brolls = list(plan.get('broll') or [])           # v2.14: frames of the picked b-roll replace the clip's
    bgen, bpiece = None, None
    prev = None
    f = 0
    painter = None
    if plan.get('decor'):                            # CK-010: a meme, a large face, a freeze, grey, a joke card
        from . import decor as decorlib
        painter = decorlib.Painter(plan['decor'], plan['fps'])
    # frames where the camera cuts (and their neighbours): never blend two different shots
    cuts = {k['f'] + d for k in plan.get('camera_keys', []) if k.get('ease') == 'cut' and k['f'] > 0 for d in (-1, 0, 1)}
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        frame = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        s, x, y = cam[min(f, len(cam) - 1)]
        if abs(s - 1) > 1e-4:
            M = np.float32([[s, 0, x - x * s], [0, s, y - y * s]])
            out = cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        else:
            out = frame
        # light motion blur only while the camera is moving fast (snap zooms)
        if prev is not None and f > 0 and f not in cuts:
            vel = abs(s - cam[min(f - 1, len(cam) - 1)][0])
            if 0.012 < vel < 0.08:
                out = cv2.addWeighted(out, 0.7, prev, 0.3, 0)
        prev = out
        tnow = f / plan['fps']
        if bpiece and tnow >= bpiece['t1']:
            bgen, bpiece = None, None
        if bpiece is None and brolls and brolls[0]['t0'] <= tnow < brolls[0]['t1']:
            from . import broll as brolllib
            bpiece = brolls.pop(0)
            bgen = brolllib.frames(bpiece, plan['fps'], (W, H))
        if bgen is not None:
            bf = next(bgen, None)
            if bf is not None:
                out = bf
        thing = painter.at(f) if painter else None
        if emojis and not (thing and thing['kind'] in decorlib.COVERS):
            out = draw_emojis(out, emojis, f / plan['fps'])
        if painter:
            out = painter.draw(out, f)
        try:
            enc.stdin.write(out.tobytes())
        except OSError:                          # the encoder stopped in the middle
            break
        f += 1
    try:
        enc.stdin.close()
    except OSError:
        pass
    dec.stdout.close()
    dec.wait()
    if enc.wait() != 0:
        tmp.unlink(missing_ok=True)
        return False
    tmp.replace(out_mp4)
    return True


# ---------------- remotion engine ----------------

REMOTION = ROOT / 'remotion'


def render_remotion(clip_mp4, plan, audio, out_mp4, workdir):
    npx = shutil.which('npx')
    if not npx:
        die('Node.js is needed for --engine remotion. Install Node, then: python install.py --remotion')
    if not (REMOTION / 'node_modules').exists():
        die('Remotion is not installed yet. Run: python install.py --remotion')
    pub = REMOTION / 'public'
    pub.mkdir(exist_ok=True)
    tag = f'clip-{os.getpid()}-{out_mp4.stem[:20]}.mp4'
    shutil.copy2(clip_mp4, pub / tag)
    font_pub = pub / 'fonts'
    font_pub.mkdir(exist_ok=True)
    for ff in {plan['caption_style']['font_file'], (plan.get('hook') or {}).get('font_file')} - {None}:
        if not (font_pub / ff).exists():
            shutil.copy2(FONTS / ff, font_pub / ff)
    props = dict(plan, src=tag)
    props_file = workdir / f'{out_mp4.stem}.props.json'
    save_json(props_file, props)
    silent = workdir / f'{out_mp4.stem}.remotion.mp4'
    cmd = [npx, 'remotion', 'render', 'src/index.ts', 'Clip', str(silent.resolve()),
           f'--props={props_file.resolve()}', '--muted', '--codec=h264', '--crf=18',
           '--concurrency=50%', '--log=error']
    r = subprocess.run(cmd, cwd=REMOTION, shell=(os.name == 'nt'))
    (pub / tag).unlink(missing_ok=True)
    if r.returncode != 0 or not silent.exists():
        die('remotion render failed (see output above)')
    if plan.get('credit') or plan.get('logo') or plan.get('outro'):
        # your brand on top (Remotion draws the captions; the credit, logo and outro are added here)
        ass = workdir / ass_name(out_mp4.stem, '.credit')
        write_ass(dict(plan, captions=[], labels=[], hook=None), ass)
        fonts_rel = os.path.relpath(FONTS, workdir).replace('\\', '/')
        vf = f"ass={ass.name}:fontsdir={fonts_rel}" if plan.get('credit') else 'null'
        extra, video = finish_args(plan, vf)

        def encode(enc):
            return subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(silent.resolve()), '-i',
                                   str(Path(audio).resolve()), *extra, *video, '-map', '1:a', *enc, '-pix_fmt', 'yuv420p',
                                   '-c:a', 'copy', '-shortest', '-movflags', '+faststart',
                                   str(Path(out_mp4).resolve())], cwd=workdir).returncode == 0
        if not with_encoder(plan.get('encoder') or video_encoder(settings())[0], encode):
            die('remotion engine: adding the credit / logo / outro failed')
    else:
        ffmpeg('-i', silent, '-i', audio, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'copy', '-shortest',
               '-movflags', '+faststart', out_mp4)
    silent.unlink(missing_ok=True)


# ---------------- main ----------------

def add_kits(jobs, a, cfg, project, pdir, work):
    """Each job gets its 'kit' (credit, logo, outro): from this run's options, else what the clip or the video
    was last edited with (kit.json, v2.16), else the settings. BrandError for a brand that can't be used.
    What this run said is saved, so editing a clip again (the review Studio) keeps the brand and a "no logo".
    The sound cleaner (CK-004) is kept the same way: job['sound'] and job['keep_db'] (soundclean.prepare)."""
    said = {k: v for k, v in (('brand', a.brand), ('credit', a.credit), ('logo', a.logo), ('outro', a.outro),
                              ('sound', getattr(a, 'sound', None)), ('sound_keep_db', getattr(a, 'keep_db', None)))
            if v is not None}
    if 'brand' in said and brandkit.brand_key(said['brand']) in brandkit.NO_BRAND:
        said['brand'] = None
    saved = brandkit.load_choices(pdir)
    kits, kept = {}, set()
    for job in jobs:
        c = {k: brandkit.choice(saved, job['id'], k, said) for k in brandkit.CHOICES}
        kept |= {k for k in ('credit', 'logo', 'outro') if c[k] is False and k not in said}
        key = (c['brand'], c['credit'], cfg.get('logo', True) if c['logo'] is None else c['logo'],
               cfg.get('outro', True) if c['outro'] is None else c['outro'])
        if key not in kits:
            kit, notes = brandkit.resolve(
                project, work, key[1], key[2], key[3], brand=key[0],
                source_credit=cfg.get('source_credit', True),
                logo_corner=a.logo_corner or cfg.get('logo_corner', brandkit.LOGO_CORNER),
                credit_corner=a.credit_corner or cfg.get('credit_corner', brandkit.CREDIT_CORNER),
                logo_background=cfg.get('logo_background', 'remove'),
                logo_shape=cfg.get('logo_shape', 'circle'))
            kits[key] = {'kit': kit, 'notes': notes, 'ids': []}
        kits[key]['ids'].append(job['id'])
        job['kit'] = kits[key]['kit']
        job['sound'] = soundclean.choice(cfg.get('sound_cleanup', 'off') if c['sound'] is None else c['sound'])
        job['keep_db'] = soundclean.keep_db(cfg.get('sound_cleanup_keep_db', soundclean.KEEP_DB)
                                            if c['sound_keep_db'] is None else c['sound_keep_db'])
        job['sound_saved'] = 'sound' not in said and c['sound'] is not None
    for k in kits.values():
        for m in k['notes']:
            print('   ' + m)
        line = brandkit.summary(k['kit'])
        if line:
            print(line + (f" (clips {', '.join(map(str, k['ids']))})" if len(kits) > 1 else ''))
    if kept:
        print('   (as this video was last edited: ' + ', '.join(f'no {k}' for k in sorted(kept)) + '; '
              + ' / '.join(f'--{k}' for k in sorted(kept)) + ' brings it back)')
    brandkit.remember(pdir, said, [j['id'] for j in jobs] if a.clips else None)

def clean_sound(jobs, work):
    """The sound cleaner's line and work (CK-004): every clip that asks for one gets job['voice']."""
    asked = [j for j in jobs if j.get('sound', soundclean.OFF) != soundclean.OFF]
    if not asked:
        return
    for how in (soundclean.VOICE, soundclean.NOISE):
        group = [j for j in asked if j['sound'] == how]
        if not group:
            continue
        keep = {j['keep_db'] for j in group}
        under = ('the cleaned voice alone' if keep == {None} else
                 f"the clip's own sound {next(iter(keep)):g} dB under it" if len(keep) == 1 else
                 "the clip's own sound under it")
        ids = '' if len(group) == len(jobs) else f" (clips {', '.join(str(j['id']) for j in group)})"
        saved = ('; saved with this video, --no-sound-cleanup turns it off' if all(j.get('sound_saved') for j in group)
                 else '')
        print(f'-> sound: {soundclean.NAMES[how]}, {under}{ids}{saved}', flush=True)
    soundclean.prepare(jobs, work)


def _video_of(pdir, project):
    """The source video if it is on disk (a large face is cut from it), else None."""
    from .kind import _video_file
    return _video_file(pdir, project)


def edit_one(job):
    """Edit one clip (run in a worker process when two clips render at once). -> (out file, messages)."""
    a, opts, cfg, brand = job['a'], job['opts'], job['cfg'], job['brand']
    pdir, out_dir, work, clips_dir = job['pdir'], job['out_dir'], job['work'], job['clips_dir']
    project = load_json(pdir / 'project.json')
    meta = load_json(job['meta'])
    msgs = []
    say = msgs.append
    clip_mp4 = clips_dir / meta['file']
    out = out_dir / meta['file']
    t0 = time.time()
    say(f"-> editing clip {meta['id']}: {meta['title']} ({a.engine} engine)")
    meta = romanize.for_captions(pdir, project, meta, cfg)
    picked = next((c for c in (load_json(pdir / 'clips.json', {}) or {}).get('clips', [])
                   if int(c.get('id', 0)) == meta['id']), {})
    meta['clarify'] = picked.get('clarify', [])
    stars_on = starlib.on(cfg) if a.stars is None else a.stars
    meta.update(star_words=stars_on, stars=picked.get('stars', []))
    _, missing = planlib.add_clarify(meta["words"], meta["clarify"])
    for m in missing:
        say(f'   ! clarify: "{m}" is not said in this clip (check the words, as in the transcript)')
    clip_opts = dict(opts, caption_y=a.caption_y or meta.get('caption_y') or 1270,
                     caption_y_fixed=a.caption_y is not None)
    safe = cfg.get('safe_zones', True) if a.safe_zones is None else a.safe_zones
    hook_on = cfg.get('hook_title', False) if a.hook_title is None else a.hook_title
    clip_opts['moods'] = mood_marks(picked.get('sfx'), meta)
    clip_opts['whoosh'] = picked.get('whooshes', True) is not False      # the review studio's switch (v2.10)
    emoji_on = cfg.get('emoji', True) if a.emoji is None else a.emoji
    clip_opts['emoji'] = emoji_times(picked.get('emoji'), meta) if emoji_on else None
    hook_text = picked.get('hook_text') or picked.get('title')
    if stars_on:
        hook_text = starlib.star_text(hook_text, starlib.marks(meta['stars']))
    clip_opts.update(safe=safe, hook=hook_on and opts['captions'], hook_text=hook_text)
    if safe or clip_opts['hook']:
        clip_opts['faces'] = layoutlib.face_boxes(clip_mp4, meta.get('shots', []))
    if meta.get('layout') == 'facecam':
        clip_opts['zoom'] = False      # zooming would push the cam / gameplay split around
    plan = planlib.build(meta, brand, clip_opts)
    if picked.get('broll') and a.engine == 'python':        # b-roll picked in the review of broll/*.jpg (v2.14)
        from . import broll as brolllib
        plan['broll'] = brolllib.pieces(picked, meta, brolllib.load_found(pdir, meta['id']))
        for b in plan['broll']:
            say(f"   b-roll {b['t0']:.1f}-{b['t1']:.1f}s: {b['credit']}")
    elif any(str(m.get('pick') or 'none') != 'none' for m in picked.get('broll') or []):
        say('   ! b-roll left out: it needs the python engine (not --engine remotion)')
    for m in plan.get('emoji_missing', []):
        say(f'   ! emoji left out: "{m}" (a word not said in this clip, or no free spot)')
    for e in plan.get('emoji', []):
        e['png'] = str(emojilib.png(e['char']) or '')
        if not e['png']:
            say(f"   ! emoji {e['char']}: its picture couldn't be downloaded (offline?), left out")
    plan['emoji'] = [e for e in plan.get('emoji', []) if e['png']]
    if a.engine == 'remotion' and (plan['emoji'] or plan['caption_style'].get('look') != 'classic'):
        say('   (the Remotion engine draws the classic caption look and no emojis: use the python engine for those)')
    if any(has_devanagari(w['text']) for g in plan['captions'] for w in g['words']):
        say(f"   captions include Devanagari -> font {plan['caption_style']['font']}")
    if picked.get('decor') and getattr(a, 'decor', True):      # CK-010: gameplay and entertainment only
        if a.engine != 'python':
            say('   ! decor left out: it needs the python engine (not --engine remotion)')
        else:
            from . import decor as decorlib
            things, cues = decorlib.plan(project, picked, meta, clip_times, cfg,
                                         _video_of(pdir, project), say, pdir.name, plan['captions'],
                                         plan['caption_style']['y'])
            if things:
                plan['decor'] = things
                plan['sfx'] = plan['sfx'] + cues
    kit = job.get('kit') or {}
    plan.update(credit=kit.get('credit'), logo=kit.get('logo'), outro=kit.get('outro'))
    save_json(plan_file(pdir, meta['name'], out_dir), {k: v for k, v in plan.items() if k != 'cam'})
    plan['encoder'] = clip_encoder(cfg, say)
    audio = work / f"{meta['name']}.mix.m4a"
    track = None
    music_on = cfg.get('music', False) if a.music is None else a.music
    if music_on and picked.get('music') and opts['sfx'] != 'none':
        track = musiclib.pick(picked['music'], meta['name'])
        if not track:
            say(f"   ! music \"{picked['music']}\": no tracks in music/{picked['music']}/ (`python run.py music`)")
    encode_audio(clip_mp4, plan['sfx'], audio, plan['duration'], track, tail=(plan['outro'] or {}).get('audio'),
                 voice=job.get('voice'), keep_db=job.get('keep_db'))
    (render_remotion if a.engine == 'remotion' else render_python)(clip_mp4, plan, audio, out, work)
    if plan['captions']:
        write_srt(plan, out.with_suffix('.srt'))
    audio.unlink(missing_ok=True)
    sfx = ', '.join(f"{c['role']}@{c['at'] + 0:.1f}s" for c in plan['sfx']) or 'none'
    moved = len({g['y'] for g in plan['captions'] if g.get('y') not in (None, H // 2)})
    extra = (f"  hook: \"{' / '.join(plan['hook']['lines'])}\" at y={plan['hook']['y']}" if plan.get('hook') else '') + \
            (f"  captions moved off a face in {moved} place(s)" if moved and safe else '')
    if track:
        extra += f'  music: {track.parent.name}/{track.name}'
    say(f"   ok {out.name}  zooms:{len(plan['transitions'])}  captions:{len(plan['captions'])}  "
          f"sfx: {sfx}  ({time.time() - t0:.0f}s){extra}")
    return out, msgs


def plan_file(pdir, name, out_dir):
    """Where a clip's edit plan is saved. A render into another folder (--out) gets its own file: the standing
    plan belongs to the clip in edited/, and post, qa, the studio and landscape read it from there."""
    own = '' if Path(out_dir).resolve() == (Path(pdir) / 'edited').resolve() else '.other'
    return Path(pdir) / '.work' / f'{name}{own}.plan.json'


def workers(cfg, n_clips, engine):
    """How many clips render at once: 2 with 4+ CPU cores and 4+ GB of free memory (each render holds
    about 1 GB), else 1. settings.json "render_workers" can fix it."""
    want = cfg.get('render_workers', 'auto')
    if isinstance(want, int) and want > 0:
        return min(want, n_clips)
    if engine != 'python' or n_clips < 2 or (os.cpu_count() or 1) < 4:
        return 1
    free_gb = 0.0
    try:
        with open('/proc/meminfo') as f:
            free_gb = next(int(l.split()[1]) for l in f if l.startswith('MemAvailable')) / 1e6
    except (OSError, StopIteration):
        try:
            import psutil
            free_gb = psutil.virtual_memory().available / 1e9
        except Exception:
            return 1
    return 2 if free_gb >= 4 else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project')
    ap.add_argument('--clips', default=None)
    ap.add_argument('--engine', default='python', choices=['python', 'remotion'])
    ap.add_argument('--no-zoom', action='store_true')
    ap.add_argument('--no-captions', action='store_true')
    ap.add_argument('--sfx', default='auto', choices=['auto', 'light', 'none'])
    ap.add_argument('--no-upper', action='store_true', help='sentence case captions instead of UPPERCASE')
    ap.add_argument('--caption-y', type=int, default=None,
                    help='caption centre line in px (0-1920); default 1270, or the seam in the facecam layout')
    ap.add_argument('--size', type=int, default=None, help='caption font size in px (default: the look\'s own)')
    ap.add_argument('--look', default=None, choices=sorted(planlib.LOOKS),
                    help='caption look (default: settings.json "caption_look", classic)')
    ap.add_argument('--out', default=None, help='output folder (default <project>/edited)')
    ap.add_argument('--no-decor', dest='decor', action='store_false',
                    help='leave out what clips.json "decor" adds (gaming and entertainment clips): plain clips')
    ap.add_argument('--emoji', action=argparse.BooleanOptionalAction, default=None,
                    help='emojis on the words clips.json names (default: settings.json "emoji", on)')
    ap.add_argument('--stars', action=argparse.BooleanOptionalAction, default=None,
                    help='abusive and taboo words written with stars in the captions, "F******" (default: '
                         'settings.json "star_words", on; the sound is never bleeped). --no-stars: every word in full')
    ap.add_argument('--encoder', default=None, choices=['auto', 'nvenc', 'x264'],
                    help='video encoder (default: settings.json "encoder", auto: the NVIDIA one if it works)')
    ap.add_argument('--workers', type=int, default=None, help='clips edited at once (default: auto)')
    ap.add_argument('--music', action=argparse.BooleanOptionalAction, default=None,
                    help='background music where clips.json names a mood (default: settings.json "music", off: on hold)')
    ap.add_argument('--hook-title', action=argparse.BooleanOptionalAction, default=None,
                    help='the hook title for the first seconds (default: settings.json "hook_title", off; "hook title")')
    ap.add_argument('--safe-zones', action=argparse.BooleanOptionalAction, default=None,
                    help='captions clear of faces and the apps\' buttons (default: settings.json "safe_zones", on)')
    ap.add_argument('--jump-label', action=argparse.BooleanOptionalAction, default=None,
                    help='a small "27 MIN LATER" label where a joined clip jumps in time '
                         '(default: "jump_label" in settings.json, else off)')
    ap.add_argument('--credit', action=argparse.BooleanOptionalAction, default=None,
                    help='"(C) Channel name" bottom left on clips from a YouTube link '
                         '(default: settings.json "source_credit", on; "no credit")')
    ap.add_argument('--logo', action=argparse.BooleanOptionalAction, default=None,
                    help='your logo (brand/logo.png) bottom right (default: settings.json "logo", on when the file is there)')
    ap.add_argument('--outro', action=argparse.BooleanOptionalAction, default=None,
                    help='your outro (brand/outro.mp4, 3-5 s) after every clip (default: settings.json "outro", on '
                         'when the file is there)')
    ap.add_argument('--brand', default=None, metavar='NAME',
                    help='one of your brands (a folder in brand/ with its own logo.png, outro.mp4 and credit.txt): '
                         'its logo and outro, and its credit text in place of "(C) Channel". The video remembers '
                         'it; "none" takes it off again. See them: python run.py brands')
    ap.add_argument('--logo-corner', default=None, choices=brandkit.CORNERS,
                    help='where the logo goes (default: settings.json "logo_corner", bottom-right)')
    ap.add_argument('--credit-corner', default=None, choices=brandkit.CORNERS,
                    help='where the credit goes (default: settings.json "credit_corner", bottom-left)')
    sound = ap.add_mutually_exclusive_group()
    sound.add_argument('--voice-cleaning', dest='sound', action='store_const', const=soundclean.VOICE,
                       help='"voice cleaning": Sidon rebuilds the voice clean and clear, also a far or "robotic" '
                            'one (a laptop mic); about 1 min a clip, 2+ GB of memory; downloads 493 MB the first time')
    sound.add_argument('--noise-removal', dest='sound', action='store_const', const=soundclean.NOISE,
                       help='"noise removal": DPDFNet takes the noise and the game sound down, the voice stays as '
                            'recorded; about 20 s a clip; downloads 15 MB the first time')
    sound.add_argument('--no-sound-cleanup', dest='sound', action='store_const', const=soundclean.OFF,
                       help='the clips\' own sound, as recorded (the default: settings.json "sound_cleanup", off)')
    ap.set_defaults(sound=None)
    ap.add_argument('--keep-db', default=None, metavar='DB|off',
                    help='with a cleaner: the clip\'s own sound stays under the cleaned voice, this many dB '
                         'quieter (default: settings.json "sound_cleanup_keep_db", 12); off: the cleaned voice alone')
    a = ap.parse_args()
    if a.keep_db is not None:
        if a.keep_db.strip().lower() == 'off':
            a.keep_db = 'off'
        else:
            try:
                a.keep_db = abs(float(a.keep_db))
            except ValueError:
                die(f'--keep-db {a.keep_db}: a number of dB (12) or off')

    pdir = project_dir(a.project)
    clips_dir = pdir / 'clips'
    if a.encoder:
        os.environ['CLIPKARO_ENCODER'] = a.encoder
    metas = sorted(clips_dir.glob('*.json'))
    if not metas:
        die('no cut clips yet. Run: python run.py cut ' + pdir.name)
    want = {int(x) for x in a.clips.split(',')} if a.clips else None
    out_dir = Path(a.out) if a.out else pdir / 'edited'
    out_dir.mkdir(parents=True, exist_ok=True)
    work = pdir / '.work'
    work.mkdir(exist_ok=True)

    from .cut import ensure_video
    project = load_json(pdir / 'project.json')
    cfg = settings()
    # the colours are saved in brand.json after the first edit: no need for the video (it may be deleted)
    brand = load_json(pdir / 'brand.json') or brandlib.resolve(pdir, ensure_video(pdir, project))
    print(f"-> brand colours: accent {brand['accent']} ({brand['source']})")
    if romanize.wants_roman(project, cfg):
        print('-> captions: Roman Hinglish (romanize.json)')
    opts = {'zoom': not a.no_zoom, 'captions': not a.no_captions, 'sfx': a.sfx,
            'uppercase': not a.no_upper, 'caption_y': a.caption_y, 'size': a.size,
            'look': a.look or cfg.get('caption_look', 'classic'),
            'jump_label': a.jump_label if a.jump_label is not None else bool(cfg.get('jump_label', False)),
            'sound_onset': 'peak' if str(cfg.get('sound_onset', 'moment')).lower() == 'peak' else 'moment'}
    jobs = []
    for mpath in metas:
        meta = load_json(mpath)
        if want and meta['id'] not in want:
            continue
        if any(w.get('quick') for w in meta.get('words') or []):
            die(f"clip {meta['id']} was cut with words from the quick listen of basic mode, and no caption is made "
                f"from those. First:  python run.py hear-clips {pdir.name} --clips {meta['id']}   then cut it again")
        jobs.append({'a': a, 'opts': opts, 'cfg': cfg, 'brand': brand, 'pdir': pdir, 'out_dir': out_dir,
                     'work': work, 'clips_dir': clips_dir, 'meta': mpath, 'id': meta['id']})
    try:
        add_kits(jobs, a, cfg, project, pdir, work)     # before anything is rendered: a brand that can't be used stops here
    except brandkit.BrandError as e:
        die(f'{e}. Nothing was rendered.')
    clean_sound(jobs, work)               # one clip at a time, before the renders (Sidon needs the memory)
    n = min(a.workers, len(jobs)) if a.workers else workers(cfg, len(jobs), a.engine)
    enc = 'the NVIDIA encoder' if video_encoder(cfg)[1] == 'h264_nvenc' else 'the processor (libx264)'
    print(f"-> {len(jobs)} clip(s), {n} at a time, encoded on {enc}")
    done = []
    if n > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=n) as pool:
            for out, msgs in pool.map(edit_one, jobs):
                print('\n'.join(msgs), flush=True)
                done.append(out)
    else:
        for job in jobs:
            out, msgs = edit_one(job)
            print('\n'.join(msgs), flush=True)
            done.append(out)
    print(f'\nDONE: {len(done)} edited clip(s) in {out_dir}')


if __name__ == '__main__':
    main()
