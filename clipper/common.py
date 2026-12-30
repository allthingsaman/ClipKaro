"""Shared helpers: paths, json, settings, text helpers (incl. Hindi), ffmpeg/ffprobe wrappers."""
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'output'
ASSETS = ROOT / 'assets'
FPS = 30          # default / maximum output frame rate
W, H = 1080, 1920
JUMP_FLASH = 20.0  # a join that skips more than this many seconds of the video is shown (flash, whoosh)

# settings.json at the repo root holds the user's defaults (all optional)
DEFAULT_SETTINGS = {
    'language': 'auto',            # auto | hinglish | en | hi | any whisper language code
    'basic_listening': 'fast',     # basic (quick) mode, long Hindi / Hinglish: fast | careful (CK-011)
    'model': 'auto',               # auto | large-v3-turbo | large-v3 | medium | small | ...
    'device': 'auto',              # auto (NVIDIA GPU if usable, else CPU) | cuda | cpu
    'hinglish_captions': 'roman',  # roman ("aaj hum baat karenge") | devanagari ("आज हम बात करेंगे")
    'layout': 'auto',              # auto (facecam layout when a webcam overlay is found) | facecam | crop
    'facecam': None,               # optional fixed cam box: {"x","y","w","h" (fractions), "shape": "circle"|"rect"}
    'facecam_order': 'face_top',   # face_top: webcam on top, game below (CK-009) | game_top: game on top, as before.
                                   # A video keeps the order it was first cut with (project.json); `cut --order` changes it
    'facecam_margins': {'left': 50, 'right': 50, 'top': 50, 'bottom': 30},   # free space (px of the 1080x1920
                                   # clip) around the cam in its panel; it grows until one side reaches it (the
                                   # owner's choice, 2026-11-21); {"left": 60, "right": 60, "top": 90, "bottom": 30}
                                   # is the layout before
    'jump_label': False,           # true: a small "27 MIN LATER" label where a joined clip jumps in time
    'hook_first': 'auto',          # auto: a clip may open on its hook when the hook was said later than its setup
                                   # (hookfirst.py, v2.18; the owner's choice, 2026-12-10); off: only the cold
                                   # open of before (one line of about 5 s moved to the front, played once)
    'short_hook': 'twice',         # twice: a hook of 5 s or less plays at the front and again in its own place;
                                   # once: only at the front (the cold open of before). Longer hooks: the critic
                                   # compares once, twice and the normal order
    'hook_jump_cue': 'always',     # always: the jump back after a hook gets the short flash and whoosh; long_jumps:
                                   # only jumps of more than 20 s get them, as before
    'deep_clips': 'ask',           # ask (videos over 21 min: ask once) | always | never
    'max_clips': 20,               # the most clips the default count gives (a number the user asks for wins)
    'careful_listening': True,     # Hindi / Hinglish gameplay and streams on an NVIDIA card: a second hearing for the
                                   # readers, two more hearings of every clip and a word check (hearing.py, v2.7)
    'unsure_words': 'hide',        # careful listening: words the hearings can't settle get no caption; ask: listed in
                                   # word-check.json for you to correct by ear
    'watch_gameplay': True,        # gameplay and streams: frame sheets for the readers, close-ups where they point, and
                                   # clips that start at what happens on screen (watch.py, v2.7); false: off
    'event_lead_in': True,         # frame sheets: a clip that starts on a reaction starts at its event instead
    'sound_onset': 'moment',       # a mood sound starts on its moment, never more than 0.1 s before it (plan.sfx_cues,
                                   # v2.7); peak: its loudest point on the moment, as before (slow sounds start early)
    'private_details': 'hide',     # an email or phone number said out loud: left out of the part files and cut out of
                                   # every clip (private.py, v2.7); keep: treated like any other words
    'overlap_clips': 'streams',    # streams: on gameplay and streams clips may share seconds when they clearly differ
                                   # (a short and a long cut, a joined clip), never near-copies, at most 3 per moment
                                   # (overlap_problem); elsewhere one clip per moment (the owner's choice, 2026-11-20);
                                   # allow: everywhere; avoid: nowhere, as before v2.7
    'bold_clips': 'boost',         # boost: bold, honest takes (an unpopular opinion, a roast, a rant, gaali said
                                   # with feeling) count extra when picking and judging (the owner's choice,
                                   # 2026-11-19); neutral: judged like any other moment, as before. Nothing is
                                   # ever censored in either mode (bold_mode, bold_note)
    'joined_note': False,          # a clip joined from far-apart moments (deep clips): its posting texts say nothing
                                   # about it (the owner, 2026-11-21: "information for us, not viewers"); the moments
                                   # stay in clips.json. true: "From 2 moments of the full video: ..." first and
                                   # "(2 moments joined)" in the YouTube title, as before (post.py strips them)
    'star_words': True,            # abusive and taboo words written with stars in captions and posting texts
                                   # ("F******"); the sound is never bleeped (stars.py); false: every word in full
    'hook_title': False,           # true: a 3-6 word title on screen for the first 2-3 seconds (clips.json hook_text);
                                   # off unless asked ("hook title"): the owner didn't want it on every clip
    'safe_zones': True,            # captions clear of faces and of the apps' buttons (narrower lines)
    'jump_cuts': True,             # cut long pauses (0.55 s+) and filler sounds out of every clip (the owner's
                                   # choice, 2026-11-14); false only as the way back to v1.1
    'action_pauses': 'smart',      # gameplay and streams: a pause where the picture changes a lot AND something
                                   # happened (a game sound burst, a reaction right after) is not cut (v2.8);
                                   # "keep": the picture alone, as in v2.7.1; "cut": by the sound alone, as in v2.7
    'caption_look': 'classic',     # classic | box | karaoke | minimal | bold | comic
    'emoji': True,                 # emojis on the strong words Claude marks (clips.json emoji)
    'music': False,                # background music where a clip names a mood (your own tracks): on hold
                                   # since 2026-11-14 (it doesn't suit podcasts); true turns it back on
    'hinglish_model': 'auto',      # Hindi / Hinglish speech model: auto (the Hinglish model on an NVIDIA card,
                                   # large-v3-turbo otherwise), or a model name; "large-v3-turbo": as in v2.2
    'game_voice_captions': False,  # gameplay: captions for game characters too (the game shows its own subtitles,
                                   # so they are off since v2.3); true: as before
    'game_subtitles': True,        # English gameplay: lines the game's own subtitles show on screen are game lines
                                   # (a text reader, v2.8); false: not read, every line keeps its captions
    'resolve_copies': 'auto',      # "export to resolve": edit copies (DNxHR) for the free Resolve on Linux only;
                                   # "yes" / "no" always / never
    'game_over_screens': True,     # gameplay: WASTED / FAILED / BUSTED screens read from the picture, as lines in the
                                   # transcript, and kept whole in clips (v2.9); false: not read
    'follow_moving': True,         # a person who walks across a still camera's picture: the crop follows them
                                   # (v2.15); false: one fixed crop per shot, as before
    'silent_reactions': True,      # podcasts: a listener's strong laugh or shock without a sound is a hint for picking
                                   # and shows both people at cut (v2.12); false: not read
    'pexels_key': None,            # b-roll (v2.14, only when asked): your free Pexels key for stock video clips
    'pixabay_key': None,           # ... or your free Pixabay key (pictures from Wikimedia Commons need no key)
    'learn_from_views': True,      # the critic's weights learned from your posted clips' real views (run.py learn,
                                   # v2.11); false: the fixed weights (hook 3, payoff 3, emotion 2, share 2, quote 1)
    'hints': True,                 # notes next to the words Claude reads: [voice raised], [explosion], (other voice) ...
                                   # (run.py hints); false: the plain transcript, as in v1.1
    'source_credit': True,         # "(C) Channel name" in the bottom-left corner of clips from a YouTube link
                                   # (never your own files); false: no credit (as before v2.4)
    'logo': True,                  # your logo (brand/logo.png) in the bottom-right corner, when the file is there
    'outro': True,                 # your outro (brand/outro.mp4, ideally 3-5 s) after every clip, when it's there
    'logo_corner': 'bottom-right', # where the logo goes: top-left | top-right | bottom-left | bottom-right
    'credit_corner': 'bottom-left',# where the credit goes: the same four (right in the corner, no gap)
    'logo_background': 'remove',   # remove: a plain background around the logo (a black or white square) is
                                   # made see-through by itself; keep: the logo exactly as it is
    'logo_shape': 'circle',        # circle: a logo that is a picture with its own background (it reaches all four
                                   # corners: a square avatar, a photo) is made round, a wide one a pill (v2.17);
                                   # a logo with a shape of its own (see-through corners) stays as it is;
                                   # square: every logo as it is, as before
    'decorate': 'auto',            # decorated clips (CK-010): 'auto': gameplay and entertainment videos get a meme, the
                                   # face large, a frozen or grey moment where one needs it (standard and deep mode;
                                   # basic only when asked; never live clipping); 'off': plain clips
    'meme_library': '',            # decorated gaming clips (CK-010): the folder of EditKaro's meme library, read only;
                                   # '': EditKaro's own place when it is there. Your own: memes/<feeling>/
    'live_brand': None,            # live clipping: the brand (a folder in brand/) whose logo, outro and credit go
                                   # on live clips (v2.16); None: the files right in brand/, as before
    'live_folder': None,           # live clipping: the folder OBS records into (pieces of 10 minutes);
                                   # settings.json ships a "<...>" placeholder: Claude asks and fills it in
    'twitch_channel': None,        # live clipping: your Twitch channel (chat and viewer clips as hints); placeholder too
    'twitch_delay': 10,            # seconds the Twitch audience is behind you (their reactions come later)
    'live_post': 'now',            # live clipping: now (post everywhere at once) | dry (a test stream: post nothing)
    'live_vram_mb': 2800,          # live: write down the words on the graphics card only with this much free memory
    'card_wait_min': 15,           # a busy graphics card: the long steps (the words, careful listening) wait up to this
                                   # many minutes for it before they use the processor (CK-008); 0: never wait
    'encoder': 'auto',             # every video (cut, compilations, edit): auto (the graphics card's encoder, of any
                                   # make, if it works, else the processor) | x264 (the processor) | one make's: nvenc
                                   # (NVIDIA), amf (AMD), qsv (Intel), videotoolbox (Mac), vaapi (AMD, Intel on Linux)
    'webcam_blur': 'fast',         # the blurred background behind the webcam: fast (blurred small and enlarged) |
                                   # full (blurred at full size, as before CK-008: much slower)
    'render_workers': 'auto',      # clips cut or edited at once: auto (2 with 4+ cores and 4+ GB free; cut: only when
                                   # an NVIDIA or AMD chip encodes) | 1 | 2 ...
    'high_fps': False,             # true: 50/60 fps videos give 50/60 fps clips (smoother, about 2x the edit time)
    'cam_zoom': 'auto',            # auto: a quick check per video; only a webcam with empty space gets zoomed clips
                                   # (CK-001..003) | always: every webcam clip | off
    'eagle_eye': 'auto',           # Eagle Eye (CK-005): moments the picture shows and the words don't (quiet action,
                                   # silent webcam reactions). auto: gameplay and live streams in standard and deep
                                   # mode | on: every video, every mode | off. "eagle eye" / "no eagle eye" in the
                                   # message decides for that video
    'eagle_eye_marks': True,       # Eagle Eye also shows the helpers the gunfire, explosions and crashes heard in the
                                   # sound (CK-006: a long fight has no sudden jump) | false: v3.4's moments only
    'sound_cleanup': 'off',        # the clips' sound, cleaned (CK-004): off (as recorded) | voice_cleaning (Sidon:
                                   # the voice rebuilt clean, also a far laptop mic; 493 MB, 2+ GB memory) |
                                   # noise_removal (DPDFNet: noise and game sound down, the voice as it was; 15 MB);
                                   # a model is downloaded the first time it is used. Usually asked in the chat
    'sound_cleanup_keep_db': 12,   # with a cleaner: the clip's own sound stays under the cleaned voice, this many dB
                                   # quieter; null: the cleaned voice alone
    'cookies_file': None,          # a cookies file with your YouTube login, used only when YouTube asks for a
                                   # sign-in check; without it, cookies.txt (or *cookies*.txt) in the ClipKaro
                                   # folder is found by itself
}

SENT_END = '.?!।॥'                 # sentence ends, incl. the Hindi danda
_CLOSERS = '"\'”’)]»'


def die(msg):
    print(f'ERROR: {msg}', file=sys.stderr)
    sys.exit(1)


def is_placeholder(value):
    """A setting still waiting for the user's answer: a "<...>" text in settings.json, such as
    "<your OBS recording folder>". It counts as not set (None), so it is never used as a real path."""
    return isinstance(value, str) and value.strip().startswith('<') and value.strip().endswith('>')


NEAR_SAME = 0.8         # overlap_clips "allow": two clips sharing more than this share of the longer one are near-copies
MAX_PER_MOMENT = 3      # ... and no second of the video is in more than this many clips


def shared_seconds(r1, r2):
    """Seconds two clips' ranges have in common."""
    return sum(max(0.0, min(b, d) - max(a, c)) for a, b in r1 for c, d in r2)


def overlap_problem(ranges, others, mode='allow'):
    """Why a clip can't share seconds with clips already picked ([(name, ranges)]), or None when it may.
    "avoid": any shared second (more than 1 s) is a problem. "allow": only a near-copy (most of the longer
    of the two is the same) or a moment already in MAX_PER_MOMENT clips."""
    length = sum(b - a for a, b in ranges)
    if mode == 'avoid':
        for name, rs in others:
            if shared_seconds(ranges, rs) > 1.0:
                return f'overlaps {name}'
        return None
    for name, rs in others:
        both = shared_seconds(ranges, rs)
        if both > NEAR_SAME * max(length, sum(b - a for a, b in rs), 1e-6):
            return f'almost the same clip as {name} ({both:.0f} s shared): keep one'
    for a, b in ranges:                            # how many picked clips hold each second of this one
        t = a
        while t < b:
            n = sum(any(c <= t < d for c, d in rs) for _, rs in others)
            if n >= MAX_PER_MOMENT:
                return f'the moment at {fmt_ts(t)} is already in {n} clips'
            t += 1.0
    return None


def overlap_mode(project=None):
    """'allow' or 'avoid' for this video. settings.json "overlap_clips": streams (the default: allowed on gameplay
    and streams, where a short, a long and a joined version of one funny moment all earn their place; one clip per
    moment elsewhere, the owner's choice of 2026-11-20), allow (everywhere) or avoid (nowhere, as before v2.7)."""
    mode = str(settings().get('overlap_clips', 'streams')).lower()
    if mode in ('allow', 'avoid'):
        return mode
    from .kind import is_irregular, stream_hint
    return 'allow' if project is not None and (is_irregular(project) or stream_hint(project)) else 'avoid'


def local_settings_file():
    """settings.local.json: your private settings (v2.16). What is in it wins over settings.json, and git never
    sees it, so a channel name or a personal choice stays on your computer. The CLIPKARO_LOCAL_SETTINGS
    environment variable names another file, or "off" for none (the tests, so they don't depend on yours)."""
    env = os.environ.get('CLIPKARO_LOCAL_SETTINGS')
    if env is None:
        return ROOT / 'settings.local.json'
    return None if env.strip().lower() in ('', 'off', 'none') else Path(env)


def free_memory_gb():
    """Memory free for new work, in GB, or None when it can't be read (voice cleaning's piece length, CK-004).
    Linux: MemAvailable; Windows: the available physical memory (GlobalMemoryStatusEx); Mac: free, inactive,
    speculative and purgeable pages (vm_stat); else psutil, when installed."""
    try:
        if sys.platform.startswith('linux'):
            with open('/proc/meminfo') as f:
                return next(int(line.split()[1]) for line in f if line.startswith('MemAvailable')) / 1e6
        if sys.platform == 'win32':
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong)] + \
                           [(n, ctypes.c_ulonglong) for n in ('total', 'avail', 'total_page', 'avail_page',
                                                               'total_virtual', 'avail_virtual', 'avail_ext')]
            st = Status()
            st.dwLength = ctypes.sizeof(Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.avail / 1e9
        if sys.platform == 'darwin':
            out = subprocess.run(['vm_stat'], capture_output=True, text=True, timeout=5).stdout
            page = int(re.search(r'page size of (\d+) bytes', out).group(1))
            pages = {m.group(1): int(m.group(2)) for m in re.finditer(r'Pages ([\w ]+?):\s+(\d+)', out)}
            return sum(pages.get(k, 0) for k in ('free', 'inactive', 'speculative', 'purgeable')) * page / 1e9
    except Exception:
        pass
    try:
        import psutil
        return psutil.virtual_memory().available / 1e9
    except Exception:
        return None


CLIPS_NEED_GB = 4.0        # free memory for two clips at once


def clips_at_once(cfg, n_clips, need_gb=CLIPS_NEED_GB):
    """How many clips `cut` and `edit` make at once: settings.json "render_workers" when it is a number, else 2 with
    4+ processor cores and `need_gb` of free memory, else 1 (also when the free memory can't be read)."""
    want = cfg.get('render_workers', 'auto')
    if isinstance(want, int) and want > 0:
        return min(want, n_clips)
    if n_clips < 2 or (os.cpu_count() or 1) < 4:
        return 1
    free = free_memory_gb()
    return 2 if free is not None and free >= need_gb else 1


def settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        s.update(load_json(ROOT / 'settings.json', {}) or {})
    except (ValueError, OSError) as e:
        print(f'   ! settings.json ignored ({e})')
    local = local_settings_file()
    if local and local.exists():
        try:
            s.update(load_json(local, {}) or {})
        except (ValueError, OSError) as e:
            print(f'   ! {local.name} ignored ({e})')
    return {k: (None if is_placeholder(v) else v) for k, v in s.items()}


BOLD_TAKES = ('an unpopular opinion, a roast, a rant, a blunt verdict, a dark joke, gaali said with real '
              'feeling, taboo talk most people are uncomfortable with (sex, cheating, adult jokes), an '
              'A-rated moment')
BOLD_NOTES = {
    # the first lines of a critic packet: the critic is blind, so the owner's choice travels in its packet
    'critic': f'Bold takes: BOOST (the owner\'s choice). A bold, honest take ({BOLD_TAKES}) earns credit in '
              'hook, share and quote, as your instructions say. A racial or caste slur on its own earns nothing '
              'either way: score the clip as if the word weren\'t there.',
    # the header of a part file (run.py parts) and of a focus read (run.py topics)
    'reader': f'BOLD TAKES COUNT EXTRA (the owner\'s choice): {BOLD_TAKES}. Bring them as candidates, score them '
              'higher and tag their topic "strong-claim". A racial or caste slur on its own adds nothing: the '
              'take does.',
    # what `run.py live next` prints for the live helper
    'live': f'bold takes count extra (the owner\'s choice): {BOLD_TAKES} make strong clips. A racial or caste '
            'slur on its own adds nothing: the take does.',
}


def bold_mode():
    """settings.json "bold_clips": "boost" (the default: bold, honest takes count extra) or "neutral" (judged like
    any other moment, as before 2026-11-19). Gaali, abuse, slurs and offensive opinions are never cut, bleeped or
    scored down in either mode."""
    v = settings().get('bold_clips', 'boost')
    return 'neutral' if v is False or str(v).strip().lower() == 'neutral' else 'boost'


def bold_note(who):
    """The owner's choice about bold takes for a helper that only sees its own file ('critic', 'reader',
    'live'), or '' with "bold_clips": "neutral": then each helper's own rule applies (no extra points)."""
    return BOLD_NOTES[who] if bold_mode() == 'boost' else ''


def is_sentence_end(word):
    """True when a transcript word ends a sentence: '.', '?', '!' or the Hindi danda '।'."""
    return word.strip().rstrip(_CLOSERS)[-1:] in SENT_END


def has_devanagari(text):
    return any('ऀ' <= c <= 'ॿ' for c in text or '')


def norm_token(text):
    """Comparable form of a word: lower case, letters + Hindi vowel signs + digits only, and one
    spelling for nukta letters (ज़ = ज). 'करेंगे।' -> 'करेंगे', 'Business,' -> 'business'."""
    t = unicodedata.normalize('NFC', text or '').lower().replace('़', '')
    return ''.join(c for c in t if unicodedata.category(c)[0] in 'LMN' or c in "$%'")


def slugify(text, maxlen=50):
    text = unicodedata.normalize('NFC', text)
    # keep letters, digits and combining marks (Hindi vowel signs), drop punctuation
    text = ''.join(c for c in text if unicodedata.category(c)[0] in 'LMN' or c in ' \t_-').strip().lower()
    text = re.sub(r'[\s_-]+', '-', text)
    return text[:maxlen].strip('-') or 'video'


def open_video(path):
    """cv2.VideoCapture for a video file. On Windows it goes through OpenCV's FFmpeg reader, which
    understands paths with Hindi (or any non-English) letters, like a project folder named after a Hindi
    title; Windows' other readers don't. Elsewhere exactly as before."""
    import cv2
    if os.name == 'nt':
        cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
        if cap.isOpened():
            return cap
    return cv2.VideoCapture(str(path))


def imread(path, flags=None):
    """cv2.imread that also works on Windows with non-English letters in the path (OpenCV's own reads
    the path the old Windows way and fails there). None when the file is missing or not a picture."""
    import cv2
    import numpy as np
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if not data.size:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR if flags is None else flags)


def imwrite(path, img, params=()):
    """cv2.imwrite that also works on Windows with non-English letters in the path. -> True when written."""
    import cv2
    ok, buf = cv2.imencode(Path(path).suffix or '.png', img, list(params))
    if ok:
        buf.tofile(str(path))
    return bool(ok)


def load_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')


def project_dir(name_or_path):
    """Accepts a project folder name (inside output/) or a path."""
    p = Path(name_or_path)
    if p.is_dir() and (p / 'project.json').exists():
        return p.resolve()
    q = OUTPUT / name_or_path
    if (q / 'project.json').exists():
        return q
    die(f'project not found: {name_or_path}  (look inside {OUTPUT})')


def filter_path(path, start):
    """A path as an ffmpeg filter takes it, for an ffmpeg that runs in the folder `start`: the short relative one, or
    the full one when the two lie on different Windows drives, where no relative path exists. The signs ffmpeg would
    read as its own are escaped, first for the filter's option, then for the graph; a plain path stays as it is."""
    try:
        p = os.path.relpath(path, start)
    except ValueError:
        p = str(Path(path).resolve())
    p = p.replace('\\', '/')
    for signs in (":'", "\\'[],;"):
        p = ''.join('\\' + ch if ch in signs else ch for ch in p)
    return p


def need(tool):
    if not shutil.which(tool):
        die(f'{tool} is not installed or not on PATH. Run: python install.py')


def run(cmd, quiet=True, check=True, running=None):
    """Run a command; on failure print the tail of stderr. `running`: a set the program is in while it runs, so that
    another thread can end it (cut, with several clips at once)."""
    cmd = [str(c) for c in cmd]
    if running is None:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    else:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                              errors='replace') as p:
            running.add(p)
            try:
                out, err = p.communicate()
            except BaseException:                # Ctrl+C: as subprocess.run does
                p.kill()
                raise
            finally:
                running.discard(p)
        r = subprocess.CompletedProcess(cmd, p.returncode, out, err)
    if check and r.returncode != 0:
        tail = '\n'.join((r.stderr or r.stdout).strip().splitlines()[-25:])
        die(f'command failed: {" ".join(str(c) for c in cmd[:6])} ...\n{tail}')
    if not quiet and r.stdout:
        print(r.stdout)
    return r


def ffmpeg(*args, check=True, running=None):
    need('ffmpeg')
    return run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *args], check=check, running=running)


def probe(path):
    need('ffprobe')
    r = run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', path])
    info = json.loads(r.stdout)
    v = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    out = {'duration': float(info['format'].get('duration', 0))}
    if v:
        num, den = (v.get('avg_frame_rate') or '30/1').split('/')
        rot = 0
        for sd in v.get('side_data_list', []) or []:
            rot = int(sd.get('rotation', 0) or 0)
        w, h = int(v['width']), int(v['height'])
        if abs(rot) in (90, 270):
            w, h = h, w
        out.update(width=w, height=h, fps=float(num) / float(den or 1) if float(den or 1) else 30.0,
                   start_time=float(v.get('start_time') or 0.0))
    return out


def out_fps(src_fps, high=None):
    """Keep the source frame rate (24/25/30) so motion stays smooth; bring 50/60 fps down to 30, unless
    settings.json "high_fps" is true (v3.2): then 50/60 fps stay, for smoother gameplay (editing takes
    about twice as long). Never during live clipping, where the processor and graphics card belong to OBS."""
    if high is None:
        high = settings().get('high_fps') is True and not os.environ.get('CLIPKARO_LIVE')
    for f in (24, 25, 30) + ((50, 60) if high else ()):
        if abs(src_fps - f) < 0.6 or abs(src_fps - f * 1000 / 1001) < 0.05:
            return f
    return FPS


def fmt_ts(t):
    m, s = divmod(max(0.0, t), 60)
    h, m = divmod(int(m), 60)
    return f'{h}:{m:02d}:{s:04.1f}' if h else f'{m}:{s:04.1f}'
