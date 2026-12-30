"""CK-011 Fast listening in basic mode: rough words to find the moments, never to caption them.

In basic (quick) mode a long Hindi or Hinglish video is heard the fast way: a speech model of half the size hears
the speech in full windows of up to 28 s. It takes less than half as long, and it drops more words, most of all
shouts, so:

- its words carry `"quick": true` in transcript/words.json, and transcript/heard.json says which stretches have
  been heard again the careful way;
- `python run.py hear-clips <project>` hears every picked range (and some seconds around it) the careful way, with
  exactly the steps a standard run takes, and those words take the place of the quick ones;
- `romanize`, the caption check, the word check, `cut` and `edit` refuse a clip that still holds quick words or
  reaches into a stretch that was not heard again (`refuse`).

Only with an NVIDIA card that has room, and only where the careful way would write English letters too; anything
else is heard the careful way, as before. Standard and deep mode never come here. Way back: settings.json
"basic_listening": "careful".

The listening in windows (`speech`, `windows`, `unheard`, `again`, `replaced`) follows the owner's video editor,
EditKaro (editkaro/quickwords.py).

    python run.py hear-clips <project>               every clip in clips.json
    python run.py hear-clips <project> --clips 3,7   only some
"""
import argparse
import os
import time
from pathlib import Path

from . import card, gpu
from .common import die, fmt_ts, load_json, norm_token, project_dir, save_json, settings

QUICK_MODEL = 'abhayhadez/anchor-hinglish-apex-ct2'     # 0.8 GB, Apache 2.0: Oriserve's Apex, turbo size
WINDOW_S = 28.0        # speech is joined to windows of at most this (the model always hears 30 s)
PAUSE_S = 3.0          # ... over a pause of at most this
AGAIN_S = 1.6          # speech at least this long without a word: that piece is heard once more, on its own
UNHEARD_S = 1.0
SR = 16000
PAD_S = 8.0            # a picked range is heard again with this much around it: a border can still move
CONTEXT_S = 5.0        # ... and the careful model hears this much more, so no word at an edge is cut
NEXT_S = 30.0          # two stretches nearer than this are heard together


# ---------------------------------------------------------------- is it for this video?

def basic(mode, wish, cfg=None):
    """True when quick words are good enough for this run: basic mode asked for now, no deep clips, and settings
    "basic_listening" is "fast"."""
    cfg = settings() if cfg is None else cfg
    return (mode == 'quick' and not (wish or {}).get('deep')
            and str(cfg.get('basic_listening') or 'fast').strip().lower() != 'careful')


def wanted(mode, wish, cfg=None, device=None):
    """True when this `fetch` should try the fast way: `basic`, not live clipping, and a graphics card to use. The
    language is checked in `listen`."""
    cfg = settings() if cfg is None else cfg
    if not basic(mode, wish, cfg) or os.environ.get('CLIPKARO_LIVE'):
        return False
    device = str(device or cfg.get('device') or 'auto').lower()
    return device != 'cpu' and card.allowed(cfg) and gpu.pick_device(device) == 'cuda'


def note_file(pdir):
    return Path(pdir) / 'transcript' / 'heard.json'


def note(pdir):
    return load_json(note_file(pdir), {}) or {}


def is_fast(pdir):
    """True when this video's transcript was made the fast way (stretches of it may be careful by now)."""
    return bool(note(pdir).get('quick'))


# ---------------------------------------------------------------- the first listen: the whole video

def speech(audio, most=12.0):
    """[(a, b)] seconds: where somebody speaks, a long speech split at its pauses."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    return [(r['start'] / SR, r['end'] / SR) for r in get_speech_timestamps(
        audio, VadOptions(min_silence_duration_ms=300, speech_pad_ms=150, max_speech_duration_s=most))]


def windows(regions, most=WINDOW_S, pause=PAUSE_S):
    """Pieces of speech joined to windows of at most `most` seconds, over pauses of at most `pause`."""
    out = []
    for a, b in regions:
        if out and b - out[-1][0] <= most and a - out[-1][1] <= pause:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def unheard(regions, words):
    """[(a, b)]: somebody speaks for UNHEARD_S or longer and no word is written down."""
    out, ws, k = [], sorted((w['s'], w['e']) for w in words), 0
    for a, b in regions:
        while k and ws[k - 1][1] > a:
            k -= 1
        at, j = a, k
        while j < len(ws) and ws[j][0] < b:
            if ws[j][0] - at >= UNHEARD_S:
                out.append((round(at, 2), round(ws[j][0], 2)))
            at = max(at, ws[j][1])
            j += 1
        k = j
        if b - at >= UNHEARD_S:
            out.append((round(at, 2), round(b, 2)))
    return out


def again(regions, words, least=AGAIN_S, most=12.0):
    """The pieces to hear once more: in a long window the model sometimes jumps over a sentence, mostly one in the
    other language. Alone it hears it. Neighbours are one piece."""
    out = []
    for a, b in unheard(regions, words):
        if b - a < least:
            continue
        if out and a - out[-1][1] <= 0.6 and b - out[-1][0] <= most:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _decode(model, audio, clips, prompt, progress=None):
    """The words of these windows, one after the other. Times are the audio's."""
    from .fetch import _word, is_nan
    out = []
    for a, b in clips:
        segs, _ = model.transcribe(audio[int(a * SR):int(b * SR)], language='hi', beam_size=5, word_timestamps=True,
                                   condition_on_previous_text=False, hotwords=prompt)
        out += [{**_word(w), 's': round(a + w.start, 3), 'e': round(a + w.end, 3)}
                for seg in segs for w in (seg.words or []) if w.word.strip() and not is_nan(w.word)]
        if progress:
            progress(b)
    return out


def hear_fast(audio, model, prompt=None, progress=None):
    """The quick words of the whole sound, piece by piece of twenty minutes (memory), each marked "quick"."""
    from .fetch import clean_words, join_pieces, split_points
    words = []
    for a, b in split_points(audio):
        piece, off = audio[a:b], a / SR
        some = speech(piece)
        got = _decode(model, piece, windows(some), prompt, (lambda t, off=off: progress(off + t)) if progress else None)
        for x, y in again(some, got):
            more = _decode(model, piece, [(max(0.0, x - 0.2), y + 0.2)], prompt)
            got += [w for w in more if x <= (w['s'] + w['e']) / 2 < y]
        got.sort(key=lambda w: w['s'])
        words = join_pieces(words, [{**w, 's': round(w['s'] + off, 3), 'e': round(w['e'] + off, 3)} for w in got])
    return [{**w, 'quick': True} for w in clean_words(words)]


def model_at():
    """The quick model's folder. A copy the owner's video editor already downloaded is used as it is (0.8 GB,
    never twice); else it is fetched like every other model, the first time."""
    from .models import model_path
    have = Path.home() / '.cache' / 'editkaro' / 'models' / QUICK_MODEL.split('/')[1]
    if (have / 'model.bin').exists() and (have / 'tokenizer.json').exists():
        return str(have)
    try:
        return model_path(QUICK_MODEL, attempts=1) if _downloaded() else _fetch_model()
    except Exception as e:
        raise RuntimeError(f'the model for the quick listen could not be fetched ({type(e).__name__}: {e})') from e


def _downloaded():
    try:
        import huggingface_hub
        from .models import ALLOW
        folder = huggingface_hub.snapshot_download(QUICK_MODEL, allow_patterns=ALLOW, local_files_only=True)
        return (Path(folder) / 'model.bin').exists()
    except Exception:
        return False


def _fetch_model():
    from .models import model_path
    print('-> the first time: the model for the quick listen is fetched (0.8 GB, once) ...', flush=True)
    return model_path(QUICK_MODEL)


def listen(wav, model_req, lang_req, device_req='auto'):
    """The first listen of a basic run. -> (words, language, model, device) like fetch.transcribe, or None: the
    careful way, as before (another language, no room on the card, a failure)."""
    import soundfile as sf
    from .fetch import HINGLISH, HINGLISH_PROMPT, is_hindi, pick_model, resolve_language, writes_roman
    model = None
    try:
        audio, _ = sf.read(str(wav), dtype='float32')
        lang, _ = resolve_language(lang_req, audio)
        if not is_hindi(lang) or not writes_roman(pick_model(model_req, lang, 'cuda')):
            return None          # English is fast already; captions in Hindi letters need the careful model
        need = card.NEED_MB['quick']
        if card.ask([('quick', need)], None) is None:
            print('-> the graphics card has no room for the quick listen now: listening the careful way, as always',
                  flush=True)
            return None
        model = card.Speech([card.Mode('cuda', 'int8_float16', model_at(), need)])
        model.ready()
        print(f'-> basic mode: a quick listen to the whole video, to find the moments ({len(audio) / SR / 60:.0f} '
              'minutes of sound). It can miss words, mostly shouts; the picked clips are heard again, carefully, '
              'before they get captions', flush=True)
        total, last = len(audio) / SR or 1, [time.time()]

        def progress(t):
            if time.time() - last[0] > 20:
                last[0] = time.time()
                print(f'   {t / total:5.0%}  ({fmt_ts(t)} / {fmt_ts(total)})', flush=True)
        words = hear_fast(audio, model, HINGLISH_PROMPT if lang == HINGLISH else None, progress)
    except Exception as e:
        print(f'   (the quick listen did not work: {type(e).__name__}: {e}; the careful way instead)', flush=True)
        return None
    finally:
        if model is not None:
            model.close()
    return (words, lang, QUICK_MODEL, 'cuda') if words else None


def forget(pdir, fast_now, model_req=None):
    """A new transcript: what belonged to the old one goes. `fast_now`: the new one was made the fast way."""
    pdir = Path(pdir)
    if not fast_now and not note_file(pdir).exists():
        return                                   # careful before and now: nothing changes
    for old in (pdir / 'transcript').glob('words-before-*.json'):
        old.unlink()                             # topics and deep match quotes against these words
    if fast_now:
        save_json(note_file(pdir), {'quick': True, 'model': QUICK_MODEL, 'model_req': model_req, 'careful': []})
    else:
        note_file(pdir).unlink()


# ---------------------------------------------------------------- what is careful by now

def merged(spans, gap=0.05):
    out = []
    for a, b in sorted(spans):
        if out and a - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def minus(spans, holes, least=0.05):
    """The spans without the holes."""
    out = [list(x) for x in spans]
    for x, y in holes:
        out = [p for a, b in out for p in ([a, min(b, x)], [max(a, y), b]) if p[1] - p[0] > least]
    return out


def careful_spans(pdir, words):
    """[[a, b]] whose words are careful ones: the stretches heard again, without any place a quick word still (or
    again) sits."""
    return minus(merged(note(pdir).get('careful') or []), [(w['s'], w['e']) for w in words if w.get('quick')])


def _quick_in(words, a, b):
    return any(w.get('quick') and w['e'] > a + 0.05 and w['s'] < b - 0.05 for w in words)


def open_ranges(pdir, ranges, words=None):
    """The ranges that may not be captioned yet: they hold a quick word, or (a fast transcript) reach into a stretch
    that was never heard carefully (the quick model may have written nothing there at all)."""
    if words is None:
        words = load_json(Path(pdir) / 'transcript' / 'words.json') or []
    fast = is_fast(pdir)
    done = careful_spans(pdir, words) if fast else []
    return [[a, b] for a, b in ranges
            if _quick_in(words, a, b) or (fast and not any(x <= a + 0.05 and b - 0.05 <= y for x, y in done))]


def open_clips(pdir, ids=None):
    """[(clip id, clip)] of clips.json that still need the careful listen."""
    clips = (load_json(Path(pdir) / 'clips.json', {}) or {}).get('clips', [])
    words = load_json(Path(pdir) / 'transcript' / 'words.json') or []
    if not is_fast(pdir) and not any(w.get('quick') for w in words):
        return []
    out = []
    for k, c in enumerate(clips, 1):
        cid = int(c.get('id', k))
        if (not ids or cid in ids) and open_ranges(pdir, c.get('ranges') or [], words):
            out.append((cid, c))
    return out


def refuse(pdir, ids=None):
    """Nothing that makes or checks captions works with quick words: stop with a plain message."""
    todo = open_clips(pdir, ids)
    if todo:
        nums = ','.join(str(i) for i, _ in todo)
        name = Path(pdir).name
        die(f'clip(s) {nums} still hold words from the quick listen of basic mode, or reach into a stretch that was '
            f'only heard quickly. No caption is made from those. First:  python run.py hear-clips {name} --clips {nums}')


# ---------------------------------------------------------------- the second listen: what goes into the clips

def stretches(pdir, ranges, words):
    """[[a, b]] to hear carefully now: every open range with PAD_S around it, near ones together, without what is
    careful already (a fixed or hidden word there stays as it is)."""
    need = [[max(0.0, a - PAD_S), b + PAD_S] for a, b in open_ranges(pdir, ranges, words)]
    return minus(merged(need, NEXT_S), careful_spans(pdir, words))


def replaced(old, new, a, b):
    """The words with a..b taken from the careful listen; a word at the edge is there once."""
    keep = [w for w in old if not a <= (w['s'] + w['e']) / 2 < b]
    got = [w for w in new if a <= (w['s'] + w['e']) / 2 < b]
    for side, at in ((0, a), (-1, b)):
        near = [w for w in keep if abs((w['e'] if side == 0 else w['s']) - at) < 0.6]
        if got and near and any(norm_token(w['w']) == norm_token(got[side]['w'])
                                and abs(w['s'] - got[side]['s']) < 0.8 for w in near):
            got = got[1:] if side == 0 else got[:-1]
    out = sorted(keep + got, key=lambda w: w['s'])
    for i, (x, y) in enumerate(zip(out, out[1:])):
        if x['e'] > y['s']:                      # a word never runs into the next one
            out[i] = {**x, 'e': round(max(x['s'] + 0.05, y['s']), 3)}
    return out


def careful_words(pdir, wav, spans, project, cfg=None):
    """Yields (span, words) for each span: heard with exactly the steps a standard run takes (fetch._transcribe)
    and tidied the same way, on the whole video's clock."""
    import soundfile as sf
    from . import sound, tidy
    from .fetch import _announce, _transcribe, speech_alone, speech_modes
    cfg = settings() if cfg is None else cfg
    lang = project.get('language') or 'hinglish'
    model_req = note(pdir).get('model_req') or cfg.get('model') or 'auto'
    model = card.Speech(speech_modes(model_req, lang, gpu.pick_device(cfg.get('device') or 'auto')),
                        announce=_announce(lang), alone=speech_alone(model_req, lang))
    cues = sound.load(pdir)
    try:
        for a, b in spans:
            x = max(0.0, a - CONTEXT_S)
            audio, _ = sf.read(str(wav), start=int(x * SR), stop=int((b + CONTEXT_S) * SR), dtype='float32')
            got = _transcribe(audio, lang, model, None) if len(audio) >= SR // 2 else []
            new = [{**w, 's': round(w['s'] + x, 3), 'e': round(w['e'] + x, 3)} for w in got]
            yield (a, b), tidy.tidy_words(new, cues)[0], model.most_used()
    finally:
        model.close()


def _new_word_based(pdir):
    """voices.json and hints.json are measured line by line: made again for the careful lines, so a game
    character's line is told apart as in a standard run."""
    from . import hints, voices
    tdir = Path(pdir) / 'transcript'
    had = (tdir / 'voices.json').exists()
    for name in ('voices.json', 'hints.json'):
        (tdir / name).unlink(missing_ok=True)
    try:
        hints.ensure(pdir, quiet=True)
        if had and not (tdir / 'voices.json').exists():
            voices.scan(pdir, quiet=True)
    except Exception as e:
        print(f'   (hints skipped: {type(e).__name__}: {e})')


def hear_clips(pdir, ids=None, quiet=False, hear=None):
    """Hear the picked ranges again the careful way and put those words in place of the quick ones. Saved after
    each stretch, so a stopped run goes on where it was. -> how many seconds were heard."""
    from .fetch import render_transcript, write_transcript
    pdir = Path(pdir)
    words = load_json(pdir / 'transcript' / 'words.json') or []
    ranges = [r for _, c in open_clips(pdir, ids) for r in c['ranges']]
    spans = stretches(pdir, ranges, words)
    if not spans:
        return 0.0
    total, t0 = sum(b - a for a, b in spans), time.time()
    if not quiet:
        print(f'-> the careful listen of the picked parts: {total / 60:.1f} minutes of sound in {len(spans)} '
              'stretch(es) ...', flush=True)
    from .hearing import _wav
    wav = _wav(pdir)
    project = load_json(pdir / 'project.json', {}) or {}
    for (a, b), new, (name, device) in (hear or careful_words)(pdir, wav, spans, project):
        words = replaced(load_json(pdir / 'transcript' / 'words.json') or [], new, a, b)
        first = pdir / 'transcript' / 'words-before-fixes.json'
        if first.exists():                                    # "as first heard" stays one story with words.json
            save_json(first, replaced(load_json(first) or [], new, a, b))
        project = load_json(pdir / 'project.json', {}) or {}
        project.update({'asr_model': name, 'asr_device': device})
        save_json(pdir / 'project.json', project)
        write_transcript(pdir, words, project)
        heard = note(pdir) or {'quick': True, 'model': QUICK_MODEL, 'careful': []}
        heard['careful'] = merged([*heard.get('careful', []), [round(a, 3), round(b, 3)]])
        save_json(note_file(pdir), heard)
        if not quiet:
            print(f'   {fmt_ts(a).split(".")[0]}-{fmt_ts(b).split(".")[0]}: {len(new)} words '
                  f'({time.time() - t0:.0f} s)', flush=True)
    _new_word_based(pdir)
    render_transcript(pdir, load_json(pdir / 'project.json', {}) or {},
                      load_json(pdir / 'transcript' / 'sentences.json') or [])
    if not quiet:
        print(f'-> heard in {time.time() - t0:.0f} s')
    return total


def report(pdir, ids=None):
    """What each clip says now, and the borders looked at again: the words the posting texts are written from."""
    from .cut import boundary_warnings
    pdir = Path(pdir)
    words = load_json(pdir / 'transcript' / 'words.json') or []
    lines = load_json(pdir / 'transcript' / 'sentences.json') or []
    clips = (load_json(pdir / 'clips.json', {}) or {}).get('clips', [])
    print('\n# The clips as heard carefully. Write each clip\'s hook, caption, post, emphasis, emoji and clarify from '
          'THESE words, never from the quick ones; fix a range that now starts or ends badly.')
    for k, c in enumerate(clips, 1):
        cid = int(c.get('id', k))
        if ids and cid not in ids:
            continue
        print(f'\n== clip {cid}: "{c.get("title")}"')
        for a, b in c.get('ranges') or []:
            for ln in lines:
                if 'i0' in ln and ln['e'] > a + 0.05 and ln['s'] < b - 0.05:
                    said = ' '.join(w['w'] for w in words[ln['i0']:ln['i1'] + 1]
                                    if not w.get('unsure') and w['e'] > a + 0.05 and w['s'] < b - 0.05)
                    if said:
                        print(f'[{ln["s"]:.2f}-{ln["e"]:.2f}] {said}')
        for m in boundary_warnings(c.get('ranges') or [], words):
            print(f'   WARNING clip {cid}: {m}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project')
    ap.add_argument('--clips', default=None, help='comma list of clip ids, e.g. 1,3')
    a = ap.parse_args()
    pdir = project_dir(a.project)
    if not (load_json(pdir / 'clips.json', {}) or {}).get('clips'):
        die(f'no clips.json in {pdir} yet. Pick the clips first.')
    ids = {int(x) for x in a.clips.split(',')} if a.clips else None
    if not is_fast(pdir) and not open_clips(pdir, ids):
        print('-> nothing to do: this video was not listened the fast way, its words are the careful ones')
        return
    if not hear_clips(pdir, ids):
        print('-> nothing to do: these clips were heard carefully already')
    report(pdir, ids)
    print(f'\nnext: check the borders (python run.py cut {pdir.name} --check), then the usual steps: rehear and '
          'wordcheck when fetch asked for careful listening, romanize, cut, edit')


if __name__ == '__main__':
    main()
