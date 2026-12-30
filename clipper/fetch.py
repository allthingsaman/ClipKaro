"""Step 1: get the video's audio and transcribe it with word timestamps.

    python run.py fetch "https://www.youtube.com/watch?v=..."
    python run.py fetch "C:/videos/my-podcast.mp4"            # a video file on your computer
    options: --lang auto|hinglish|en|hi|...   --model auto|large-v3-turbo|large-v3|medium|small.en|...
             --device auto|cuda|cpu   --cookies-from-browser chrome   --retranscribe   --no-video
             --mode quick (basic mode: the fast listen, clipper/quickwords.py)

Hindi / Hinglish is detected automatically (force it with --lang hinglish). Whisper then writes Hindi
in Devanagari and English words in Roman ("आज हम business की बात करेंगे।"); `run.py romanize`
turns the picked clips into Roman Hinglish captions later. Defaults come from settings.json.

Creates output/<slug>/ with project.json, source/audio.*, transcript/words.json and transcript.txt.
For a YouTube link the video (max 1080p) downloads in the background while the audio is transcribed:
`cut` needs it anyway, and the picture shows what kind of video it is (`run.py kind`: a live stream?
gameplay with a facecam? break screens like "Starting soon" or "Be right back", whose lines are then
left out of the transcript). --no-video skips that; `cut` downloads the video later.
"""
import argparse
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import card, gpu
from .models import is_network_error, model_path, network_help
from .common import (OUTPUT, die, ffmpeg, fmt_ts, has_devanagari, is_sentence_end, load_json, norm_token, probe,
                     save_json, settings, slugify)

YTDLP_BASE = ['--no-progress', '--no-playlist', '--retries', '5', '--sleep-requests', '1']

HINGLISH = 'hinglish'
HINDI_LIKE = ('hi', 'ur')      # Whisper often labels spoken Hindi as Urdu; both are decoded as Hindi
LANG_ALIASES = {'hinglish': HINGLISH, 'hi-en': HINGLISH, 'hindi-english': HINGLISH, 'hindi': 'hi', 'english': 'en'}
# Whisper copies the style of the text it is primed with: Hindi in Devanagari, English words in Roman,
# with punctuation. Given as "hotwords" it primes every 30 s window, not only the first one.
HINGLISH_PROMPT = 'मैंने ये video पिछले week record किया था, और इसमें काफी important points हैं।'
MAX_WORD_S = 1.2       # no spoken word lasts longer; a longer one means Whisper skipped audio after it
MIN_GAP_S = 1.0        # uncovered speech at least this long gets transcribed again
# Whisper turns all the audio it is given into one big table first: ~7 GB of memory for 3 hours, enough
# to crash a 16 GB laptop. Audio longer than LONG_S is therefore transcribed in pieces of at most
# PIECE_S, cut in a pause, so memory stays the same for any length.
SR = 16000
LONG_S = 30 * 60
PIECE_S = 20 * 60
OVERLAP_S = 45         # more than one 30 s Whisper window, even after VAD drops some silence


# YouTube's sign-in check ("Sign in to confirm you're not a bot") needs your YouTube login as cookies. On
# Windows, Chrome, Edge and Brave lock theirs (app-bound encryption, since 2024), so `--cookies-from-browser`
# fails there ("Failed to decrypt with DPAPI"). A cookies file works everywhere: exported once from the
# browser, put in the ClipKaro folder, and found by itself. It is used only when YouTube asks for the check,
# so most downloads never send your login.
SIGN_IN = ('not a bot', 'Sign in to confirm')
COOKIES_GUIDE = 'docs/troubleshooting.md ("YouTube asks you to sign in")'
# The cookies file that got past the sign-in check in this run: the next downloads of the video use it at once.
signed_in = {'file': None}


def find_cookies_file(cfg=None, root=None):
    """The cookies file for YouTube's sign-in check, or None: settings.json "cookies_file" (a path, relative
    to the ClipKaro folder or full), else cookies.txt in the ClipKaro folder, else a file the browser
    extension named itself there (www.youtube.com_cookies.txt), the newest first."""
    from .common import ROOT
    root = Path(root or ROOT)
    cfg = settings() if cfg is None else cfg
    named = cfg.get('cookies_file')
    if named:
        p = Path(str(named).strip().strip('"\'')).expanduser()
        p = p if p.is_absolute() else root / p
        if p.is_file():
            return p
        print(f'   ! settings.json "cookies_file": {p} not found; looking for cookies.txt instead', flush=True)
    found = [p for p in root.glob('*cookies*.txt') if p.is_file()]
    found.sort(key=lambda p: (p.name.lower() != 'cookies.txt', -p.stat().st_mtime))
    return found[0] if found else None


def saved_cookies_file(project):
    """The cookies file a project was fetched with, while it is still there."""
    p = project.get('cookies_file')
    return p if p and Path(p).is_file() else None


def given_cookies_file(path):
    """--cookies FILE: the file, checked (None when not given)."""
    if not path:
        return None
    p = Path(path.strip().strip('"\'')).expanduser()
    if not p.is_file():
        die(f'cookies file not found: {p}\nHow to make one: {COOKIES_GUIDE}')
    return p


def ytdlp_cmd(cookies_browser=None, cookies_file=None):
    cmd = [sys.executable, '-m', 'yt_dlp', *YTDLP_BASE]
    if shutil.which('node'):
        cmd += ['--js-runtimes', 'node']
    if cookies_browser:
        cmd += ['--cookies-from-browser', cookies_browser]
    elif cookies_file:
        cmd += ['--cookies', str(cookies_file)]
    return cmd


def run_ytdlp(cmd):
    import subprocess
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')


def asks_sign_in(text):
    return any(s in (text or '') for s in SIGN_IN)


def ytdlp_problem(stderr, cookies_browser=None, cookies_file=None, windows=None):
    """yt-dlp's last lines, and what to do about them in plain words."""
    from .common import ROOT
    msg = '\n'.join((stderr or '').strip().splitlines()[-8:])
    low = msg.lower()
    windows = os.name == 'nt' if windows is None else windows
    browser = (cookies_browser or 'the browser').split(':')[0]
    steps = ('  1. In the browser where you are logged in to YouTube, add the extension "Get cookies.txt LOCALLY".\n'
             '  2. Open youtube.com, click the extension and press "Export": it saves www.youtube.com_cookies.txt.\n'
             f'  3. Move that file into the ClipKaro folder ({ROOT}) and run the same command again,\n'
             '     without --cookies-from-browser. ClipKaro finds the file by itself.\n'
             f'  More: {COOKIES_GUIDE}')
    export = 'Use a cookies file instead (once, about 2 minutes):\n' + steps
    if 'dpapi' in low or 'app-bound' in low or 'app_bound' in low:
        tip = (f"Windows locks {browser}'s saved logins (Chrome, Edge and Brave do this since 2024), so no other "
               'program can read them, even with the browser closed.\n' + export +
               '\n  (Firefox logins can still be read: --cookies-from-browser firefox)')
    elif 'could not copy' in low and 'cookie' in low:
        tip = (f'{browser} is still running (perhaps in the background, with its icon next to the clock) and keeps '
               'its cookies locked. Close it completely and try again.')
        if windows:
            tip += ('\nOn Windows, Chrome, Edge and Brave may still refuse after that (they lock their logins):\n'
                    + export)
    elif 'netscape' in low or ('cookies' in low and ('no such file' in low or 'does not exist' in low)):
        tip = (f"{cookies_file or 'The cookies file'} is not a cookies file ClipKaro can read. Export it again "
               'with "Get cookies.txt LOCALLY" (it writes the right format).\n  More: ' + COOKIES_GUIDE)
    elif asks_sign_in(msg) and cookies_file:
        tip = (f'YouTube did not accept the login in {Path(str(cookies_file)).name}: it is probably old (YouTube '
               'changes it now and then, and logging out ends it). Export the cookies again, replace the file, '
               'and run the same command again.\n  More: ' + COOKIES_GUIDE)
    elif asks_sign_in(msg) and cookies_browser:
        tip = (f"YouTube did not accept {browser}'s login: is YouTube logged in there?\n" + export)
    elif asks_sign_in(msg):
        tip = ('YouTube asked for a sign-in check: ClipKaro needs your YouTube login, saved as a cookies file '
               '(once, about 2 minutes):\n' + steps +
               ('\n  (On Windows, Chrome, Edge and Brave logins cannot be read; Firefox works: '
                '--cookies-from-browser firefox)' if windows else
                '\n  Or use a browser where you are logged in: --cookies-from-browser chrome   (or firefox / edge)'))
    else:
        return msg
    return f'{msg}\n\n{tip}'


def ytdlp(args, cookies_browser=None, cookies_file=None):
    """Run yt-dlp and return what it prints. Cookies only when given, or when YouTube asks for a sign-in
    check: then the cookies file (find_cookies_file) is tried once, and kept for the next downloads."""
    cookies_file = cookies_file or signed_in['file']
    r = run_ytdlp(ytdlp_cmd(cookies_browser, cookies_file) + args)
    if r.returncode != 0 and not cookies_browser and not cookies_file and asks_sign_in(r.stderr):
        spare = find_cookies_file()
        if spare:
            print(f'-> YouTube asked for a sign-in check: trying again with your login from {spare.name}', flush=True)
            cookies_file = spare
            r = run_ytdlp(ytdlp_cmd(None, spare) + args)
            if r.returncode == 0:
                signed_in['file'] = str(spare)
    if r.returncode != 0:
        die('yt-dlp failed:\n' + ytdlp_problem(r.stderr, cookies_browser, cookies_file))
    return r.stdout


def is_url(s):
    return s.startswith('http://') or s.startswith('https://')


def video_extras(meta):
    """What the video page itself says, kept for reading long videos in parts: the description,
    the creator's own chapters, and YouTube's "most replayed" curve (when the site has them)."""
    out = {}
    desc = (meta.get('description') or '').strip()
    if desc:
        out['description'] = desc[:3000]
    chapters = [{'start': round(float(c.get('start_time') or 0), 2), 'end': round(float(c.get('end_time') or 0), 2),
                 'title': (c.get('title') or '').strip()} for c in meta.get('chapters') or [] if c.get('title')]
    if chapters:
        out['chapters'] = chapters
    heat = [[round(float(h['start_time']), 2), round(float(h['end_time']), 2), round(float(h['value']), 4)]
            for h in meta.get('heatmap') or [] if h.get('value') is not None]
    if heat:
        out['heatmap'] = heat
    return out


def page_facts(meta):
    """Whether it was a live stream, and YouTube's category: what `run.py kind` goes by."""
    return {'live_status': meta.get('live_status'), 'was_live': bool(meta.get('was_live')),
            'categories': meta.get('categories') or [], 'page_language': meta.get('language')}


def length_line(project):
    """'1:40:09, was a live stream' for the first line of fetch / info."""
    from .kind import live_info
    bits = [fmt_ts(project['duration']).split('.')[0]] if project.get('duration') else []
    if live_info(project)[0]:
        bits.append('was a live stream')
    if 'Gaming' in (project.get('categories') or []):
        bits.append('Gaming')
    return ', '.join(bits)


def download_audio(url, proj, cookies, cookies_file=None):
    import json
    meta = json.loads(ytdlp(['--dump-single-json', '--skip-download', url], cookies, cookies_file))
    cookies_file = cookies_file or signed_in['file']
    title = meta.get('title') or 'video'
    slug = f"{slugify(title, 40)}-{meta.get('id', '')}".strip('-')
    pdir = proj or (OUTPUT / slug)
    src = pdir / 'source'
    src.mkdir(parents=True, exist_ok=True)
    existing = list(src.glob('audio.*'))
    facts = {'duration': meta.get('duration'), 'source': url, **page_facts(meta)}
    print(f'-> {title}  ({length_line(facts)})', flush=True)
    if not existing:
        print('-> downloading audio')
        ytdlp(['-f', 'ba[ext=m4a]/ba/b', '-o', str(src / 'audio.%(ext)s'), url], cookies, cookies_file)
        existing = list(src.glob('audio.*'))
    if not existing:
        die('audio download produced no file')
    project = load_json(pdir / 'project.json', {}) or {}
    project.update({
        'source': url, 'kind': 'youtube', 'id': meta.get('id'), 'title': title,
        'channel': meta.get('channel') or meta.get('uploader'), 'channel_url': meta.get('channel_url'),
        'duration': meta.get('duration'), 'slug': pdir.name, 'audio': existing[0].name,
        'width': meta.get('width'), 'height': meta.get('height'), **page_facts(meta),
    })
    project.update(video_extras(meta))
    if cookies:
        project['cookies_from_browser'] = cookies
    if cookies_file:          # YouTube asked for the sign-in check: the video download (and cut) use it too
        project['cookies_file'] = str(Path(cookies_file).resolve())
    save_json(pdir / 'project.json', project)
    return pdir, project


VIDEO_FORMAT = 'bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b'


def video_file(pdir):
    """source/video.mp4 (or .mkv/.webm) once it is complete. yt-dlp's half-done pieces
    (video.f137.mp4, video.mp4.part) never count."""
    found = [p for p in (pdir / 'source').glob('video.*') if p.stem == 'video' and p.suffix in ('.mp4', '.mkv', '.webm')]
    return found[0] if found else None


def video_download_cmd(pdir, project):
    cmd = ytdlp_cmd(project.get('cookies_from_browser'), saved_cookies_file(project))
    return cmd + ['-f', VIDEO_FORMAT, '--merge-output-format', 'mp4',
                  '-o', str(pdir / 'source' / 'video.%(ext)s'), project['source']]


def start_video_download(pdir, project):
    """Start downloading the video in the background (YouTube only). Returns the process, or None."""
    import subprocess
    if project.get('kind') != 'youtube' or video_file(pdir):
        return None
    log = open(pdir / 'source' / 'video-download.log', 'w', encoding='utf-8')
    print('-> downloading the video in the background (max 1080p; cut needs it, and the picture shows '
          'break screens and the facecam)', flush=True)
    return subprocess.Popen(video_download_cmd(pdir, project), stdout=log, stderr=subprocess.STDOUT)


def finish_video_download(pdir, proc):
    """Wait for the background download. Returns the video path, or None (never fatal)."""
    if proc is None:
        return video_file(pdir)
    if proc.poll() is None:
        print('-> waiting for the video download to finish ...', flush=True)
    code = proc.wait()
    if code != 0 or not video_file(pdir):
        tail = (pdir / 'source' / 'video-download.log').read_text(encoding='utf-8', errors='replace').strip()
        tail = '\n'.join('     ' + ln for ln in tail.splitlines()[-4:])
        print(f'   ! the video download failed (cut tries again later):\n{tail}')
        return None
    return video_file(pdir)


def download_video(pdir, project):
    """Download the video now and wait for it (what `cut` does when fetch didn't)."""
    print('-> downloading video (max 1080p, first time only) ...', flush=True)
    ytdlp(['-f', VIDEO_FORMAT, '--merge-output-format', 'mp4', '-o', str(pdir / 'source' / 'video.%(ext)s'),
           project['source']], project.get('cookies_from_browser'), saved_cookies_file(project))
    found = video_file(pdir)
    if not found:
        die('video download produced no file')
    return found


def local_source(path, name=None):
    p = Path(path.strip().strip('"\'')).expanduser().resolve()
    if not p.exists():
        die(f'file not found: {p}\n(tip: put the path in quotes if it has spaces)')
    if p.is_dir():
        die(f'{p} is a folder. Give the path of the video file itself.')
    info = probe(p)
    if not info.get('width'):
        die(f'{p.name} has no video track. Clipping needs a video file (mp4, mov, mkv, webm, ...).')
    pdir = OUTPUT / slugify(name or p.stem, 50)       # name: live clipping names its pieces (live-gta6-p03)
    old = load_json(pdir / 'project.json')
    if old and old.get('source') != str(p):
        # another file with the same name already has a project: keep them apart
        pdir = pdir.with_name(f'{pdir.name}-{hashlib.sha1(str(p).encode()).hexdigest()[:6]}')
    (pdir / 'source').mkdir(parents=True, exist_ok=True)
    project = load_json(pdir / 'project.json', {}) or {}
    print(f"-> {p.name}  ({fmt_ts(info['duration']).split('.')[0]})", flush=True)
    project.update({'source': str(p), 'kind': 'local', 'title': p.stem, 'channel': None,
                    'duration': info['duration'], 'slug': pdir.name, 'video': str(p),
                    'width': info.get('width'), 'height': info.get('height')})
    save_json(pdir / 'project.json', project)
    return pdir, project


def parse_time(text):
    """Seconds from "1:05:30", "20:00", "90", "1h", "1h30m", "45m" or "30s"; None for None/empty."""
    import re
    if text is None or str(text).strip() == '':
        return None
    t = str(text).strip().lower()
    if re.fullmatch(r'\d+(\.\d+)?', t):
        return float(t)
    if re.fullmatch(r'\d+(:\d{1,2}){1,2}(\.\d+)?', t):
        secs = 0.0
        for part in t.split(':'):
            secs = secs * 60 + float(part)
        return secs
    m = re.fullmatch(r'(?:(\d+(?:\.\d+)?)h)?\s*(?:(\d+(?:\.\d+)?)m(?:in)?)?\s*(?:(\d+(?:\.\d+)?)s)?', t)
    if m and any(m.groups()):
        h, mi, se = (float(x) if x else 0.0 for x in m.groups())
        return h * 3600 + mi * 60 + se
    die(f'not a time: "{text}" (write it like 1:05:30, 20:00, 90, 1h or 45m)')


def video_range(start, end, duration=None):
    """[start, end] in seconds for "only part of the video" (--from / --to), or None for the whole video.
    end None = to the end of the video."""
    s, e = parse_time(start), parse_time(end)
    if s is None and e is None:
        return None
    s = max(0.0, s or 0.0)
    if duration:
        e = min(e, float(duration)) if e is not None else float(duration)
    if e is not None and e - s < 30:
        die('the part of the video to clip must be at least 30 seconds long (check --from / --to)')
    return [round(s, 3), None if e is None else round(e, 3)]


def range_wav(wav, rng, dst):
    """A copy of the 16 kHz wav holding only the asked-for part (made again each time)."""
    args = ['-ss', f'{rng[0]:.3f}'] + (['-to', f'{rng[1]:.3f}'] if rng[1] is not None else [])
    ffmpeg(*args, '-i', wav, '-c:a', 'pcm_s16le', dst)
    return dst


def to_wav16k(src, dst, stream=None):
    """16 kHz mono wav of the file's sound (of audio track `stream` when given: the microphone track)."""
    if not dst.exists():
        pick = ['-map', f'0:a:{stream}'] if stream is not None else []
        ffmpeg('-i', src, *pick, '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', dst)
    return dst


# ---------------- a recording with the microphone on its own track ----------------
# OBS can record the microphone and the game on separate audio tracks (track 1 usually the mix). Then
# the streamer's own voice can be written down without the game's sound and characters at all: the
# cleanest separation there is (research, Nov 2026: separating the voice from a mix afterwards makes
# speech recognition worse). The clips keep the full mix; only the transcription uses the mic track.
MIC_SAMPLES = 6            # stretches of MIC_SAMPLE_S seconds, spread over the file, are compared
MIC_SAMPLE_S = 20.0
MIC_MARGIN_DB = 6.0        # the mic track must be this much quieter between words than the first track


def audio_tracks(path):
    """[(index among audio streams, title or '')] of a file."""
    import json as _json
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries',
                        'stream=index:stream_tags=title,handler_name', '-of', 'json', str(path)],
                       capture_output=True, text=True)
    try:
        streams = _json.loads(r.stdout or '{}').get('streams') or []
    except ValueError:
        return []
    return [(k, ((st.get('tags') or {}).get('title') or (st.get('tags') or {}).get('handler_name') or ''))
            for k, st in enumerate(streams)]


def _track_sample(path, k, duration):
    """16 kHz mono samples of audio track k, MIC_SAMPLES stretches spread over the file, joined."""
    import numpy as np
    out = []
    for j in range(MIC_SAMPLES):
        t = duration * (j + 0.5) / MIC_SAMPLES
        r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{max(0.0, t - MIC_SAMPLE_S / 2):.2f}', '-t',
                            f'{MIC_SAMPLE_S:.2f}', '-i', str(path), '-map', f'0:a:{k}', '-ac', '1', '-ar', '16000',
                            '-f', 'f32le', '-'], capture_output=True)
        out.append(np.frombuffer(r.stdout, np.float32))
    return np.concatenate(out) if out else np.zeros(0, np.float32)


def track_quiet_gap(x):
    """(share of speech, dB between speech and the rest) of a sample: a microphone track is silent
    between words (a big gap); a mix carries the game's sound there."""
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    if len(x) < SR:
        return 0.0, 0.0
    mask = np.zeros(len(x), bool)
    for r in get_speech_timestamps(x, VadOptions(min_silence_duration_ms=300, speech_pad_ms=50)):
        mask[r['start']:r['end']] = True
    if mask.mean() < 0.05 or mask.mean() > 0.98:
        return float(mask.mean()), 0.0
    db = lambda y: 10 * np.log10(np.mean(y ** 2) + 1e-10)
    return float(mask.mean()), float(db(x[mask]) - db(x[~mask]))


def mic_track(path, duration):
    """The audio track with the microphone alone, when a file has one besides the mix, else None."""
    tracks = audio_tracks(path)
    if len(tracks) < 2:
        return None
    named = [k for k, title in tracks if re.search(r'\bmic|microphone|voice|commentary', title, re.I)]
    stats = {k: track_quiet_gap(_track_sample(path, k, duration)) for k, _ in tracks}
    talk = [k for k, (share, _) in stats.items() if share >= 0.15]
    if not talk:
        return None
    best = named[0] if named and named[0] in talk else max(talk, key=lambda k: stats[k][1])
    first = stats[tracks[0][0]][1]
    if best == tracks[0][0] or (not named and stats[best][1] < first + MIC_MARGIN_DB):
        return None
    return best


# ---------------- language ----------------
# Which language is spoken, before the words are written down (CK-012). An average over the whole video can't see
# a streamer under a story game: the characters talk English all the time, so a 2.5-hour Hinglish stream came out
# "English 51 %, Hindi 15 %" and was written down as made-up English. So the guesses are counted too: ClipKaro
# listens in many places, and enough places that are clearly Hindi make it Hinglish.

LANG_PLACES = 16           # a video longer than this many minutes: that many places spread over it, else every minute
LANG_PLACE_S = 60.0        # each place is this long, and only the speech in it is heard, up to LANG_HEARD_S
LANG_HEARD_S = 30.0
LANG_MIN_SPEECH_S = 5.0    # less speech than this says nothing about a language
HINDI_PIECE = 0.5          # a place counts as Hindi: Hindi (with Urdu) at least this sure, and above English
HINDI_PIECES = 2           # Hinglish when this many places are Hindi ...
HINDI_SHARE = 0.10         # ... and at least this share of all the places. Measured (30 Dec 2026): nine English
#                            videos had no such place at all, four Hinglish gameplay videos 20 to 33 % of them
# words in Roman letters that say "Hindi" in a title and are no English words
HINGLISH_WORDS = frozenset(
    'hai hain nahi nahin kya kyun kyu kyon kaise kaisa toh mein mera meri mere tera teri tere apna apni apne yaar bhai '
    'karna karo karke kiya liya diya gaya gayi gaye wala wale wali aur lekin bahut bohot zyada accha achha dekho chalo '
    'aaj ka ki ke ko se ne bhi hua hoga raha rahi rahe'.split())

# what fetch knows about the video besides its sound, and the answer: basic mode asks twice for one video, and
# listening once is enough. Filled and emptied by main().
asked = {}


def detect_language(audio):
    """Whisper's language guess in many places of the video. -> (ranked, pieces): [(lang, mean prob), ...] best
    first, and [hindi, english] for every place that had speech."""
    import numpy as np
    from faster_whisper import WhisperModel
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.vad import collect_chunks, get_speech_timestamps
    model = WhisperModel(model_path('base'), device='cpu', compute_type='int8')

    def guess(x):
        enc = model.encode(pad_or_trim(model.feature_extractor(x)))
        return {token[2:-2]: p for token, p in model.model.detect_language(enc)[0]}
    n, size = len(audio), int(LANG_PLACE_S * SR)
    k = max(1, min(LANG_PLACES, -(-n // size)))
    if n <= k * size:                   # short: the whole video, in k parts
        places = [(i * n // k, (i + 1) * n // k) for i in range(k)]
    else:
        places = [(s, s + size) for s in (int((i + 0.5) * (n - size) / k) for i in range(k))]
    heard = []
    for a, b in places:
        x = audio[a:b]
        try:
            chunks, _ = collect_chunks(x, get_speech_timestamps(x))
            speech = np.concatenate(chunks) if chunks else x[:0]
        except Exception:
            speech = x
        if len(speech) >= LANG_MIN_SPEECH_S * SR:
            heard.append(guess(speech[:int(LANG_HEARD_S * SR)]))
    all_probs = heard or [guess(audio[:int(LANG_HEARD_S * SR)])]     # hardly any speech anywhere
    probs = {}
    for got in all_probs:
        for lang, p in got.items():
            probs[lang] = probs.get(lang, 0.0) + p / len(all_probs)
    pieces = [[round(sum(got.get(x, 0.0) for x in HINDI_LIKE), 2), round(got.get('en', 0.0), 2)] for got in heard]
    return sorted(probs.items(), key=lambda x: -x[1]), pieces


def hindi_places(pieces):
    return sum(1 for hindi, english in pieces if hindi >= HINDI_PIECE and hindi > english)


def hinglish_hint(title, page_language=None):
    """True when the title or the video's page say Hindi: it tips a close case, and never decides alone."""
    if (page_language or '').lower().split('-')[0] in HINDI_LIKE:
        return True
    title = title or ''
    words = set(re.findall(r'[a-z]+', title.lower()))
    return has_devanagari(title) or bool(words & {'hindi', 'hinglish'}) or len(words & HINGLISH_WORDS) >= 2


def judge_language(ranked, pieces, title=None, page_language=None, earlier=()):
    """-> what the check found: {'language', 'why', 'hindi_pieces', 'of', 'close', 'average', 'pieces'}.
    earlier: the checks of the pieces before this one of a live stream. The stream's places are counted together,
    and a stream that was Hinglish stays Hinglish, so the language doesn't flip from piece to piece."""
    probs = dict(ranked)
    top = ranked[0][0]
    hindi = sum(probs.get(k, 0.0) for k in HINDI_LIKE)
    counted = [p for c in earlier for p in c.get('pieces') or []] + list(pieces)
    found, total = hindi_places(counted), len(counted)
    need = max(HINDI_PIECES, math.ceil(HINDI_SHARE * total - 1e-9))
    lang, why, close = top, 'average', False
    if top in HINDI_LIKE or (top == 'en' and hindi >= 0.25):
        lang, close = HINGLISH, top == 'en' and found < need
    elif top == 'en':
        if any(c.get('language') == HINGLISH for c in earlier):
            lang, why = HINGLISH, 'earlier in this live stream'
        elif found >= need:
            lang, why, close = HINGLISH, 'count', found == need
        elif found and hinglish_hint(title, page_language):
            lang, why, close = HINGLISH, 'title', True
        else:           # a Hindi title over sound where no Hindi was heard: perhaps the streamer hardly spoke
            close = bool(found) or hinglish_hint(title, page_language)
    return {'language': lang, 'why': why, 'hindi_pieces': found, 'of': total, 'close': close,
            'average': {'hi': round(hindi, 2), 'en': round(probs.get('en', 0.0), 2)}, 'pieces': list(pieces)}


def check_line(check):
    """The check in one plain line, with how to change its answer."""
    lang = check['language']
    other = 'en' if lang == HINGLISH else 'hinglish'
    line = (f"language check: Hindi in {check['hindi_pieces']} of {check['of']} places listened to. ")
    if check.get('close'):
        line += (f'A close one: if the first lines make no sense, it is the other one: rerun with --lang {other} '
                 '--retranscribe')
    else:
        line += f'Not right? rerun with --lang {other} --retranscribe'
    return line


def resolve_language(requested, audio):
    """-> (language, detection ranking or None). 'hinglish' means: decode as Hindi, keep English in Roman.
    What the message or settings.json say wins; only "auto" is checked."""
    lang = LANG_ALIASES.get(requested.lower(), requested.lower())
    if lang != 'auto':
        return lang, None
    if asked.get('check'):
        return asked['check']['language'], asked['ranked']
    ranked, pieces = detect_language(audio)
    check = judge_language(ranked, pieces, asked.get('title'), asked.get('page_language'), asked.get('earlier') or ())
    if 'title' in asked:
        asked.update(check=check, ranked=ranked)
    top = ', '.join(f'{k} {p:.0%}' for k, p in ranked[:3])
    print(f"-> detected language: {check['language']}  ({top})\n   {check_line(check)}", flush=True)
    return check['language'], ranked


def is_hindi(lang):
    return lang == HINGLISH or lang in HINDI_LIKE


# ---------------- the Hinglish speech model ----------------
# On public test sets with checked texts (Nov 2026, `run.py asr-bench public`), a Hinglish fine-tune of
# Whisper large-v3 (Oriserve's Whisper-Hindi2Hinglish-Prime, Apache 2.0, here as a CTranslate2 int8 build
# that fits a 4 GB card) got 21 % of Hinglish conversation wrong where large-v3-turbo got 50 %, and 19 %
# of everyday Hindi against 34 %. On the owner's noisy review it read "Isilie filmon mein ... emotion ki
# thodi kami hai" where turbo wrote "पो संदे निकला ... इमोसन की तोरी कमी". Its word times matched turbo's
# within 0.04 s (median). It writes Hindi in English letters (a textbook spelling that romanize turns into
# the house one), so Claude writes far fewer spellings and reads about half the tokens. Two habits are
# handled: in one 30 s window it can loop (385 words in 30 s of the review), so it hears speech in pieces
# of at most 12 s; and it writes "nan" for silence, which is dropped. English videos keep large-v3-turbo:
# on an English podcast this model repeated lines and its word times were off by seconds.
HINGLISH_MODEL = 'Hub84/faster-whisper-hinglish-prime'
PIECE_MAX_S = 12.0


def writes_roman(model_name):
    """True for a speech model that writes Hindi in English letters (the Hinglish model)."""
    return bool(model_name) and (model_name == HINGLISH_MODEL or 'hinglish' in str(model_name).lower())


def hinglish_model(device):
    """The model for a Hindi / Hinglish video: settings.json "hinglish_model" ("auto": the Hinglish model
    on an NVIDIA card when captions are in English letters; large-v3-turbo on the processor, where the
    big model is slow, and for captions in Hindi letters, which it can't write)."""
    cfg = settings()
    want = cfg.get('hinglish_model', 'auto') or 'auto'
    if want != 'auto':
        return want
    if device == 'cuda' and cfg.get('hinglish_captions', 'roman') != 'devanagari':
        return HINGLISH_MODEL
    return 'large-v3-turbo'


def pick_model(requested, lang, device):
    if requested and requested != 'auto':
        return requested[:-3] if lang != 'en' and requested.endswith('.en') else requested
    if is_hindi(lang):
        return hinglish_model(device)
    if device == 'cuda':
        return 'large-v3-turbo'      # far better than small; fast on an NVIDIA GPU
    return 'small.en' if lang == 'en' else 'small'


def is_nan(word):
    """The Hinglish model's word for silence."""
    return word.strip().strip('.,!?').lower() == 'nan'


def decode_in_pieces(model, audio, language, beam_size, prompt=None, progress=None):
    """Words of the speech in `audio`, each piece of speech (at most PIECE_MAX_S) heard on its own."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    regions = [(r['start'] / SR, r['end'] / SR) for r in get_speech_timestamps(
        audio, VadOptions(min_silence_duration_ms=300, speech_pad_ms=150, max_speech_duration_s=PIECE_MAX_S))]
    got = []
    for a, b in regions:
        segs, _ = model.transcribe(audio[int(a * SR):int(b * SR)], language=language, beam_size=beam_size,
                                   word_timestamps=True, condition_on_previous_text=False, hotwords=prompt)
        got += [{**_word(w), 's': round(a + w.start, 3), 'e': round(a + w.end, 3)}
                for seg in segs for w in (seg.words or []) if w.word.strip() and not is_nan(w.word)]
        if progress:
            progress(b)
    return got


# ---------------- transcription ----------------

_LOOP = re.compile(r'(.{1,6}?)\1{3,}')


def clean_words(words):
    """Remove decoding glitches: half characters (�), a vowel sign/letter looping inside a Hindi
    word ("हूँँँँँ"), and the same word repeated 4+ times in a row."""
    out = []
    for w in words:
        t = w['w'].replace('\ufffd', '').strip()
        if has_devanagari(t):
            t = _LOOP.sub(r'\1', t)
        if not t:
            continue
        k = norm_token(t)
        if k and len(out) >= 3 and all(norm_token(o['w']) == k for o in out[-3:]):
            continue
        out.append({**w, 'w': t})
    return out


def _word(w):
    return {'w': w.word.strip(), 's': round(float(w.start), 3), 'e': round(float(w.end), 3),
            'p': round(float(w.probability), 3)}


def _uncovered(regions, words):
    """Stretches of speech (VAD regions) that no word covers."""
    covered = []
    for s, e in sorted((w['s'], min(w['e'], w['s'] + MAX_WORD_S)) for w in words):
        if covered and s <= covered[-1][1] + 0.3:
            covered[-1][1] = max(covered[-1][1], e)
        else:
            covered.append([s, e])
    gaps = []
    for a, b in regions:
        t = a
        for s, e in covered:
            if e <= t or s >= b:
                continue
            if s - t >= MIN_GAP_S:
                gaps.append((t, s))
            t = max(t, e)
        if b - t >= MIN_GAP_S:
            gaps.append((t, b))
    return gaps


def fill_gaps(model, audio, words, language, beam_size, rounds=2):
    """Whisper now and then skips a stretch of speech (in tests: 2-30% of Hinglish speech) and
    stretches the word before it over the hole. Find speech that no word covers and transcribe just
    those stretches again, as short separate clips, then merge the words in."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    try:
        # speech regions of at most 12 s, split at natural pauses: short clips decode completely
        regions = [(c['start'] / 16000, c['end'] / 16000) for c in get_speech_timestamps(
            audio, VadOptions(min_silence_duration_ms=500, speech_pad_ms=100, max_speech_duration_s=12))]
    except Exception:
        return words
    for _ in range(rounds):
        gaps = _uncovered(regions, words)
        if not gaps:
            break
        print(f'   re-transcribing {len(gaps)} stretch(es) of speech that were skipped '
              f'({sum(b - a for a, b in gaps):.0f}s)', flush=True)
        clips = [x for a, b in gaps for x in (max(0.0, a - 0.2), b + 0.2)]
        segments, _ = model.transcribe(audio, language=language, beam_size=beam_size, word_timestamps=True,
                                       condition_on_previous_text=False, clip_timestamps=clips)
        new = []
        for seg in segments:
            if seg.no_speech_prob > 0.5 and seg.avg_logprob < -0.7:     # music / noise, not speech
                continue
            for w in seg.words or []:
                mid = (w.start + w.end) / 2
                if w.word.strip() and any(a - 0.2 <= mid <= b + 0.2 for a, b in gaps):
                    new.append(_word(w))
        if not new:
            break
        words = sorted(words + new, key=lambda w: w['s'])
        for cur, nxt in zip(words, words[1:]):          # a word never runs into the next one
            if cur['e'] > nxt['s']:
                cur['e'] = round(max(cur['s'] + 0.05, nxt['s']), 3)
        print(f'   recovered {len(new)} word(s)', flush=True)
    return words


UNSURE_P = 0.45       # mean word confidence below this over a stretch: the recogniser was guessing


BRIDGE_WORDS, BRIDGE_S, BRIDGE_P = 6, 2.5, 0.75   # a short, shaky gap between two unsure cores joins them


def _cores(vals, lo, hi, out):
    """Stretches of vals[lo:hi] with the largest positive sum (= mean confidence under the threshold),
    best first, then the same left and right of it."""
    if hi - lo <= 0:
        return
    best, cur, cur_lo, b_lo, b_hi = 0.0, 0.0, lo, None, None
    for k in range(lo, hi):
        if cur <= 0:
            cur, cur_lo = 0.0, k
        cur += vals[k]
        if cur > best:
            best, b_lo, b_hi = cur, cur_lo, k + 1
    if b_lo is None:
        return
    out.append((b_lo, b_hi - 1))
    _cores(vals, lo, b_lo, out)
    _cores(vals, b_hi, hi, out)


def _greedy_stretches(words, thr, min_words, min_s):
    """The first version's runs: grown word by word while the mean stays under thr + 0.08, kept when
    the whole run's mean is under thr. Finds short runs well; misses a run whose clear words after
    it push the mean over thr (see unsure_stretches)."""
    out, i = [], 0
    while i < len(words):
        if words[i].get('p', 1.0) >= 0.5:
            i += 1
            continue
        j = i
        while j + 1 < len(words) and words[j + 1]['s'] - words[j]['e'] < 1.0 and \
                sum(w.get('p', 1.0) for w in words[i:j + 2]) / (j + 2 - i) < thr + 0.08:
            j += 1
        run = words[i:j + 1]
        if len(run) >= min_words and run[-1]['e'] - run[0]['s'] >= min_s and \
                sum(w.get('p', 1.0) for w in run) / len(run) < thr:
            out.append((i, j))
        i = j + 1
    return out


def unsure_stretches(words, thr=UNSURE_P, min_words=4, min_s=1.5):
    """[(first word index, last word index)] of stretches the recogniser was unsure of: at least 4
    words and 1.5 s, mean confidence under 0.45. Mostly a second voice in another language (a game
    character, a film clip, a song), music or noise. Measured (Nov 2026): podcasts and talking-head
    videos have 0-2 such stretches; a 44-minute gameplay video had 91 (its game cutscenes).

    Each stretch is the run of words (no pause of 1 s or more inside) whose confidence sums furthest
    below the threshold, so clear words next to it can't hide it. (The first version grew a stretch
    word by word and dropped all of it when the clear words after it pushed the mean over 0.45: a game
    character's English line, heard as Devanagari nonsense, kept its wrong captions. Its runs are
    still taken too, so nothing it found is missed.) Two stretches with only a short, shaky bit
    between them (6 words, 2.5 s, mean confidence under 0.75: a hallucinated "कर दो कर दो") become one."""
    groups, g0 = [], 0
    for k in range(1, len(words) + 1):
        if k == len(words) or words[k]['s'] - words[k - 1]['e'] >= 1.0:
            groups.append((g0, k))
            g0 = k
    found = []
    for lo, hi in groups:
        vals = [thr - w.get('p', 1.0) for w in words[lo:hi]]
        cores = []
        _cores(vals, 0, len(vals), cores)
        found += [(lo + a, lo + b) for a, b in cores]
    found = sorted((i, j) for i, j in found if j > i)          # one odd word alone is no stretch
    merged = []
    for i, j in found:
        if merged:
            pi, pj = merged[-1]
            between = words[pj + 1:i]
            if (len(between) <= BRIDGE_WORDS and words[i]['s'] - words[pj]['e'] <= BRIDGE_S
                    and all(b['s'] - a['e'] < 1.0 for a, b in zip(words[pj:i], words[pj + 1:i + 1]))
                    and (not between or sum(w.get('p', 1.0) for w in between) / len(between) < BRIDGE_P)):
                merged[-1] = (pi, j)
                continue
        merged.append((i, j))
    joined = []                                 # + the first version's runs, overlaps joined
    for i, j in sorted(merged + _greedy_stretches(words, thr, min_words, min_s)):
        if joined and i <= joined[-1][1] + 1:
            joined[-1] = (joined[-1][0], max(joined[-1][1], j))
        else:
            joined.append((i, j))
    out = []
    for i, j in joined:
        # take in unsure words right next to it (the tail of a game line: "वह राइज हैं")
        while i > 0 and words[i - 1].get('p', 1.0) < 0.5 and words[i]['s'] - words[i - 1]['e'] < 1.2 \
                and not (out and i - 1 <= out[-1][1]):
            i -= 1
        while j + 1 < len(words) and words[j + 1].get('p', 1.0) < 0.5 and words[j + 1]['s'] - words[j]['e'] < 1.2:
            j += 1
        if out and i <= out[-1][1]:
            i = out[-1][1] + 1
        run = words[i:j + 1]
        if len(run) >= min_words and run[-1]['e'] - run[0]['s'] >= min_s and \
                sum(w.get('p', 1.0) for w in run) / len(run) < thr + 0.05:     # mostly unsure, even when joined
            out.append((i, j))
    return out


# a second language the captions can show and the audience reads: English in a Hindi/Hinglish video.
# Other languages (a Japanese anime line, game audio heard as Korean) stay without captions; in tests
# their "recognised" words were loops and made-up text.
SECOND_LANGS = {'hi': {'en'}, 'en': set()}


RELISTEN_P = 0.6        # a second listen must be at least this sure (and 0.15 surer than the first)


def _looping(words):
    """Whisper's own test for a decode stuck in a loop ("कर दो कर दो कर दो ..."): the text
    compresses more than 2.4 times."""
    import zlib
    text = ' '.join(w['w'] for w in words).encode('utf-8')
    return len(text) >= 40 and len(text) / len(zlib.compress(text)) > 2.4


def _decode(model, audio, windows, lang, beam_size, keep, prompt=None, context=None):
    """Words heard in `lang` in each (lo, hi) window, kept only inside keep=(lo, hi). One fixed
    decode (temperature 0): the random retries Whisper makes otherwise gave a different answer each
    run. -> (words, mean confidence)."""
    got = []
    for lo, hi in windows:
        try:
            # only this window's audio: given the whole video (clip_timestamps), Whisper prepares all
            # of it again for every window (18 minutes for 105 stretches of an 83-minute video)
            segs, _ = model.transcribe(audio[int(lo * SR):int(hi * SR)], language=lang, beam_size=beam_size,
                                       word_timestamps=True, condition_on_previous_text=False,
                                       temperature=0.0, hotwords=prompt, initial_prompt=context)
            got += [{**_word(w), 's': round(lo + w.start, 3), 'e': round(lo + w.end, 3)}
                    for s in segs for w in (s.words or [])
                    if w.word.strip() and keep[0] <= lo + (w.start + w.end) / 2 <= keep[1]]
        except Exception:
            pass
    got = clean_words(got)                 # loops and broken characters out first
    if _looping(got):                      # stuck in a loop: heard nothing usable
        return [], 0.0
    return got, (sum(w['p'] for w in got) / len(got) if got else 0.0)


def _listen_again(model, audio, words, i0, i1, lang, beam_size):
    """The stretch heard again in `lang`: with a little room around it, then without, then as two
    halves split at its longest pause. Whisper sometimes drops a whole line for a window a few tenths
    of a second wider (a 13 s game line came back as just "Oh"), so a thin answer gets another try.
    -> (words, mean confidence), or ([], 0.0)."""
    a, b = words[i0]['s'], words[i1]['e']
    # new words only between the kept neighbours, so a word just outside is never heard twice
    keep = (max(a - 0.3, words[i0 - 1]['e']) if i0 > 0 else max(0.0, a - 0.3),
            min(b + 0.3, words[i1 + 1]['s']) if i1 + 1 < len(words) else b + 0.3)
    tries = [[(max(0.0, a - 0.3), b + 0.3)], [(a, b)]]
    if i1 > i0 + 3:
        k = max(range(i0 + 1, i1 + 1), key=lambda m: words[m]['s'] - words[m - 1]['e'])
        tries.append([(max(0.0, a - 0.2), words[k - 1]['e'] + 0.1), (words[k]['s'] - 0.1, b + 0.2)])
    best = ([], 0.0)
    for windows in tries:
        got, p = _decode(model, audio, windows, lang, beam_size, keep)
        same = lambda x, y: norm_token(x['w']) == norm_token(y['w'])
        if got and i1 + 1 < len(words) and same(got[-1], words[i1 + 1]):
            got = got[:-1]                                  # "How am" + the kept "am I meant ..."
        if got and i0 > 0 and same(got[0], words[i0 - 1]):
            got = got[1:]
        full = len(got) >= max(2, 0.25 * (b - a))          # speech is 2-3 words a second
        if full and p >= RELISTEN_P:
            return got, p
        if full and p > best[1]:
            best = (got, p)
    return best


def relisten(model, audio, words, base_lang, beam_size, sr=16000):
    """Listen again to each unsure stretch. A video transcribed as Hindi whose game character speaks
    English got that English forced into Devanagari nonsense, which became wrong captions.
    - Whisper hears English there: the stretch is decoded in English, and it replaces the nonsense
      when it is sure (0.6, and 0.15 surer than the first listen). One check first: forced into
      English, a streamer's own Hinglish comes back *translated* ("usko ghar jaana hai" -> "I have to
      go to his house"). So the stretch is also decoded in the video's own language: English speech
      comes back in English letters there ("don't push me ..."), Hinglish in Hindi letters ("इसको घर
      जाना है"). Mostly Hindi letters, heard surer than the English: no English. That decode is only
      a check, never used for captions (alone, it loops: "कर दो कर दो ...").
    - Otherwise the words are marked "unsure" and get no captions (no captions beat wrong ones; a
      game shows its own subtitles). -> (words, summary dict)."""
    found = unsure_stretches(words)
    if not found:
        return words, {}
    info = {'stretches': len(found), 'fixed': 0, 'unsure': 0, 'langs': {}}
    res, last = [], 0
    for i0, i1 in found:
        a, b = words[i0]['s'], words[i1]['e']
        lo, hi = max(0.0, a - 0.3), b + 0.3
        old_p = sum(w.get('p', 1.0) for w in words[i0:i1 + 1]) / (i1 + 1 - i0)
        new = None
        try:
            lang, prob, _ = model.detect_language(audio=audio[int(lo * sr):int(hi * sr)])
        except Exception:
            lang, prob = None, 0.0
        # English must be Whisper's top guess for the stretch (Hindi speech is guessed as Hindi, so it
        # is never turned into English); a game line mixed with music can guess as low as 0.49
        if lang and lang != base_lang and prob >= 0.3 and lang in SECOND_LANGS.get(base_lang, set()):
            got, p = _listen_again(model, audio, words, i0, i1, lang, beam_size)
            if got and p >= RELISTEN_P and p >= old_p + 0.15:
                own, own_p = _listen_again(model, audio, words, i0, i1, base_lang, beam_size)
                hindi = sum(has_devanagari(w['w']) for w in own) / len(own) if own else 0.0
                if hindi >= 0.5 and own_p > p:     # Hindi words, heard surer: the English is a translation
                    info['own'] = info.get('own', 0) + 1
                else:
                    new = [{**w, 'lang': lang} for w in got]
                    info['langs'][lang] = info['langs'].get(lang, 0) + 1
        res += words[last:i0]
        if new:
            res += new
            info['fixed'] += 1
        else:
            res += [{**w, 'unsure': True} for w in words[i0:i1 + 1]]
            info['unsure'] += 1
        last = i1 + 1
    res += words[last:]
    for cur, nxt in zip(res, res[1:]):                 # a word never runs into the next one
        if cur['e'] > nxt['s']:
            cur['e'] = round(max(cur['s'] + 0.05, nxt['s']), 3)
    return res, info


def relisten_report(info):
    if not info:
        return
    langs = ', '.join(f'{k}: {v}' for k, v in info['langs'].items())
    own = info.get('own', 0)
    print(f"   re-listened to {info['stretches']} unclear stretch(es): {info['fixed']} recognised in another "
          f"language{f' ({langs})' if langs else ''}, {info['unsure']} left without captions (game voices, "
          f"music or noise{f'; {own} of them sounded like translated speech' if own else ''})", flush=True)


def split_points(audio, piece_s=PIECE_S, search_s=90):
    """-> [(first sample, end sample), ...]: long audio in pieces of about piece_s seconds, each cut
    in the longest pause within search_s of the even split point. Short audio stays one piece."""
    import math
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    n = len(audio)
    if n <= LONG_S * SR:
        return [(0, n)]
    k = math.ceil(n / (piece_s * SR))
    cuts = []
    for i in range(1, k):
        t = i * n // k
        a, b = max(0, t - search_s * SR), min(n, t + search_s * SR)
        try:
            speech = get_speech_timestamps(audio[a:b], VadOptions(min_silence_duration_ms=100, speech_pad_ms=0))
        except Exception:
            speech = []
        gaps = [(s['end'], e['start']) for s, e in zip(speech, speech[1:])]
        if gaps:            # the longest pause; of equal pauses, the one nearest the split point
            g0, g1 = max(gaps, key=lambda g: (g[1] - g[0], -abs(a + (g[0] + g[1]) // 2 - t)))
            cut = a + (g0 + g1) // 2
        else:               # no pause found: the quietest tenth of a second
            f = SR // 10
            frames = audio[a:a + (b - a) // f * f].reshape(-1, f)
            cut = a + int(np.argmin((frames ** 2).mean(axis=1))) * f + f // 2
        cuts.append(cut)
    bounds = [0] + cuts + [n]
    return list(zip(bounds, bounds[1:]))


# ---------- stretched words: one word over several that were skipped ----------
# Whisper sometimes skips a few words and stretches the word next to them over their time: one "word"
# of 1.5-3 s where a sentence was said (a podcast clip lost "ki ye America ki chaal hai"). Forced
# alignment can't bring them back (it only re-times words that exist), so that stretch is heard again
# with a little context, and the new words replace the old ones only when they add words, have no
# stretched word left, and keep most of the old words (so a guess never replaces real words). fill_gaps
# already catches holes of 1 s or more; this catches the shorter ones it leaves.
STRETCH_PER_CHAR = 0.15    # a word is suspect when it lasts longer than max(MAX_WORD_S, 0.15 s a letter + 0.5 s)
STRETCH_BASE = 0.5
STRETCH_SPEECH = 0.5       # ... and speech fills at least half of the time after its first STRETCH_HEAD seconds
STRETCH_HEAD = 0.5
STRETCH_CONTEXT = 25       # words before the stretch given as context (keeps the case and punctuation)


def stretch_limit(w):
    return max(MAX_WORD_S, STRETCH_PER_CHAR * len(w['w']) + STRETCH_BASE)


def speech_share(audio, a, b, sr=SR):
    """Share of [a, b] that Silero VAD (inside faster-whisper) hears as speech."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    lo = max(0, int((a - 0.3) * sr))
    piece = audio[lo:int((b + 0.3) * sr)]
    if b - a <= 0 or len(piece) < sr // 4:
        return 0.0
    try:
        regs = get_speech_timestamps(piece, VadOptions(min_silence_duration_ms=150, speech_pad_ms=30))
    except Exception:
        return 0.0
    heard = sum(max(0.0, min(b, (lo + r['end']) / sr) - max(a, (lo + r['start']) / sr)) for r in regs)
    return heard / (b - a)


def stretched_words(audio, words):
    """Indexes of words that hide skipped speech: too long for their letters, with speech inside."""
    out = []
    for i, w in enumerate(words):
        if w.get('unsure') or w['e'] - w['s'] <= stretch_limit(w):
            continue
        if speech_share(audio, w['s'] + STRETCH_HEAD, w['e']) >= STRETCH_SPEECH:
            out.append(i)
    return out


def _content(ws):
    """The words that carry something: no fillers ("um", "uh") and no word said twice in a row ("I I")."""
    from .cut import FILLERS
    out = []
    for w in ws:
        t = norm_token(w['w'])
        if t and t not in FILLERS and (not out or out[-1] != t):
            out.append(t)
    return out


def _lost(old, new):
    """How many of the old words (by sound) are not found again, in order, in the new ones."""
    import difflib
    a, b = [norm_token(w['w']) for w in old], [norm_token(w['w']) for w in new]
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return len(a) - sum(blk.size for blk in m.get_matching_blocks())


def repair_stretched(model, audio, words, lang, beam_size, prompt=None, around=2, protect=()):
    """Hear each stretched word again with `around` words on each side. -> (words, [(old, new) texts]).
    A stretch that holds a word of `protect` (indexes: a hidden word, a caption fixed by hand) is left
    as it is, so nothing hidden comes back and no fix is undone."""
    sus = stretched_words(audio, words)
    if not sus:
        return words, []
    # windows of words: the suspect and `around` words either side; suspects close together share one
    spans = []
    for i in sus:
        i0, i1 = max(0, i - around), min(len(words) - 1, i + around)
        if spans and i0 <= spans[-1][1] + 1:
            spans[-1][1] = i1
        else:
            spans.append([i0, i1])
    protect = set(protect or ())
    spans = [sp for sp in spans if not protect.intersection(range(sp[0], sp[1] + 1))]
    if not spans:
        return words, []
    print(f'   listening again to {len(spans)} stretched word(s) (one word over several that were skipped)',
          flush=True)
    out, changes, last = [], [], 0
    for i0, i1 in spans:
        old = words[i0:i1 + 1]
        a, b = old[0]['s'], old[-1]['e']
        keep = (max(a - 0.05, words[i0 - 1]['e']) if i0 > 0 else max(0.0, a - 0.05),
                min(b + 0.05, words[i1 + 1]['s']) if i1 + 1 < len(words) else b + 0.05)
        context = ' '.join(w['w'] for w in words[max(0, i0 - STRETCH_CONTEXT):i0]) or None
        got, p = _decode(model, audio, [(max(0.0, a - 0.5), b + 0.5)], lang, beam_size, keep, prompt, context)
        worst_old = max(w['e'] - w['s'] for w in old)
        sure_old = [w for w in old if w['e'] - w['s'] <= stretch_limit(w)]     # the words that weren't stretched
        ok = (got and p >= 0.5
              # real words were added (fillers and stammered repeats don't count: captions leave them out)
              and len(_content(got)) > len(_content(old))
              and all(w['e'] - w['s'] <= max(stretch_limit(w), 0.6 * worst_old) for w in got)
              # and at most one of the old, well-heard words is gone (a guess never replaces real words)
              and _lost(sure_old, got) <= (1 if len(sure_old) >= 3 else 0))
        out += words[last:i0]
        if ok:
            out += got
            changes.append((' '.join(w['w'] for w in old), ' '.join(w['w'] for w in got)))
        else:
            out += old
        last = i1 + 1
    out += words[last:]
    for cur, nxt in zip(out, out[1:]):               # a word never runs into the next one
        if cur['e'] > nxt['s']:
            cur['e'] = round(max(cur['s'] + 0.05, nxt['s']), 3)
    if changes:
        print(f'   recovered words in {len(changes)} of them', flush=True)
    return out, changes


def speech_modes(model_req, lang, device):
    """The ways of running the speech model, the best first (card.Mode): on the card in full, lighter, then the
    processor. The Hinglish model stays the Hinglish model on the processor while the card is busy (about 4x the
    length of the sound, large-v3-turbo 1.5x): one transcript is never half in English letters and half in Hindi
    ones, and the work is back on the card a minute after that is free. Without a card, or with one that is no use
    (speech_alone): the processor's own model, as always."""
    if device != 'cuda':
        return [speech_alone(model_req, lang)]
    name, need = pick_model(model_req, lang, 'cuda'), card.NEED_MB
    if writes_roman(name):
        # its weights are 8-bit; as 16-bit it would need a bigger card than 4 GB
        known = name == HINGLISH_MODEL
        return [card.Mode('cuda', 'int8_float16', name, need['hinglish'] if known else None),
                card.Mode('cuda', 'int8_float16', name, need['hinglish light'] if known else None, 1, (('best_of', 1),)),
                card.Mode('cpu', 'int8', name, None, 1, (('best_of', 1),))]
    known = name == 'large-v3-turbo'
    if is_hindi(lang):
        modes = [card.Mode('cuda', 'float16', name, need['turbo'] if known else None),
                 card.Mode('cuda', 'int8_float16', name, need['turbo int8'] if known else None)]
    else:
        modes = [card.Mode('cuda', 'float16', name, need['turbo batch'] if known else None, 8),
                 card.Mode('cuda', 'int8_float16', name, need['turbo batch int8'] if known else None, 8),
                 card.Mode('cuda', 'int8_float16', name, need['turbo batch int8 small'] if known else None, 2)]
    return modes + [card.Mode('cpu', 'int8', pick_model(model_req, lang, 'cpu'), None, 8)]


def speech_alone(model_req, lang):
    """The processor's own way: there is no card, or it is broken or too small, so the work never goes back to it."""
    return card.Mode('cpu', 'int8', pick_model(model_req, lang, 'cpu'), None, 8)


def _announce(lang):
    def say(mode):
        if mode.device == 'cuda':
            speed = 'a few minutes even for a long video'
        elif is_hindi(lang):
            speed = 'on a laptop CPU 1-4x as long as the video'
        else:
            speed = 'on a laptop CPU roughly 1/5 of the video length'
        print(f'-> transcribing with whisper "{mode.name}" on {mode.device.upper()} ({speed}; '
              f'the first run also downloads the model) ...', flush=True)
    return say


def _transcribe(audio, lang, model, beam):
    """The words of the whole audio. model: a card.Speech, which repeats only the stretch it was hearing when the
    graphics card fills up; every piece before it is kept."""
    hindi = is_hindi(lang)
    model.ready()
    roman = writes_roman(model.mode.name)         # fixed from here on: the model that loaded is kept
    language = 'hi' if hindi else lang

    def beam_size():
        return beam or (5 if hindi or model.device == 'cuda' else 1)
    pieces = split_points(audio)
    if len(pieces) > 1:
        print(f'   long video: transcribing it in {len(pieces)} pieces of about '
              f'{len(audio) / SR / len(pieces) / 60:.0f} minutes (keeps memory use low)', flush=True)
    words, total, last_print = [], len(audio) / SR or 1, time.time()
    for a, b in pieces:
        # Whisper reads 30 s windows; in the last, shorter window of the audio it is given, it invents
        # words and misplaces times (tests: junk words, a lost sentence 5 s before the end). So each
        # piece hears OVERLAP_S past its cut and keeps only the words before the cut, which then lie
        # in a full window. The next piece starts right at the cut, in a pause (starts were clean).
        piece, off = audio[a:min(len(audio), b + OVERLAP_S * SR)], a / SR
        model.ready()                          # which device decides the beam size below

        def progress(t, off=off):
            nonlocal last_print
            if time.time() - last_print > 20:
                print(f'   {(off + t) / total:5.0%}  ({fmt_ts(off + t)} / {fmt_ts(total)})', flush=True)
                last_print = time.time()

        def heard(seg):
            progress(seg.end)
        if hindi and roman:
            # the Hinglish model: each piece of speech on its own (in one 30 s window it can loop)
            got = decode_in_pieces(model, piece, language, beam_size(),
                                   HINGLISH_PROMPT if lang == HINGLISH else None, progress)
        elif hindi:
            # One window at a time. Hindi in Devanagari needs 3-4x the tokens of English, so a 30 s
            # window can hit Whisper's 448-token limit: here decoding resumes where it stopped instead
            # of dropping the rest (batched mode lost whole sentences in tests), and a looping window
            # is retried at a higher temperature. VAD skips silences, where Whisper tends to invent text.
            segments, _ = model.transcribe(
                piece, progress=heard, language=language, beam_size=beam_size(), word_timestamps=True, vad_filter=True,
                condition_on_previous_text=False, hotwords=HINGLISH_PROMPT if lang == HINGLISH else None)
        else:
            # batched inference: ~2x faster than sequential on CPU with the same words (benchmarked)
            segments, _ = model.batched(piece, progress=heard, language=language, word_timestamps=True,
                                        beam_size=beam_size())
        if not (hindi and roman):
            got = [_word(w) for seg in segments for w in seg.words or [] if w.word.strip()]
        got = fill_gaps(model, piece, got, language, beam_size())
        if len(pieces) > 1:
            got = [{**w, 's': round(w['s'] + off, 3), 'e': round(min(w['e'] + off, b / SR), 3)} for w in got
                   if w['s'] + off < b / SR]
        words = join_pieces(words, got)
    words, _ = repair_stretched(model, audio, clean_words(words), language, beam_size(),
                                HINGLISH_PROMPT if lang == HINGLISH else None)
    words, info = relisten(model, audio, words, language, beam_size())
    relisten_report(info)
    if roman:
        words = [w for w in words if not is_nan(w['w'])]
    return words


def join_pieces(words, got, max_dup=3, within=3.0):
    """Words of the next piece added to the words so far. If the last 1-3 words before the cut are the
    same as the first words after it (a word's time slipped across the cut, so both pieces have it),
    one copy is kept: the next piece's, which heard it from the pause on."""
    if not words or not got:
        return words + got
    for k in range(min(max_dup, len(words), len(got)), 0, -1):
        if [norm_token(w['w']) for w in words[-k:]] == [norm_token(w['w']) for w in got[:k]] \
                and got[0]['s'] - words[-k]['s'] < within:
            words = words[:-k]
            break
    if words and words[-1]['e'] > got[0]['s']:          # a word never runs into the next one
        words[-1] = {**words[-1], 'e': round(max(words[-1]['s'] + 0.05, got[0]['s']), 3)}
    return words + got


def transcribe(wav, model_req, lang_req, device_req, beam=None):
    """-> (words, language, model, device). Uses the graphics card when it can: a busy one is waited for, and one
    that fills up in the middle costs only the stretch being heard (card.Speech), never what is written down."""
    import soundfile as sf
    audio, sr = sf.read(str(wav), dtype='float32')
    try:
        lang, ranked = resolve_language(lang_req, audio)
    except Exception as e:
        if is_network_error(e):
            die(network_help('base', e))
        raise
    if ranked and lang == HINGLISH:
        if writes_roman(pick_model(model_req, lang, gpu.pick_device(device_req))):
            print('   Hindi/Hinglish: written down in English letters by the Hinglish speech model')
        else:
            print('   Hindi/Hinglish: Hindi is written in Devanagari, English words in Roman')
    model = card.Speech(speech_modes(model_req, lang, gpu.pick_device(device_req)), announce=_announce(lang),
                        alone=speech_alone(model_req, lang))
    try:
        words = _transcribe(audio, lang, model, beam)
    except Exception as e:
        if is_network_error(e):              # the model download failed: no other device will help
            die(network_help(model.mode.name, e))
        raise
    finally:
        model.close()
    return words, lang, *model.most_used()


def sentences(words, soft_max=30, hard_max=60, gap=0.8):
    """Group words into sentence lines for Claude to read. Long sentences are only broken at a comma
    (or at hard_max), so a line end is never mistaken for a sentence end."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        end_punct = is_sentence_end(w['w'])
        long_gap = nxt is not None and nxt['s'] - w['e'] > gap
        comma_break = len(cur) >= soft_max and w['w'][-1:] in ',;:'
        if nxt is None or end_punct or long_gap or comma_break or len(cur) >= hard_max:
            text = ' '.join(x['w'] for x in cur)
            if 2 * sum(1 for x in cur if x.get('unsure')) >= len(cur):
                text = '(unclear: a game voice, music or noise) ' + text     # the recogniser was guessing
            out.append({'s': cur[0]['s'], 'e': cur[-1]['e'], 'i0': i - len(cur) + 1, 'i1': i, 'text': text})
            cur = []
    return out


def write_transcript(pdir, words, project):
    tdir = pdir / 'transcript'
    save_json(tdir / 'words.json', words)
    lines = sentences(words)
    save_json(tdir / 'sentences.json', lines)
    return render_transcript(pdir, project, lines), len(lines)


def render_transcript(pdir, project, lines):
    """transcript.txt from the sentence lines. Lines said during a break screen (see `run.py kind`)
    are replaced by one marker line, so no clip is picked from them."""
    from .kind import active_breaks, hide_breaks
    tdir = pdir / 'transcript'
    lang = project.get('language') or '-'
    if is_hindi(lang):
        lang += ('  (Hindi in English letters, written by the Hinglish speech model; captions: python run.py '
                 'romanize <project>)' if writes_roman(project.get('asr_model')) else
                 '  (Hindi in Devanagari, English words in Roman; captions: python run.py romanize <project>)')
    from . import hints
    try:
        nt = hints.notes(pdir, project)
    except Exception:
        nt = {}
    head = [f"# {project.get('title')}", f"# channel: {project.get('channel') or '-'}",
            f"# duration: {fmt_ts(project.get('duration') or max([x.get('e', 0) for x in lines] or [0]))}",
            f'# language: {lang}',
            '# format: [start_seconds-end_seconds] text   (seconds are what clips.json uses)']
    if project.get('range'):
        r0, r1 = project['range']
        head.insert(3, f"# only part of the video is written down: {fmt_ts(r0).split('.')[0]} to "
                       f"{fmt_ts(r1).split('.')[0] if r1 is not None else 'the end'} (the owner asked; clip only from it)")
    if nt:
        head.append('# ' + hints.READER_NOTE)
    breaks = active_breaks(project)
    try:
        silent = hints.silent_notes(pdir, project, lines)
    except Exception:
        silent = []
    from .quickwords import is_fast
    if is_fast(pdir):
        head.append('# Basic mode: listened the fast way. Rough words, only for finding the moments; the picked '
                    'ones are heard again carefully (python run.py hear-clips <project>).')
    body = [hints.line_text(s, nt) for s in hints.with_silent(hide_breaks(lines, breaks), silent, breaks)]
    head.append('')
    (tdir / 'transcript.txt').write_text('\n'.join(head + body) + '\n', encoding='utf-8')
    return tdir / 'transcript.txt'


WORD_BASED = ('voices.json', 'hints.json')     # made from the transcript's lines: stale after a new transcript


def forget_word_based(pdir):
    """A new transcript (--retranscribe, another part of the video): the files made from the old lines go, so
    the voices and the raised-voice hints are made again for the new lines further down (21 Dec 2026: a stream
    written down again in Hinglish kept the English run's voices, 2,127 rows for 1,987 lines)."""
    for name in WORD_BASED:
        (pdir / 'transcript' / name).unlink(missing_ok=True)


def earlier_checks(projects):
    """The language checks saved by these projects (a live stream's earlier pieces)."""
    found = (load_json(OUTPUT / name / 'project.json', {}) or {} for name in projects)
    return [p['language_check'] for p in found if p.get('language_check')]


def main():
    cfg = settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('source', help='YouTube URL or local video file')
    ap.add_argument('--model', default=cfg['model'],
                    help='whisper model: auto (default: large-v3-turbo for Hindi/Hinglish or on a GPU, '
                         'else small.en), or e.g. large-v3, medium, small')
    ap.add_argument('--lang', default=cfg['language'], help='auto (default), hinglish, en, hi, ... ')
    ap.add_argument('--device', default=cfg['device'], help='auto (default: NVIDIA GPU if usable), cuda or cpu')
    ap.add_argument('--beam', type=int, default=None, help='beam size (default 5 for Hindi or on GPU, else 1)')
    ap.add_argument('--cookies-from-browser', default=None, help='chrome / firefox / edge (if YouTube blocks)')
    ap.add_argument('--cookies', default=None, metavar='FILE',
                    help='a cookies file with your YouTube login (if YouTube blocks; cookies.txt in the ClipKaro '
                         'folder is found by itself, and used only when YouTube asks)')
    ap.add_argument('--retranscribe', action='store_true')
    ap.add_argument('--heard-before', action='append', default=[], metavar='PROJECT',
                    help=argparse.SUPPRESS)          # live clipping: the pieces of this stream before this one
    ap.add_argument('--mode', choices=['standard', 'quick'], default=None,
                    help='quick (basic mode, only when the user asked): a long Hindi / Hinglish video is heard the '
                         'fast way; standard: the careful way (the default)')
    ap.add_argument('--from', dest='start', default=None, metavar='TIME',
                    help='clip only from this time on (e.g. 20:00 or 1:05:30): only that part is written down')
    ap.add_argument('--to', dest='end', default=None, metavar='TIME',
                    help='clip only up to this time (e.g. 1:00:00 for "only the first hour")')
    ap.add_argument('--name', default=None, help='project name for a local file (default: from the file name)')
    ap.add_argument('--no-video', action='store_true',
                    help="don't download the video now (cut does it later; break screens aren't checked then)")
    a = ap.parse_args()

    video_job = None
    if is_url(a.source):
        pdir, project = download_audio(a.source, None, a.cookies_from_browser, given_cookies_file(a.cookies))
        audio_src = pdir / 'source' / project['audio']
        if not a.no_video:
            video_job = start_video_download(pdir, project)
    else:
        pdir, project = local_source(a.source, a.name)
        audio_src = Path(project['video'])
        # the microphone on its own audio track (OBS can record that): the words come from it alone
        if 'mic_track' not in project:
            try:
                project['mic_track'] = mic_track(audio_src, project['duration'])
            except Exception:
                project['mic_track'] = None
            save_json(pdir / 'project.json', project)
        if project.get('mic_track') is not None:
            print(f"-> the microphone has its own audio track (track {project['mic_track'] + 1}): "
                  'the words are written down from it, without the game sound; clips keep the full mix')

    tx = pdir / 'transcript' / 'transcript.txt'
    from . import quickwords
    wish = dict(project.get('wish') or {})
    if tx.exists() and quickwords.is_fast(pdir) and not quickwords.basic(a.mode, wish, cfg):
        print('-> this video was listened the fast way (basic mode). This run needs the careful way: listening to '
              'it again, in full')
        a.retranscribe, a.mode = True, a.mode or 'standard'
        if a.lang == 'auto' and project.get('language'):
            a.lang = project['language']          # the same video: its language is not asked about again
    if a.mode and wish.get('mode') != a.mode:        # the mode is known before listening (and `parts` keeps it)
        project['wish'] = wish = {**wish, 'mode': a.mode}
        save_json(pdir / 'project.json', project)
    # "only the first hour" / "from 20:00 to 1:10:00" (v2.8): only that part is written down; every time stays
    # on the full video's clock, so cut, the hints and the frame sheets work as for a whole video
    rng = video_range(a.start, a.end, project.get('duration'))
    if tx.exists() and not a.retranscribe and project.get('range') != rng:
        print('-> the part of the video to clip changed: writing it down again')
        a.retranscribe = True
    if tx.exists() and not a.retranscribe:
        print('-> transcript already exists (use --retranscribe to redo)')
    else:
        wav = to_wav16k(audio_src, pdir / 'source' / 'audio16k.wav', project.get('mic_track'))
        use = wav
        if rng:
            use = range_wav(wav, rng, pdir / 'source' / 'audio16k-part.wav')
            print(f"-> only part of the video: {fmt_ts(rng[0]).split('.')[0]} to "
                  f"{fmt_ts(rng[1]).split('.')[0] if rng[1] is not None else 'the end'}")
        t0 = time.time()
        asked.clear()
        asked.update(title=project.get('title'), page_language=project.get('page_language'),
                     earlier=earlier_checks(a.heard_before))
        fast = quickwords.listen(use, a.model, a.lang, a.device) \
            if quickwords.wanted(a.mode, wish, cfg, a.device) else None
        words, lang, model_name, device = fast or transcribe(use, a.model, a.lang, a.device, a.beam)
        if not words:
            die('no speech found in this video' + (' (in that part)' if rng else ''))
        if rng:
            for w in words:
                w['s'], w['e'] = round(w['s'] + rng[0], 3), round(w['e'] + rng[0], 3)
            Path(use).unlink(missing_ok=True)
        if rng:
            project['range'] = rng
        else:
            project.pop('range', None)
        project.update({'language': lang, 'asr_model': model_name, 'asr_device': device})
        check = asked.get('check')
        if check:
            project['language_check'] = check
        elif a.lang != project.get('language_check', {}).get('language'):
            project.pop('language_check', None)          # the language was said: the check's answer no longer counts
        asked.clear()
        save_json(pdir / 'project.json', project)
        quickwords.forget(pdir, bool(fast), a.model)
        tx, n = write_transcript(pdir, words, project)
        forget_word_based(pdir)
        print(f'-> {len(words)} words, {n} lines in {time.time() - t0:.0f}s')
        del words
        import gc
        gc.collect()                    # the speech model's memory is free before the sound pass

    # laughter, applause, both talking at once, lively spots: hints every video has (about 1 minute
    # for 3 hours). Never fatal: without it, clips are picked from the words alone, as in v1.1.
    try:
        from . import sound
        to_wav16k(audio_src, pdir / 'source' / 'audio16k.wav', project.get('mic_track'))
        sound.ensure(pdir)
    except Exception as e:
        print(f'   (sound cues skipped: {type(e).__name__}: {e})')

    # no captions for words made up during laughter, noise ("झाल") or in loops ("कर दो कर दो ...")
    try:
        from . import sound, tidy
        words_now = load_json(pdir / 'transcript' / 'words.json') or []
        tidied, why = tidy.tidy_words(words_now, sound.load(pdir))
        if why:
            write_transcript(pdir, tidied, load_json(pdir / 'project.json', {}) or project)
            print(f'-> tidy: {tidy.report(why)}')
    except Exception as e:
        print(f'   (tidy skipped: {type(e).__name__}: {e})')

    # what kind of video: a live stream? gameplay with a facecam? break screens to leave out?
    if not a.no_video:
        finish_video_download(pdir, video_job)
    try:
        from . import kind
        project = kind.run(pdir, load_json(pdir / 'project.json', {}) or project)
    except Exception as e:
        print(f'   (video kind check skipped: {type(e).__name__}: {e})')

    # hints next to the words: a raised voice, a shout, game sound bursts, big action on screen and, in
    # gameplay, lines in another voice than the streamer's. Never fatal: without them, clips are picked
    # from the words (and laughs) alone.
    try:
        from . import gameover, hints
        hints.ensure(pdir)
        if not a.no_video:
            gameover.ensure(pdir)                  # gameplay: WASTED / FAILED screens as lines (v2.9)
            from . import reactions               # talk videos: a strong laugh or shock without a sound (v2.12)
            reactions.ensure(pdir)
        render_transcript(pdir, project, load_json(pdir / 'transcript' / 'sentences.json') or [])
    except Exception as e:
        print(f'   (hints skipped: {type(e).__name__}: {e})')

    # frame sheets (v2.7): gameplay and streams get a frame overview, one frame every 10 s (about a minute per 4 h)
    try:
        from . import watch
        from .kind import _video_file
        now = load_json(pdir / 'project.json', {}) or project
        if not a.no_video and watch.wanted(now)[0]:
            if _video_file(pdir, now):          # never a second download here: parts or `run.py watch` make it later
                watch.overview(pdir, now)
            else:
                print('   (frame overview later: the video is not downloaded yet)')
    except (Exception, SystemExit) as e:        # die() inside must not stop fetch (v2.7.1 review)
        print(f'   (frame overview skipped: {type(e).__name__}: {e})')

    # careful listening (v2.7): a Hindi / Hinglish stream or gameplay on an NVIDIA card gets a second hearing
    try:
        from . import hearing
        ok, why = hearing.wanted(load_json(pdir / 'project.json', {}) or project, device=a.device)
        if ok and quickwords.is_fast(pdir):     # basic mode: no second hearing of the whole video
            print('-> careful listening: the picked clips are checked after `hear-clips` (`run.py rehear`); no '
                  'second hearing of the whole video in basic mode')
        elif ok:
            import subprocess
            import sys
            subprocess.run([sys.executable, '-m', 'clipper.hear', pdir.name], check=False)
    except Exception as e:
        print(f'   (second hearing skipped: {type(e).__name__}: {e})')

    print('\nDONE')
    print(f'project:    {pdir.name}')
    print(f"language:   {project.get('language')}")
    now = project.get('language_check') or {}
    if now.get('close') and now.get('language') == project.get('language'):
        print(f'   {check_line(now)}')
    print(f'transcript: {tx}')
    if quickwords.is_fast(pdir):
        print('listened:   the FAST way (basic mode): these words are only for finding the moments, and a moment can '
              'be missed. After picking: python run.py hear-clips ' + pdir.name)
    print(f'next: python run.py parts {pdir.name}   (add --at-least N / --at-most N if the user asked for a number '
          'of clips, --deep yes|no for their deep-clip answer, --mode quick only if they asked for quick)')


if __name__ == '__main__':
    # `python -m` runs this file as a second module next to the one the others import: without this, the quick
    # listen (quickwords) asked that other one about the language, without the title, and nothing was saved
    from clipper.fetch import main as run
    run()
