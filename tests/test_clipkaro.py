"""ClipKaro's own checks: python run.py test

Fast (no video, no model, no internet). They protect v1.1's behaviour (the classic captions, the
zoom rhythm, cut points on whole words, Roman Hinglish, post.json) and the upgrades since, so a
change can't break them without anyone noticing.
"""
import contextlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock
from pathlib import Path

os.environ['CLIPKARO_LOCAL_SETTINGS'] = 'off'   # your private settings (settings.local.json) stay out of the tests

from clipper import cut, fixword, kind, layout, more, plan, tidy  # noqa: E402
from clipper.fetch import unsure_stretches  # noqa: E402


def W(text, s, e, p=0.95, **kw):
    return dict(w=text, s=s, e=e, p=p, **kw)


def sentence(text, start, gap=0.08, dur=0.3, p=0.95):
    out, t = [], start
    for word in text.split():
        out.append(W(word, round(t, 3), round(t + dur, 3), p))
        t += dur + gap
    return out


def meta_for(words, duration=None, shots=None):
    duration = duration or round(words[-1]['e'] + 0.4, 3)
    return {'words': words, 'duration': duration, 'fps': 30,
            'shots': shots or [{'t0': 0.0, 't1': duration, 'mode': 'crop', 'focus': [540, 700]}],
            'splices': [], 'jumps': [], 'parts': [[0.0, duration]]}


V11 = {'look': 'classic', 'safe': False, 'hook': False, 'captions': True, 'zoom': True, 'sfx': 'none',
       'caption_y': 1270}


class V11Baseline(unittest.TestCase):
    """With the upgrades switched off, the edit is v1.1's."""

    def setUp(self):
        self.meta = meta_for(sentence('this is how the market really works for most people today. '
                                      'and nobody tells you the real reason behind it.', 0.0))

    def test_classic_captions(self):
        p = plan.build(self.meta, {'accent': '#FFD60A', 'text': '#FFFFFF', 'outline': '#000000'}, V11)
        st = p['caption_style']
        self.assertEqual((st['font'], st['size'], st['outline'], st['y']), ('Montserrat ExtraBold', 96, 8, 1270))
        self.assertTrue(st['uppercase'] and st['pop'])
        self.assertIsNone(p['hook'])
        for g in p['captions']:
            self.assertLessEqual(len(g['words']), 3)
            self.assertNotIn('y', g)                      # one fixed line, as in v1.1
            line = ' '.join(w['text'] for w in g['words'])
            self.assertLessEqual(plan.caption_width(line, st) * g.get('scale', 1), plan.MAX_CAPTION_W + 1)
            self.assertEqual(line, line.upper())

    def test_owner_defaults(self):
        # the owner's choice (2026-11-14): pauses cut, captions off faces and app buttons, emojis on;
        # no title on screen unless the message says "hook title"; background music on hold
        from clipper.common import DEFAULT_SETTINGS
        self.assertTrue(DEFAULT_SETTINGS['jump_cuts'] and DEFAULT_SETTINGS['safe_zones'] and DEFAULT_SETTINGS['emoji'])
        self.assertFalse(DEFAULT_SETTINGS['hook_title'])
        self.assertFalse(DEFAULT_SETTINGS['music'])
        self.assertEqual(DEFAULT_SETTINGS['caption_look'], 'classic')
        brand = {'accent': '#FFD60A', 'text': '#FFFFFF', 'outline': '#000000'}
        p = plan.build(self.meta, brand, {k: v for k, v in V11.items() if k != 'hook'})
        self.assertIsNone(p['hook'])
        p = plan.build(self.meta, brand, dict(V11, hook=True, hook_text='Nobody tells you this'))
        self.assertIsNotNone(p['hook'])

    def test_plain_transcript_way_back(self):
        # "hints": false gives Claude v1.1's transcript lines, without any notes
        from clipper import common, hints
        saved = common.settings
        common.settings = lambda: dict(common.DEFAULT_SETTINGS, hints=False)
        try:
            self.assertEqual(hints.notes(Path(tempfile.gettempdir()) / 'no-such-project'), {})
        finally:
            common.settings = saved
        self.assertEqual(hints.line_text({'s': 3.5, 'e': 6.25, 'text': 'hello there'}, {}), '[3.50-6.25] hello there')

    def test_zoom_rhythm(self):
        keys, cam, transitions, beats = plan.build_camera(self.meta)
        self.assertEqual(transitions[0]['kind'], 'open')
        self.assertAlmostEqual(cam[0][0], plan.OPEN_SCALE, places=2)
        starts = [t['t'] for t in transitions]
        self.assertTrue(all(b - a >= 0.5 for a, b in zip(starts, starts[1:])))

    def test_cut_snaps_to_whole_words(self):
        words = self.meta['words']
        s, e, i0, i1 = cut.snap_range(words[2]['s'] + 0.1, words[8]['e'] - 0.1, words)
        self.assertLessEqual(s, words[i0]['s'])
        self.assertGreaterEqual(e, words[i1]['e'])
        self.assertGreater(s, words[i0 - 1]['e'])


class Captions(unittest.TestCase):
    def test_no_ellipsis_shown(self):
        self.assertEqual(plan.display('like...', True), 'LIKE')
        self.assertEqual(plan.display('हाग…', False), 'हाग')
        self.assertEqual(plan.display('...so', True), 'SO')
        self.assertEqual(plan.display('…', True), '')

    def test_safe_width(self):
        words = sentence('MISUNDERSTANDINGS ABOUT INTERNATIONALISATION OVERWHELMINGLY', 0.0, dur=0.6)
        st = {'font': plan.LATIN_FONT[0], 'font_file': plan.LATIN_FONT[1], 'size': 96, 'outline': 8, 'spacing': 1}
        for g in plan.caption_groups(meta_for(words), style=st, max_w=layout.SAFE_W):
            line = ' '.join(w['text'] for w in g['words'])
            self.assertLessEqual(plan.caption_width(line, st) * g.get('scale', 1), layout.SAFE_W + 1)

    def test_hook_lines_fit(self):
        st = {'font': plan.LATIN_FONT[0], 'font_file': plan.LATIN_FONT[1], 'size': 76, 'spacing': 1, 'outline': 18}
        for text in ['PAKISTAN KA PM BANOGE?', "WHY HE KEPT A BRICK FROM BIN LADEN'S HOUSE", 'MISUNDERSTANDINGS']:
            lines, size = plan.hook_lines(text, st)
            self.assertLessEqual(len(lines), 3)
            for line in lines:
                self.assertLessEqual(plan.caption_width(line, dict(st, size=size)), layout.SAFE_W)

    def test_emoji_spot(self):
        st = {'font': plan.LATIN_FONT[0], 'font_file': plan.LATIN_FONT[1], 'size': 96, 'outline': 8, 'spacing': 1}
        words = sentence('the police are here now run', 0.0)
        caps = [{'start': 0.0, 'end': 0.7, 'words': [{'text': 'RUN'}]},
                {'start': 0.76, 'end': 2.2, 'words': [{'text': 'POLICE'}]}]
        for mode, where in (('crop', 'above'), ('facecam', 'beside')):
            shots = [{'t0': 0.0, 't1': 3.0, 'mode': mode}]
            got, missing = plan.emoji_marks([['police', '🚨']], words, caps, shots, {}, 1160, 3.0, st)
            self.assertEqual(len(got), 1, missing)
            e = got[0]
            self.assertEqual('above' if e['y'] < 1160 - 100 else 'beside', where)
            if where == 'beside':     # clear of the wider line that follows while it shows
                wide = plan.caption_width('POLICE', st)
                self.assertGreaterEqual(abs(e['x'] - 540) - plan.EMOJI_SIZE / 2, wide / 2)

    def test_own_emoji_goes_first(self):
        """v2.10.1: an emoji the owner put on a word (with its second) wins a place among the 3, on that moment."""
        st = {'font': plan.LATIN_FONT[0], 'font_file': plan.LATIN_FONT[1], 'size': 96, 'outline': 8, 'spacing': 1}
        words = sentence('one two three four five bhai six bhai', 0.0, gap=1.2)
        caps = [{'start': w['s'], 'end': w['e'] + 1.0, 'words': [{'text': w['w'].upper()}]} for w in words]
        shots = [{'t0': 0.0, 't1': 20.0, 'mode': 'crop'}]
        claude = [['one', 'a'], ['two', 'b'], ['three', 'c'], ['four', 'd']]
        got, _ = plan.emoji_marks(claude, words, caps, shots, {}, 1160, 20.0, st)
        self.assertEqual([e['char'] for e in got], ['a', 'b', 'c'])                   # as before: the first 3
        got, _ = plan.emoji_marks(claude + [['bhai', 'z', words[7]['s']]], words, caps, shots, {}, 1160, 20.0, st)
        self.assertIn('z', [e['char'] for e in got])
        self.assertEqual(next(e for e in got if e['char'] == 'z')['t0'], words[7]['s'])  # the second "bhai"

    def test_caption_part_at_a_split_keeps_the_seam(self):
        # podcast clip 10: the split starts on frame 374 (14.96 s at 25 fps) but its t0 says 14.98; the part
        # of a caption from that frame on belongs on the seam, not on the lower person's head
        shots = [{'t0': 0.0, 't1': 14.98, 'f0': 0, 'mode': 'crop'},
                 {'t0': 14.98, 't1': 20.0, 'f0': 374, 'mode': 'split'}]
        faces = {0: [(300, 300, 780, 900)], 1: [(300, 300, 780, 700), (300, 1200, 780, 1500)]}
        caps = [{'start': 14.55, 'end': 14.96, 'words': []},
                {'start': 14.96, 'end': 15.37, 'cont': True, 'y': 960, 'words': []}]
        plan.safe_caption_y(caps, shots, faces, 1270, False, None, 25)
        self.assertEqual(caps[1]['y'], 960)
        self.assertNotEqual(caps[0].get('y', 1270), 960)

    def test_hand_is_not_a_face(self):
        face, hand = (240, 139, 919, 1082), (154, 799, 727, 1510)       # a fist under the chin (PS5 clip 1)
        self.assertEqual(layout.real_faces([hand, face]), [face])
        top, bottom = (200, 100, 800, 700), (200, 1000, 800, 1600)      # two people in a split screen
        self.assertEqual(sorted(layout.real_faces([top, bottom])), [top, bottom])

    def test_text_avoids_faces(self):
        face = [(300, 400, 780, 1000)]
        y = layout.place(400, 135, face, layout.TITLE_LINES)
        self.assertGreater(abs(y - 700), 135 / 2 + 300)    # not over the face
        self.assertEqual(layout.zoomed(face, None, 30, 0, 1), face)
        grown = layout.zoomed(face, [[1.2, 540, 700]] * 40, 30, 0, 1)[0]
        self.assertLess(grown[1], 400)
        self.assertGreater(grown[3], 1000)


class Transcripts(unittest.TestCase):
    def test_tidy(self):
        real = sentence("let's go let's go let's go", 0.0, p=0.8)
        junk = sentence('कर दो कर दो कर दो', 5.0, p=0.6)
        noise = [W('झाल', 9.0, 9.2, 0.7)]
        new, why = tidy.tidy_words(real + junk + noise)
        self.assertFalse(any(w.get('unsure') for w in new[:len(real)]))
        self.assertTrue(all(w.get('unsure') for w in new[len(real):]))
        laugh, why = tidy.tidy_words(sentence('ha ha', 20.0) + sentence('that was funny', 21.0))
        self.assertTrue(laugh[0].get('unsure') and laugh[1].get('unsure'))
        self.assertFalse(laugh[2].get('unsure'))

    def test_unsure_stretch_not_hidden_by_clear_words(self):
        # a shaky game line right before clear words (the case the first version missed)
        shaky = [W(f'x{k}', 10 + 0.4 * k, 10.3 + 0.4 * k, p) for k, p in
                 enumerate([0.47, 0.24, 0.41, 0.23, 0.74, 0.29, 0.87, 0.41, 0.9, 0.66, 0.2, 0.15, 0.45, 0.46])]
        clear = sentence('naam se bula raha hai bhai ye to', shaky[-1]['e'] + 0.1, p=0.9)
        found = unsure_stretches(shaky + clear)
        self.assertTrue(found)
        i0, i1 = found[0]
        self.assertLessEqual(i0, 1)
        self.assertGreaterEqual(i1, len(shaky) - 3)
        self.assertLess(i1, len(shaky) + 2)

    def test_fixword(self):
        words = sentence('driving like a cycle path michael', 0.0)
        words[-1]['w'] = 'michael?'
        hits, n = fixword.find_all(words, 'cycle path')
        self.assertEqual((hits, n), ([3], 2))
        new, k = fixword.replace_at(words, 3, 2, 'psychopath')
        self.assertEqual([w['w'] for w in new], ['driving', 'like', 'a', 'psychopath', 'michael?'])
        self.assertEqual((new[3]['s'], new[3]['e']), (words[3]['s'], words[4]['e']))
        new, _ = fixword.replace_at(words, 5, 1, 'Michael')
        self.assertEqual(new[-1]['w'], 'Michael?')         # the punctuation stays


class StretchedWords(unittest.TestCase):
    """One word stretched over several that were skipped is heard again (roadmap item 9)."""
    def setUp(self):
        from clipper import fetch
        self.fetch = fetch
        # "ki ye America ki chaal hai" was skipped: "बात" lasts 2.6 s
        self.words = [W('ये', 0.0, 0.2), W('तो', 0.25, 0.4), W('सबको', 0.45, 0.8), W('पता', 0.85, 1.1),
                      W('बात', 1.15, 3.75), W('है', 3.8, 4.0), W('कि', 4.05, 4.2), W('अब', 4.25, 4.5)]
        self.saved = (fetch.stretched_words, fetch._decode)
        fetch.stretched_words = lambda audio, words: [i for i, w in enumerate(words) if w['e'] - w['s'] > 2]

    def tearDown(self):
        self.fetch.stretched_words, self.fetch._decode = self.saved

    def heard(self, text):
        ws = text.split()
        step = (3.75 - 0.0) / len(ws)
        self.fetch._decode = lambda *a, **k: ([W(w, round(i * step, 2), round((i + 1) * step - 0.05, 2))
                                              for i, w in enumerate(ws)], 0.8)

    def test_skipped_words_come_back(self):
        self.heard('तो सबको पता है कि ये America की चाल है बात')
        new, changes = self.fetch.repair_stretched(None, None, [dict(w) for w in self.words], 'hi', 5)
        self.assertEqual(len(changes), 1)
        self.assertIn('America', [w['w'] for w in new])
        self.assertLess(max(w['e'] - w['s'] for w in new), 2.0)

    def test_a_guess_never_replaces_real_words(self):
        self.heard('कुछ और ही बातें यहां सुनाई दे रहीं')             # none of the well-heard words again
        new, changes = self.fetch.repair_stretched(None, None, [dict(w) for w in self.words], 'hi', 5)
        self.assertEqual(changes, [])
        self.assertEqual([w['w'] for w in new], [w['w'] for w in self.words])

    def test_hidden_or_fixed_words_are_never_touched(self):
        self.heard('तो सबको पता है कि ये America की चाल है बात')
        _, changes = self.fetch.repair_stretched(None, None, [dict(w) for w in self.words], 'hi', 5, protect={3})
        self.assertEqual(changes, [])

    def test_fillers_alone_are_not_a_repair(self):
        self.heard('तो सबको um um पता पता बात')
        _, changes = self.fetch.repair_stretched(None, None, [dict(w) for w in self.words], 'hi', 5)
        self.assertEqual(changes, [])


class Hints(unittest.TestCase):
    """Sound and picture hints next to the words (roadmap items 12 and 13)."""
    def test_main_voice_and_other_voices(self):
        import numpy as np
        from clipper import voices
        rng = np.random.default_rng(0)
        streamer, game = rng.normal(size=192), rng.normal(size=192)
        prints, lines = [], []
        for i in range(60):
            base = streamer if i % 3 else game                  # 40 streamer lines, 20 game lines
            p = base + 0.3 * rng.normal(size=192)
            prints.append(p / np.linalg.norm(p))
            lines.append({'s': i * 3.0, 'e': i * 3.0 + 2.5, 'i0': 0, 'i1': 0, 'text': 'x'})
        found, labels = voices.find_voices(prints)
        self.assertGreaterEqual(len(found), 2)
        main = max(set(labels), key=labels.count)
        self.assertEqual({i for i in range(60) if labels[i] == main}, {i for i in range(60) if i % 3})
        saved = voices.prints_for
        voices.prints_for = lambda a, w, l: prints
        try:
            v = voices.analyse(None, [], lines)
        finally:
            voices.prints_for = saved
        self.assertEqual(voices.other_lines(v), {i for i in range(60) if i % 3 == 0})

    def test_raised_voice_needs_higher_and_louder(self):
        from clipper import hints
        lines = [{'s': i * 4.0, 'e': i * 4.0 + 3.0} for i in range(20)]
        levels = [(0.0, -20.0)] * 20
        levels[5] = (5.0, -12.0)            # +5 semitones, +8 dB: raised
        levels[9] = (9.0, -9.0)             # +9, +11: shouting
        levels[12] = (6.0, -20.0)           # only higher (a question): nothing
        levels[15] = (25.0, -10.0)          # +25 semitones: a pitch-tracker slip, nothing
        got = hints.raised_lines(levels, lines, None, lambda a, b: False)
        self.assertEqual([(r[0], r[2]) for r in got], [(20.0, 'voice raised'), (36.0, 'shouting')])

    def test_big_action_is_rare_and_long_enough(self):
        import numpy as np
        from clipper import motion
        track = np.ones(4 * 600, np.float32)
        track[400:420] = 10.0               # 5 s of big motion
        track[1000:1003] = 10.0             # under a second: not a moment
        got = motion.action_spans(track)
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0][0], 100.0, delta=1.0)

    def test_action_without_talking_gets_its_own_line(self):
        from clipper import hints
        spans = [(10.0, 14.0), (20.0, 24.0)]
        self.assertEqual(hints.host_line((11.0, 13.0, 'x'), spans), 0)          # said over it
        self.assertEqual(hints.host_line((9.8, 12.3, 'x'), spans), 0)           # starts just before: most is on the line
        self.assertIsNone(hints.host_line((15.0, 19.0, 'x'), spans))            # nobody talks then
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            lines = [{'s': 10.0, 'e': 14.0, 'i0': 0, 'i1': 0, 'text': 'bhai dekho'},
                     {'s': 20.0, 'e': 24.0, 'i0': 1, 'i1': 1, 'text': 'arre arre'}]
            (pdir / 'transcript' / 'motion.json').write_text(json.dumps({'v': 1, 'action': [[15.0, 18.0, 1.4]]}))
            (pdir / 'transcript' / 'cues.json').write_text(json.dumps({'v': 1, 'bursts': [[16.5, 17.5, 'explosion', 0.8]]}))
            silent = hints.silent_notes(pdir, {}, lines)
            self.assertEqual(silent, [{'s': 15.0, 'e': 18.0, 'note': '(no talking) [big action on screen ~3 s] [explosion]'}])
            shown = [hints.line_text(ln) for ln in hints.with_silent(lines, silent)]
            self.assertEqual(shown[1], '[15.00-18.00] (no talking) [big action on screen ~3 s] [explosion]')
            self.assertEqual(hints.strip_hints(shown[1].split('] ', 1)[1]).split(), [])   # nothing to quote

    def test_notes_in_a_line_and_never_in_a_quote(self):
        from clipper import hints
        ln = {'s': 12.4, 'e': 15.1, 'text': 'You call it whatever you want'}
        nt = {12.4: ('(other voice)', ['[voice raised]', '[explosion]'])}
        text = hints.line_text(ln, nt)
        self.assertEqual(text, '[12.40-15.10] (other voice) You call it whatever you want [voice raised] [explosion]')
        self.assertEqual(hints.strip_hints(text.split('] ', 1)[1]).split(), 'You call it whatever you want'.split())
        self.assertEqual(hints.line_text({'s': 1.0, 'e': 2.0, 'text': 'plain'}), '[1.00-2.00] plain')

    def test_microphone_track_chosen_only_when_clearly_alone(self):
        from clipper import fetch
        saved = (fetch.audio_tracks, fetch._track_sample, fetch.track_quiet_gap)
        try:
            fetch.audio_tracks = lambda p: [(0, ''), (1, '')]
            fetch._track_sample = lambda p, k, d: k
            fetch.track_quiet_gap = lambda k: {0: (0.7, 7.6), 1: (0.7, 26.5)}[k]
            self.assertEqual(fetch.mic_track('x', 100), 1)
            fetch.track_quiet_gap = lambda k: {0: (0.7, 7.6), 1: (0.7, 9.0)}[k]     # not clearly quieter
            self.assertIsNone(fetch.mic_track('x', 100))
            fetch.audio_tracks = lambda p: [(0, '')]
            self.assertIsNone(fetch.mic_track('x', 100))
        finally:
            fetch.audio_tracks, fetch._track_sample, fetch.track_quiet_gap = saved


class Relisten(unittest.TestCase):
    def test_hidden_words_stay_hidden(self):
        from clipper.relisten import keep_hidden
        before = [W('ye', 1.0, 1.2), dict(W('आंट्टी', 1.3, 1.6), unsure=True), W('chalo', 1.7, 2.0)]
        new = [W('ye', 1.0, 1.2), W('आंट्टी', 1.3, 1.6), W('You', 2.1, 2.3), W('chalo', 1.7, 2.0)]
        out = keep_hidden(before, new)
        self.assertEqual([w['w'] for w in out if not w.get('unsure')], ['ye', 'You', 'chalo'])


class GameVoiceCaptions(unittest.TestCase):
    """Gameplay: no captions for game characters, the streamer's words keep theirs (owner, Nov 2026)."""
    def project(self, d, kind=True, lang='hinglish'):
        pdir = Path(d)
        (pdir / 'transcript').mkdir()
        words = [W('आप', 0.0, 0.3), W('माइकल', 0.4, 0.8), W('को', 0.9, 1.0), W('बचा', 1.1, 1.4), W('लाएं।', 1.5, 2.0),
                 W('That', 3.0, 3.3), W("doesn't", 3.4, 3.7), W('sound', 3.8, 4.1), W('good.', 4.2, 4.6),
                 W('Stay', 5.0, 5.3), W('with', 5.4, 5.6), W('me.', 5.7, 5.9),
                 W('यार', 7.0, 7.3), W('but', 7.4, 7.6), W('he', 7.7, 7.8), W('broke', 7.9, 8.2), W('it.', 8.3, 8.6)]
        lines = [{'s': 0.0, 'e': 2.0, 'i0': 0, 'i1': 4, 'text': ''}, {'s': 3.0, 'e': 4.6, 'i0': 5, 'i1': 8, 'text': ''},
                 {'s': 5.0, 'e': 5.9, 'i0': 9, 'i1': 11, 'text': ''}, {'s': 7.0, 'e': 8.6, 'i0': 12, 'i1': 16, 'text': ''}]
        voices_ = {'v': 1, 'main': 0, 'voices': {}, 'lines': [[0.0, 2.0, 0, 0.8], [3.0, 4.6, None, 0.1],
                                                              [5.0, 5.9, None, None], [7.0, 8.6, None, 0.2]]}
        for name, data in (('words.json', words), ('sentences.json', lines), ('voices.json', voices_)):
            (pdir / 'transcript' / name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        project = {'language': lang, 'video_kind': {'gaming': kind, 'facecam': kind}}
        return pdir, project, words

    def test_game_lines_lose_captions_streamer_keeps_his(self):
        from clipper import voices
        with tempfile.TemporaryDirectory() as d:
            pdir, project, words = self.project(d)
            game = voices.game_words(pdir, project, words)
            self.assertEqual({words[k]['w'] for k in game},
                             {'That', "doesn't", 'sound', 'good.', 'Stay', 'with', 'me.', 'but', 'he', 'broke', 'it.'})
            self.assertNotIn(12, game)                                    # "यार": the streamer, in a mixed line
            self.assertFalse(any(k in game for k in range(5)))            # the streamer's own line

    def test_only_gameplay_with_a_hindi_streamer(self):
        from clipper import voices
        with tempfile.TemporaryDirectory() as d:
            pdir, project, words = self.project(d, kind=False)
            self.assertEqual(voices.game_words(pdir, project, words), set())
        with tempfile.TemporaryDirectory() as d:
            pdir, project, words = self.project(d, lang='en')
            self.assertEqual(voices.game_words(pdir, project, words), set())

    class FakeVocab:
        """A speech model's word pieces: these English words are one piece each, anything else three."""
        ENGLISH = set('hands up this is a stick i think that called stream rate map stay with me you know him so '
                      'good sound broke it he but'.split())

        def encode(self, text, add_special_tokens=False):
            from types import SimpleNamespace
            return SimpleNamespace(ids=[1] if text.strip() in self.ENGLISH else [1, 2, 3])

    def test_friends_hinglish_lines_are_not_english(self):
        # v2.7: on a 3-friends GTA stream these lost their captions (less common Hindi words looked English)
        from clipper import voices
        tok = self.FakeVocab()
        for line in ('Kisko khaoon?', 'Main kama loon', 'Vaah, vaah.', 'Stream par stream par rate bata',
                     'Mumbai map?', 'chale gae vaapas.'):
            self.assertFalse(voices.mostly_english(line.split(), tok), line)
        for line in ('Hands up, this is a stick up', "I think that's called stalking Mandy.", 'Stay with me.',
                     'You know him so.'):
            self.assertTrue(voices.mostly_english(line.split(), tok), line)     # game lines stay hidden

    def test_friend_unlike_the_streamer_keeps_captions(self):
        from unittest import mock
        from clipper import voices
        with tempfile.TemporaryDirectory() as d:
            pdir, project, words = self.project(d)
            words[5:9] = [W('Kisko', 3.0, 3.3), W('khaoon', 3.4, 3.7), W('bata', 3.8, 4.1), W('yaar.', 4.2, 4.6)]
            (pdir / 'transcript' / 'words.json').write_text(json.dumps(words, ensure_ascii=False), encoding='utf-8')
            with mock.patch.object(voices, 'english_tokenizer', return_value=self.FakeVocab()):
                game = voices.game_words(pdir, project, words)
            self.assertFalse(any(k in game for k in range(5, 9)))               # the friend's line keeps its captions
            self.assertTrue({9, 10, 11} <= game)                                # "Stay with me." is the game's

    def test_captions_skip_game_words(self):
        groups = plan.caption_groups(meta_for([W('Franklin', 0.0, 0.4), dict(W('Stay', 0.5, 0.8), game=True),
                                               W('sorry', 0.9, 1.2)]))
        shown = ' '.join(w['text'] for g in groups for w in g['words']).upper().split()
        self.assertEqual(shown, ['FRANKLIN', 'SORRY'])


class CaptionCheck(unittest.TestCase):
    def test_lines_as_viewers_read_them(self):
        from clipper import captions
        words = [W('फ्रैंक्लिन', 10.0, 10.4), W('को', 10.5, 10.6), W('सारी।', 10.7, 11.0),
                 dict(W('झाल', 11.2, 11.5), unsure=True), W('Stay', 12.0, 12.3), W('भाई', 13.0, 13.3)]
        lines = [{'s': 10.0, 'e': 11.5, 'i0': 0, 'i1': 3}, {'s': 12.0, 'e': 12.3, 'i0': 4, 'i1': 4},
                 {'s': 13.0, 'e': 13.3, 'i0': 5, 'i1': 5}]
        table = {'फ्रैंक्लिन': 'Franklin', 'को': 'ko', 'सारी': 'saari', 'भाई': 'bhai'}
        rows = captions.clip_lines(None, {}, {'ranges': [[9.0, 12.9]]}, words, lines, table, {4}, True)
        self.assertEqual(rows, [(10.0, 'Franklin ko saari.', 'फ्रैंक्लिन को सारी।'),   # no made-up word
                                (12.0, captions.GAME_MARK + 'Stay', 'Stay')])          # v2.7: hidden, but listed
        # v2.7: a friend speaking English, brought back by hand
        rows = captions.clip_lines(None, {}, {'ranges': [[9.0, 12.9]], 'show_captions': [[11.9, 12.5]]},
                                   words, lines, table, {4}, True)
        self.assertEqual(rows[1], (12.0, 'Stay', 'Stay'))
        rows = captions.clip_lines(None, {}, {'ranges': [[9.0, 13.5]], 'hide_captions': [[12.9, 13.4]]},
                                   words, lines, table, set(), True)
        self.assertEqual(rows[-1], (13.0, captions.GAME_MARK + 'भाई', 'भाई'))      # a game line the rule let through


class CaptionCheckRules(unittest.TestCase):
    def test_the_check_names_its_rules(self):
        from clipper import captions
        for must in ('sorry', 'names', 'digits', '2013', 'एक दिन', 'not sure'):
            self.assertIn(must, captions.RULES)


class HinglishModel(unittest.TestCase):
    """The Hinglish speech model for Hindi / Hinglish videos on an NVIDIA card (roadmap 9b)."""
    def pick(self, lang, device, **cfg):
        from clipper import common, fetch
        saved = fetch.settings
        fetch.settings = lambda: dict(common.DEFAULT_SETTINGS, **cfg)
        try:
            return fetch.pick_model('auto', lang, device)
        finally:
            fetch.settings = saved

    def test_which_model(self):
        from clipper.fetch import HINGLISH_MODEL
        self.assertEqual(self.pick('hinglish', 'cuda'), HINGLISH_MODEL)
        self.assertEqual(self.pick('hi', 'cuda'), HINGLISH_MODEL)
        self.assertEqual(self.pick('hinglish', 'cpu'), 'large-v3-turbo')         # the big model is slow there
        self.assertEqual(self.pick('en', 'cuda'), 'large-v3-turbo')              # English stays as it was
        self.assertEqual(self.pick('en', 'cpu'), 'small.en')
        self.assertEqual(self.pick('hinglish', 'cuda', hinglish_captions='devanagari'), 'large-v3-turbo')
        self.assertEqual(self.pick('hinglish', 'cuda', hinglish_model='large-v3-turbo'), 'large-v3-turbo')  # way back

    def test_silence_word_and_spelling(self):
        from clipper import fetch, romanize
        self.assertTrue(fetch.is_nan('nan') and fetch.is_nan(' Nan.') and not fetch.is_nan('naan'))
        self.assertTrue(fetch.writes_roman(fetch.HINGLISH_MODEL) and not fetch.writes_roman('large-v3-turbo'))
        table = {k: v for k, v in romanize.ROMAN_RESPELL.items() if v != k}
        out, missing = romanize.apply([W('Nahin', 0, 0.3), W('vahaan', 0.4, 0.7), W('the', 0.8, 1.0),
                                       W('VFX', 1.1, 1.4)], table)
        self.assertEqual([w['w'] for w in out], ['Nahi', 'wahan', 'the', 'VFX'])
        self.assertEqual(missing, [])


class SpeechTest(unittest.TestCase):
    def test_every_right_spelling_counts(self):
        from clipper import asrbench
        ref = asrbench.lattice_keys([['इम्प्रूव', 'improve'], ['होता', 'hota'], ['है', 'hai']])
        self.assertEqual(asrbench.lattice_wer(ref, asrbench.keys('improve hota hai')), 0.0)
        self.assertEqual(asrbench.lattice_wer(ref, asrbench.keys('इम्प्रूव होता है')), 0.0)
        self.assertAlmostEqual(asrbench.lattice_wer(ref, asrbench.keys('improve hai')), 1 / 3)


class JumpCuts(unittest.TestCase):
    def setUp(self):
        self.words = sentence('so this is the first point', 0.0) + sentence('and here is the second one', 4.0) \
            + [W('um', 7.0, 7.2)] + sentence('and the third', 7.6)

    def test_pauses_and_fillers_cut(self):
        pieces = cut.jump_pieces(0.0, self.words[-1]['e'], self.words, lambda a, b: True)
        self.assertEqual(len(pieces), 3)
        kept = [w['w'] for w in self.words for a, b in pieces if a <= w['s'] and w['e'] <= b]
        self.assertNotIn('um', kept)
        self.assertEqual(len(kept), len(self.words) - 1)

    def test_never_across_a_laugh(self):
        pieces = cut.jump_pieces(0.0, self.words[-1]['e'], self.words, lambda a, b: not (a < 3.5 and b > 2.5))
        self.assertEqual(len(pieces), 2)

    def test_voice_track_made_again_from_the_video(self):
        # a project tidied after posting keeps only video.mp4: the director must still hear who talks
        import shutil
        import subprocess
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'source').mkdir()
            video = pdir / 'source' / 'video.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=black:s=64x36:d=1', '-f', 'lavfi',
                            '-i', 'sine=f=440:d=1:sample_rate=44100', '-shortest', '-ac', '2', str(video)], check=True)
            wav = cut.audio16k(pdir, video)
            self.assertTrue(wav.exists())
            import soundfile as sf
            info = sf.info(str(wav))
            self.assertEqual((info.samplerate, info.channels), (16000, 1))

    def test_loud_clipped_sound_stays_under_the_peak_limit(self):
        # harsh, clipped sound (a phone mic): the AAC encoder adds peaks; the edit measures and limits again
        import shutil
        import subprocess
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        from clipper import edit
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / 'clip.wav', Path(d) / 'mix.m4a'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'aevalsrc=clip(4*sin(2*PI*180*t)*(0.6+0.4*sin(2*PI*3*t))\\,-1\\,1):s=48000:d=4',
                            str(src)], check=True)
            edit.encode_audio(src, [], out, 4.0)
            self.assertLessEqual(edit.true_peak(out), edit.MAX_PEAK_DB + 0.05)
            self.assertFalse(out.with_suffix('.wav').exists())

    def test_loud_first_syllable_fades_in_and_timing_kept(self):
        # v2.7: a loud sound in a clip's first milliseconds made the AAC encoder overshoot whatever the limiter
        # did (clip 149 of a GTA stream: -0.7 dB at 12 ms, with the limit tried down to -4 dB); the mix now fades
        # in over START_FADE (30 ms, not heard). Nothing else moves: same length, no shift in time, with or
        # without sound effects mixed in, and the encoded peak stays under the apps' limit
        import shutil
        import subprocess
        import numpy as np
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        from clipper import edit
        with tempfile.TemporaryDirectory() as d:
            src, cue, out = Path(d) / 'clip.wav', Path(d) / 'cue.wav', Path(d) / 'mix.wav'
            # loud from the very first sample; a short click at exactly 2.0 s to measure the timing by
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            "aevalsrc='0.9*sin(2*PI*300*t)*lt(t\\,0.3)+0.02*sin(2*PI*200*t)+0.9*between(t\\,2\\,2.002)'"
                            ':s=48000:d=3', '-ac', '2', str(src)], check=True)
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=f=900:d=0.5:sample_rate=44100',
                            str(cue)], check=True)
            cues = [{'file': 'cue.wav', 'path': str(cue), 'offset': 0.0, 'length': 0.5, 'at': 0.0, 'gain_db': -6,
                     'norm_db': 0}]
            for cc in ([], cues):
                edit.mix_audio(src, cc, out, 3.0)
                r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(out), '-f', 'f32le', '-'], capture_output=True)
                x = np.abs(np.frombuffer(r.stdout, dtype=np.float32)).reshape(-1, 2).max(axis=1)   # both channels
                self.assertAlmostEqual(len(x) / 48000, 3.0, delta=0.002)                 # nothing lost or added
                first_ms, later = x[:48].max(), x[int(0.04 * 48000):int(0.1 * 48000)].max()
                self.assertLess(first_ms, later / 10)                                    # faded in at the start
                self.assertGreater(later, 10 ** (-6 / 20))                               # then at full level
                click = 1.95 * 48000 + int(np.argmax(x[int(1.95 * 48000):int(2.05 * 48000)]))
                self.assertAlmostEqual(click / 48000, 2.0, delta=0.001)                  # no shift in time
            m4a = Path(d) / 'mix.m4a'
            edit.encode_audio(src, cues, m4a, 3.0)
            self.assertLessEqual(edit.true_peak(m4a), edit.MAX_PEAK_DB + 0.05)

    def test_gameplay_keeps_long_quiet(self):
        words = sentence('so this is the first point', 0.0) + sentence('and here is the second one', 5.0)
        quiet = words[6]['s'] - words[5]['e']                                  # 2.8 s of gameplay
        self.assertGreater(quiet, cut.GAME_PAUSE)
        self.assertEqual(len(cut.jump_pieces(0.0, words[-1]['e'], words, lambda a, b: True, cut.GAME_PAUSE)), 1)
        self.assertEqual(len(cut.jump_pieces(0.0, words[-1]['e'], words, lambda a, b: True)), 2)

    def test_never_inside_a_word_still_being_said(self):
        # clip 21 of the GTA stream: a short mark lay inside a stretched word ("kaun," held 1.5 s); the pause
        # was measured from the mark's end and the cut fell inside "kaun". Now it counts from the word's end.
        words = [W('Through', 0.0, 0.4), W('kaun,', 0.4, 2.0), W('…', 1.0, 1.2), W('chaahe', 2.4, 2.8),
                 W('kaun', 2.8, 3.0), W('kaun', 3.1, 3.6)]
        pieces = cut.jump_pieces(0.0, 3.8, words, lambda a, b: True, cut.GAME_PAUSE)
        self.assertEqual(len(pieces), 1)                      # 0.4 s after "kaun," ends: no pause to cut
        words[1]['e'] = 1.1                                   # the same with a normal "kaun,": cut as before
        self.assertEqual(len(cut.jump_pieces(0.0, 3.8, words, lambda a, b: True, cut.GAME_PAUSE)), 2)

    def test_gameplay_keeps_a_pause_with_action_on_screen(self):
        # v2.7.1, clip 143 of the GTA stream: a takedown happened in a quiet second and pause cutting took it
        # out. A pause where the picture changes a lot stays; the same pause on a still picture is cut, and
        # motion only inside the webcam box doesn't count.
        import shutil
        import subprocess
        from clipper.common import DEFAULT_SETTINGS
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        words = sentence('so this is the first', 0.0) + sentence('abey yaar ye kya ho gaya', 3.1)
        self.assertTrue(cut.JUMP_PAUSE < words[5]['s'] - words[4]['e'] < cut.GAME_PAUSE)    # a 1.3 s pause
        clip = {'ranges': [[0.0, words[-1]['e'] + 0.2]]}
        with tempfile.TemporaryDirectory() as d:
            still, action, cam_only = (Path(d) / f'{n}.mp4' for n in ('still', 'action', 'cam'))
            gray = 'color=gray:s=320x180:r=30:d=6'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', gray, '-pix_fmt', 'yuv420p', str(still)], check=True)
            # a white box swinging back and forth from 2 s to 3 s: in the game area, or only inside the cam box
            for out, x, y in ((action, '120+100*sin(t*20)', 50), (cam_only, '200+40*sin(t*20)', 100)):
                subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', gray, '-f', 'lavfi', '-i',
                                'color=white:s=70x70:r=30:d=6', '-filter_complex',
                                f"[0][1]overlay=x='{x}':y={y}:enable='between(t,2,3)'", '-pix_fmt', 'yuv420p',
                                str(out)], check=True)
            cam = {'x': 160, 'y': 90, 'w': 160, 'h': 90}
            n = lambda video, box=None: len(cut.with_jump_cuts(clip, words, {}, True,
                                                               cut.action_check(clip, video, box, (320, 180)))['ranges'])
            self.assertEqual(n(still), 2)                       # nothing happens: the pause is cut as before
            self.assertEqual(n(action), 1)                      # something happens: the pause stays
            self.assertEqual(n(cam_only, cam), 2)               # only the webcam moved: cut as before
            self.assertEqual(n(cam_only), 1)                    # (the same picture without the cam box left out)
            out = cut.with_jump_cuts(clip, words, {}, True, cut.action_check(clip, action, None, (320, 180)))
            self.assertEqual(out.get('action_kept'), 1)
        self.assertEqual(len(cut.with_jump_cuts(clip, words, {}, True)['ranges']), 2)       # no check: as before
        self.assertEqual(DEFAULT_SETTINGS['action_pauses'], 'smart')   # v2.8: picture + an event; 'keep' = this test's v2.7.1 rule
        from unittest import mock                                # one flicker (a quarter second) is not action
        calm = [(i / 4, (i + 1) / 4, 10.0) for i in range(24)]
        for spikes, expect in (({9}, False), ({9, 10}, True)):
            rows = [(a, b, 40.0 if i in spikes else c) for i, (a, b, c) in enumerate(calm)]
            with mock.patch.object(cut, 'picture_change', return_value=rows):
                self.assertEqual(cut.action_check({'ranges': [[0, 6]]}, 'v.mp4')(2.1, 3.0), expect)


class EdgeFlash(unittest.TestCase):
    """A camera cut in a piece's last frames must not show a flash of the next shot (roadmap item 17)."""
    def setUp(self):
        self.words = sentence('so this is the first point', 10.0)
        self.clip = {'ranges': [[10.0, self.words[-1]['e']]]}
        self.end = cut.snap_range(10.0, self.words[-1]['e'], self.words)[1]

    def trims(self, cut_at):
        return cut.edge_trims(self.clip, self.words, 25.0,
                              lambda t0, dur: [(t0 + i * 0.04, 0.9 if abs(t0 + i * 0.04 - cut_at) < 0.02 else 0.01)
                                               for i in range(int(dur / 0.04) + 1)])

    def test_cut_after_the_last_word_ends_the_piece_before_it(self):
        last_e = self.words[-1]['e']
        tr = list(self.trims(last_e + 0.12).values())
        self.assertEqual(len(tr), 1)
        self.assertLess(tr[0]['e'], last_e + 0.12)
        self.assertGreater(tr[0]['e'], last_e)                 # no word lost
        self.assertEqual(tr[0]['hold_out'], 0.0)

    def test_cut_during_the_last_word_holds_the_old_shot(self):
        last = self.words[-1]
        tr = list(self.trims(last['e'] - 0.1).values())[0]
        self.assertAlmostEqual(tr['e'], round(self.end, 3))   # the sound plays to the end of the word
        self.assertGreater(tr['hold_out'], 0.1)
        self.assertLessEqual(tr["hold_out"], cut.EDGE_HOLD + 0.5 / 25.0 + 1e-6)   # up to half a frame more
        f = cut.edge_hold_filter('0:v', tr, 3.0, '0h', 25)
        self.assertIn('tpad=', f)
        self.assertIn('stop_mode=clone', f)

    def test_the_held_frame_keeps_the_picture_as_long_as_the_sound(self):
        # v3.4.2, the Doomsday review of 23 Dec: on ffmpeg 7.1 the still frame was never added, the picture
        # came out 0.47 s short and the lips ran ahead of the voice. So the filter is really run here.
        import shutil
        import subprocess
        if not shutil.which('ffmpeg'):
            self.skipTest('ffmpeg not installed')
        import numpy as np
        for hi, ho in ((0.4, 0.0), (0.0, 0.4), (0.4, 0.2)):
            f = cut.edge_hold_filter('0:v', {'hold_in': hi, 'hold_out': ho}, 2.0, 'o', 25)
            r = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=64x36:rate=25:duration=2',
                                '-filter_complex', f'{f};[o]format=gray[g]', '-map', '[g]', '-f', 'rawvideo', '-'],
                               capture_output=True, check=True)
            fr = np.frombuffer(r.stdout, np.uint8).reshape(-1, 36, 64)
            self.assertEqual(len(fr), 50, (hi, ho))                      # 2 s at 25 frames a second, as the sound
            first, last = round(hi * 25), round(ho * 25)
            self.assertTrue((fr[:first + 1] == fr[0]).all(), (hi, ho))           # the still at the start
            self.assertTrue((fr[len(fr) - last - 1:] == fr[-1]).all(), (hi, ho))     # and at the end

    def test_framing_switch_never_leaves_a_sliver_at_an_edge(self):
        # podcast clip 14: the split screen switched to a speaker crop 0.3 s before the end
        shots = [{'a': 0.0, 'b': 5.0, 'mode': 'crop'}, {'a': 5.0, 'b': 9.7, 'mode': 'split'},
                 {'a': 9.7, 'b': 10.0, 'mode': 'crop'}]
        out = cut.merge_edge_slivers(shots)
        self.assertEqual([(x['a'], x['b'], x['mode']) for x in out], [(0.0, 5.0, 'crop'), (5.0, 10.0, 'split')])
        out = cut.merge_edge_slivers([{'a': 0.0, 'b': 0.2, 'mode': 'split'}, {'a': 0.2, 'b': 4.0, 'mode': 'crop'}])
        self.assertEqual([(x['a'], x['b'], x['mode']) for x in out], [(0.0, 4.0, 'crop')])
        self.assertEqual(cut.merge_edge_slivers(shots[:2]), shots[:2])     # nothing short: unchanged

    def test_a_cut_deep_in_a_kept_lead_in_or_tail_moves_nothing(self):
        # v3.4, the buggy clip of 21 Dec: an event clip starts 15 s before anyone talks, and a camera cut
        # 9 s into that quiet start moved the clip's start past it (19 s became 4 s, the event was lost)
        def scores(cut_at):
            return lambda t0, dur: [(t0 + i * 0.04, 0.9 if abs(t0 + i * 0.04 - cut_at) < 0.02 else 0.01)
                                    for i in range(int(dur / 0.04) + 1)]
        first = self.words[0]['s']
        clip = {'ranges': [[first - 15.0, self.words[-1]['e']]], 'event_at': first - 13.5}
        self.assertEqual(cut.snap_piece(clip, *clip['ranges'][0], self.words)[0], first - 15.0)
        self.assertEqual(cut.edge_trims(clip, self.words, 25.0, scores(first - 6.0)), {})
        moved = cut.edge_trims(clip, self.words, 25.0, scores(first - 14.8))     # a real flash: still fixed
        self.assertAlmostEqual(list(moved.values())[0]['s'], first - 14.8, places=2)
        # a kept tail (keep_whole: the blast after the last word) with a cut 3 s before its end
        last_e = self.words[-1]['e']
        clip = {'ranges': [[10.0, last_e + 5.0]], 'keep_whole': [[last_e, last_e + 5.0]]}
        self.assertEqual(cut.edge_trims(clip, self.words, 25.0, scores(last_e + 2.0)), {})

    def test_the_check_measures_a_kept_quiet_start(self):
        # v3.4: an Eagle Eye clip 6 s of picture before its first word, kept whole: `cut --check` said 14 s for 21 s
        first, last = self.words[0]['s'], self.words[-1]['e']
        plain = {'ranges': [[first - 6.0, last]]}
        kept = dict(plain, keep_whole=[[first - 6.0, last]])
        self.assertLess(cut.clip_length(plain, self.words), last - first + 1.0)       # trimmed to the words
        self.assertAlmostEqual(cut.clip_length(kept, self.words), last - first + 6.0, places=2)

    def test_no_cut_no_change(self):
        self.assertEqual(self.trims(-100), {})
        clip = cut.with_edge_trims(self.clip, None, self.words, 25.0) if False else self.clip
        self.assertEqual(cut.snap_piece(clip, *self.clip['ranges'][0], self.words)[1], self.end)


class Streams(unittest.TestCase):
    def test_break_markers(self):
        lines = [{'s': 0.0, 'e': 5.0, 'text': 'starting soon song'}, {'s': 200.0, 'e': 205.0, 'text': 'hello chat'}]
        out = kind.hide_breaks(lines, [{'n': 1, 'start': 0.0, 'end': 160.0, 'where': 'start'}])
        self.assertIn('marker', out[0])
        self.assertEqual(out[1]['text'], 'hello chat')

    def test_still_runs(self):
        import numpy as np
        frames = np.concatenate([np.zeros((10, 36, 64), np.float32),               # a still screen
                                 np.random.default_rng(1).uniform(0, 255, (10, 36, 64)).astype(np.float32)])
        times = np.arange(20) * 6.0
        runs = kind.still_runs(times, frames)
        self.assertEqual(runs, [(0, 9)])

    def test_friends_on_voice_chat_count_like_the_streamer(self):
        # v2.7: the helpers were told to build only on the streamer; a 3-friends stream needed it said by hand
        self.assertIn('friends', kind.RULES)
        self.assertIn('count the same', kind.RULES)
        root = Path(__file__).resolve().parent.parent / '.claude' / 'agents'
        for name in ('clipkaro-part-reader.md', 'clipkaro-critic.md'):
            self.assertIn('friend', (root / name).read_text(encoding='utf-8'), name)


class MoreClips(unittest.TestCase):
    def test_unused_ideas(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'critic').mkdir()
            ideas = [{'id': 'p1-c1', 'ranges': [[10, 40]], 'title': 'A', 'clip_score': 7.0, 'rank_score': 7.0},
                     {'id': 'p1-c2', 'ranges': [[100, 130]], 'title': 'B', 'clip_score': 6.0, 'rank_score': 6.0},
                     {'id': 'p1-c3', 'ranges': [[120, 150]], 'title': 'C', 'clip_score': 5.0, 'rank_score': 5.0},
                     {'id': 'p2-c1', 'ranges': [[300, 330]], 'title': 'D', 'clip_score': 4.0, 'rank_score': 4.0}]
            (p / 'critic' / 'critic.json').write_text(json.dumps({'clips': ideas}))
            (p / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'from': 'p1-c1', 'ranges': [[10, 40]]}]}))
            from unittest import mock
            with mock.patch.object(more, 'overlap_mode', return_value='avoid'):
                left = [x['id'] for x in more.unused(p)]
            self.assertEqual(left, ['p1-c2', 'p2-c1'])     # "avoid": C overlaps the better B
            self.assertEqual([x['id'] for x in more.unused(p)], ['p1-c2', 'p2-c1'])   # a normal video: as before
            (p / 'project.json').write_text(json.dumps({'video_kind': {'live': True}}))  # a stream (v2.7 default)
            left = [x['id'] for x in more.unused(p)]       # C shares only 10 of its 30 s with B: allowed
            self.assertEqual(left, ['p1-c2', 'p1-c3', 'p2-c1'])
            ideas.append({'id': 'p2-c2', 'ranges': [[303, 333]], 'title': 'E', 'clip_score': 3.0, 'rank_score': 3.0})
            (p / 'critic' / 'critic.json').write_text(json.dumps({'clips': ideas}))
            self.assertNotIn('p2-c2', [x['id'] for x in more.unused(p)])       # a near-copy of D: never

    def two_rounds(self, d, clips):
        """The Doomsday review of 23 Dec 2026, made small: both critic rounds name their ideas s1, s2 ..."""
        p = Path(d)
        idea = lambda i, a, title, score, **k: {'id': i, 'ranges': [[a, a + 30]], 'title': title, 'clip_score': score,
                                                'rank_score': score, **k}
        for f, doc in (('critic/old/20261223-140000', [idea('s1', 100, 'Doom', 6.0), idea('s2', 300, 'Logic', 4.8),
                                                       idea('s3', 500, 'Thanos', 5.5), idea('s4', 700, 'Thor', 5.2)]),
                       ('critic', [idea('s1', 100, 'Doom', 6.9, origin='s1'), idea('s2', 505, 'Thanos 2', 6.2, origin='s3'),
                                   idea('s3', 690, 'Thor 2', 6.9, origin='s4'), idea('s4', 705, 'Thor 3', 4.7, origin='s4')])):
            (p / f).mkdir(parents=True, exist_ok=True)
            (p / f / 'critic.json').write_text(json.dumps({'clips': doc}))
        (p / 'clips.json').write_text(json.dumps({'clips': clips}))
        return p

    def test_a_name_from_another_round_hides_nothing(self):
        # v3.4.2: the clip made from this round's "s3" (Thor) also hid the idea whose original was called "s3"
        # (Thanos, 6.2), and so on: three good ideas of the Doomsday review were never offered
        with tempfile.TemporaryDirectory() as d:
            p = self.two_rounds(d, [{'id': 1, 'from': 's1', 'ranges': [[100, 130]]},
                                    {'id': 2, 'from': 's3', 'ranges': [[690, 720]]}])
            left = more.unused(p)
            self.assertEqual([(x['id'], x['title']) for x in left], [('s2', 'Thanos 2'), ('r1-s2', 'Logic')])

    def test_the_better_of_two_repairs_of_one_idea_stays(self):
        with tempfile.TemporaryDirectory() as d:          # "Thor 3" (4.7) came later and wiped out "Thor 2" (6.9)
            p = self.two_rounds(d, [{'id': 1, 'from': 's1', 'ranges': [[100, 130]]}])
            self.assertEqual([x['title'] for x in more.ideas(p)], ['Doom', 'Thor 2', 'Thanos 2', 'Logic', 'Thor 3'])
            self.assertEqual([x['title'] for x in more.unused(p)], ['Thor 2', 'Thanos 2', 'Logic'])

    def test_a_clip_that_names_the_reader_idea_still_counts_as_cut(self):
        # a stream (overlaps allowed): the clip names the reader's "p2-c3", the critic's list calls it s1
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'critic').mkdir()
            (p / 'critic' / 'critic.json').write_text(json.dumps({'clips': [
                {'id': 's1', 'origin': 'p2-c3', 'ranges': [[10, 70]], 'title': 'A', 'clip_score': 7.0},
                {'id': 's2', 'origin': 'p2-c4', 'ranges': [[200, 240]], 'title': 'B', 'clip_score': 6.0}]}))
            (p / 'candidates.json').write_text(json.dumps([{'id': 'p2-c3', 'ranges': [[5, 80]], 'score': 9},
                                                           {'id': 'p2-c4', 'ranges': [[190, 250]], 'score': 8}]))
            (p / 'project.json').write_text(json.dumps({'video_kind': {'live': True}}))
            (p / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'from': 'p2-c3', 'ranges': [[10, 30]]}]}))
            self.assertEqual([x['title'] for x in more.unused(p)], ['B'])

    def test_overlaps_only_on_gameplay_and_streams(self):
        from unittest import mock
        from clipper import common
        podcast, stream = {'title': 'Mic Talks', 'video_kind': {}}, {'video_kind': {'live': True}}
        with mock.patch.object(common, 'settings', return_value={}):                  # the default: "streams"
            self.assertEqual((common.overlap_mode(podcast), common.overlap_mode(stream)), ('avoid', 'allow'))
        with mock.patch.object(common, 'settings', return_value={'overlap_clips': 'allow'}):
            self.assertEqual(common.overlap_mode(podcast), 'allow')
        with mock.patch.object(common, 'settings', return_value={'overlap_clips': 'avoid'}):
            self.assertEqual(common.overlap_mode(stream), 'avoid')

    def test_overlap_rule(self):
        # v2.7, overlap_clips "allow": a short and a long cut of one moment, a joined clip: fine; near-copies and
        # a fourth clip of the same seconds: not
        from clipper.common import overlap_problem
        short, long_ = [[100, 125]], [[100, 170]]
        self.assertIsNone(overlap_problem(long_, [('clip 1', short)]))
        self.assertIn('almost the same', overlap_problem([[101, 126]], [('clip 1', short)]))
        three = [('clip 1', short), ('clip 2', long_), ('clip 3', [[90, 130], [400, 420]])]
        self.assertIn('already in 3 clips', overlap_problem([[110, 200]], three))
        self.assertIn('overlaps clip 1', overlap_problem(long_, [('clip 1', short)], 'avoid'))


class ManyClips(unittest.TestCase):
    """v2.7: "no limit" / "as many as possible" / "100+": no cap, and each reader brings up to 20 ideas."""

    def test_no_limit(self):
        from types import SimpleNamespace
        from clipper import parts
        project = {'duration': 14650, 'breaks': [], 'video_kind': {}}
        t = parts.clip_target(project, 0, 14650, {}, 20)
        self.assertEqual((t['lo'], t['hi']), (3, 20))                         # the default, as before
        self.assertEqual(parts.ideas_per_part(t, 12), 5)
        t = parts.clip_target(project, 0, 14650, {'no_limit': True}, 20)
        self.assertEqual(t['hi'], parts.NO_LIMIT)                              # no cap
        self.assertGreaterEqual(t['lo'], 20)                                   # at least the usual number
        self.assertEqual(parts.ideas_per_part(t, 12), 20)
        t = parts.clip_target(project, 0, 14650, {'at_least': 100}, 20)        # "at least 100": many as well
        self.assertEqual(parts.ideas_per_part(t, 12), 20)
        a = SimpleNamespace(any_count=False, clips=None, at_least=None, at_most=None, deep=None, mode=None,
                            no_limit=True)
        self.assertEqual(parts.update_wish({'wish': {'at_most': 5}}, a), {'no_limit': True})   # no limit wins
        a = SimpleNamespace(any_count=True, clips=None, at_least=None, at_most=None, deep=None, mode=None)
        self.assertEqual(parts.update_wish({'wish': {'no_limit': True}}, a), {})                # forgotten again


class StarterSounds(unittest.TestCase):
    """v2.7: a free starter set of mood sounds (Mixkit), only for mood folders that are still empty."""

    def test_starter_set_covers_every_mood(self):
        from clipper import sfx
        self.assertEqual(set(sfx.STARTER), set(sfx.MOODS))
        for mood, items in sfx.STARTER.items():
            self.assertGreaterEqual(len(items), 2, mood)                     # so clips don't all sound alike
        self.assertIn('{id}', sfx.STARTER_URL)

    def test_own_sounds_are_never_touched_and_moods_needed(self):
        from unittest import mock
        from clipper import sfx
        with tempfile.TemporaryDirectory() as d:
            mine = Path(d)
            with mock.patch.object(sfx, 'MINE', mine), mock.patch.object(sfx, 'CATALOG', mine / '.catalog.json'):
                sfx.make_folders()
                for m in sfx.MOODS:                                          # every mood already has a sound
                    (mine / m / 'mine.mp3').write_bytes(b'x' * 10)
                with mock.patch('urllib.request.urlopen') as net:
                    self.assertEqual(sfx.starter(quiet=True), 0)
                    net.assert_not_called()
                self.assertEqual(sorted(p.name for p in (mine / 'funny').iterdir()), ['mine.mp3'])
            with mock.patch.object(sfx, 'moods_available', return_value={'funny': 3}):
                want, missing = sfx.needed([{'sfx': [[5.0, 'funny'], [9.0, 'shock']]}, {'sfx': [[2.0, 'funny']]}, {}])
            self.assertEqual(want, {'funny': 2, 'shock': 1})
            self.assertEqual(missing, ['shock'])

    def test_failed_download_comes_on_the_next_run_a_deleted_one_never(self):
        """After v3.0: a starter sound that failed to download is fetched by the next install; one the user
        deleted stays deleted; install ends on a clear [ok] / [!] line."""
        from clipper import sfx
        offline = {'2894'}                                                   # funny/boing-hit fails the first time
        asked = []

        def net(req, timeout=30):
            sid = req.full_url.rsplit('/', 1)[1].split('-')[0]
            asked.append(sid)
            if sid in offline:
                raise OSError('no internet')
            return io.BytesIO(b'x' * 3000)

        def run():
            asked.clear()
            out = io.StringIO()
            with mock.patch('urllib.request.urlopen', side_effect=net), contextlib.redirect_stdout(out):
                n = sfx.starter()
            return n, out.getvalue()

        with tempfile.TemporaryDirectory() as d:
            mine = Path(d)
            funny = mine / 'funny'
            with mock.patch.object(sfx, 'MINE', mine), mock.patch.object(sfx, 'CATALOG', mine / '.catalog.json'):
                n, said = run()
                self.assertEqual(n, 32)
                self.assertIn('[!] sound effects: 1 of 33 starter sounds could not be downloaded', said)
                self.assertFalse((funny / 'mixkit-boing-hit-2894.mp3').exists())
                (funny / 'mixkit-clown-horn-2886.mp3').unlink()             # the user didn't like this one
                offline.clear()
                n, said = run()
                self.assertEqual((n, asked), (1, ['2894']))                  # only the failed one, nothing else
                self.assertIn('[ok] sound effects: 1 starter sound downloaded', said)
                self.assertTrue((funny / 'mixkit-boing-hit-2894.mp3').exists())
                self.assertFalse((funny / 'mixkit-clown-horn-2886.mp3').exists())
                n, said = run()                                              # the next update: nothing to do
                self.assertEqual((n, asked), (0, []))
                self.assertIn('[ok] sound effects: nothing new to download', said)
                for p in (mine / 'sad').iterdir():                           # a whole mood emptied: the set again,
                    p.unlink()                                               # as before (`sfx starter` gets them back)
                self.assertEqual(run()[0], 2)
                (mine / '.starter.json').unlink()                            # set up before the log was written:
                (mine / 'shock' / 'mixkit-short-bass-hit-2299.mp3').unlink() # what is there counts as the set
                n, said = run()
                self.assertEqual((n, asked), (0, []))


class PrivateDetails(unittest.TestCase):
    """v2.7: an email address or phone number said out loud never ends up in a clip."""

    @staticmethod
    def said(text, t0=100.0, step=0.4):
        return [W(w, round(t0 + k * step, 2), round(t0 + k * step + 0.3, 2)) for k, w in enumerate(text.split())]

    def test_spelled_email_and_phone_found(self):
        from clipper import private
        words = self.said('ab mera email ID hai r k 9 dot s h a r m a 2 1 at gmail dot com yaar')
        sp = private.spans(words)
        self.assertEqual(len(sp), 1)
        self.assertLessEqual(sp[0][0], words[2]['s'])                         # from "email"
        self.assertGreaterEqual(sp[0][1], words[-2]['e'])                     # to "com"
        words = self.said('mera number hai nine eight seven six five four three two one zero theek hai')
        self.assertEqual(private.spans(words)[0][2], 'a phone number')

    def test_talk_about_email_counting_and_buttons_are_left_alone(self):
        from clipper import private
        for text in ('naam ke saath mail ID bhej do sab log jaldi bhejo bhai',          # talk about an email
                     '1 2 3 4 5 6 7 8 9 10 11 12 13',                                   # counting
                     'look at the package x dabao phir R 2 aur L 1 se aim',             # game buttons
                     'tera number 1 .5 kauri meter 1 .5 kauri meter 1 .5 kauri meter'):  # a garbled loop
            self.assertEqual(private.spans(self.said(text)), [], text)

    def test_seconds_taken_out_and_lines_hidden(self):
        from clipper import private
        sp = [(110.0, 120.0, 'a phone number')]
        self.assertEqual(private.subtract([[100.0, 130.0]], sp), [[100.0, 110.0], [120.0, 130.0]])
        self.assertEqual(private.subtract([[112.0, 118.0]], sp), [])                    # all of it private
        lines = [{'s': 100.0, 'e': 108.0, 'text': 'a'}, {'s': 109.0, 'e': 113.0, 'text': 'b'},
                 {'s': 114.0, 'e': 119.0, 'text': 'c'}, {'s': 121.0, 'e': 125.0, 'text': 'd'}]
        out = private.hide_lines(lines, sp)
        self.assertEqual([ln.get('text') for ln in out], ['a', None, 'd'])
        self.assertIn('PRIVATE DETAILS', out[1]['marker'])
        self.assertIn('2 line(s)', out[1]['marker'])
        self.assertFalse(private.enabled({'private_details': 'keep'}))                  # the way back


class CarefulListening(unittest.TestCase):
    """v2.7: noisy Hindi / Hinglish streams: two more hearings, word-check packets, answers applied safely."""

    def project(self, d):
        pdir = Path(d)
        (pdir / 'transcript').mkdir()
        words = [W('Kisko', 10.0, 10.3), W('khaao', 10.4, 10.7), W('yaar', 10.8, 11.0),
                 W('vah', 12.0, 12.2), W('bhaag', 12.3, 12.6), W('gaya', 12.7, 13.0),
                 W('Thank', 14.0, 14.2), W('you.', 14.3, 14.5),
                 W('main', 16.0, 16.2), W('aaunga', 16.3, 16.7)]
        lines = [{'s': 10.0, 'e': 11.0, 'i0': 0, 'i1': 2}, {'s': 12.0, 'e': 13.0, 'i0': 3, 'i1': 5},
                 {'s': 14.0, 'e': 14.5, 'i0': 6, 'i1': 7}, {'s': 16.0, 'e': 16.7, 'i0': 8, 'i1': 9}]
        for name, data in (('words.json', words), ('sentences.json', lines)):
            (pdir / 'transcript' / name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        (pdir / 'project.json').write_text(json.dumps({'language': 'hinglish', 'title': 'GTA stream'}))
        (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'title': 'A', 'ranges': [[9.5, 17.0]]}]}))
        return pdir

    def test_only_for_hindi_streams_on_a_graphics_card(self):
        from unittest import mock
        from clipper import gpu, hearing
        stream = {'language': 'hinglish', 'video_kind': {'live': True}}
        with mock.patch.object(gpu, 'cuda_device_count', return_value=1):
            self.assertTrue(hearing.wanted(stream, {})[0])
            self.assertFalse(hearing.wanted(dict(stream, language='en'), {})[0])
            self.assertFalse(hearing.wanted({'language': 'hinglish', 'video_kind': {}}, {})[0])    # a podcast
            self.assertFalse(hearing.wanted(stream, {'careful_listening': False})[0])           # the way back
        with mock.patch.object(gpu, 'cuda_device_count', return_value=0):
            self.assertFalse(hearing.wanted(stream, {})[0])                                     # no card: no

    def test_packets_show_three_hearings(self):
        from unittest import mock
        from clipper import hearing
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            (pdir / 'second-hearing' / 'clips').mkdir(parents=True)
            heard = {'1': [{'range': [9.5, 17.0], 'words': [['किसको', 10.0, 10.3], ['खाऊं', 10.4, 10.7]]}]}
            (pdir / 'second-hearing' / 'clips' / 'capsbro.json').write_text(json.dumps(heard, ensure_ascii=False))
            with mock.patch('clipper.voices.game_words', return_value={6, 7}):
                files = hearing.packets(pdir)
            text = files[0].read_text(encoding='utf-8')
            self.assertIn('CAPTIONS NOW', text)
            self.assertIn('[10.00] किसको खाऊं', text)                              # hearing B
            self.assertIn('(nothing heard)', text)                                 # hearing C missing
            self.assertIn('GAME [14.00-14.50] Thank you.', text)                   # hidden by the game-voice rule

    def test_answers_applied_safely(self):
        from unittest import mock
        from clipper import hearing
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            (pdir / 'wordcheck').mkdir()
            answer = [{'id': 1,
                       'fixes': [{'at': 10.4, 'wrong': 'khaao', 'right': 'khaaoon'},
                                 {'at': 16.0, 'wrong': 'main aaunga', 'right': 'main nahin aaunga'}],   # meaning flip
                       'doubts': [{'at': 12.3, 'heard': 'bhaag', 'maybe': ['bhaagh'], 'context': 'x'}],
                       'friend_english': [14.0], 'game_english': [], 'problem': None}]
            (pdir / 'wordcheck' / 'batch-01.json').write_text(json.dumps(answer))
            with mock.patch.object(hearing, 'settings', return_value={}):
                n = hearing.apply(pdir)
            words = json.loads((pdir / 'transcript' / 'words.json').read_text(encoding='utf-8'))
            self.assertEqual(words[1]['w'], 'khaaoon')                              # agreed fix written
            self.assertTrue(words[4].get('unsure'))                                 # doubt: no caption
            self.assertTrue(words[8].get('unsure') and words[9].get('unsure'))      # never a meaning flip
            self.assertEqual([w['w'] for w in words[8:10]], ['main', 'aaunga'])
            clips = json.loads((pdir / 'clips.json').read_text())['clips']
            self.assertEqual(clips[0]['show_captions'], [[13.95, 14.55]])         # a friend's English shown
            self.assertEqual((n['fixed'], n['meaning'], n['shown_lines']), (1, 1, 1))
            self.assertTrue((pdir / 'transcript' / 'words-before-wordcheck.json').exists())

    def test_ask_mode_lists_doubts_instead(self):
        from unittest import mock
        from clipper import hearing
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            (pdir / 'wordcheck').mkdir()
            (pdir / 'wordcheck' / 'batch-01.json').write_text(json.dumps(
                [{'id': 1, 'doubts': [{'at': 12.3, 'heard': 'bhaag', 'context': 'x'}]}]))
            with mock.patch.object(hearing, 'settings', return_value={'unsure_words': 'ask'}):
                hearing.apply(pdir)
            words = json.loads((pdir / 'transcript' / 'words.json').read_text(encoding='utf-8'))
            self.assertFalse(words[4].get('unsure'))                                # not hidden
            doubts = json.loads((pdir / 'word-check.json').read_text())['doubts']
            self.assertEqual((doubts[0]['heard'], doubts[0]['correct']), ('bhaag', ''))

    def test_a_models_loop_is_cut(self):
        from clipper import hearing
        ws = [['Are', 1.0, 1.1]] + [['bhai,', 1.2 + k / 10, 1.25 + k / 10] for k in range(40)] + [['itna', 6.0, 6.2]]
        out = hearing.no_loops(ws)
        self.assertEqual([w[0] for w in out], ['Are', 'bhai,', 'bhai,', 'bhai,', 'itna'])
        loop = [[t, 0, 0] for t in 'Raahul gaandhi kaary maal kar rahe the.'.split()] * 10 + [['Tabhi', 0, 0]]
        self.assertEqual(' '.join(w[0] for w in hearing.no_loops(loop)),
                         'Raahul gaandhi kaary maal kar rahe the. Tabhi')               # a phrase loop: kept once
        chant = [[t, 0, 0] for t in 'GTA six GTA six GTA six aa gaya'.split()]
        self.assertEqual(len(hearing.no_loops(chant)), 8)                                 # said three times: stays

    def test_readers_get_their_stretch_of_the_second_hearing(self):
        from clipper import hearing
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'second-hearing').mkdir()
            (pdir / 'second-hearing' / 'full.json').write_text(json.dumps(
                {'model': hearing.SECOND, 'complete': True,
                 'segments': [{'s': 5.0, 'e': 9.0, 't': 'पहले'}, {'s': 100.0, 'e': 104.0, 't': 'बाद में'}]},
                ensure_ascii=False), encoding='utf-8')
            text = hearing.part_text(pdir, 1, 2, (0.0, 50.0), (0.0, 60.0))
            self.assertIn('पहले', text)
            self.assertNotIn('बाद में', text)                                           # outside this part
            self.assertIn('Never quote it', text)


class ReleaseReviewFixes(unittest.TestCase):
    """v2.7.1 review (2026-11-21): what the review before the release found, each fixed and kept fixed."""

    @staticmethod
    def said(text, start=0.0, dur=0.3, gap=0.08):
        out, t = [], start
        for w in text.split():
            out.append(W(w, round(t, 2), round(t + dur, 2)))
            t += dur + gap
        return out

    def test_private_details_leave_everyday_talk_alone(self):
        from clipper import private
        for text in ('The number of people who quit at 25 is huge. One in two founders fail at 30, and at that point '
                     'you have maybe two options left.',
                     'My phone was dead, so I waited at the station for one hour, two hours, and at 9 I got home.',
                     'मेरा नंबर एक पे आया था, फिर दो साल बाद 2019 में मैंने एक और try किया, और 3 महीने में हो गया।',
                     'मुझे नहीं पता था कि एक दिन ऐसा होगा, दो साल पहले मैंने 5 लाख लगाए थे और 2020 में सब डूब गया',
                     'From 1999 2000 2001 the company grew very fast.'):
            self.assertEqual(private.spans(self.said(text)), [], text)
        for text in ('email ID hai x x 1 2 1 1 at the rate gmail dot com',
                     'Thik hai email ID aapki yahi sahi hai na. Haan, aman bhi baat hai 1211. 1 1. Bataana kaha aap '
                     'mujhe. AMAN. Haan. UP8. DH. YAY. 1 2 1 1.',                       # the real one, from a stream
                     'Kya tha 0 7 double 0 7 7 double 0. 77, haan, aage',
                     'mera number hai nine eight seven six five four three two one zero'):
            self.assertTrue(private.spans(self.said(text)), text)
        podcast, stream = {'title': 'Business talk', 'video_kind': {}}, {'video_kind': {'live': True}}
        self.assertFalse(private.wanted(podcast, {}))                  # gameplay and streams only, by default
        self.assertTrue(private.wanted(stream, {}))
        self.assertTrue(private.wanted(podcast, {'private_details': 'all'}))
        self.assertFalse(private.wanted(stream, {'private_details': 'keep'}))

    def test_long_clips_are_heard_in_windows(self):
        import wave
        from unittest import mock
        import numpy as np
        from clipper import hearing
        sr = 16000
        self.assertIsNone(hearing._windows(np.zeros(20 * sr, np.float32)))     # short: heard whole, as before
        audio = (np.random.default_rng(1).standard_normal(45 * sr) * 0.3).astype(np.float32)
        audio[int(24.5 * sr):int(25.5 * sr)] = 0.0                             # a pause at 25 s
        win = hearing._windows(audio)
        self.assertEqual((win[0]['start'], win[-1]['end']), (0.0, 45.0))
        odd = hearing._windows(np.zeros(650_207, np.float32))                  # 40.6379 s: never past the last sample
        self.assertLessEqual(int(odd[-1]['end'] * sr), 650_207)
        self.assertTrue(all(w['end'] - w['start'] <= 28.0 for w in win))
        self.assertTrue(24.5 <= win[0]['end'] <= 25.5)                          # split in the pause
        seen = []

        class Stub:                                    # faster-whisper's batch mode, as strict as the real one
            def batched(self, audio, **kw):
                if kw.get('clip_timestamps') is None and len(audio) / sr >= 30:
                    raise RuntimeError('No clip timestamps found.')
                seen.append(kw.get('clip_timestamps'))
                return [], None

            def close(self):
                pass
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'source').mkdir()
            with wave.open(str(pdir / 'source' / 'audio16k.wav'), 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes((audio * 20000).astype(np.int16).tobytes())
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'ranges': [[6.0, 40.0]]},
                                                                   {'id': 2, 'ranges': [[10.0, 25.0]]}]}))
            with mock.patch.object(hearing, '_speech', return_value=Stub()):
                hearing.hear_clips(pdir, quiet=True)                           # crashed on clip 1 before
        self.assertEqual(len(seen), 4)                                         # 2 clips x 2 models
        self.assertTrue(seen[0] and seen[1] is None)                           # long: windows; short: whole

    def test_never_on_the_graphics_card_when_live_or_on_the_processor(self):
        import os
        from unittest import mock
        from clipper import gpu, hearing, watch
        stream = {'language': 'hinglish', 'video_kind': {'live': True}}
        with mock.patch.object(gpu, 'cuda_device_count', return_value=1):
            self.assertTrue(hearing.wanted(stream, {})[0])
            self.assertFalse(hearing.wanted(stream, {}, device='cpu')[0])          # live clipping chose the processor
            self.assertFalse(hearing.wanted(stream, {'device': 'cpu'})[0])
            with mock.patch.dict(os.environ, {'CLIPKARO_LIVE': '1'}):
                self.assertFalse(hearing.wanted(stream, {})[0])
                self.assertFalse(watch.wanted(stream, {})[0])

    def test_no_flip_of_a_nahin_in_any_spelling(self):
        from clipper import hearing
        n = hearing._negations
        self.assertNotEqual(n("don't go"), n('go'))                                # was applied before
        self.assertNotEqual(n('nahin-aaunga'), n('aaunga'))
        self.assertNotEqual(n('main nahiii jaunga'), n('main jaunga'))
        self.assertEqual(n('main nahi aaunga'), n('main nahin aaunga'))           # a respelling keeps the meaning
        self.assertEqual(n('मैं नहीं आऊंगा'), n('main nahin aaunga'))

    def test_a_hidden_flip_stays_hidden(self):
        from unittest import mock
        from clipper import hearing
        with tempfile.TemporaryDirectory() as d:
            pdir = CarefulListening.project(None, d)
            (pdir / 'wordcheck').mkdir()
            (pdir / 'wordcheck' / 'batch-01.json').write_text(json.dumps([
                {'id': 1, 'fixes': [{'at': 16.0, 'wrong': 'main aaunga', 'right': 'main nahin aaunga'}]},
                {'id': 2, 'fixes': [{'at': 16.0, 'wrong': 'main aaunga', 'right': 'main aaoonga'},
                                    {'wrong': 'yaar', 'right': 'yar'}]}]))         # no "at": skipped, no crash
            with mock.patch.object(hearing, 'settings', return_value={}):
                hearing.apply(pdir)
            words = json.loads((pdir / 'transcript' / 'words.json').read_text(encoding='utf-8'))
            self.assertTrue(words[8].get('unsure') and words[9].get('unsure'))     # a later fix can't show it again
            self.assertTrue((pdir / 'transcript' / 'words-before-fixes.json').exists())   # words as first heard

    def test_game_line_marks_its_own_line(self):
        from unittest import mock
        from clipper import hearing
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            words = [W('bhai', 10.0, 10.4), W('chal.', 10.5, 11.0), W('Get', 11.1, 11.4), W('down!', 11.5, 12.0)]
            lines = [{'s': 10.0, 'e': 11.0, 'i0': 0, 'i1': 1}, {'s': 11.1, 'e': 12.0, 'i0': 2, 'i1': 3}]
            (pdir / 'transcript' / 'words.json').write_text(json.dumps(words))
            (pdir / 'transcript' / 'sentences.json').write_text(json.dumps(lines))
            (pdir / 'project.json').write_text('{}')
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'ranges': [[9.5, 12.5]]}]}))
            (pdir / 'wordcheck').mkdir()
            (pdir / 'wordcheck' / 'batch-01.json').write_text(json.dumps([{'id': 1, 'game_english': [11.1]}]))
            with mock.patch.object(hearing, 'settings', return_value={}):
                hearing.apply(pdir)
            clip = json.loads((pdir / 'clips.json').read_text())['clips'][0]
            self.assertEqual(clip['hide_captions'], [[11.05, 12.05]])              # not the friend's line before it

    def events(self, clips, events, cfg=None):
        from unittest import mock
        from clipper import watch
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'frames').mkdir()
            (pdir / 'project.json').write_text(json.dumps({'duration': 600.0}))
            (pdir / 'clips.json').write_text(json.dumps({'clips': clips}))
            (pdir / 'frames' / 'events.json').write_text(json.dumps(
                [dict({'spot': 1, 'where': 'game', 'title': 'Crash', 'why': 'x'}, **e) for e in events]))
            with mock.patch.object(watch, 'settings', return_value=cfg or {}), \
                    mock.patch.object(watch, '_video', return_value=None), mock.patch.object(watch, 'exact_sheet'):
                done = watch.apply_events(pdir)
            return [(what, cid) for what, cid, _ in done], json.loads((pdir / 'clips.json').read_text())['clips'] \
                if done else clips

    def test_event_starts(self):
        ev = {'event_at': 100.0, 'end': 130.0}
        done, clips = self.events([{'id': 1, 'ranges': [[102.0, 130.0]]}], [ev])
        self.assertEqual(done, [('starts at its event', 1)])                      # 2 s after: it gets its lead-in
        self.assertEqual(clips[0]['ranges'][0][0], 98.5)
        done, _ = self.events([{'id': 1, 'ranges': [[60.0, 120.0]]}, {'id': 2, 'ranges': [[118.0, 150.0]]}], [ev])
        self.assertEqual(done, [('already shows it', 1)])                         # never a second clip of it
        done, _ = self.events([{'id': 1, 'ranges': [[125.0, 210.0]]}], [ev])
        self.assertEqual(done, [('reaction clip kept', 1)])                       # would pass 90 s
        done, _ = self.events([{'id': 1, 'ranges': [[110.0, 140.0]]}], [ev], {'event_lead_in': False})
        self.assertEqual(done, [('reaction clip kept', 1)])                       # no near-copy next to it
        done, clips = self.events([], [{'event_at': 300.0, 'end': 500.0}, {'event_at': 599.5, 'end': 640.0}])
        self.assertEqual(done, [('new clip', 1)])                                 # past the end: nothing
        self.assertEqual(clips[0]['ranges'], [[298.5, 388.5]])                    # at most 90 s

    def test_joined_clips_dont_say_so_in_posts(self):
        import contextlib
        import io
        from unittest import mock
        from clipper import common, post
        line = 'From 3 moments of the full video: 2:30:20 · 2:52:29 · 2:53:36'
        clip = {'id': 1, 'title': 'Club Ki Talash', 'ranges': [[0.0, 20.0]], 'deep': {'moments': ['2:30:20']},
                'caption': f'{line}\nClub dhoondha, jannat mil gayi #GTA6\nFull video: https://www.twitch.tv/videos/1',
                'post': {'youtube': {'title': 'Club Dhoondha, Jannat Mili | GTA 6 Hindi #Shorts (3 moments joined)',
                                     'description': f'{line}\nStory missions skip karke club pahunch gaye.'},
                         'instagram': {'caption': f'{line}\nYah to jannat aa gaya 😍 #GTA6'}}}
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'edited').mkdir()
            (pdir / 'edited' / '01-club.mp4').write_bytes(b'')
            (pdir / 'clips.json').write_text(json.dumps({'clips': [clip]}, ensure_ascii=False), encoding='utf-8')
            (pdir / 'project.json').write_text('{}')
            saved = common.settings
            try:
                for joined in (None, True):
                    common.settings = lambda: dict(common.DEFAULT_SETTINGS, **({} if joined is None else
                                                                               {'joined_note': joined}))
                    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()), \
                            mock.patch.object(post, 'settings', common.settings):
                        c = post.build(pdir)[0]['clips'][0]
                    texts = [c['caption'], c['text']['youtube']['title'], c['text']['youtube']['description'],
                             c['text']['instagram']['caption']]
                    if joined is None:                    # the default: for us, not for viewers
                        self.assertFalse(any('moments' in t for t in texts), texts)
                        self.assertEqual(c['text']['youtube']['title'], 'Club Dhoondha, Jannat Mili | GTA 6 Hindi #Shorts')
                        self.assertEqual(c['caption'], 'Club dhoondha, jannat mil gayi #GTA6\n'
                                                       'Full video: https://www.twitch.tv/videos/1')
                    else:                                 # the way back
                        self.assertTrue(all('moments' in t for t in texts))
            finally:
                common.settings = saved

    def test_frame_sheets_safe_on_windows(self):
        import numpy as np
        from clipper import watch
        from clipper.common import imwrite
        self.assertIsNone(watch.compose([], Path(tempfile.gettempdir()) / 'none.jpg'))   # no frames: no sheet, no crash
        src = Path(watch.__file__).read_text(encoding='utf-8')
        self.assertNotIn('cv2.imread(', src)              # OpenCV's own file calls fail on Hindi letters on Windows
        self.assertNotIn('cv2.imwrite(', src)
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'gta-6-दिन-एक'
            folder.mkdir()
            imwrite(folder / 'f.jpg', np.full((180, 320, 3), 90, np.uint8))
            self.assertTrue(watch.compose([(folder / 'f.jpg', '0:10', True, 'bhaag', False)], folder / 'sheet.jpg'))


class PartOfVideo(unittest.TestCase):
    """v2.8: "only the first hour" writes down and clips only that part, on the full video's clock."""

    def test_times(self):
        from clipper.fetch import parse_time
        for text, secs in (('1:05:30', 3930), ('20:00', 1200), ('90', 90), ('1h', 3600), ('1h30m', 5400),
                           ('45m', 2700), ('30s', 30), (None, None), ('', None)):
            self.assertEqual(parse_time(text), secs, text)
        with self.assertRaises(SystemExit):
            parse_time('soon')

    def test_ranges(self):
        from clipper.fetch import video_range
        self.assertIsNone(video_range(None, None, 3600))                          # the whole video, as before
        self.assertEqual(video_range(None, '1:00:00', 14650), [0.0, 3600.0])      # "only the first hour"
        self.assertEqual(video_range('20:00', '1:10:00', 14650), [1200.0, 4200.0])
        self.assertEqual(video_range('2:00:00', None, 14650), [7200.0, 14650.0])  # to the end
        self.assertEqual(video_range(None, '9:00:00', 3600), [0.0, 3600.0])       # never past the end
        with self.assertRaises(SystemExit):
            video_range('10:00', '10:20', 3600)                                   # too short

    def test_transcript_says_which_part(self):
        from clipper import fetch
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            words = sentence('this part was asked for by the owner.', 3600.0)
            project = {'title': 'Stream', 'language': 'en', 'duration': 14650, 'range': [3600.0, 7200.0]}
            tx, _ = fetch.write_transcript(pdir, words, project)
            head = Path(tx).read_text(encoding='utf-8')
        self.assertIn('only part of the video is written down: 1:00:00 to 2:00:00', head)


class ReactionWords(unittest.TestCase):
    """v2.8: reaction words on the frame sheets are whole words, in English and Hindi letters."""

    def test_whole_words_both_scripts(self):
        from clipper.common import norm_token
        from clipper.watch import reaction_word
        said = lambda t: reaction_word(' '.join(norm_token(w) for w in t.split()))    # noqa: E731
        self.assertEqual(said('aag lag gayi'), 'aag')
        self.assertIsNone(said('aage chalo bhai'))                 # was "AAG" (fire) before v2.8
        self.assertIsNone(said('bachpan mein'))                    # was "BACH"
        self.assertEqual(said('Bhaago bhai!'), 'bhaago')
        self.assertEqual(said('kya kar raha hai'), 'kya kar')
        self.assertEqual(said('भाग भाई'), 'bhaag')                 # Hindi letters, written in English letters
        self.assertEqual(said('क्या हो गया यार'), 'kya ho gaya')
        self.assertIsNone(said('आगे चलो'))


class WordCheckAnswers(unittest.TestCase):
    """v2.8: "word check done" applies the owner's corrections from word-check.json ("unsure_words": "ask")."""

    def test_answers_applied(self):
        from clipper import hearing
        with tempfile.TemporaryDirectory() as d:
            pdir = CarefulListening.project(None, d)
            (pdir / 'word-check.json').write_text(json.dumps({'doubts': [
                {'at': 12.3, 'heard': 'bhaag', 'correct': 'bhaago'},          # what was really said
                {'at': 10.4, 'heard': 'khaao', 'correct': '-'},               # no caption
                {'at': 16.0, 'heard': 'main aaunga', 'correct': ''}]}))      # it was right
            n = hearing.apply_answers(pdir)
            words = json.loads((pdir / 'transcript' / 'words.json').read_text(encoding='utf-8'))
            doubts = json.loads((pdir / 'word-check.json').read_text())['doubts']
        self.assertEqual((n['fixed'], n['hidden'], n['left'], n['clips']), (1, 1, 1, [1]))
        self.assertEqual(words[4]['w'], 'bhaago')
        self.assertTrue(words[1].get('unsure'))
        self.assertEqual([w['w'] for w in words[8:10]], ['main', 'aaunga'])
        self.assertTrue(doubts[0].get('done') and not doubts[2].get('done'))


class SmartActionPauses(unittest.TestCase):
    """v2.8: a gameplay pause stays only when the picture changes a lot AND something happened (a game sound
    burst around it, or a reaction right after it); a camera swing alone is cut like any pause."""

    def test_event_signs(self):
        from clipper import cut, sound
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            words = (sentence('chalo aage chalte hain', 0.0) + sentence('ye kya ho gaya bhai', 10.0)
                     + sentence('theek hai', 30.0))
            lines = [{'s': 0.0, 'e': 1.5, 'i0': 0, 'i1': 3}, {'s': 10.0, 'e': 11.9, 'i0': 4, 'i1': 8},
                     {'s': 30.0, 'e': 30.7, 'i0': 9, 'i1': 10}]
            (pdir / 'transcript' / 'cues.json').write_text(json.dumps(
                {'v': sound.CUES_V, 'bursts': [[20.0, 20.6, 'explosion']], 'laughter': []}))
            (pdir / 'transcript' / 'hints.json').write_text(json.dumps({'raised': []}))
            happened = cut.event_signs(pdir, words, lines)
        self.assertTrue(happened(8.0, 9.6))           # "ye kya ho gaya" right after: the takedown stays
        self.assertTrue(happened(19.5, 21.0))         # an explosion in the pause
        self.assertFalse(happened(2.0, 4.0))          # a camera swing with nothing after it
        swing = lambda a, b: True                     # noqa: E731  (the picture changes a lot everywhere)
        both = cut.smart_moving(swing, happened)
        self.assertEqual((both(8.0, 9.6), both(2.0, 4.0)), (True, False))
        self.assertIsNone(cut.smart_moving(None, happened))

    def test_a_shout_after_the_pause(self):
        """A voice 6 dB or more above the talk around it counts (a friend's shout); excited talk (+3 dB) doesn't."""
        import wave
        import numpy as np
        from clipper import cut, sound
        sr = 16000
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            (pdir / 'source').mkdir()
            words = sentence('chalo aage chalte hain yaar dekh', 0.0) + sentence('haan bhai', 10.0) \
                + sentence('acha theek', 20.0)
            x = np.zeros(30 * sr, np.float32)
            tone = lambda a, b, amp: x.__setitem__(slice(int(a * sr), int(b * sr)),       # noqa: E731
                                                   amp * np.sin(np.arange(int(b * sr) - int(a * sr)) * 0.05))
            for w in words:
                tone(w['s'], w['e'], 0.1)
            tone(10.0, 10.8, 0.1 * 10 ** (8 / 20))     # +8 dB after the pause 8.0-10.0: a shout
            tone(20.0, 20.8, 0.1 * 10 ** (3 / 20))     # +3 dB after the pause 18.0-20.0: excited talk
            with wave.open(str(pdir / 'source' / 'audio16k.wav'), 'wb') as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(sr)
                f.writeframes((x * 32767).astype(np.int16).tobytes())
            (pdir / 'transcript' / 'cues.json').write_text(json.dumps({'v': sound.CUES_V, 'bursts': [], 'laughter': []}))
            (pdir / 'transcript' / 'hints.json').write_text(json.dumps({'raised': []}))
            happened = cut.event_signs(pdir, words, [])
            self.assertTrue(happened(8.0, 10.0))
            self.assertFalse(happened(18.0, 20.0))

    def test_default_and_way_back(self):
        from clipper.common import DEFAULT_SETTINGS
        self.assertEqual(DEFAULT_SETTINGS['action_pauses'], 'smart')     # "keep" = v2.7.1, "cut" = v2.7


class AnotherDrive(unittest.TestCase):
    """A project on another Windows drive than ClipKaro (31 Dec 2026): the edit stopped, because no relative path
    leads from D: to C:. The full path is used there; everything else keeps the short one."""

    def other_drive(self):
        return mock.patch('os.path.relpath', side_effect=ValueError("path is on mount 'C:', start on mount 'D:'"))

    def test_the_same_drive_stays_as_it_was(self):
        from clipper import edit
        from clipper.common import OUTPUT, filter_path
        self.assertEqual(filter_path(edit.FONTS, OUTPUT / 'a video' / '.work'), '../../../assets/fonts')

    def test_the_full_path_on_another_drive(self):
        from clipper.common import filter_path
        with tempfile.TemporaryDirectory() as d, self.other_drive():
            fonts = Path(d).resolve() / 'fonts'
            got = filter_path(fonts, 'D:/videos/.work')
        self.assertEqual(got.replace('\\', ''), fonts.as_posix())
        self.assertNotIn(':', got.replace('\\\\:', ''))                  # the drive's ":" is escaped twice

    def test_ffmpeg_finds_the_font_in_a_folder_with_odd_signs(self):
        import shutil
        import subprocess
        if not shutil.which('ffmpeg'):
            self.skipTest('ffmpeg not installed')
        from clipper import edit
        from clipper.common import filter_path
        with tempfile.TemporaryDirectory() as d:
            fonts, work = Path(d) / "it's [mine], a; b = 50%" / 'fonts', Path(d) / 'work'
            fonts.mkdir(parents=True)
            work.mkdir()
            shutil.copy2(edit.FONTS / 'Bangers-Regular.ttf', fonts)
            (work / 'a.ass').write_text(
                '[Script Info]\nScriptType: v4.00+\nPlayResX: 320\nPlayResY: 180\n\n[V4+ Styles]\n'
                'Format: Name, Fontname, Fontsize\nStyle: Default,Bangers,40\n\n[Events]\n'
                'Format: Layer, Start, End, Style, Text\nDialogue: 0,0:00:00.00,0:00:01.00,Default,HELLO\n',
                encoding='utf-8')
            short = filter_path(fonts, work)
            with self.other_drive():
                full = filter_path(fonts, work)
            self.assertNotEqual(short, full)
            for where in (short, full):
                for how in (['-vf', f'ass=a.ass:fontsdir={where}'],
                            ['-filter_complex', f'[0:v]ass=a.ass:fontsdir={where},format=yuv420p[v]', '-map', '[v]']):
                    r = subprocess.run(['ffmpeg', '-v', 'verbose', '-f', 'lavfi', '-i', 'color=black:s=320x180:d=0.1', *how,
                                        '-f', 'null', '-'], cwd=work, capture_output=True, text=True, encoding='utf-8',
                                       errors='replace')
                    self.assertEqual(r.returncode, 0, r.stderr[-600:])
                    self.assertRegex(r.stderr, r'fontselect: \(Bangers.*Bangers-Regular')

    def test_the_whole_folder_is_passed_on_not_only_its_name(self):
        """The wide copy and the review Studio start other steps: by name alone those look inside output/ only."""
        import subprocess
        import sys
        from clipper import landscape, studio
        ran = []

        def run(cmd, **kw):
            ran.append(cmd)
            return mock.Mock(returncode=1, stdout='', stderr='')
        with tempfile.TemporaryDirectory() as d:
            pdir = (Path(d) / 'elsewhere').resolve()
            for sub in ('clips', 'edited', '.work'):
                (pdir / sub).mkdir(parents=True)
            (pdir / 'project.json').write_text('{}', encoding='utf-8')
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'title': 'a', 'start': 0, 'end': 5}]}),
                                             encoding='utf-8')
            (pdir / 'clips' / '01-a.json').write_text(json.dumps({'id': 1, 'name': '01-a', 'file': '01-a.mp4'}),
                                                      encoding='utf-8')
            for f in ('clips/01-a.mp4', 'edited/01-a.mp4', '.work/01-a.plan.json'):
                (pdir / f).write_bytes(b'{}')
            quiet = io.StringIO()
            with mock.patch.object(subprocess, 'run', run), contextlib.redirect_stdout(quiet), \
                    contextlib.redirect_stderr(quiet):
                studio.render(pdir, 1)
                with mock.patch.object(sys, 'argv', ['landscape', str(pdir)]), self.assertRaises(SystemExit):
                    landscape.main()
        self.assertEqual([c[2] for c in ran], ['clipper.cut', 'clipper.cut'])
        self.assertEqual({c[3] for c in ran}, {str(pdir)})


class LandscapeCopy(unittest.TestCase):
    """v2.8: a 16:9 copy of a finished clip: the standing edit's captions, credit, logo and emojis placed for
    1920x1080, on the same timeline."""

    def plan(self):
        return {'caption_style': {'size': 96, 'y': 1270, 'font': 'Montserrat ExtraBold', 'font_file': 'x.ttf'},
                'captions': [{'start': 0.0, 'end': 1.0, 'y': 1150, 'scale': 0.8, 'words': [{'text': 'HI', 's': 0.0, 'e': 0.5}]}],
                'credit': {'text': '(C) twitch.tv/x', 'an': 1, 'x': 0, 'y': 1920, 'size': 30},
                'logo': {'file': 'logo.png', 'w': 160, 'h': 120, 'x': 920, 'y': 1800, 'alpha': 0.7,
                         'corner': 'bottom-right'},
                'emoji': [{'char': 'x', 'png': 'e.png', 't0': 0.2, 't1': 1.4, 'x': 700, 'y': 1100, 'size': 150}],
                'hook': None, 'outro': {'file': 'outro.mp4'}}

    def test_the_short_is_posted_not_the_wide_copy(self):
        from clipper import post
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'clips').mkdir()
            (pdir / 'edited').mkdir()
            (pdir / 'clips' / '03-a-title.mp4').write_bytes(b'')
            (pdir / 'edited' / '03-a-title-landscape.mp4').write_bytes(b'')
            self.assertEqual(post.clip_files(pdir)[3], pdir / 'clips' / '03-a-title.mp4')
            (pdir / 'edited' / '03-a-title.mp4').write_bytes(b'')
            self.assertEqual(post.clip_files(pdir)[3], pdir / 'edited' / '03-a-title.mp4')

    def test_placed_for_a_wide_frame(self):
        from clipper import landscape
        old = self.plan()
        land = landscape.landscape_plan(old)
        self.assertEqual((land['caption_style']['y'], land['caption_style']['size']), (landscape.CAP_Y, 72))
        self.assertNotIn('y', land['captions'][0])                       # standing-frame heights are dropped
        self.assertEqual((land['credit']['x'], land['credit']['y']), (0, 1080))      # bottom-left corner
        self.assertEqual((land['logo']['x'], land['logo']['y']), (1920 - 160, 1080 - 120))   # bottom-right
        self.assertEqual((land['emoji'][0]['x'], land['emoji'][0]['y']), (960, landscape.EMOJI_Y))
        self.assertIsNone(land['outro'])                                 # the outro is standing
        self.assertEqual(old['caption_style']['y'], 1270)                # the standing plan is left alone

    def test_captions_drawn_wide(self):
        from clipper import edit, landscape
        with tempfile.TemporaryDirectory() as d:
            plan = dict(landscape.landscape_plan(self.plan()), brand={'text': '#FFFFFF', 'accent': '#FFD60A',
                                                                      'outline': '#000000'}, fps=30, duration=1.5)
            plan['caption_style'].update(pop=True, uppercase=True, outline=8, look='classic', spacing=1)
            plan['credit'].update(font='Poppins', font_file=str(Path(edit.FONTS) / 'Poppins-ExtraBold.ttf'))
            plan['caption_style']['font_file'] = str(Path(edit.FONTS) / 'Montserrat-ExtraBold.ttf')
            out = Path(d) / 'wide.ass'
            edit.write_ass(plan, out, frame=(1920, 1080), jump_y=landscape.JUMP_Y)
            text = out.read_text(encoding='utf-8')
        self.assertIn('PlayResX: 1920', text)
        self.assertIn('PlayResY: 1080', text)
        self.assertIn(f'\\pos(960,{landscape.CAP_Y})', text)
        self.assertIn('\\pos(0,1080)', text)                            # the credit in its corner


class LiveSettings(unittest.TestCase):
    """settings.json ships "<...>" placeholders for the user's own live settings (OBS folder, Twitch
    channel): they count as not set, so Claude asks for them and a placeholder is never used as a path."""

    def test_placeholder(self):
        from clipper import common
        self.assertTrue(common.is_placeholder('<your OBS recording folder>'))
        self.assertTrue(common.is_placeholder(' <your Twitch channel> '))
        for real in ('D:/OBS_Recording', 'mychannel', None, 10, '', 'a <b> c'):
            self.assertFalse(common.is_placeholder(real))

    def test_settings_turn_placeholders_into_none(self):
        from unittest import mock
        from clipper import common
        fake = {'live_folder': '<your OBS recording folder>', 'twitch_channel': 'mychannel', 'live_post': 'now'}
        with mock.patch.object(common, 'load_json', return_value=fake):
            s = common.settings()
        self.assertIsNone(s['live_folder'])
        self.assertEqual(s['twitch_channel'], 'mychannel')
        self.assertEqual(s['live_post'], 'now')


class Posting(unittest.TestCase):
    def test_without_postkaro_the_user_is_told_how_to_get_the_link(self):
        """v3.1: no PostKaro, no "Post them" link, so `post` says why and how to add it; setup says it too."""
        from clipper import post

        def run(app, link=None):
            out = io.StringIO()
            with tempfile.TemporaryDirectory() as d, \
                    mock.patch.object(post, 'project_dir', return_value=Path(d)), \
                    mock.patch.object(post, 'build', return_value=({'clips': [{'id': 1}]}, [])), \
                    mock.patch('clipper.more.summary_line', return_value=''), \
                    mock.patch.object(post, 'postkaro_app', return_value=app), \
                    mock.patch.object(post, 'link_from_postkaro', return_value=(link, None)), \
                    mock.patch('sys.argv', ['post', 'proj']), contextlib.redirect_stdout(out):
                post.main()
            return out.getvalue()

        said = run(None)
        self.assertIn('No PostKaro:', said)
        self.assertIn('no "Post them" link yet', said)
        self.assertIn('Say "install PostKaro"', said)
        self.assertIn(post.POSTKARO_URL, said)
        self.assertNotIn('Post them: ', said)
        said = run({'path': '/x', 'port': 8765}, 'http://127.0.0.1:8765/open?k=1')
        self.assertIn('Post them: http://127.0.0.1:8765/open?k=1', said)
        self.assertNotIn('No PostKaro', said)
        with mock.patch.object(post, 'postkaro_app', return_value=None):
            self.assertIn('say "install PostKaro"', post.install_line())
        with mock.patch.object(post, 'postkaro_app', return_value={'path': '/x'}):
            self.assertTrue(post.install_line().startswith('[ok] PostKaro'))

    def test_honesty_note(self):
        from clipper.post import honesty_note
        self.assertEqual(honesty_note({'deep': {'honesty_note': {'role': 'viewer', 'reason': 'x'}}}), 'x')
        self.assertIsNone(honesty_note({}))


class BrandKit(unittest.TestCase):
    """v2.4: your logo bottom right, your outro after the clip, "(C) Channel" bottom left (YouTube links)."""

    def test_credit_only_for_youtube_links(self):
        from clipper import brandkit
        yt = {'kind': 'youtube', 'channel': 'Mic Talks'}
        self.assertEqual(brandkit.credit_text(yt), '© Mic Talks')
        self.assertIsNone(brandkit.credit_text({'kind': 'local', 'channel': None}))   # your own file
        self.assertIsNone(brandkit.credit_text(yt, on=False))                         # "source_credit": false
        self.assertIsNone(brandkit.credit_text({'kind': 'youtube', 'channel': '  '}))
        long = brandkit.credit_text({'kind': 'youtube', 'channel': 'A very long channel name ' * 4})
        self.assertLessEqual(len(long), brandkit.CREDIT_MAX + 2)
        self.assertTrue(long.endswith('…'))
        cr = brandkit.credit(yt)
        self.assertEqual((cr['x'], cr['y']), (brandkit.PAD, 1920 - brandkit.PAD))       # bottom left, padded
        self.assertEqual(brandkit.credit({'kind': 'youtube', 'channel': 'खान सर'})['font_file'],
                         'Poppins-ExtraBold.ttf')                                       # Hindi letters

    def test_credit_names_twitch_and_kick(self):
        # v2.7: a streamer's name alone read like their (different) YouTube channel
        from unittest import mock
        from clipper import brandkit
        tw = {'kind': 'youtube', 'channel': 'mychannel', 'source': 'https://www.twitch.tv/videos/2933339699'}
        self.assertEqual(brandkit.credit_text(tw), '© twitch.tv/mychannel')
        self.assertEqual(brandkit.credit_text(dict(tw, channel='twitch.tv/mychannel')),
                         '© twitch.tv/mychannel')                                   # never twice
        self.assertEqual(brandkit.credit_text({'kind': 'youtube', 'channel': 'xqc', 'source': 'https://kick.com/xqc'}),
                         '© kick.com/xqc')
        self.assertEqual(brandkit.credit_text({'kind': 'youtube', 'channel': 'Mic Talks',
                                               'source': 'https://youtu.be/abc'}), '© Mic Talks')
        with mock.patch.object(brandkit, 'settings', return_value={'credit_text': 'clipped from {channel}'}):
            self.assertEqual(brandkit.credit_text(tw), 'clipped from twitch.tv/mychannel')

    def test_logo_bottom_right_with_padding(self):
        from clipper import brandkit
        for w, h in ((400, 400), (800, 200), (300, 900)):
            lw, lh, x, y = brandkit.logo_box(w, h)
            self.assertLessEqual(lw, brandkit.LOGO_MAX_W)
            self.assertLessEqual(lh, brandkit.LOGO_MAX_H)
            self.assertEqual((x + lw, y + lh), (1080 - brandkit.PAD, 1920 - brandkit.PAD))
            self.assertLess(abs(lw / lh - w / h), 0.1)                                  # not stretched
        self.assertEqual(brandkit.logo_box(400, 400)[:2], (120, 120))

    def test_outro_length_and_shape(self):
        from clipper import brandkit
        self.assertEqual(brandkit.outro_check(4.0, 1080, 1920), (True, []))
        ok, msgs = brandkit.outro_check(7.0, 1080, 1920)
        self.assertTrue(ok and len(msgs) == 1)                  # a warning: 3-5 s is ideal
        ok, msgs = brandkit.outro_check(12.0, 1080, 1920)
        self.assertFalse(ok)                                    # never longer than the clip itself
        ok, msgs = brandkit.outro_check(4.0, 1920, 1080)
        self.assertTrue(ok and 'blurred' in msgs[0])            # not standing: fitted

    def test_files_found_in_the_folder(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(brandkit.find('logo', brandkit.IMAGE_EXT, d))
            (Path(d) / 'logo.txt').write_text('x')
            (Path(d) / 'Logo.PNG').write_bytes(b'x')
            self.assertEqual(brandkit.find('logo', brandkit.IMAGE_EXT, d).name, 'Logo.PNG')
            self.assertEqual(brandkit.logo(True, d)[0], None)   # not a real picture: left out, with a note
            self.assertTrue(brandkit.logo(True, d)[1])
            kit, _ = brandkit.resolve({'kind': 'local'}, d, where=d)
            self.assertEqual(kit, {'credit': None, 'logo': None, 'outro': None})

    def test_logo_before_the_outro(self):
        from clipper import brandkit
        lg = {'w': 120, 'h': 120, 'x': 920, 'y': 1760, 'alpha': 0.9}
        g = brandkit.video_graph('ass=x.ass', 30, lg, {'duration': 4}, 2, 3)
        self.assertIn('overlay=920:1760', g)
        self.assertLess(g.index('overlay=920:1760'), g.index('concat=n=2'))       # no logo on the outro
        self.assertTrue(g.endswith('[v]'))
        self.assertEqual(brandkit.inputs({'logo': {'file': 'l.png'}, 'outro': None}), (['-i', 'l.png'], 2, None))

    def test_credit_in_the_captions_file(self):
        from clipper import brandkit, edit
        p = plan.build(meta_for(sentence('this is the first point.', 0.0)),
                       {'accent': '#FFD60A', 'text': '#FFFFFF', 'outline': '#000000'}, V11)
        p['credit'] = brandkit.credit({'kind': 'youtube', 'channel': 'Mic Talks'})
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / 'x.ass'
            edit.write_ass(p, ass)
            text = ass.read_text(encoding='utf-8')
        self.assertIn('Style: Credit,', text)
        self.assertIn(',&H4DFFFFFF,', text)                     # 70 % visible, like the logo
        self.assertEqual(brandkit.logo_box(400, 400)[:2], (120, 120))
        self.assertIn('{\\an1\\pos(0,1920)}© Mic Talks', text)          # right in the corner

    def test_corners_from_settings(self):
        from clipper import brandkit
        self.assertEqual(brandkit.corner('bot right', 'x'), ('bottom-right', None))
        self.assertEqual(brandkit.corner('Top_Left', 'x'), ('top-left', None))
        self.assertEqual(brandkit.corner('TR', 'x'), ('top-right', None))
        c, note = brandkit.corner('middle', 'bottom-left')
        self.assertEqual(c, 'bottom-left')                     # only the four corners
        self.assertTrue(note)
        self.assertEqual(brandkit.logo_box(400, 400, 'top-left'), (120, 120, 0, 0))   # no gap
        self.assertEqual(brandkit.logo_box(400, 400, 'bottom-right'), (120, 120, 960, 1800))
        cr = brandkit.credit({'kind': 'youtube', 'channel': 'X'}, where='top-right')
        self.assertEqual((cr['an'], cr['x'], cr['y']), (9, 1080, 0))
        # both in one corner: the credit goes next to the logo (above it at the bottom), never under it
        lg = {'x': 960, 'y': 1800, 'w': 120, 'h': 120, 'corner': 'bottom-right'}
        cr = brandkit.share_corner(brandkit.credit({'kind': 'youtube', 'channel': 'X'}, where='bottom-right'), lg)
        self.assertEqual(cr['y'], 1800)
        with tempfile.TemporaryDirectory() as d:
            kit, notes = brandkit.resolve({'kind': 'youtube', 'channel': 'X'}, d, where=d,
                                          logo_corner='top-left', credit_corner='nowhere')
            self.assertEqual(kit['credit']['corner'], 'bottom-left')
            self.assertEqual(len(notes), 1)

    def test_plain_logo_background_made_see_through(self):
        import cv2
        import numpy as np
        from clipper import brandkit
        img = np.zeros((200, 200, 3), np.uint8)                   # a logo on a black square:
        cv2.circle(img, (100, 100), 60, (255, 200, 0), 14)        # a ring, black inside it
        self.assertEqual(brandkit.plain_background(img), (0, 0, 0))
        out = brandkit.see_through(img, (0, 0, 0))
        self.assertEqual(out[2, 2, 3], 0)                         # the background: see-through
        self.assertEqual(out[100, 40, 3], 255)                    # the ring: solid
        self.assertEqual(out[100, 100, 3], 255)                   # black inside the logo stays
        noisy = np.random.default_rng(1).integers(0, 255, (200, 200, 3), dtype=np.uint8)
        self.assertIsNone(brandkit.plain_background(noisy))       # a photo: left alone
        clear = np.dstack([img, np.full((200, 200), 255, np.uint8)])
        clear[:5] = 0
        self.assertIsNone(brandkit.plain_background(clear))       # already see-through: left alone
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'logo.png'
            cv2.imwrite(str(f), img)
            use, note, size, shape = brandkit.clean_logo(f, d)
            self.assertNotEqual(use, f)
            self.assertIn('black background', note)
            self.assertEqual(cv2.imread(str(use), cv2.IMREAD_UNCHANGED).shape[2], 4)
            self.assertLess(size[0], 200)                         # the empty margin trimmed: right in the corner
            self.assertEqual(shape, 'own')                        # a shape of its own now: never made round (v2.17)
            self.assertEqual(brandkit.clean_logo(f, d, keep=True, shape='square'),
                             (f, None, (200, 200), 'as-is'))      # "keep" (and square): the file as it is

    def test_way_back(self):
        from clipper import edit
        from clipper.common import DEFAULT_SETTINGS
        self.assertTrue(DEFAULT_SETTINGS['source_credit'] and DEFAULT_SETTINGS['logo'] and DEFAULT_SETTINGS['outro'])
        self.assertEqual((DEFAULT_SETTINGS['logo_corner'], DEFAULT_SETTINGS['credit_corner']),
                         ('bottom-right', 'bottom-left'))
        self.assertEqual(DEFAULT_SETTINGS['logo_background'], 'remove')
        self.assertEqual(DEFAULT_SETTINGS['logo_shape'], 'circle')
        # no logo, no outro: the encoder gets exactly the picture arguments it got before v2.4
        self.assertEqual(edit.finish_args({'fps': 30}, 'null'), ([], ['-vf', 'null', '-map', '0:v']))


class RoundLogo(unittest.TestCase):
    """v2.17: a logo that is a picture with its own background (it reaches all four corners) is made round; a
    logo with a shape of its own (see-through corners, or a plain background ClipKaro removes) stays as it is.
    The file type doesn't decide: a PNG can have a full background, a JPG can be a logo on plain black."""

    def picture(self, d, name, img):
        import cv2
        f = Path(d) / name
        cv2.imwrite(str(f), img)
        return f

    def test_a_picture_with_a_background_becomes_a_circle(self):
        import cv2
        import numpy as np
        from clipper import brandkit
        busy = np.random.default_rng(2).integers(0, 255, (200, 200, 3), dtype=np.uint8)   # no plain border
        with tempfile.TemporaryDirectory() as d:
            for name in ('logo.png', 'logo.jpg'):                                   # PNG or JPG: the same
                use, note, size, shape = brandkit.clean_logo(self.picture(d, name, busy), d)
                self.assertEqual((shape, size, note), ('circle', (200, 200), None))
                a = cv2.imread(str(use), cv2.IMREAD_UNCHANGED)[:, :, 3]
                self.assertEqual(a[100, 100], 255)                                  # the middle: solid
                self.assertEqual((a[2, 2], a[2, 197], a[197, 2], a[197, 197]), (0, 0, 0, 0))   # corners: gone
                self.assertEqual(a[100, 1], 255)                                    # the circle touches the edge
            ring = brandkit.round_off(np.dstack([busy, np.full((200, 200), 255, np.uint8)]))[:, :, 3]
            self.assertTrue(((ring > 0) & (ring < 255)).any())                     # anti-aliased, not jagged
            opaque_png = np.dstack([busy, np.full((200, 200), 255, np.uint8)])      # a PNG with alpha, all solid
            self.assertEqual(brandkit.clean_logo(self.picture(d, 'solid.png', opaque_png), d)[3], 'circle')

    def test_a_wide_picture_becomes_a_pill(self):
        import cv2
        import numpy as np
        from clipper import brandkit
        wide = np.random.default_rng(3).integers(0, 255, (100, 300, 3), dtype=np.uint8)
        with tempfile.TemporaryDirectory() as d:
            use, _, size, shape = brandkit.clean_logo(self.picture(d, 'logo.png', wide), d)
            self.assertEqual((shape, size), ('circle', (300, 100)))
            a = cv2.imread(str(use), cv2.IMREAD_UNCHANGED)[:, :, 3]
            self.assertEqual((a[1, 1], a[98, 298]), (0, 0))                         # round ends
            self.assertEqual((a[1, 150], a[98, 150], a[50, 1]), (255, 255, 255))    # nothing else lost

    def test_a_logo_with_its_own_shape_stays(self):
        import cv2
        import numpy as np
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            badge = np.zeros((200, 200, 4), np.uint8)                                # a see-through PNG badge
            cv2.rectangle(badge, (20, 30), (180, 170), (40, 90, 200, 255), -1)
            use, _, size, shape = brandkit.clean_logo(self.picture(d, 'badge.png', badge), d)
            self.assertEqual(shape, 'own')                                          # trimmed, not rounded:
            a = cv2.imread(str(use), cv2.IMREAD_UNCHANGED)[:, :, 3]
            self.assertEqual(a[0, 0], 255)                                          # its square corner stays
            dot = np.zeros((200, 200, 4), np.uint8)
            cv2.circle(dot, (100, 100), 100, (0, 200, 0, 255), -1)                  # round already, filling its box
            self.assertEqual(brandkit.clean_logo(self.picture(d, 'dot.png', dot), d)[3], 'as-is')
            black = np.zeros((200, 200, 3), np.uint8)                               # a JPG logo on plain black
            cv2.putText(black, 'GT', (30, 130), cv2.FONT_HERSHEY_SIMPLEX, 3, (255, 120, 255), 12)
            _, note, _, shape = brandkit.clean_logo(self.picture(d, 'gt.jpg', black), d)
            self.assertIn('background', note)
            self.assertEqual(shape, 'own')                                          # its black removed, not cut round

    def test_square_is_the_way_back(self):
        import numpy as np
        from clipper import brandkit
        busy = np.random.default_rng(4).integers(0, 255, (120, 120, 3), dtype=np.uint8)
        with tempfile.TemporaryDirectory() as d:
            f = self.picture(d, 'logo.png', busy)
            self.assertEqual(brandkit.clean_logo(f, d, shape='square'), (f, None, (120, 120), 'as-is'))
            for said in ('square', 'Square', False, 'as is'):
                self.assertEqual(brandkit.logo_shape(said), 'square')
            for said in ('circle', 'round', None, 'anything'):
                self.assertEqual(brandkit.logo_shape(said), 'circle')
            kit, _ = brandkit.resolve({'kind': 'local'}, d, where=d)                # the default: round
            self.assertEqual(kit['logo']['shape'], 'circle')
            self.assertIn('bottom right, round', brandkit.summary(kit))
            kit, _ = brandkit.resolve({'kind': 'local'}, d, where=d, logo_shape='square')
            self.assertEqual(kit['logo']['shape'], 'as-is')
            self.assertEqual(Path(kit['logo']['file']), f.resolve())
            self.assertNotIn('round', brandkit.summary(kit))
            # an older square file in .work is never reused for the round one
            self.assertIn('round', Path(brandkit.clean_logo(f, d)[0]).name)


class Brands(unittest.TestCase):
    """v2.16: several brands, a folder each inside brand/ (logo, outro, credit.txt). A named brand uses only
    its own files; a brand that can't be used stops the edit before anything is rendered; with no brand named
    everything is as before. The names here are made up."""

    def kit(self, d):
        """brand/: a logo right in it (the old way), "My Channel" (logo + credit) and "second" (credit only)."""
        import cv2
        import numpy as np
        root = Path(d) / 'brand'
        (root / 'My Channel').mkdir(parents=True)
        (root / 'second').mkdir()
        rng = np.random.default_rng(1)
        for f in (root / 'logo.png', root / 'My Channel' / 'logo.png'):
            cv2.imwrite(str(f), rng.integers(0, 255, (60, 60, 3), dtype=np.uint8))
        (root / 'My Channel' / 'credit.txt').write_text('\n  @my.channel  \nsecond line\n', encoding='utf-8')
        (root / 'second' / 'Credit.TXT').write_text('﻿@second.channel', encoding='utf-8')
        return root

    def test_names_are_read_loosely(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            root = self.kit(d)
            self.assertEqual(sorted(brandkit.brands(root)), ['mychannel', 'second'])
            for said in ('mychannel', 'My Channel', 'MY-CHANNEL', 'my_channel.'):
                self.assertEqual(brandkit.brand_folder(said, root).name, 'My Channel')
            self.assertEqual(brandkit.brand_info('second', root)['credit'], '@second.channel')   # no BOM, any case
            self.assertEqual(brandkit.brand_info('mychannel', root)['credit'], '@my.channel')    # the first line

    def test_a_brand_that_is_not_there(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            root = self.kit(d)
            with self.assertRaises(brandkit.BrandError) as e:
                brandkit.resolve({'kind': 'local'}, None, where=root, brand='nosuch')
            self.assertIn('no brand "nosuch"', str(e.exception))
            self.assertIn('My Channel, second', str(e.exception))               # the brands there are
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(brandkit.BrandError) as e:
                brandkit.brand_folder('mychannel', d)
            self.assertIn('no brands are set up yet', str(e.exception))

    def test_a_named_brand_uses_only_its_own_files(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            root = self.kit(d)
            own = {'kind': 'local'}                                             # your own file: no source credit
            kit, _ = brandkit.resolve(own, None, where=root, brand='my channel', credit_on=None)
            self.assertEqual(kit['brand'], 'My Channel')
            self.assertEqual(Path(kit['logo']['file']).parent.name, 'My Channel')
            self.assertEqual(kit['credit']['text'], '@my.channel')              # the brand's credit, also on your own file
            self.assertIsNone(kit['outro'])                                     # it has none, and borrows none
            self.assertIn('your brand (My Channel)', brandkit.summary(kit))
            link = {'kind': 'youtube', 'channel': 'Some Channel'}
            kit, _ = brandkit.resolve(link, None, where=root, brand='mychannel', credit_on=None, source_credit=False)
            self.assertEqual(kit['credit']['text'], '@my.channel')              # in place of "(C) Some Channel"
            kit, _ = brandkit.resolve(link, None, where=root, brand='mychannel', credit_on=False, logo_on=False)
            self.assertEqual((kit['credit'], kit['logo']), (None, None))        # "no credit", "no logo" still work
            self.assertIn('nothing to add', brandkit.summary(kit))

    def test_a_missing_logo_never_comes_from_elsewhere(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            root = self.kit(d)                                                  # "second" has no logo; two others exist
            with self.assertRaises(brandkit.BrandError) as e:
                brandkit.resolve({'kind': 'local'}, None, where=root, brand='second')
            self.assertIn('the brand "second" has no logo yet', str(e.exception))
            self.assertIn(str(root / 'second'), str(e.exception))               # the exact folder to put it in
            kit, _ = brandkit.resolve({'kind': 'local'}, None, where=root, brand='second', logo_on=False,
                                      credit_on=None)
            self.assertIsNone(kit['logo'])                                      # "no logo": fine, and still none
            self.assertEqual(kit['credit']['text'], '@second.channel')
            (root / 'second' / 'logo.png').write_bytes(b'not a picture')
            with self.assertRaises(brandkit.BrandError) as e:
                brandkit.check_brand('second', True, root)
            self.assertIn('not a picture ClipKaro can read', str(e.exception))

    def test_no_brand_named_is_as_before(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            root = self.kit(d)
            link = {'kind': 'youtube', 'channel': 'Some Channel'}
            kit, _ = brandkit.resolve(link, None, where=root)
            self.assertNotIn('brand', kit)
            self.assertEqual(Path(kit['logo']['file']), (root / 'logo.png').resolve())   # the file right in brand/
            self.assertEqual(kit['credit']['text'], '© Some Channel')
            self.assertEqual(brandkit.summary(kit).split(':')[0], '-> your brand')
            # nobody said "no credit" or "with credit": the setting decides the source credit
            self.assertIsNone(brandkit.resolve(link, None, where=root, credit_on=None, source_credit=False)[0]['credit'])
            self.assertEqual(brandkit.resolve(link, None, where=root, credit_on=True, source_credit=False)[0]
                             ['credit']['text'], '© Some Channel')              # "with credit" for one video
            (root / 'logo.png').unlink()
            kit, _ = brandkit.resolve({'kind': 'local'}, None, where=root)      # nothing right in brand/: nothing added
            self.assertEqual(kit, {'credit': None, 'logo': None, 'outro': None})

    def test_a_brand_without_a_credit_text_keeps_the_source_credit(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            root = self.kit(d)
            (root / 'My Channel' / 'credit.txt').unlink()
            link = {'kind': 'youtube', 'channel': 'Some Channel'}
            kit, _ = brandkit.resolve(link, None, where=root, brand='mychannel', credit_on=None)
            self.assertEqual(kit['credit']['text'], '© Some Channel')
            long = brandkit.credit_text({'kind': 'local'}, True, 'x' * 90)
            self.assertLessEqual(len(long), brandkit.CREDIT_MAX + 2)

    def test_a_video_and_its_clips_remember(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(brandkit.choice(brandkit.load_choices(d), 1, 'brand'))
            brandkit.remember(d, {})                                            # nothing said: nothing written
            self.assertFalse((Path(d) / 'kit.json').exists())
            brandkit.remember(d, {'brand': 'mychannel'})                        # the whole video
            brandkit.remember(d, {'logo': False}, [3])                          # "no logo" for clip 3 only
            c = brandkit.load_choices(d)
            self.assertEqual(brandkit.choice(c, 3, 'brand'), 'mychannel')
            self.assertIs(brandkit.choice(c, 3, 'logo'), False)
            self.assertIsNone(brandkit.choice(c, 5, 'logo'))                    # the other clips keep their logo
            self.assertIs(brandkit.choice(c, 3, 'logo', {'logo': True}), True)  # what is said now wins
            brandkit.remember(d, {'brand': None}, [3])                          # "Brand: none" for clip 3
            c = brandkit.load_choices(d)
            self.assertIsNone(brandkit.choice(c, 3, 'brand'))
            self.assertEqual(brandkit.choice(c, 5, 'brand'), 'mychannel')
            brandkit.remember(d, {'brand': 'second', 'logo': True})             # the whole video again: clips follow
            c = brandkit.load_choices(d)
            self.assertEqual((brandkit.choice(c, 3, 'brand'), brandkit.choice(c, 3, 'logo')), ('second', True))
            self.assertNotIn('clips', c)

    def edit_kits(self, pdir, cfg=None, clips=None, ids=(1, 2), **said):
        """edit's own step that gives every clip its kit, as `edit [--clips ..] [--brand ..] [--no-logo ..]` would."""
        import argparse
        from clipper import edit
        a = argparse.Namespace(brand=None, credit=None, logo=None, outro=None, logo_corner=None, credit_corner=None,
                               clips=clips)
        vars(a).update(said)
        want = [int(x) for x in clips.split(',')] if clips else list(ids)
        jobs = [{'id': i} for i in want]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            edit.add_kits(jobs, a, dict({'logo_background': 'keep'}, **(cfg or {})),
                          {'kind': 'youtube', 'channel': 'Some Channel'}, pdir, None)
        return {j['id']: j['kit'] for j in jobs}, out.getvalue()

    def test_edit_remembers_the_brand_and_the_no_options(self):
        from clipper import brandkit
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as pdir:
            root = self.kit(d)
            with mock.patch.dict(os.environ, {'CLIPKARO_BRAND': str(root)}):
                kits, out = self.edit_kits(pdir, brand='My Channel')
                self.assertEqual(kits[1]['credit']['text'], '@my.channel')
                self.assertIn('your brand (My Channel)', out)
                kits, _ = self.edit_kits(pdir)                                  # a later edit, nothing said
                self.assertEqual(kits[2]['brand'], 'My Channel')
                kits, _ = self.edit_kits(pdir, clips='2', logo=False)           # "no logo" for clip 2
                self.assertIsNone(kits[2]['logo'])
                kits, out = self.edit_kits(pdir, clips='2')                     # the review Studio renders clip 2 again
                self.assertIsNone(kits[2]['logo'])
                self.assertIn('no logo', out)
                self.assertIn('--logo brings it back', out)
                kits, _ = self.edit_kits(pdir)
                self.assertTrue(kits[1]['logo'])                                # clip 1 kept its logo
                self.assertIsNone(kits[2]['logo'])
                kits, _ = self.edit_kits(pdir, clips='2', logo=True)            # "with logo"
                self.assertTrue(kits[2]['logo'])
                with self.assertRaises(brandkit.BrandError):                    # stops before anything is rendered ...
                    self.edit_kits(pdir, brand='second')
                self.assertEqual(brandkit.load_choices(pdir)['brand'], 'My Channel')    # ... and changes nothing
                kits, _ = self.edit_kits(pdir, brand='none')                    # "Brand: none"
                self.assertNotIn('brand', kits[1])
                self.assertEqual(kits[1]['credit']['text'], '© Some Channel')
                kits, _ = self.edit_kits(pdir, credit=False)                    # "no credit" is remembered too
                kits, _ = self.edit_kits(pdir, clips='1')
                self.assertIsNone(kits[1]['credit'])

    def test_credit_off_in_the_settings_and_with_credit(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as pdir:
            root = self.kit(d)
            (root / 'logo.png').unlink()
            off = {'source_credit': False}
            with mock.patch.dict(os.environ, {'CLIPKARO_BRAND': str(root)}):
                kits, out = self.edit_kits(pdir, off)                           # no brand named: nothing is added
                self.assertEqual(kits[1], {'credit': None, 'logo': None, 'outro': None})
                self.assertNotIn('your brand', out)
                kits, _ = self.edit_kits(pdir, off, brand='mychannel')          # a brand's own credit still shows
                self.assertEqual(kits[1]['credit']['text'], '@my.channel')
                kits, _ = self.edit_kits(pdir, off, brand='none', credit=True)  # "with credit"
                self.assertEqual(kits[1]['credit']['text'], '© Some Channel')
                self.assertIsNone(kits[1]['logo'])

    def test_private_settings_win_and_stay_out_of_tests(self):
        from clipper import common
        self.assertIsNone(common.local_settings_file())                         # switched off at the top of this file
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'settings.local.json'
            f.write_text('{"source_credit": false, "live_brand": "mychannel"}', encoding='utf-8')
            with mock.patch.dict(os.environ, {'CLIPKARO_LOCAL_SETTINGS': str(f)}):
                s = common.settings()
            self.assertIs(s['source_credit'], False)
            self.assertEqual(s['live_brand'], 'mychannel')
            self.assertEqual(s['logo_corner'], 'bottom-right')                  # everything else as in settings.json
        self.assertIs(common.settings()['source_credit'], True)                 # without it: as before
        self.assertIsNone(common.DEFAULT_SETTINGS['live_brand'])
        env = dict(os.environ)
        env.pop('CLIPKARO_LOCAL_SETTINGS')
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(common.local_settings_file(), common.ROOT / 'settings.local.json')

    def test_live_clipping_has_its_own_brand(self):
        from clipper import brandkit, live
        with tempfile.TemporaryDirectory() as d:
            root = self.kit(d)
            with mock.patch.dict(os.environ, {'CLIPKARO_BRAND': str(root)}):
                self.assertIsNone(live.live_brand({}))                          # not set: as before
                self.assertEqual(live.live_brand({'live_brand': 'my channel'}), 'My Channel')
                for bad in ('second', 'nosuch'):                                # stops at `live start`, with the reason
                    with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()) as err:
                        live.live_brand({'live_brand': bad})
                    self.assertIn('live_brand', err.getvalue())
                self.assertEqual(live.live_brand({'live_brand': 'second', 'logo': False}), 'second')
                # a live piece's video is given the brand, so its clips get it at edit
                brandkit.remember(Path(d) / 'piece', {'brand': 'My Channel'})
                kits, _ = self.edit_kits(Path(d) / 'piece')
                self.assertEqual(kits[1]['credit']['text'], '@my.channel')


class WindowsAndMac(unittest.TestCase):
    """Install check for Windows and macOS (v2.5): things this Linux laptop can still check."""

    def test_pictures_in_a_hindi_folder(self):
        import numpy as np
        from clipper.common import imread, imwrite
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'black-myth-wukong-इतना-मुश्किल'
            folder.mkdir()
            img = np.zeros((20, 30, 3), np.uint8)
            img[5:10, 5:10] = (0, 128, 255)
            f = folder / 'frame.png'
            self.assertTrue(imwrite(f, img))
            back = imread(f)
            self.assertEqual(back.shape, img.shape)
            self.assertTrue((back == img).all())
            self.assertIsNone(imread(folder / 'missing.png'))

    def test_caption_file_names(self):
        from clipper.edit import ass_name
        self.assertEqual(ass_name('01-final-boss'), '01-final-boss.ass')          # as before
        name = ass_name('02-पहली-बड़ी-डकैती')
        self.assertTrue(name.isascii() and name.endswith('.ass'))
        self.assertNotEqual(name, ass_name('02-पहली-बड़ी-चोरी'))                       # two clips never share one
        self.assertTrue(ass_name('03-हिंदी', '.credit').endswith('.credit.ass'))

    def test_python_versions(self):
        import install
        self.assertIsNone(install.python_problem((3, 12), 'nt', 'AMD64'))
        self.assertIsNone(install.python_problem((3, 14), 'darwin', 'arm64'))
        self.assertIsNone(install.python_problem((3, 13), 'darwin', 'x86_64'))
        self.assertIn('too new', install.python_problem((3, 15), 'darwin', 'arm64'))   # "brew install python"
        self.assertIn('Intel Mac', install.python_problem((3, 14), 'darwin', 'x86_64'))
        self.assertIn('3.10', install.python_problem((3, 9), 'fedora', 'x86_64'))

    def test_ffmpeg_features(self):
        """v3.2: libass is asked of ffmpeg itself (-h filter=ass), so ffmpeg 9's filter list, with two flag
        letters where older versions had three, no longer reads as an ffmpeg without libass."""
        import types
        from unittest import mock
        import install
        enc = ' V....D libx264              libx264 H.264 / AVC / MPEG-4 AVC / MPEG-4 part 10 (codec h264)\n'
        filters9 = ' .. ass               V->V       Render ASS subtitles onto input video using the libass library.\n'

        def ffmpeg(has_ass, encoders=enc):
            def run(cmd, **kw):
                if '-encoders' in cmd:
                    return types.SimpleNamespace(stdout=encoders, stderr='')
                if '-filters' in cmd:
                    return types.SimpleNamespace(stdout=filters9 if has_ass else '', stderr='')
                if 'filter=ass' in cmd:
                    return (types.SimpleNamespace(stdout='Filter ass\n  Render ASS subtitles onto input video.\n',
                                                  stderr='') if has_ass else
                            types.SimpleNamespace(stdout='', stderr="Unknown filter 'ass'.\n"))
                raise AssertionError(cmd)
            return mock.patch.object(install.subprocess, 'run', run)
        with ffmpeg(True):
            self.assertEqual(install.ffmpeg_missing_features(), [])                 # ffmpeg 9.0.2 full (winget)
        with ffmpeg(False):
            self.assertEqual(install.ffmpeg_missing_features(), ['libass (captions)'])
        with ffmpeg(True, encoders=''):
            self.assertEqual(install.ffmpeg_missing_features(), ['libx264 (video encoder)'])

    def test_mac_finds_the_full_ffmpeg(self):
        import os
        import sys
        from unittest import mock
        import run
        full = '/opt/homebrew/opt/ffmpeg-full/bin'
        # p.replace: the test also runs on Windows, where os.path.join puts a backslash before "ffmpeg"
        with mock.patch.object(sys, 'platform', 'darwin'), \
                mock.patch('os.path.isfile', lambda p: p.replace('\\', '/') == full + '/ffmpeg'), \
                mock.patch.dict(os.environ, {'PATH': '/usr/bin:/opt/homebrew/bin'}):
            run.find_ffmpeg()
            self.assertTrue(os.environ['PATH'].startswith(full + os.pathsep))     # ahead of a plain ffmpeg
        with mock.patch.object(sys, 'platform', 'darwin'), mock.patch('shutil.which', lambda n: None), \
                mock.patch('os.path.isfile', lambda p: p.replace('\\', '/') == '/opt/homebrew/bin/ffmpeg'), \
                mock.patch.dict(os.environ, {'PATH': '/usr/bin:/bin'}):
            run.find_ffmpeg()                                     # a background app without Homebrew's folder
            self.assertTrue(os.environ['PATH'].endswith(os.pathsep + '/opt/homebrew/bin'))


class YouTubeSignIn(unittest.TestCase):
    """2026-11-17: YouTube's sign-in check on Windows, where Chrome, Edge and Brave lock their logins.
    A cookies file in the ClipKaro folder is used, but only when YouTube asks."""

    BOT = ("ERROR: [youtube] CswOUBuokjo: Sign in to confirm you're not a bot. Use --cookies-from-browser or "
           '--cookies for the authentication.')

    def setUp(self):
        from clipper import fetch
        self.fetch = fetch
        fetch.signed_in['file'] = None
        self.addCleanup(fetch.signed_in.update, {'file': None})

    def test_finds_the_cookies_file(self):
        import os
        import time
        find = self.fetch.find_cookies_file
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(find({}, root))                                     # none: as before
            ext = root / 'www.youtube.com_cookies.txt'                            # the extension's own name
            ext.write_text('# Netscape HTTP Cookie File\n', encoding='utf-8')
            self.assertEqual(find({}, root), ext)
            plain = root / 'cookies.txt'
            plain.write_text('# Netscape HTTP Cookie File\n', encoding='utf-8')
            os.utime(ext, (time.time() + 60, time.time() + 60))                   # newer, but cookies.txt wins
            self.assertEqual(find({}, root), plain)
            (root / 'mine').mkdir()
            own = root / 'mine' / 'yt.txt'
            own.write_text('x', encoding='utf-8')
            self.assertEqual(find({'cookies_file': 'mine/yt.txt'}, root), own)  # settings.json wins
            self.assertEqual(find({'cookies_file': 'gone.txt'}, root), plain)    # missing: falls back

    def test_used_only_when_youtube_asks(self):
        from types import SimpleNamespace as R
        from unittest import mock
        calls = []

        def answers(*replies):
            it = iter(replies)
            return lambda cmd: (calls.append(cmd), next(it))[1]

        ok, bot = R(returncode=0, stdout='{}', stderr=''), R(returncode=1, stdout='', stderr=self.BOT)
        spare = Path('C:/ClipKaro/cookies.txt')
        # no check: the same command as before, no login sent
        with mock.patch.object(self.fetch, 'run_ytdlp', answers(ok)), \
                mock.patch.object(self.fetch, 'find_cookies_file', lambda: spare):
            self.assertEqual(self.fetch.ytdlp(['URL']), '{}')
        self.assertNotIn('--cookies', calls[-1])
        self.assertIsNone(self.fetch.signed_in['file'])
        # the check: tried again with the file, which the next downloads then use at once
        calls.clear()
        with mock.patch.object(self.fetch, 'run_ytdlp', answers(bot, ok, ok)), \
                mock.patch.object(self.fetch, 'find_cookies_file', lambda: spare):
            self.fetch.ytdlp(['URL'])
            self.assertEqual(calls[1][calls[1].index('--cookies') + 1], str(spare))
            self.fetch.ytdlp(['AUDIO'])
        self.assertEqual(len(calls), 3)
        self.assertIn('--cookies', calls[2])
        # a browser named by hand: used as before, never mixed with the file
        self.fetch.signed_in['file'] = None
        cmd = self.fetch.ytdlp_cmd('firefox', spare)
        self.assertEqual(cmd[cmd.index('--cookies-from-browser') + 1], 'firefox')
        self.assertNotIn('--cookies', cmd)
        # the check and no file: stops, with the way to make one
        with mock.patch.object(self.fetch, 'run_ytdlp', answers(bot)), \
                mock.patch.object(self.fetch, 'find_cookies_file', lambda: None), \
                self.assertRaises(SystemExit):
            self.fetch.ytdlp(['URL'])

    def test_plain_words_for_each_problem(self):
        problem = self.fetch.ytdlp_problem
        dpapi = problem('ERROR: Failed to decrypt with DPAPI. See https://github.com/yt-dlp/yt-dlp/issues/10927',
                        'brave', windows=True)
        self.assertIn('Get cookies.txt LOCALLY', dpapi)
        self.assertIn('without --cookies-from-browser', dpapi)
        locked = problem('ERROR: Could not copy Chrome cookie database. See ...', 'brave', windows=True)
        self.assertIn('Close it completely', locked)
        self.assertIn('Get cookies.txt LOCALLY', locked)
        self.assertNotIn('Get cookies.txt', problem('ERROR: Could not copy Chrome cookie database.', 'chrome',
                                                     windows=False))
        self.assertIn('firefox', problem(self.BOT, windows=True))
        self.assertIn('probably old', problem(self.BOT, None, 'C:/ClipKaro/cookies.txt'))
        self.assertEqual(problem('ERROR: Video unavailable'), 'ERROR: Video unavailable')   # others: as before

    def test_never_committed(self):
        from fnmatch import fnmatch
        root = Path(__file__).resolve().parent.parent
        rules = [ln.strip() for ln in (root / '.gitignore').read_text(encoding='utf-8').splitlines()
                 if ln.strip() and not ln.startswith(('#', '!'))]
        for name in ('cookies.txt', 'www.youtube.com_cookies.txt', 'youtube_cookies.txt'):
            self.assertTrue(any(fnmatch(name, r) for r in rules), name)


class LiveClipping(unittest.TestCase):
    """v2.6: clips while the stream runs (OBS pieces, Twitch chat and viewer clips as hints)."""

    def test_chat_lines(self):
        from clipper import twitch
        self.assertEqual(twitch.parse_privmsg(':ravi!ravi@ravi.tmi.twitch.tv PRIVMSG #gamingthings :KEKW bhai'),
                         ('ravi', 'KEKW bhai'))
        self.assertIsNone(twitch.parse_privmsg(':tmi.twitch.tv 001 justinfan123 :Welcome'))
        self.assertEqual(twitch.reaction(['KEKW', 'kekw bro', 'nice']), 'KEKW')
        self.assertEqual(twitch.reaction(['nice', 'ok']), '')

    def test_chat_spike_lands_before_the_reaction(self):
        from clipper import twitch
        t0 = 1_000_000.0
        chat = [{'t': t0 + i * 5, 'u': 'a', 'm': 'hi'} for i in range(120)]             # one message per 5 s
        chat += [{'t': t0 + 300 + k * 0.4, 'u': f'u{k}', 'm': 'KEKW'} for k in range(12)]  # 12 in 5 s at +300 s
        spikes = twitch.chat_spikes(sorted(chat, key=lambda c: c['t']), start=t0 + 100, end=t0 + 700, delay=10)
        self.assertEqual(len(spikes), 1)
        a, b, note = spikes[0]
        self.assertAlmostEqual(a, 190, delta=5)               # 300 s - 10 s delay - 100 s piece start
        self.assertIn('chat exploded', note)
        self.assertIn('KEKW', note)
        self.assertEqual(twitch.chat_spikes([], t0, t0 + 600), [])

    def test_viewer_clips(self):
        from clipper import twitch
        t0 = 2_000_000.0
        clips = [{'created': t0 + 100, 'duration': 30}, {'created': t0 + 110, 'duration': 30},
                 {'created': t0 + 900, 'duration': 30}]                                # the last one: another piece
        marks = twitch.clip_marks(clips, t0, t0 + 600, delay=10)
        self.assertEqual(len(marks), 1)
        a, b, note = marks[0]
        self.assertEqual((a, b), (60.0, 100.0))
        self.assertIn('x2', note)

    def test_obs_pieces(self):
        import os
        import time
        from clipper import live
        from datetime import datetime
        self.assertEqual(live.piece_start('/x/2026-11-19 00-10-03.mkv'), datetime(2026, 11, 19, 0, 10, 3).timestamp())
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / '2026-11-19 00-00-00.mkv', Path(d) / '2026-11-19 00-10-00.mkv'
            a.write_bytes(b'x' * 10)
            b.write_bytes(b'y' * 10)
            os.utime(a, (time.time() - 50, time.time() - 50))
            (Path(d) / 'notes.txt').write_text('not a video')
            sizes = {}
            self.assertEqual(live.finished_pieces(d, 0, sizes), [a])                  # the newest is still recording
            now = time.time()
            self.assertEqual(live.finished_pieces(d, 0, sizes, now=now + live.IDLE_S + 1), [a, b])  # stream ended

    def test_twitch_notes_are_hints(self):
        from clipper import hints
        self.assertEqual(hints.strip_hints('kya hua [chat exploded ~15 s: KEKW] [viewers clipped this x2]').split(),
                         ['kya', 'hua'])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'transcript').mkdir()
            (Path(d) / 'transcript' / 'twitch.json').write_text('[[10.0, 25.0, "[viewers clipped this]"]]')
            self.assertEqual(hints.twitch_events(Path(d)), [(10.0, 25.0, '[viewers clipped this]')])
            self.assertEqual(hints.twitch_events(Path(d) / 'nothing'), [])

    def test_heavy_steps_step_aside_for_obs(self):
        import os
        import time
        from unittest import mock
        import run
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(run, 'ROOT', Path(d)):
                self.assertFalse(run.live_running())
                hb = Path(d) / 'output' / '_live' / 'gta6'
                hb.mkdir(parents=True)
                (hb / 'heartbeat').write_text(str(time.time()))
                self.assertTrue(run.live_running())
                (hb / 'heartbeat').write_text(str(time.time() - 600))                 # a session that stopped
                self.assertFalse(run.live_running())
        self.assertIn('edit', run.HEAVY)
        self.assertNotIn('live', run.HEAVY)


class BoldClips(unittest.TestCase):
    """Nothing censored, bold takes count extra (the owner's choice, 2026-11-19): the blind critic learns the
    choice from one line in its packet, and "bold_clips": "neutral" leaves it out (the critic's old rule)."""

    def packet(self, setting):
        import contextlib
        import io
        from unittest import mock
        from clipper import common, critic, sound
        words = (sentence('honestly most fitness advice on youtube is complete garbage and you know it.', 0.0)
                 + sentence('bhai sach bolun toh ye log sirf paise ke liye bolte hain yaar.', 5.0))
        lines = [{'s': words[0]['s'], 'e': words[12]['e'], 'text': ' '.join(w['w'] for w in words[:13])},
                 {'s': words[13]['s'], 'e': words[-1]['e'], 'text': ' '.join(w['w'] for w in words[13:])}]
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d) / 'output' / 'bold-test'
            (pdir / 'transcript').mkdir(parents=True)
            (pdir / 'transcript' / 'words.json').write_text(json.dumps(words))
            (pdir / 'transcript' / 'sentences.json').write_text(json.dumps(lines))
            (pdir / 'project.json').write_text(json.dumps({'language': 'en', 'duration': 12.0}))
            (pdir / 'clips.json').write_text(json.dumps({'clips': [
                {'title': 'Fitness advice is garbage', 'ranges': [[0.0, words[12]['e']]]},
                {'title': 'Sirf paise ke liye', 'ranges': [[words[13]['s'], words[-1]['e']]]}]}))
            saved = common.settings
            common.settings = lambda: dict(common.DEFAULT_SETTINGS, **setting)
            try:
                with mock.patch.object(sound, 'ensure', return_value=None), \
                        contextlib.redirect_stdout(io.StringIO()):
                    critic.prepare(pdir, 'clips', 1)
            finally:
                common.settings = saved
            return (pdir / 'critic' / 'run-1.txt').read_text(encoding='utf-8')

    def test_boost_note_in_the_critic_packet_by_default(self):
        from clipper import common
        self.assertEqual(common.DEFAULT_SETTINGS['bold_clips'], 'boost')
        text = self.packet({})
        self.assertIn('# Bold takes: BOOST', text)
        self.assertIn('caste slur on its own earns nothing', text)
        self.assertIn('fitness advice', text)                  # the clips are still there, word for word

    def test_neutral_leaves_the_critic_packet_as_before(self):
        self.assertNotIn('Bold takes', self.packet({'bold_clips': 'neutral'}))
        self.assertNotIn('Bold takes', self.packet({'bold_clips': False}))

    def test_readers_and_the_live_helper_get_the_same_choice(self):
        from clipper import common
        saved = common.settings
        try:
            common.settings = lambda: dict(common.DEFAULT_SETTINGS)
            self.assertIn('strong-claim', common.bold_note('reader'))
            self.assertIn('bold takes count extra', common.bold_note('live'))
            common.settings = lambda: dict(common.DEFAULT_SETTINGS, bold_clips='neutral')
            self.assertEqual(common.bold_note('reader'), '')
            self.assertEqual(common.bold_note('live'), '')
        finally:
            common.settings = saved


class StarredWords(unittest.TestCase):
    """Rude words with stars in the text only (the owner's choice, 2026-11-19): "F******" in the captions and
    posting texts; the sound and the transcript keep every word; "star_words": false shows them in full."""

    def caption_text(self, **meta_extra):
        meta = meta_for(sentence('what the fuck is this chutiya plan yaar.', 0.0))
        meta.update(meta_extra)
        return ' '.join(w['text'] for g in plan.caption_groups(meta) for w in g['words'])

    def test_captions_get_stars(self):
        self.assertEqual(self.caption_text(star_words=True), 'WHAT THE F*** IS THIS C****** PLAN YAAR')
        self.assertIn('P***', self.caption_text(star_words=True, stars=['plan']))       # a word Claude marked
        self.assertEqual(self.caption_text(), 'WHAT THE FUCK IS THIS CHUTIYA PLAN YAAR')  # a bare plan: in full
        self.assertEqual(self.caption_text(star_words=False), 'WHAT THE FUCK IS THIS CHUTIYA PLAN YAAR')

    def test_hinglish_caption_and_devanagari(self):
        from clipper import stars
        w = sentence('ye banda', 0.0) + [W('chutiya', 0.8, 1.2, orig='चूतिया')]
        meta = meta_for(w)
        meta['star_words'] = True
        caps = ' '.join(x['text'] for g in plan.caption_groups(meta) for x in g['words'])
        self.assertEqual(caps, 'YE BANDA C******')
        self.assertEqual(stars.star('चूतिया'), 'चू**')
        self.assertEqual(stars.star('fucking!'), 'f******!')

    def test_harmless_words_stay(self):
        from clipper import stars
        for word in ('chodo', 'chhodo', 'गाड़ी', 'लड़ाई', 'ganda', 'Dickens', 'cocktail', 'Gandhi', 'class',
                     'assessment', 'saala', 'sex'):
            self.assertFalse(stars.is_rude(word), word)

    def test_posting_texts(self):
        from clipper import stars
        self.assertEqual(stars.star_text('Ye banda poora chutiya hai, what the fuck | GTA 6 Hindi #Shorts'),
                         'Ye banda poora c****** hai, what the f*** | GTA 6 Hindi #Shorts')
        self.assertEqual(stars.star_text('Already F****** starred'), 'Already F****** starred')
        self.assertTrue(stars.on({}) and not stars.on({'star_words': False}))

    def test_post_json_gets_stars(self):
        import contextlib
        import io
        from clipper import common, post
        clip = {'id': 1, 'title': 'Chutiya plan', 'ranges': [[0.0, 20.0]], 'caption': 'what the fuck #gta6',
                'stars': ['cheater'],
                'post': {'youtube': {'title': 'Ye cheater nikla, what the fuck | GTA 6 #Shorts', 'description': 'x'},
                         'instagram': {'caption': 'Bhenchod kya scene hai'}}}
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'edited').mkdir()
            (pdir / 'edited' / '01-chutiya-plan.mp4').write_bytes(b'')
            (pdir / 'clips.json').write_text(json.dumps({'clips': [clip]}))
            (pdir / 'project.json').write_text('{}')
            saved = common.settings
            try:
                for on, want in ((None, 'Ye c****** nikla, what the f*** | GTA 6 #Shorts'),
                                 (False, 'Ye cheater nikla, what the fuck | GTA 6 #Shorts')):
                    common.settings = lambda: dict(common.DEFAULT_SETTINGS, **({} if on is None else {'star_words': on}))
                    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                        kit, _ = post.build(pdir)
                    c = kit['clips'][0]
                    self.assertEqual(c['text']['youtube']['title'], want)
                    if on is None:
                        self.assertEqual((c['title'], c['caption'], c['text']['instagram']['caption']),
                                         ('C****** plan', 'what the f*** #gta6', 'B******* kya scene hai'))
            finally:
                common.settings = saved


class FacecamFinder(unittest.TestCase):
    """v2.7: a rectangular cam with two people in it (they move and look down, so no single face stays put)."""

    @staticmethod
    def frames(with_box=True, n=24, seed=1):
        import numpy as np
        rng = np.random.default_rng(seed)
        out = []
        for _ in range(n):
            f = rng.integers(0, 140, (360, 640, 3), dtype=np.uint8)            # the game: changes every frame
            if with_box:
                f[140:230, 486:640] = rng.integers(170, 230, (90, 154, 3), dtype=np.uint8)   # the cam: a bright room
            out.append(f)
        return out

    @staticmethod
    def faces(n=24, seed=2):
        import numpy as np
        rng = np.random.default_rng(seed)
        per = []
        for i in range(n):                    # two people side by side, leaning; often nobody is found
            fs = []
            if i % 3:
                fs.append((520 + rng.uniform(-14, 14), 170 + rng.uniform(-6, 6), 26.0))
            if i % 2:
                fs.append((600 + rng.uniform(-14, 14), 172 + rng.uniform(-6, 6), 25.0))
            per.append(fs)
        return per

    def test_two_people_cam_found_by_its_border(self):
        from clipper import facecam
        box = facecam.framed_box(self.frames(), self.faces(), 640, 360)
        self.assertIsNotNone(box)
        self.assertEqual(box['shape'], 'rect')
        self.assertAlmostEqual(box['x'], 486, delta=3)
        self.assertAlmostEqual(box['y'], 140, delta=3)
        self.assertAlmostEqual(box['y'] + box['h'], 230, delta=3)

    def test_two_person_finder_only_for_gameplay_and_streams(self):
        # v2.7: a podcast recorded in boxes must never be taken for a webcam (it would then count as gameplay)
        import numpy as np
        from unittest import mock
        from clipper import facecam, kind
        rng = np.random.default_rng(5)                 # people moving about the whole box, as on the GTA stream
        frames = self.frames()
        faces = [[(float(rng.uniform(500, 625)), float(170 + rng.uniform(-6, 6)), 26.0)] if i % 3 else []
                 for i in range(24)]
        with mock.patch.object(facecam, '_sample', return_value=frames), \
                mock.patch.object(facecam, '_faces_px', side_effect=faces):
            self.assertIsNone(facecam.detect('v.mp4', 600, 640, 360))                 # a normal video: no
        with mock.patch.object(facecam, '_sample', return_value=frames), \
                mock.patch.object(facecam, '_faces_px', side_effect=faces):
            self.assertIsNotNone(facecam.detect('v.mp4', 600, 640, 360, framed=True))  # gameplay / a stream: yes
        self.assertEqual(kind.stream_hint({'title': 'Mic Talks with Guru Ji', 'source': 'https://youtu.be/x'}), [])
        self.assertTrue(kind.stream_hint({'title': 'GTA 6 day one', 'source': 'https://youtu.be/x'}))
        self.assertTrue(kind.stream_hint({'title': 'Chill evening', 'source': 'https://www.twitch.tv/videos/1'}))
        self.assertTrue(kind.stream_hint({'title': 'x', 'categories': ['Gaming']}))

    def test_no_box_no_cam(self):
        # people near a side but no fixed box around them (a normal video): never taken for a cam
        from clipper import facecam
        self.assertIsNone(facecam.framed_box(self.frames(with_box=False), self.faces(), 640, 360))

    @staticmethod
    def low_faces(n=24, seed=3):
        # as on the stream, scaled to these frames: one friend higher, one low in the cam (centres 531-620 of a
        # 410-670 cam, faces 87 px)
        import numpy as np
        rng = np.random.default_rng(seed)
        per = []
        for i in range(n):
            fs = []
            if i % 2:
                fs.append((530 + rng.uniform(-10, 10), 180 + rng.uniform(-2, 2), 29.0))
            if i % 3:
                fs.append((600 + rng.uniform(-10, 10), 210 + rng.uniform(-2, 2), 29.0))
            per.append(fs)
        return per

    def test_game_edge_below_the_cam_is_not_its_border(self):
        # 2026-11-21, a GTA 6 stream: the friends sat low in the cam, so the bottom border was searched below them
        # and a fixed line of the game 200 px lower was taken for it; the 16:9 cam came out square and the layout
        # shrank the faces. The box now ends at the cam's own border, where a 16:9 picture ends.
        from clipper import facecam
        frames = self.frames()
        for f in frames:
            f[296:300, 486:640] = 250                        # a fixed bright line of the game below the cam
        box = facecam.framed_box(frames, self.low_faces(), 640, 360)
        self.assertIsNotNone(box)
        self.assertAlmostEqual(box['y'], 140, delta=3)
        self.assertAlmostEqual(box['y'] + box['h'], 230, delta=3)      # was 296: the game line
        self.assertFalse(facecam.is_tall(box))

    def test_a_line_in_the_room_above_the_faces_is_not_a_border(self):
        # a tall cam with a shelf across it, the people below the shelf: the shelf is never taken for the border
        import numpy as np
        from clipper import facecam
        rows = np.full(359, 1.0)
        rows[139], rows[229], rows[299] = 40.0, 40.0, 40.0              # top border, a shelf, bottom border
        self.assertEqual(facecam.camera_shape(rows, 154, 140, 300, True, True, (245, 270)), (140, 300))
        self.assertEqual(facecam.camera_shape(rows, 154, 140, 300, True, True, (170, 215)), (140, 230))
        self.assertEqual(facecam.camera_shape(rows, 154, 140, 228, True, True, (170, 215)), (140, 228))   # 16:9 already
        self.assertTrue(facecam.is_tall({'shape': 'rect', 'w': 154, 'h': 160}))
        self.assertFalse(facecam.is_tall({'shape': 'circle', 'w': 154, 'h': 154}))

    def test_cam_fills_its_panel_up_to_the_margins(self):
        # the owner's choice, 2026-11-21: 50 px free left, right and top (captions), 30 px at the bottom; the cam
        # grows evenly until one side reaches them (a 16:9 cam fills the width, a round or 4:3 one the height)
        from clipper import facecam
        from clipper.common import DEFAULT_SETTINGS
        m = facecam.margins(DEFAULT_SETTINGS['facecam_margins'])
        self.assertEqual(m, {'left': 50, 'right': 50, 'top': 50, 'bottom': 30})
        wide = facecam.geometry({'x': 1458, 'y': 410, 'w': 462, 'h': 260, 'shape': 'rect'}, 1920, 1080, m)
        self.assertEqual((wide['cam_w'], wide['cam_h'], wide['cam_x'], wide['cam_y']), (980, 550, 50, 120))
        rnd = facecam.geometry({'x': 1500, 'y': 400, 'w': 300, 'h': 300, 'shape': 'circle'}, 1920, 1080, m)
        self.assertEqual((rnd['cam_w'], rnd['cam_h'], rnd['cam_y']), (690, 690, 50))
        before = facecam.margins({'left': 60, 'right': 60, 'top': 90, 'bottom': 30})     # the way back
        old = facecam.geometry({'x': 1458, 'y': 410, 'w': 462, 'h': 260, 'shape': 'rect'}, 1920, 1080, before)
        self.assertEqual((old['cam_w'], old['cam_h'], old['cam_x'], old['cam_y']), (958, 540, 61, 145))   # as v2.7.1
        self.assertEqual(facecam.margins([60, 60, 90, 30]), before)
        self.assertEqual(facecam.margins({'top': 'x', 'left': 20}), {'left': 20, 'right': 50, 'top': 50, 'bottom': 30})
        self.assertEqual(facecam.geometry({'x': 1458, 'y': 410, 'w': 462, 'h': 260, 'shape': 'rect'}, 1920, 1080), wide)

    def test_doubtful_box_gets_a_picture(self):
        import subprocess
        import tempfile
        from pathlib import Path
        from clipper import facecam
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / 'v.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=gray:s=640x360:d=1', str(v)],
                           check=True)
            out = facecam.box_sheet(v, {'x': 486, 'y': 140, 'w': 154, 'h': 160}, 0.5, Path(d) / 'f' / 'box.jpg')
            self.assertTrue(out.exists())


class SoundTiming(unittest.TestCase):
    """v2.7: a mood sound never starts before its moment (clip 159: a trombone started 1 s before the crash)."""

    @staticmethod
    def cues(peak, onset):
        from unittest import mock
        from clipper import plan
        sound = {'file': 's.mp3', 'path': 'sounds/fail/s.mp3', 'variant': 0, 'start': 0.0, 'length': 2.6, 'peak': peak,
                 'norm_db': 0.0}
        with mock.patch.object(plan.sfxlib, 'pick', side_effect=lambda role, *a, **k: None if role == 'whoosh' else sound):
            out = plan.sfx_cues([], [], 20.0, moods=[(5.0, 'fail')], onset=onset)
        return [c for c in out if c['role'] == 'fail'][0]['at']

    def test_slow_sound_starts_on_the_moment(self):
        self.assertAlmostEqual(self.cues(1.06, 'moment'), 4.9, places=3)     # was 3.94: a second early
        self.assertAlmostEqual(self.cues(1.06, 'peak'), 3.94, places=3)      # "sound_onset": "peak": as before

    def test_quick_sound_lands_as_before(self):
        self.assertAlmostEqual(self.cues(0.02, 'moment'), 4.98, places=3)
        self.assertAlmostEqual(self.cues(0.02, 'peak'), 4.98, places=3)


class FrameSheets(unittest.TestCase):
    """v2.7, gameplay and streams only: frame sheets, close-ups where the readers point, clips from the event."""

    def test_only_for_gameplay_and_streams(self):
        from clipper import watch
        self.assertFalse(watch.wanted({'title': 'Mic Talks with Guru Ji', 'video_kind': {}}, {})[0])
        self.assertTrue(watch.wanted({'title': 'x', 'video_kind': {'live': True}}, {})[0])
        self.assertTrue(watch.wanted({'title': 'GTA 6 day one gameplay', 'video_kind': {}}, {})[0])
        self.assertFalse(watch.wanted({'video_kind': {'live': True}}, {'watch_gameplay': False})[0])   # way back
        # v2.7.1 review: a game or console in the title of a podcast or a review is not gameplay
        self.assertFalse(watch.wanted({'title': 'PS5 Pro review in Hindi', 'video_kind': {}}, {})[0])
        self.assertFalse(watch.wanted({'title': 'Gaming addiction in kids | Doctor podcast', 'video_kind': {}}, {})[0])
        self.assertTrue(watch.wanted({'title': 'x', 'source': 'https://www.twitch.tv/videos/1', 'video_kind': {}}, {})[0])

    def test_sheet_of_21_frames_with_marks(self):
        import cv2
        import numpy as np
        from clipper import watch
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            tiles = []
            for k in range(21):
                f = d / f'f{k:02d}.jpg'
                cv2.imwrite(str(f), np.full((180, 320, 3), 90, np.uint8))
                tiles.append((f, f'0:00:{k * 10:02d}', k == 4, 'bhaag' if k == 5 else '', False))
            out = watch.compose(tiles, d / 'sheet.jpg')
            img = cv2.imread(str(out))
            self.assertEqual(img.shape[:2], (3 * watch.TILE_H, 7 * watch.TILE_W))      # 7 across, 3 down
            b, g, r = img[watch.TILE_H // 2, 4 * watch.TILE_W + 2]                        # frame 5's left border
            self.assertGreater(int(r), 150)
            self.assertLess(int(b), 100)                                                  # red: the sound jumps

    def test_red_border_only_on_the_loudest(self):
        # a stream with friends is loud everywhere: at a fixed 6 dB, 53 % of the GTA stream's frames were red
        import numpy as np
        from clipper import watch
        rng = np.random.default_rng(3)
        loud_stream = rng.uniform(4, 14, 3600).astype(np.float32)
        level = watch.loud_level(loud_stream)
        slots = [loud_stream[t:t + 10].max() for t in range(0, 3600, 10)]
        self.assertAlmostEqual(np.mean(np.array(slots) >= level), watch.LOUD_SHARE, delta=0.03)
        self.assertEqual(watch.loud_level(np.zeros(600, np.float32)), watch.LOUD_DB)      # a calm video: the floor

    def test_spots_merged_and_events_collected(self):
        from clipper import watch
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'parts').mkdir()
            (pdir / 'frames').mkdir()
            (pdir / 'parts' / 'part-01.json').write_text(json.dumps({'look_closer': [
                {'at': 100, 'where': 'game', 'why': 'fire'}, {'at': 108, 'where': 'game', 'why': 'running'},
                {'at': 300, 'where': 'webcam', 'why': 'someone falls'}]}))
            spots = watch.requests(pdir)
            self.assertEqual([(s['at'], s['where']) for s in spots], [(100.0, 'game'), (300.0, 'webcam')])
            (pdir / 'frames' / 'spots.json').write_text(json.dumps(spots))
            (pdir / 'frames' / 'zoom-batch-01.json').write_text(json.dumps([
                {'spot': 1, 'verdict': 'clip', 'event_at': 98, 'end': 130, 'title': 'Aag', 'why': 'bike fire'},
                {'spot': 2, 'verdict': 'no', 'event_at': None, 'end': None}]))
            events = watch.collect(pdir)
            self.assertEqual([(e['event_at'], e['end'], e['where']) for e in events], [(98.0, 130.0, 'game')])

    def test_clips_start_at_their_event(self):
        from unittest import mock
        from clipper import watch
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'frames').mkdir()
            (pdir / 'project.json').write_text('{}')
            (pdir / 'clips.json').write_text(json.dumps({'clips': [
                {'id': 1, 'ranges': [[110.0, 140.0]]},                       # starts on the reaction
                {'id': 2, 'ranges': [[500.0, 540.0]]}]}))                    # shows its event already
            (pdir / 'frames' / 'events.json').write_text(json.dumps([
                {'spot': 1, 'event_at': 100.0, 'end': 140.0, 'where': 'game', 'title': 'A', 'why': ''},
                {'spot': 2, 'event_at': 510.0, 'end': 530.0, 'where': 'game', 'title': 'B', 'why': ''},
                {'spot': 3, 'event_at': 900.0, 'end': 925.0, 'where': 'webcam', 'title': 'C', 'why': 'chair'}]))
            with mock.patch.object(watch, '_video', return_value=Path('v.mp4')), \
                    mock.patch.object(watch, 'exact_sheet') as sheet:
                done = watch.apply_events(pdir)
            self.assertEqual([w for w, _, _ in done], ['starts at its event', 'already shows it', 'new clip'])
            clips = json.loads((pdir / 'clips.json').read_text())['clips']
            self.assertEqual((clips[0]['ranges'][0][0], clips[0]['event_at']), (98.5, 100.0))
            self.assertEqual((clips[2]['id'], clips[2]['ranges'], clips[2]['event_where']), (3, [[898.5, 925.0]], 'webcam'))
            self.assertEqual(sheet.call_count, 2)                            # an exact-frame sheet for each
            done = watch.apply_events(pdir, dry=True)                         # run again: nothing moves twice
            self.assertEqual([w for w, _, _ in done], ['already shows it'] * 3)

    def test_the_event_plays_whole(self):
        # pause cutting leaves the event's first seconds alone; the talk after it is tightened as usual
        words = [W('Are', 105.0, 105.3), W('bhaag', 107.5, 107.9), W('bhaag', 109.5, 109.9),
                 W('phir', 115.0, 115.3), W('bike', 116.5, 116.8), W('phat', 118.0, 118.3), W('gayi', 118.4, 118.7)]
        clip = {'ranges': [[98.5, 119.0]], 'event_at': 100.0}
        out = cut.with_jump_cuts(clip, words, {}, True)
        self.assertTrue(out['ranges'][0][0] == 98.5 and out['ranges'][0][1] > 109.9)      # 98.5 to past "bhaag bhaag"
        self.assertGreater(len(out['ranges']), 1)                                          # later pauses still cut
        plain = cut.with_jump_cuts({'ranges': [[98.5, 119.0]]}, words, {}, True)
        self.assertLess(plain['ranges'][0][1], 109.0)                                     # without an event: cut
        r = cut.snap_piece(clip, 98.5, out['ranges'][0][1], words)
        self.assertEqual(r[0], 98.5)                                                       # starts on the event


class GameSubtitles(unittest.TestCase):
    """v2.8: with an English streamer, a line the game's own subtitles show on screen is a game line (no captions)."""

    def lines_for(self, words, spans):
        return [{'s': words[a]['s'], 'e': words[b]['e'], 'i0': a, 'i1': b} for a, b in spans]

    def test_match(self):
        from clipper import subtitles as st
        heard = st.tokens('you think you can just walk in here')
        self.assertTrue(st.is_game(*st.on_screen(heard, 'You think you can just walk in here?')))
        self.assertTrue(st.is_game(*st.on_screen(heard, 'You think you can just walkin here?')))   # a reading slip
        self.assertFalse(st.is_game(*st.on_screen(st.tokens('bro this guy is crazy'),
                                                    'You think you can just walk in here?')))
        self.assertFalse(st.is_game(*st.on_screen(st.tokens('go to the car now bro'), 'Go to the')))  # 3 of 6
        self.assertFalse(st.is_game(*st.on_screen(heard, '')))

    def test_webcam_blacked_out(self):
        import numpy as np
        from clipper import subtitles as st
        img = np.full((1080, 1920, 3), 200, np.uint8)
        out = st.band(img, {'x': 1458, 'y': 700, 'w': 462, 'h': 300})
        self.assertEqual(out.shape[0], int(1080 * st.SUB_BOTTOM) - int(1080 * st.SUB_TOP))
        self.assertEqual(int(out[100, -1].sum()), 0)                 # inside the cam box
        self.assertEqual(int(out[100, 0].sum()), 600)                # outside it
        self.assertEqual(int(out[-1, -1].sum()), 600)                # below it

    def scan(self, read, voices_rows=None):
        """scan() with a stand-in reader: read(t) -> the text on screen at t seconds."""
        from clipper import subtitles as st
        words = (sentence('you think you can just walk in here', 0.0) + sentence('bro this guy is crazy yaar', 5.0)
                 + sentence('get in the car right now', 10.0))
        lines = self.lines_for(words, [(0, 7), (8, 13), (14, 19)])
        d = tempfile.mkdtemp()
        pdir = Path(d)
        (pdir / 'transcript').mkdir()
        if voices_rows:
            (pdir / 'transcript' / 'voices.json').write_text(json.dumps(
                {'v': 1, 'main': 0, 'voices': {}, 'lines': [[ln['s'], ln['e'], lab, like]
                                                            for ln, (lab, like) in zip(lines, voices_rows)]}))
        project = {'language': 'en', 'video_kind': {'gaming': True}}
        with mock.patch.object(st, 'engine', return_value=lambda img: None), \
                mock.patch.object(st, 'frame_at', side_effect=lambda video, t: t), \
                mock.patch.object(st, 'prepare', side_effect=lambda img, cam=None: img), \
                mock.patch.object(st, 'read_text', side_effect=lambda t, ocr: read(t)), \
                mock.patch.object(st, 'settings', return_value={}):
            st.scan(pdir, project, [{'ranges': [[0.0, 13.0]]}], words, lines, 'video.mp4', quiet=True)
        return pdir, project, words, lines

    def test_scan_and_game_words(self):
        from clipper import voices
        subs = {(0.0, 3.2): 'You think you can just walk in here?', (10.0, 12.5): 'Get in the car right now!'}
        read = lambda t: next((x for (a, b), x in subs.items() if a <= t <= b), '')     # noqa: E731
        pdir, project, words, lines = self.scan(read, [(1, 0.1), (0, 0.9), (1, 0.15)])
        with mock.patch('clipper.subtitles.settings', return_value={}):
            game = voices.game_words(pdir, project, words, lines)
        self.assertEqual(game, set(range(0, 8)) | set(range(14, 20)))   # the line outside the clips was checked
        v = json.loads((pdir / 'transcript' / 'voices.json').read_text())
        v['lines'] = [[a, b, 0, 0.9] for a, b, *_ in v['lines']]          # every line in the streamer's voice
        (pdir / 'transcript' / 'voices.json').write_text(json.dumps(v))
        hindi = dict(project, language='hinglish')                       # Hinglish keeps its own rule (voice +
        self.assertEqual(voices.game_words(pdir, hindi, words, lines), set())   # language): subtitles not used
        with mock.patch('clipper.subtitles.settings', return_value={}):
            self.assertEqual(voices.game_words(pdir, project, words, lines), game)

    def test_no_subtitles_on_screen(self):
        from clipper import subtitles as st
        pdir, *_ = self.scan(lambda t: '', [(1, 0.1), (0, 0.9), (1, 0.15)])
        s = st.load(pdir)
        self.assertEqual(st.game_lines(pdir, []), set())
        self.assertFalse(s.get('none'))         # only 2 other-voice lines tried (< PRECHECK): no verdict yet
        self.assertEqual(len(s['lines']), 3)

    def test_a_video_without_subtitles_is_read_once(self):
        from clipper import subtitles as st
        words, spans = [], []
        for k in range(14):                                   # 14 lines in another voice, nothing on screen
            ws = sentence('so we go there and then', k * 5.0)
            spans.append((len(words), len(words) + len(ws) - 1))
            words += ws
        lines = self.lines_for(words, spans)
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            (pdir / 'transcript' / 'voices.json').write_text(json.dumps(
                {'v': 1, 'main': 0, 'voices': {}, 'lines': [[ln['s'], ln['e'], 1, 0.1] for ln in lines]}))
            reads = []
            with mock.patch.object(st, 'engine', return_value=lambda img: None), \
                    mock.patch.object(st, 'frame_at', side_effect=lambda video, t: t), \
                    mock.patch.object(st, 'prepare', side_effect=lambda img, cam=None: img), \
                    mock.patch.object(st, 'read_text', side_effect=lambda t, ocr: reads.append(t) or ''), \
                    mock.patch.object(st, 'settings', return_value={}):
                project = {'language': 'en', 'video_kind': {'gaming': True}}
                st.scan(pdir, project, [{'ranges': [[0.0, 70.0]]}], words, lines, 'v.mp4', quiet=True)
                self.assertTrue(st.load(pdir)['none'])
                self.assertEqual(len(reads), st.PRECHECK * len(st.PROBES))      # 10 lines, not 14
                st.scan(pdir, project, [{'ranges': [[0.0, 70.0]]}], words, lines, 'v.mp4', quiet=True)
                self.assertEqual(len(reads), st.PRECHECK * len(st.PROBES))      # the next run reads nothing

    def test_only_english_gameplay(self):
        from clipper import subtitles as st
        with mock.patch.object(st, 'settings', return_value={}):
            self.assertTrue(st.wanted({'language': 'en', 'video_kind': {'live': True}}))
            self.assertFalse(st.wanted({'language': 'hinglish', 'video_kind': {'live': True}}))
            self.assertFalse(st.wanted({'language': 'en', 'video_kind': {}}))          # a podcast
        with mock.patch.object(st, 'settings', return_value={'game_subtitles': False}):
            self.assertFalse(st.wanted({'language': 'en', 'video_kind': {'live': True}}))


class ResolveExport(unittest.TestCase):
    """v2.8: "export to resolve": a clip as a Final Cut Pro 7 XML timeline (its pieces, sound, sound effects)."""

    def test_pieces_follow_the_pause_cuts(self):
        from clipper import resolve
        meta = {'parts': [[0.38, 3.6], [4.92, 12.88]], 'duration': 11.18}
        self.assertEqual(resolve.pieces(meta), [(0.0, 3.22), (3.22, 11.18)])
        self.assertEqual(resolve.pieces({'duration': 9.0}), [(0.0, 9.0)])

    def test_timeline(self):
        import xml.dom.minidom
        from fractions import Fraction
        from clipper import resolve
        x = resolve.timeline_xml('Fail Hoga (ClipKaro)', '/tmp/my clips/01 गिरा.mov', 11.18, Fraction(30),
                                 [(0.0, 3.22), (3.22, 11.18)], [('/tmp/sfx-01.wav', 4.34, 2.5)])
        d = xml.dom.minidom.parseString(x.encode('utf-8'))
        spans = [(c.getAttribute('id'), int(c.getElementsByTagName('start')[0].firstChild.data),
                  int(c.getElementsByTagName('end')[0].firstChild.data)) for c in d.getElementsByTagName('clipitem')]
        self.assertEqual(spans, [('v-1', 0, 97), ('v-2', 97, 335), ('a-1', 0, 97), ('a-2', 97, 335), ('sfx-1', 130, 205)])
        self.assertEqual(len(d.getElementsByTagName('marker')), 1)          # one pause cut
        # spaces and Hindi letters encoded; on Windows /tmp is on a drive (file://localhost/C:/tmp/...)
        self.assertRegex(x, r'file://localhost/([A-Za-z]:/)?tmp/my%20clips/01%20%E0%A4%97')
        self.assertIn('<width>1080</width><height>1920</height>', x)

    @unittest.skipUnless(os.name == 'nt', 'a Windows path')
    def test_windows_file_url(self):
        from clipper import resolve
        self.assertEqual(resolve.file_url(r'D:\my clips\01 गिरा.mov'),
                         'file://localhost/D:/my%20clips/01%20%E0%A4%97%E0%A4%BF%E0%A4%B0%E0%A4%BE.mov')

    def test_copies_only_on_linux_unless_set(self):
        from clipper import resolve
        with mock.patch.object(resolve, 'settings', return_value={}), mock.patch.object(resolve.sys, 'platform', 'win32'):
            self.assertFalse(resolve.copies_wanted())
        with mock.patch.object(resolve, 'settings', return_value={}), mock.patch.object(resolve.sys, 'platform', 'linux'):
            self.assertTrue(resolve.copies_wanted())
        with mock.patch.object(resolve, 'settings', return_value={'resolve_copies': 'no'}), \
                mock.patch.object(resolve.sys, 'platform', 'linux'):
            self.assertFalse(resolve.copies_wanted())


class BoastThenFail(unittest.TestCase):
    """v2.9: game-over screens as transcript lines, story clips of up to 6 pieces (pieces without words allowed),
    and seconds kept whole."""

    def test_game_over_titles(self):
        from clipper import gameover as go
        self.assertEqual(go.title_of(['FaiLed', 'THE PHOENIX WAS DESTROYED.'], [0.29, 0.04]),
                         ('FAILED', 'THE PHOENIX WAS DESTROYED.'))
        self.assertEqual(go.title_of(['wasted'], [0.2]), ('WASTED', ''))
        self.assertIsNone(go.title_of(['failed to load save'], [0.04]))          # small text: not a screen title
        self.assertIsNone(go.title_of(['VB 9973 16', 'OR'], [0.12, 0.16]))        # big text, no fail word
        keys = [5420.86, 5425.03, 5429.2, 5433.36, 5437.53, 5441.7, 5445.86]
        self.assertEqual(go.screens_from([(5437.53, 'FAILED', 'THE PHOENIX WAS DESTROYED.')], keys),
                         [[5437.03, 5441.53, 'FAILED', 'THE PHOENIX WAS DESTROYED.']])
        two = go.screens_from([(100.0, 'WASTED', ''), (104.0, 'WASTED', ''), (300.0, 'WASTED', '')], [100.0, 104.0, 108.0, 300.0])
        self.assertEqual([x[:2] for x in two], [[99.5, 108.0], [299.5, 304.0]])

    def test_screens_are_lines_of_their_own(self):
        from clipper import hints, gameover
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            (pdir / 'transcript' / 'gameover.json').write_text(json.dumps(
                {'v': gameover.GAMEOVER_V, 'screens': [[5437.03, 5441.53, 'FAILED', 'THE PHOENIX WAS DESTROYED.']]}))
            lines = [{'s': 5436.1, 'e': 5442.6, 'text': 'main karta hoon ... who is gonna try next?', 'i0': 0, 'i1': 9}]
            with mock.patch('clipper.common.settings', return_value={}):
                notes = hints.silent_notes(pdir, {'video_kind': {'gaming': True}}, lines)
        self.assertEqual(notes, [{'s': 5437.03, 'e': 5441.53, 'note': '[on screen: FAILED - THE PHOENIX WAS DESTROYED.]'}])
        self.assertEqual(hints.strip_hints('arre [on screen: FAILED - X] yaar').split(), ['arre', 'yaar'])

    def test_pieces_without_words_and_kept_whole(self):
        words = sentence('main karta hoon main karta hoon', 10.0) + sentence('who is gonna try next', 14.0)
        clip = {'ranges': [[5.0, 8.0]], 'keep_whole': []}
        self.assertEqual(cut.snap_piece(clip, 5.0, 8.0, words), (5.0, 8.0, None, None))   # shown as given
        self.assertIsNone(cut.snap_piece(clip, 5.0, 5.3, words))                           # a sliver: dropped
        plain = cut.snap_piece(clip, 9.0, 13.0, words)
        self.assertGreater(plain[0], 9.5)                                                  # trimmed to the words
        kept = cut.snap_piece(dict(clip, keep_whole=[[9.0, 13.0]]), 9.0, 13.0, words)
        self.assertEqual(kept[:2], (9.0, 13.0))                                            # exactly as given
        fades = cut.piece_fades([[0, 2], [5.0, 8.0], [20, 22]], 1, 5.0, 8.0, 3.0, None, None)
        self.assertIn('afade=t=in', fades)

    def test_no_pause_cut_inside_kept_seconds(self):
        words = sentence('chalo', 0.0) + sentence('arre yaar', 1.3) + sentence('kya hua', 3.0)
        clip = {'ranges': [[0.0, 4.0]]}
        cut_all = cut.with_jump_cuts(clip, words, {}, True)
        self.assertGreater(len(cut_all['ranges']), 1)
        kept = cut.with_jump_cuts(dict(clip, keep_whole=[[0.2, 3.5]]), words, {}, True)
        self.assertEqual(len(kept['ranges']), 1)

    def test_story_candidates(self):
        from clipper import topics as tp
        words = (sentence('ye mission hum like a boss karenge dekhna', 10.0) + sentence('agar fail hua to clip banegi', 40.0)
                 + sentence('arre gaadi paani mein gayi yaar', 300.0) + sentence('who is gonna try next bhai', 312.0))
        lines = [{'s': words[a]['s'], 'e': words[b]['e'], 'i0': a, 'i1': b} for a, b in [(0, 6), (7, 12), (13, 18), (19, 24)]]
        notes = [{'s': 306.0, 'e': 310.5, 'note': '[on screen: FAILED]'}]
        tr = tp.Transcript(words, lines, notes)
        piece = lambda f, fl, l, ll: {'first': f, 'first_line': fl, 'last': l, 'last_line': ll}   # noqa: E731
        story = {'id': 'c1', 'kind': 'story', 'title': 'Like a boss... FAILED', 'hook_type': 'story', 'score': 8,
                 'why': 'boast, then fail', 'pieces': [
                     piece('ye mission hum like a', 10.0, 'a boss karenge dekhna', 10.0),
                     piece('agar fail hua to clip', 40.0, 'hua to clip banegi', 40.0),
                     piece('arre gaadi paani mein gayi', 300.0, 'paani mein gayi yaar', 300.0),
                     {'note_line': 306.0},
                     piece('who is gonna try next', 312.0, 'gonna try next bhai', 312.0)]}
        part = {'part': 1, 'stretch': [0.0, 400.0], 'context': [0.0, 400.0], 'blocks': []}
        pb = tp.Problems()
        _, cands, _, _ = tp.read_part(tr, pb, part, {'topics': [], 'blocks': [], 'candidates': [story]}, 10.0)
        self.assertEqual(pb.errors, [])
        self.assertEqual(cands[0]['kind'], 'story')
        self.assertEqual(cands[0]['keep_whole'], [[306.0, 310.5]])
        self.assertEqual(len(cands[0]['ranges']), 5)
        self.assertIn('[on screen: FAILED]', cands[0]['text'])
        plain = dict(story, kind=None)                       # not a story: no note pieces, at most 3 pieces
        pb = tp.Problems()
        tp.read_part(tr, pb, part, {'topics': [], 'blocks': [], 'candidates': [plain]}, 10.0)
        self.assertTrue(any('story' in m for _, m in pb.errors))
        late = [dict(w, s=w['s'] + 400, e=w['e'] + 400) if w['s'] >= 300 else w for w in words]   # the fail 11 min later
        late_lines = [dict(ln, s=late[ln['i0']]['s'], e=late[ln['i1']]['e']) for ln in lines]
        tr2 = tp.Transcript(late, late_lines, [{'s': 706.0, 'e': 710.5, 'note': '[on screen: FAILED]'}])
        far = dict(story, pieces=story['pieces'][:2] + [{'note_line': 706.0},
                                                         piece('who is gonna try next', 712.0, 'gonna try next bhai', 712.0)])
        pb = tp.Problems()
        tp.read_part(tr2, pb, dict(part, stretch=[0.0, 800.0], context=[0.0, 800.0]),
                     {'topics': [], 'blocks': [], 'candidates': [far]}, 10.0)
        self.assertTrue(any('deep clip' in m for _, m in pb.errors))      # farther apart than 10 min: deep pass


class Compilations(unittest.TestCase):
    """v2.9: one clip from moments of several videos (advanced mode): frame-exact pieces, the checked words,
    game-over screens and voices carried over onto the compilation's clock."""

    def moments(self):
        return {'moments': [{'project': 'A', 'ranges': [[100.0, 110.2]], 'what': 'wheel'},
                            {'project': 'B', 'ranges': [[50.0, 54.0], [60.0, 63.5]], 'what': 'tree'}]}

    def test_pieces_in_whole_frames(self):
        from clipper import compile as cp
        pieces, total = cp.pieces_of(self.moments(), 60.0)
        self.assertEqual([p['T'] for p in pieces], [0.0, 10.2, 14.2])
        self.assertEqual([p['frames'] for p in pieces], [612, 240, 210])
        self.assertAlmostEqual(total, 17.7)
        self.assertEqual(cp.at(pieces, 'B', 61.0), 15.2)
        self.assertIsNone(cp.at(pieces, 'B', 57.0))                        # cut out between the two ranges

    def test_words_screens_voices_carried(self):
        from clipper import compile as cp, gameover
        pieces, _ = cp.pieces_of(self.moments(), 60.0)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for proj, ws in (('A', sentence('haath pahiye ke andar', 101.0) + sentence('outside the piece', 120.0)),
                             ('B', sentence('ped gayab ho gaya', 61.0))):
                (out / proj / 'transcript').mkdir(parents=True)
                (out / proj / 'transcript' / 'words.json').write_text(json.dumps(ws))
            (out / 'B' / 'transcript' / 'gameover.json').write_text(json.dumps(
                {'v': gameover.GAMEOVER_V, 'screens': [[62.0, 66.0, 'WASTED', '']]}))
            (out / 'A' / 'transcript' / 'voices.json').write_text(json.dumps(
                {'v': 1, 'main': 3, 'voices': {}, 'lines': [[100.9, 103.0, 3, 0.8]]}))
            with mock.patch.object(cp, 'OUTPUT', out):
                words = cp.carry_words(pieces)
                screens = cp.carry_screens(pieces)
                lines = [{'s': 1.0, 'e': 2.5, 'i0': 0, 'i1': 3}, {'s': 15.2, 'e': 16.5, 'i0': 4, 'i1': 7}]
                v = cp.carry_voices(pieces, lines)
        self.assertEqual([w['w'] for w in words], ['haath', 'pahiye', 'ke', 'andar', 'ped', 'gayab', 'ho', 'gaya'])
        self.assertEqual(words[0]['s'], 1.0)                               # 101.0 in A -> 1.0
        self.assertEqual(words[4]['s'], 15.2)                              # 61.0 in B -> 15.2
        self.assertEqual(screens, [[16.2, 17.7, 'WASTED', '']])           # clipped to the piece
        self.assertEqual(v['lines'][0][2:], [0, 0.8])                      # A's streamer -> the main voice
        self.assertEqual(v['lines'][1][2:], [None, None])                  # B has no voices.json

    def test_moments_checked(self):
        from clipper import compile as cp
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / 'A').mkdir()
            (out / 'A' / 'project.json').write_text(json.dumps({'duration': 200.0}))
            (out / 'comp').mkdir()
            bad = {'moments': [{'project': 'A', 'ranges': [[100.0, 110.0]]}, {'project': 'A', 'ranges': [[105.0, 120.0]]},
                               {'project': 'nope', 'ranges': [[1, 2]]}, {'project': 'A', 'ranges': [[190.0, 230.0]]}]}
            (out / 'comp' / 'moments.json').write_text(json.dumps(bad))
            with mock.patch.object(cp, 'OUTPUT', out), self.assertRaises(SystemExit) as e:
                with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                    cp.read_moments(out / 'comp')
        self.assertTrue(e.exception.code)


class ReviewStudio(unittest.TestCase):
    """v2.10: the review studio's changes to one clip (PostKaro's Studio page calls run.py studio)."""

    def clip(self):
        return {'id': 3, 'ranges': [[100.0, 110.0], [130.0, 140.0]], 'emoji': [['billion', 'x'], ['glitch', 'y']],
                'sfx': [[105.0, 'shock'], [135.5, 'funny']]}

    def test_clock(self):
        from clipper import studio
        parts = [[100.0, 110.0], [130.0, 140.0]]
        self.assertEqual(studio.to_source(parts, 12.0), 132.0)
        self.assertEqual(studio.to_clip(parts, 132.0), 12.0)
        self.assertIsNone(studio.to_clip(parts, 120.0))            # cut out between the pieces

    def test_changes(self):
        from clipper import studio
        words = sentence('farts are back', 101.0) + sentence('yes yes', 131.0)
        c, w = studio.change_clip(self.clip(), {
            'start': 98.5, 'end': 142.0, 'framing': 'split', 'emoji_off': ['glitch'], 'moods_off': [135.5],
            'whooshes': False, 'words': [{'i': 0, 'text': 'fads'}, {'i': 3, 'hide': True}]}, words)
        self.assertEqual(c['ranges'], [[98.5, 110.0], [130.0, 142.0]])
        self.assertEqual(c['framing'], [[98.5, 142.0, 'split']])
        self.assertEqual((c['emoji'], c['emoji_off']), ([['billion', 'x']], [['glitch', 'y']]))
        self.assertEqual((c['sfx'], c['sfx_off']), ([[105.0, 'shock']], [[135.5, 'funny']]))
        self.assertIs(c['whooshes'], False)
        self.assertEqual((w[0]['w'], w[0]['s']), ('fads', 101.0))         # fixed, its time kept
        self.assertTrue(w[3]['unsure'])                                   # hidden: no caption
        back, w2 = studio.change_clip(c, {'framing': 'auto', 'emoji_off': [], 'moods_off': [], 'whooshes': True,
                                          'words': [{'i': 3, 'show': True}]}, w)
        self.assertNotIn('framing', back)
        self.assertEqual(len(back['emoji']), 2)
        self.assertNotIn('emoji_off', back)
        self.assertEqual(len(back['sfx']), 2)
        self.assertNotIn('whooshes', back)
        self.assertNotIn('unsure', w2[3])
        self.assertEqual(studio.framing_now(c), 'split')
        self.assertEqual(studio.framing_now(back), 'auto')

    def test_bad_changes_refused(self):
        from clipper import studio
        for ch in ({'start': 109.5}, {'end': 130.5}, {'framing': 'sideways'}, {'words': [{'i': 99, 'text': 'x'}]},
                   {'words': [{'i': 0, 'text': ' '}]}):
            with self.assertRaises(ValueError):
                studio.change_clip(self.clip(), ch, sentence('one two', 101.0))

    def test_no_whoosh_keeps_mood_sounds(self):
        from clipper import plan
        with mock.patch.object(plan.sfxlib, 'pick', side_effect=lambda role, *a, **k: {
                'file': role, 'variant': 0, 'start': 0.0, 'length': 1.0, 'peak': 0.1, 'path': role}):
            on = plan.sfx_cues([], [], 20.0, moods=[(5.0, 'funny')])
            off = plan.sfx_cues([], [], 20.0, moods=[(5.0, 'funny')], whoosh=False)
        self.assertIn('whoosh', [c['role'] for c in on])
        self.assertEqual([c['role'] for c in off], ['funny'])

    def test_cut_add_and_own_marks(self):
        from clipper import studio
        c, _ = studio.change_clip(self.clip(), {
            'cut': [[103.0, 106.0]], 'add': [[200.0, 204.0], [139.0, 141.0]],
            'emoji_add': [['glitch', 'z', 135.2]], 'sfx_add': [[132.0, 'funny']]}, [])
        self.assertEqual(c['ranges'], [[100.0, 103.0], [106.0, 110.0], [130.0, 141.0], [200.0, 204.0]])
        self.assertEqual(c['emoji'], [['billion', 'x'], ['glitch', 'z', 135.2]])      # replaces Claude's on that word
        self.assertIn([132.0, 'funny'], c['sfx'])
        with self.assertRaises(ValueError):
            studio.change_clip(self.clip(), {'cut': [[90.0, 150.0]]}, [])               # nothing left
        with self.assertRaises(ValueError):
            studio.change_clip(self.clip(), {'add': [[300.0, 300.5]]}, [])              # too short
        framed = dict(self.clip(), framing=[[100.0, 140.0, 'left']])
        c, _ = studio.change_clip(framed, {'add': [[150.0, 155.0]]}, [])
        self.assertEqual(c['framing'], [[100.0, 155.0, 'left']])                        # follows the new end

    def test_find_and_lines(self):
        from clipper import studio
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            words = sentence('main technical gamer hoon', 10.0) + sentence('who is gonna try next', 30.0)
            (pdir / 'transcript' / 'words.json').write_text(json.dumps(words))
            (pdir / 'transcript' / 'sentences.json').write_text(json.dumps(
                [{'s': 10.0, 'e': 11.5, 'i0': 0, 'i1': 3}, {'s': 30.0, 'e': 31.9, 'i0': 4, 'i1': 8}]))
            self.assertEqual([ln['s'] for ln in studio.find_lines(pdir, 'gonna try')], [30.0])
            self.assertEqual([ln['s'] for ln in studio.find_lines(pdir, 'tecnical')], [10.0])   # a spelling slip
            self.assertEqual([ln['s'] for ln in studio.lines_between(pdir, 20.0, 40.0)], [30.0])
            self.assertEqual(studio.lines_between(pdir, 20.0, 40.0)[0]['words'][0], {'i': 4, 'w': 'who', 's': 30.0, 'e': 30.3})

    def test_own_emoji_on_its_moment_and_first(self):
        from clipper import edit
        meta = {'parts': [[100.0, 110.0], [130.0, 140.0]]}
        self.assertEqual(edit.emoji_times([['bhai', 'x', 132.0], ['yaar', 'y']], meta), [['bhai', 'x', 12.0], ['yaar', 'y']])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(edit.emoji_times([['bhai', 'x', 120.0]], meta), [])            # its moment was cut out

    def test_one_render_at_a_time(self):
        from clipper import studio
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            self.assertIsNone(studio.lock_owner(pdir))
            studio.lock(pdir)
            self.assertEqual(studio.lock_owner(pdir), os.getpid())
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(io.StringIO()):
                studio.lock(pdir)
            studio.unlock(pdir)
            self.assertIsNone(studio.lock_owner(pdir))
            (pdir / '.studio' / 'lock').write_text(f'{os.getpid()} 1000')      # left over long ago
            self.assertIsNone(studio.lock_owner(pdir))


class LearnFromViews(unittest.TestCase):
    """v2.11: each clip's real result is its place on its own channel; the critic's weights move slowly with it."""

    def post(self, acct, reach, pct=None, shares=None, likes=None, age=8.0, clip=1):
        n = {'reach': reach, 'watched_pct': pct, 'shares_per_1k': shares, 'likes': likes,
             'likes_per_1k': round(1000 * likes / reach, 2) if likes is not None and shares is None else None}
        return {'platform': 'youtube', 'account': acct, 'age_days': age, 'numbers': n, 'kit': '', 'clip': clip}

    def test_ranked_on_its_own_channel(self):
        from clipper import learn
        posts = [self.post('big', 3000, 60, 5), self.post('big', 9000, 80, 9), self.post('big', 1000, 40, 1),
                 self.post('small', 30, 70, 8), self.post('small', 10, 30, 2),
                 self.post('small', 900, 90, 9, age=1.0)]                      # too young: left out
        rs = learn.results(posts)
        self.assertEqual(len(rs), 5)
        top = {(r['account'], r['numbers']['reach']): r['third'] for r in rs}
        self.assertEqual(top[('big', 9000)], 'top')
        self.assertEqual(top[('small', 30)], 'top')            # 30 views is the best of its small channel
        self.assertEqual(top[('big', 1000)], 'bottom')
        self.assertEqual(learn.rank([5, None, 1, 5]), [0.75, None, 0.0, 0.75])

    def test_weights_move_slowly_and_only_with_enough_clips(self):
        from clipper import learn
        from clipper.critic import WEIGHTS
        def rows(n):
            out = []
            for k in range(n):                 # the hook follows the result exactly, the rest is noise
                res = k / max(1, n - 1)
                out.append({'result': res, 'facts': {'kind': 'gameplay', 'clip_score': 5,
                            'scores': {'hook': res * 5, 'payoff': (k * 7) % 5, 'emotion': (k * 3) % 5, 'share': 2, 'quote': 1}}})
            return out
        few = learn.learn_weights(rows(10))['gameplay']
        self.assertIsNone(few['weights'])                      # 10 clips: nothing moves
        many = learn.learn_weights(rows(200))['gameplay']
        self.assertEqual(many['rho']['hook'], 1.0)
        self.assertEqual(many['weights']['hook'], WEIGHTS['hook'] * 1.5)         # at most half up
        self.assertTrue(all(0.5 * WEIGHTS[d] <= many['weights'][d] <= 1.5 * WEIGHTS[d] for d in WEIGHTS))
        some = learn.learn_weights(rows(75))['gameplay']        # half the way at 75 clips
        self.assertAlmostEqual(some['weights']['hook'], WEIGHTS['hook'] * 1.25, places=2)
        self.assertIsNone(learn.learn_weights(rows(200))['talk']['weights'])     # the other kind keeps its own

    def test_facts_travel_in_post_json(self):
        """The clip's critic scores go to PostKaro with the clip: learning works after the project is deleted."""
        from clipper import learn
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'critic').mkdir()
            (pdir / 'project.json').write_text(json.dumps({'video_kind': {'gaming': True}, 'language': 'hinglish'}))
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 2, 'from': 'p1-c3', 'title': 'T', 'hook_type': 'story',
                                                                    'ranges': [[1, 5], [9, 20], [30, 33]], 'keep_whole': [[30, 33]]}]}))
            (pdir / 'critic' / 'critic.json').write_text(json.dumps({'clips': [{'id': 'p1-c3', 'clip_score': 7.2,
                'scores': {'hook': {'mean': 4.3}, 'payoff': {'mean': 3.0}}}]}))
            f = learn.clip_facts(pdir, 2, {})
        self.assertEqual((f['kind'], f['clip_score'], f['scores']['hook'], f['pieces'], f['story']),
                         ('gameplay', 7.2, 4.3, 3, True))

    def test_the_critic_uses_them_and_the_way_back(self):
        from clipper import learn
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(learn, 'LEARN', Path(d)):
                (Path(d) / 'weights.json').write_text(json.dumps({'made': '2026-11-23T10:00:00', 'kinds': {
                    'gameplay': {'n': 40, 'weights': {'hook': 4.0, 'payoff': 3, 'emotion': 2, 'share': 2, 'quote': 1}},
                    'talk': {'n': 3, 'weights': None}}}))
                game = {'video_kind': {'gaming': True}}
                with mock.patch.object(learn, 'settings', return_value={}):
                    w, why = learn.learned_weights(game)
                    self.assertEqual(w['hook'], 4.0)
                    self.assertIn('40 posted clips', why)
                    self.assertIsNone(learn.learned_weights({'video_kind': {}}))           # talk: not learned yet
                with mock.patch.object(learn, 'settings', return_value={'learn_from_views': False}):
                    self.assertIsNone(learn.learned_weights(game))


class SilentReactions(unittest.TestCase):
    """v2.12: a listener's strong laugh or shock without a sound: a picking hint, and both people shown at cut."""

    def samples(self, happy_r):
        return [(round(k / 3, 2), {'L': {'happiness': 0.1, 'surprise': 0.0},
                                   'R': {'happiness': h, 'surprise': 0.0}}) for k, h in enumerate(happy_r)]

    def test_only_strong_and_held(self):
        from clipper import reactions as rx
        st = rx.strong(self.samples([0.2, 0.96, 0.98, 0.97, 0.3, 0.99, 0.2, 0.5, 0.96, 0.97]))
        self.assertEqual([(r[2], r[3]) for r in st], [('R', 'laugh'), ('R', 'laugh')])
        self.assertEqual((st[0][0], st[0][1]), (0.33, 1.33))       # 3 samples in a row
        self.assertEqual(st[1][0], 2.67)                            # the lone 0.99 at 1.67 s is too short
        self.assertEqual(rx.strong(self.samples([0.93] * 10)), [])   # a broad smile is not a strong laugh
        joined = rx.strong(self.samples([0.96, 0.96, 0.2, 0.96, 0.96]))
        self.assertEqual(len(joined), 1)                            # a blink between two halves: one reaction

    def test_silent_means_not_heard_and_not_talking(self):
        from clipper import reactions as rx
        r = [(7.0, 8.0, 'R', 'laugh', 0.99), (12.0, 13.0, 'L', 'laugh', 0.95), (20.0, 21.0, 'R', 'shock', 0.9)]
        left_talks = lambda s, e, side: side == 'L'                  # noqa: E731
        got = rx.silent(r, [(19.5, 20.5)], left_talks)
        self.assertEqual(got, [(7.0, 8.0, 'R', 'laugh', 0.99)])     # L is the talker; 20 s was heard

    def test_the_director_shows_both(self):
        from clipper import director
        words = sentence('so this is what happened next and then', 0.0, gap=0.4)
        voices = [(0.0, 10.0, 'v1')]
        plain = director.direct((0.0, 10.0), words, voices, [], {'v1': 'L'})
        self.assertEqual({how for _, _, how in plain}, {'left'})
        with_r = director.direct((0.0, 10.0), words, voices, [], {'v1': 'L'}, reactions=[(4.0, 5.0)])
        split = [(a, b) for a, b, how in with_r if how == 'split']
        self.assertTrue(split and split[0][0] <= 4.0 and split[0][1] >= 5.0)     # the reaction is covered (switches in word gaps)

    def test_hint_text(self):
        from clipper import reactions as rx, hints
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'transcript').mkdir()
            (pdir / 'transcript' / 'reactions.json').write_text(json.dumps(
                {'v': rx.REACTIONS_V, 'reactions': [[7.0, 9.1, 'R', 'laugh', 0.99], [20.0, 21.0, 'L', 'shock', 0.9]]}))
            self.assertEqual([n[2] for n in rx.notes(pdir)], ['[a silent laugh on screen ~2 s]', '[shock on a face ~1 s]'])
        self.assertEqual(hints.strip_hints('haan [a silent laugh on screen ~2 s] bilkul').split(), ['haan', 'bilkul'])
        self.assertFalse(rx.wanted({'video_kind': {'gaming': True}}))                 # gameplay has its own hints


class ThreePeople(unittest.TestCase):
    """v2.13: a shot with three people: the one talking cropped, everyone stacked for laughs and cross-talk."""

    def samples(self, faces, n=10):
        return [(k * 0.4, list(faces)) for k in range(n)]

    def test_a_group_is_found(self):
        from clipper import reframe
        three = [(0.17, 0.4, 0.09), (0.60, 0.4, 0.094), (0.83, 0.4, 0.115)]
        face, info = reframe.choose_subject(self.samples(three), 0.32, 3)
        self.assertEqual([round(f[0], 2) for f in info['group']], [0.17, 0.6, 0.83])
        two = [(0.26, 0.4, 0.21), (0.74, 0.4, 0.2)]
        face, info = reframe.choose_subject(self.samples(two), 0.32, 3)
        self.assertNotIn('group', info)                                   # two people: as before

    def test_framing_in_a_group_shot(self):
        sh = {'a': 0.0, 'b': 4.0, 'mode': 'crop', 'face': (0.83, 0.4, 0.115), 'faces': [(0.83, 0.4, 0.115)] * 3,
              'subjects': [0.83, 0.6, 0.17], 'pair': [(0.17, 0.4, 0.09), (0.83, 0.4, 0.115)],
              'group': [(0.17, 0.4, 0.09), (0.6, 0.4, 0.094), (0.83, 0.4, 0.115)], 'ambiguous': True}
        st = cut._framed(sh, 'split', 1280, 720)
        self.assertEqual((st['mode'], len(st['panels'])), ('split', 3))
        self.assertTrue(all(abs(w / h - 1080 / 640) < 0.02 for _, _, w, h in st['panels']))   # 27:16 panels
        mid = cut._framed(sh, 'middle', 1280, 720)
        left = cut._framed(sh, 'left', 1280, 720)
        self.assertLess(left['x0'], mid['x0'])                            # the middle person is to the right of the left one
        self.assertTrue(cut._two_shot(sh) and cut._group(sh))
        f = __import__('clipper.reframe', fromlist=['shot_filter']).shot_filter('0:v', st, 1280, 720, 'v0')
        self.assertIn('vstack=inputs=3', f)

    def test_who_talks_in_a_group(self):
        from clipper import speakers, director
        words = sentence('a b c d e f g h i j k l', 0.0, gap=0.0, dur=0.5)
        voices = [(0.0, 6.0, 'v1')]
        act = [(t / 4, {'L': 1.0, 'M': 6.0, 'R': 1.5}) for t in range(0, 24)]
        self.assertEqual(speakers.group_sides(act, voices, [], words), {'v1': 'M'})
        even = [(t / 4, {'L': 2.0, 'M': 2.2, 'R': 2.1}) for t in range(0, 24)]
        self.assertEqual(speakers.group_sides(even, voices, [], words), {})     # not clear: not placed
        spans = director.direct((0.0, 6.0), words, voices, [], {'v1': 'M'})
        self.assertEqual({how for _, _, how in spans}, {'middle'})

    def test_captions_on_the_lower_seam(self):
        from clipper import plan
        meta = {'duration': 4.0, 'fps': 30, 'words': sentence('one two three four', 0.0),
                'shots': [{'t0': 0.0, 't1': 4.0, 'mode': 'split', 'focus': [540, 960], 'f0': 0,
                           'panels': [[0, 0, 400, 237]] * 3}], 'splices': [], 'jumps': []}
        brand = {'accent': '#FFD60A', 'text': '#FFFFFF', 'outline': '#000000'}
        p = plan.build(meta, brand, {'zoom': False, 'captions': True, 'sfx': 'none', 'caption_y': 1270})
        self.assertTrue(p['captions'] and all(g['y'] == 1280 for g in p['captions']))


class BRoll(unittest.TestCase):
    """v2.14: b-roll over the speaker, only when asked: a short trailer piece or a picture of what is named."""

    FOUND = {'0': {'ask': 'film|Animal 2023', 'cands': [
                 {'id': 'T1', 'type': 'video', 'file': 'tr.mp4', 'start': 40.0, 'credit': 'Trailer: T-Series',
                  'crop': '1280:536:0:92', 'source': 'https://www.youtube.com/watch?v=x'}]},
             '1': {'ask': 'place|Taj Mahal', 'cands': [
                 {'id': 'P1', 'type': 'image', 'file': 'taj.jpg', 'credit': 'Photo: A, CC BY-SA 3.0, Wikimedia Commons',
                  'source': 'https://commons.wikimedia.org/wiki/File:Taj.jpg'}]},
             '2': [{'id': 'P1', 'type': 'image', 'file': 'x.jpg', 'credit': 'Photo: B, Wikimedia Commons'}]}

    def test_pieces_follow_the_rules(self):
        from clipper import broll
        meta = {'parts': [[100.0, 120.0], [200.0, 220.0]], 'duration': 40.0}
        clip = {'broll': [{'at': 105.0, 'len': 9.0, 'kind': 'film', 'pick': 'T1', 'fit': True},
                          {'at': 210.0, 'len': 9.0, 'kind': 'place', 'pick': 'P1'},
                          {'at': 150.0, 'len': 2.0, 'kind': 'thing', 'pick': 'P1'}]}       # its moment was cut out
        got = broll.pieces(clip, meta, self.FOUND)
        self.assertEqual([(p['t0'], p['t1']) for p in got], [(5.0, 10.0), (30.0, 33.0)])  # trailer 5 s, picture 3 s
        self.assertTrue(got[0]['fit'] and got[0]['crop'] == '1280:536:0:92')
        self.assertFalse(got[1]['fit'])
        clip['broll'][1].update(at=106.0)                                  # overlapping the trailer: never two at once
        self.assertEqual(len(broll.pieces(clip, meta, self.FOUND)), 1)
        clip['broll'][0]['pick'] = 'none'                                   # "none": nothing right, no guessing
        self.assertEqual([p['type'] for p in broll.pieces(clip, meta, self.FOUND)], ['image'])

    def test_switched_off_in_the_studio(self):
        from clipper import broll, studio
        clip = {'ranges': [[100.0, 120.0]], 'broll': [{'at': 105.0, 'len': 2.0, 'kind': 'film', 'pick': 'T1'},
                                                       {'at': 112.0, 'len': 2.0, 'kind': 'place', 'pick': 'P1'}]}
        c, _ = studio.change_clip(clip, {'broll_off': [0]}, [])
        self.assertEqual([bool(m.get('off')) for m in c['broll']], [True, False])
        meta = {'parts': [[100.0, 120.0]], 'duration': 20.0}
        self.assertEqual([p['type'] for p in broll.pieces(c, meta, self.FOUND)], ['image'])
        c2, _ = studio.change_clip(c, {'broll_off': []}, [])                       # on again
        self.assertEqual(len(broll.pieces(c2, meta, self.FOUND)), 2)

    def test_wikimedia_answer(self):
        from clipper import broll
        answer = {'query': {'pages': {
            '2': {'index': 2, 'title': 'File:B.svg', 'imageinfo': [{'mime': 'image/svg+xml', 'url': 'u2'}]},
            '1': {'index': 1, 'title': 'File:Taj Mahal.jpg', 'imageinfo': [{
                'mime': 'image/jpeg', 'thumburl': 'https://upload/t.jpg', 'descriptionurl': 'https://commons/File:T',
                'extmetadata': {'Artist': {'value': '<a href="x">Jos&eacute; K</a>'},
                                'LicenseShortName': {'value': 'CC BY-SA 4.0'}}}]}}}}

        def get(url, params=None, timeout=30):
            return json.dumps(answer).encode() if 'api.php' in url else b'jpg'
        with tempfile.TemporaryDirectory() as d, mock.patch.object(broll, 'CACHE', Path(d)), \
                mock.patch.object(broll, '_get', side_effect=get):
            got = broll.commons('Taj Mahal')
        self.assertEqual([(g['author'], g['license'], g['url']) for g in got],
                         [('José K', 'CC BY-SA 4.0', 'https://commons/File:T')])   # pictures only, no drawings

    def test_credit_on_screen_and_in_the_posts(self):
        from clipper import edit, post
        p = {'duration': 10.0, 'captions': [], 'zooms': [], 'emoji': [], 'jump_labels': [],
             'broll': [{'t0': 2.0, 't1': 4.5, 'credit': 'Trailer: T-Series {x}'}]}
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'a.ass'
            try:
                edit.write_ass({**plan.build({'duration': 10.0, 'fps': 30, 'words': sentence('one two', 0.0),
                                              'shots': [], 'splices': [], 'jumps': []},
                                             {'accent': '#FFD60A', 'text': '#FFFFFF', 'outline': '#000000'},
                                             {'zoom': False, 'captions': True, 'sfx': 'none'}), **{'broll': p['broll']}}, out)
            except Exception as e:                                                  # the plan needs more: say so
                self.fail(f'write_ass failed: {e}')
            ass = out.read_text()
        self.assertIn('Style: Broll,', ass)
        self.assertIn(',Broll,,0,0,0,,{\\pos(540,250)}Trailer: T-Series (x)', ass)
        text = {'youtube': {'title': 't', 'description': 'About it. #tag'}, 'instagram': {'caption': 'Hi #tag'}}
        creds = [('Trailer: T-Series', 'https://youtu.be/x'), ('Photo: A, CC BY-SA 3.0, Wikimedia Commons', 'https://c/F')]
        got = post.with_broll_credits(text, creds)
        self.assertEqual(got['youtube']['description'], 'About it. #tag\n\nB-roll: Trailer: T-Series · Photo: A, '
                                                        'CC BY-SA 3.0, Wikimedia Commons\nhttps://c/F')
        self.assertTrue(got['instagram']['caption'].endswith('Wikimedia Commons'))
        self.assertEqual(post.with_broll_credits(got, creds), got)                 # never twice

    def test_frames_and_letterbox(self):
        import subprocess
        import numpy as np
        import cv2
        from clipper import broll
        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / 'p.png'
            cv2.imwrite(str(img), np.full((90, 160, 3), 200, np.uint8))
            fr = list(broll.frames({'t0': 0.0, 't1': 0.5, 'type': 'image', 'file': str(img)}, 30, (108, 192)))
            self.assertEqual((len(fr), fr[0].shape), (15, (192, 108, 3)))
            fit = list(broll.frames({'t0': 0.0, 't1': 0.2, 'type': 'image', 'file': str(img), 'fit': True}, 30, (108, 192)))
            self.assertEqual(len(fit), 6)
            vid = Path(d) / 'lb.mp4'                     # a wide film inside a 16:9 frame: black bands top and bottom
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=320x132:rate=10:duration=3',
                            '-vf', 'pad=320:180:0:24', '-pix_fmt', 'yuv420p', str(vid)], check=True)
            self.assertEqual(broll.bars(vid, at=0.0), '320:132:0:24')
            full = Path(d) / 'full.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=10:duration=3',
                            '-pix_fmt', 'yuv420p', str(full)], check=True)
            self.assertIsNone(broll.bars(full, at=0.0))                             # no bands: nothing cut off


class FollowPeople(unittest.TestCase):
    """v2.15: a person who walks across a still camera's picture: the crop follows them, smoothly."""

    def test_when_to_follow(self):
        from clipper import follow
        crop = 0.316                                                  # a 9:16 crop of a 16:9 picture
        still = [0.50, 0.52, 0.49, 0.51, 0.50, 0.53, 0.50]
        self.assertFalse(follow.needs_follow(still, 0.5, crop, 0.4))
        walk = [0.50, 0.55, 0.62, 0.70, 0.76, 0.80, 0.82]
        self.assertTrue(follow.needs_follow(walk, 0.5, crop, 0.4))
        blip = [0.50, 0.50, 0.75, 0.50, 0.50]                         # one sample far off: not a walk
        self.assertFalse(follow.needs_follow(blip, 0.5, crop, 0.4))
        self.assertEqual(follow.fill([None, 0.4, None, 0.6, None]), [0.4, 0.4, 0.5, 0.6, 0.6])
        self.assertIsNone(follow.fill([None, None]))

    def test_the_camera_moves_like_an_operator(self):
        from clipper import follow
        crop = 0.316
        sway = [0.50 + 0.02 * ((-1) ** i) for i in range(20)]         # small moves: the camera holds still
        cam = follow.camera(sway, 0.4, crop)
        self.assertLess(max(cam) - min(cam), 0.01)
        walk = [0.3] * 10 + [0.3 + 0.05 * k for k in range(1, 9)] + [0.7] * 12
        cam = follow.camera(walk, 0.4, crop)
        self.assertAlmostEqual(cam[0], 0.3, delta=0.02)
        self.assertAlmostEqual(cam[-1], 0.7, delta=0.02)               # it ends centred on the person
        steps = [b - a for a, b in zip(cam, cam[1:])]
        self.assertTrue(all(abs(d) <= follow.SPEED * 0.4 + 1e-9 for d in steps))   # never faster than the top speed
        self.assertTrue(all(d >= -1e-9 for d in steps))                # one way, no back-and-forth jitter
        self.assertTrue(all(crop / 2 - 1e-9 <= c <= 1 - crop / 2 + 1e-9 for c in follow.camera([0.0, 1.0] * 5, 0.4, crop)))

    def test_the_path_for_ffmpeg(self):
        from clipper import follow
        path = [[0.0, 100], [2.0, 100], [4.0, 500], [6.0, 500], [7.0, 300]]
        self.assertEqual(follow.simplify([(0, 0), (1, 1), (2, 2.01), (3, 3)], 0.1), [(0, 0), (3, 3)])
        for a, b in ((0.0, 7.0), (1.0, 5.0), (3.0, 6.5)):
            expr = follow.path_expr(path, a, b).replace('\\,', ',')
            for t in (0.0, 0.5, 1.7, 2.9, 3.4, b - a):
                if t <= b - a:
                    self.assertAlmostEqual(eval(expr, {'max': max, 't': t}), follow.x_at({'path': path}, a + t), delta=0.6)
        big = [[k * 0.4, 100 + (k * 37) % 400] for k in range(400)]          # FFmpeg can't nest 60+ terms in a row:
        self.assertLess(follow.path_expr(big, 0, 160).count('(') - 400, 40)  # a balanced sum keeps it shallow
        self.assertEqual(follow.x_at({'x0': 42}, 3.0), 42)

    def test_faces_and_bodies(self):
        from clipper import follow
        # the face is seen, then the person turns to the board (no face), then it's seen again; the body's middle
        # sits 0.05 left of the face (a pointing arm)
        samples = [(0.0, [(0.40, 0.3, 0.1)]), (0.4, [(0.45, 0.3, 0.1)]), (0.8, []), (1.2, []),
                   (1.6, [(0.62, 0.3, 0.1)]), (2.0, [(0.30, 0.3, 0.05)])]              # someone else far away
        found = {0.0: [(0.35, 0.2, 0.2, 0.7, 0.9)], 0.4: [(0.40, 0.2, 0.2, 0.7, 0.9)],
                 0.8: [(0.50, 0.2, 0.2, 0.7, 0.9)], 1.2: [(0.55, 0.2, 0.2, 0.7, 0.9)], 1.6: [], 2.0: []}
        pos = follow.track_both(samples, found, 0.40)
        self.assertEqual([round(p, 2) if p is not None else None for p in pos], [0.4, 0.45, 0.55, 0.6, 0.62, None])
        # a face in a picture on the board (0.38, never a body under it): he walks past it and on, it stays behind
        board = [(k * 0.4, [(0.38, 0.3, 0.15)] + [(0.2 + 0.05 * k, 0.3, 0.16)]) for k in range(9)]
        bodies = {k * 0.4: [(0.2 + 0.05 * k, 0.2, 0.12, 0.7, 0.9)] for k in range(9)}
        pos = follow.track_both(board, bodies, 0.2)
        for k, p in enumerate(pos):                     # (right in front of it, it may stand in for one sample)
            self.assertAlmostEqual(p, 0.2 + 0.05 * k, delta=0.03)

    def test_still_people_keep_their_fixed_crop(self):
        from unittest import mock
        from clipper import follow, reframe
        samples = [(k * 0.4, [(0.5 + 0.01 * (k % 2), 0.3, 0.1)]) for k in range(20)]
        with mock.patch.object(follow, 'bodies', side_effect=AssertionError('no body check needed')):
            self.assertIsNone(follow.plan(None, samples, 0.0, 8.0, (0.5, 0.3, 0.1), 0.0, 1920, 1080, 0.4))
        walk = [(k * 0.4, [(min(0.85, 0.3 + 0.04 * k), 0.3, 0.1)]) for k in range(20)]
        with mock.patch.object(follow, 'bodies', return_value={}):
            path = follow.plan(None, walk, 0.0, 8.0, (0.5, 0.3, 0.1), 0.0, 1920, 1080, 0.4)
        self.assertTrue(path and path[-1][1] > path[0][1] + 500)                   # it pans right with them
        with mock.patch.object(follow, 'settings', return_value={'follow_moving': False}):
            self.assertIsNone(follow.plan(None, walk, 0.0, 8.0, (0.5, 0.3, 0.1), 0.0, 1920, 1080, 0.4))
        sh = {'a': 0.0, 'b': 8.0, 'mode': 'crop', 'x0': 300, 'path': path, 'face': (0.5, 0.3, 0.1), 'subjects': [0.5]}
        self.assertIn("crop=606:1080:'", reframe.shot_filter('0:v', sh, 1920, 1080, 'v0'))
        self.assertNotIn('path', cut._framed(sh, 'left', 1920, 1080))           # a hand-picked framing stays put


class NormalVideosUntouched(unittest.TestCase):
    """v2.7 release check: everything new for gameplay and streams stays off for a normal video (a podcast, a talk),
    so it does no extra work there and nothing v2.6 did changes for it (the owner's rule: only upgrades)."""

    PODCAST = {'title': 'Mic Talks with Guru Ji | Episode 12', 'source': 'https://youtu.be/abc',
               'categories': ['People & Blogs'], 'live_status': 'not_live', 'language': 'hinglish',
               'video_kind': {'live': False, 'gaming': False, 'facecam': False}}

    def test_no_gameplay_work_on_a_podcast(self):
        from unittest import mock
        from clipper import common, gpu, hearing, kind, voices, watch
        p = self.PODCAST
        self.assertEqual(kind.stream_hint(p), [])                                   # not taken for a stream
        self.assertFalse(watch.wanted(p, {})[0])                                    # no frame sheets
        with mock.patch.object(gpu, 'cuda_device_count', return_value=1):
            self.assertFalse(hearing.wanted(p, {})[0])                              # no careful listening
        with mock.patch.object(common, 'settings', return_value={}):
            self.assertEqual(common.overlap_mode(p), 'avoid')                       # one clip per moment, as in v2.6
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(voices.game_words(Path(d), p, [W('hello', 0.0, 0.4)]), set())   # no game-voice rule


class HookFirst(unittest.TestCase):
    """v2.18: a clip may open on its hook when the hook was said later than its setup (the owner's plan of
    10 Dec 2026): a hook of 5 s or less plays twice, a longer one is compared by the critic (once, twice, the
    order said), any order goes to the three judges, and the jump back after the hook gets the flash."""

    ZEKE = [[241.35, 245.76], [198.87, 221.96], [228.97, 241.11]]   # a real cold open: its hook comes after the story
    EREN = [[377.7, 383.1], [341.25, 377.7], [383.1, 393.27]]      # a 5.4 s hook from between its own pieces

    @contextlib.contextmanager
    def cfg(self, **kw):
        from clipper import common
        saved = common.settings
        common.settings = lambda: dict(common.DEFAULT_SETTINGS, **kw)
        try:
            yield
        finally:
            common.settings = saved

    def project(self, d):
        """A toy video: a setup (10 s), a short hook (20 s), something after (30 s), a long hook (40 s), more (60 s)."""
        words = (sentence('pehle ki baat suno ek din wo aaya.', 10.0) + sentence('sher ke den mein sher nahi maarte.', 20.0)
                 + sentence('ab agla topic dekhte hain.', 30.0)
                 + sentence('aur yahi wajah hai ki koi bhi is baat par usko defend nahi kar sakta chahe fan ho ya na ho.', 40.0)
                 + sentence('phir sab badal gaya.', 60.0))
        bounds, k = [], 0
        for n in (8, 7, 5, 21, 4):
            bounds.append((k, k + n - 1))
            k += n
        lines = [{'s': words[a]['s'], 'e': words[b]['e'], 'i0': a, 'i1': b,
                  'text': ' '.join(w['w'] for w in words[a:b + 1])} for a, b in bounds]
        pdir = Path(d) / 'output' / 'hook-test'
        (pdir / 'transcript').mkdir(parents=True)
        (pdir / 'transcript' / 'words.json').write_text(json.dumps(words))
        (pdir / 'transcript' / 'sentences.json').write_text(json.dumps(lines))
        (pdir / 'project.json').write_text(json.dumps({'language': 'hinglish', 'duration': 70.0}))
        return pdir, words

    def test_shapes_and_their_limits(self):
        from clipper import hookfirst as hf
        self.assertEqual(hf.shape([[10, 20], [30, 40]]), 'plain')
        self.assertEqual(hf.shape([[10, 20]]), 'plain')
        self.assertEqual((hf.shape(self.ZEKE), hf.shape(self.EREN)), ('move', 'move'))
        self.assertEqual(hf.shape([[100, 104], [90, 120]]), 'twice')                 # the hook again in its own place
        self.assertEqual(hf.shape([[50, 60], [30, 40], [10, 20]]), 'reorder')
        self.assertEqual(hf.shape([[100, 120], [10, 20]]), 'reorder')                # a "hook" of 20 s is not a hook
        self.assertEqual(hf.problems(self.ZEKE), [])
        self.assertIn('overlap', hf.problems([[10, 20], [15, 30]])[0])               # the same words twice, by mistake
        self.assertIn('at most 15 s', ' '.join(hf.problems([[100, 117], [90, 130]])))
        self.assertEqual(hf.story_start(self.ZEKE), 1)
        self.assertEqual(hf.span(self.ZEKE), (198.87, 245.76))
        # "hook_first": "off": the rule before v2.18, a cold open of about 5 s played once and nothing else
        self.assertEqual(hf.problems(self.EREN, 'off'), [])
        self.assertTrue(hf.problems([[100, 110], [10, 20]], 'off'))
        self.assertTrue(hf.problems([[100, 104], [90, 120]], 'off'))

    def test_the_orders_follow_the_owners_rule(self):
        from clipper import hookfirst as hf
        with self.cfg():
            v = dict(hf.versions(self.ZEKE))                     # 4.4 s: played twice, and the order said
            self.assertEqual(sorted(v), ['', '~plain'])
            self.assertEqual(hf.shape(v['']), 'twice')
            self.assertEqual(v[''][-1], [241.35, 245.76])        # ends on the hook again: it closes the loop
            self.assertEqual(v['~plain'], sorted(self.ZEKE))
            v = dict(hf.versions(self.EREN))                     # 5.4 s: the critic compares all three
            self.assertEqual(sorted(v), ['', '~plain', '~twice'])
            self.assertEqual(v['~twice'], [[377.7, 383.1], [341.25, 393.27]])
            self.assertEqual(v['~plain'], [[341.25, 393.27]])
            self.assertEqual([s for s, _ in hf.versions([[50, 60], [30, 40], [10, 20]])], ['', '~plain'])
            self.assertEqual(hf.versions([[10, 20], [30, 40]]), [])
            self.assertEqual(hf.once(hf.twice(self.ZEKE)), self.ZEKE)                 # once <-> twice
        with self.cfg(short_hook='once'):
            self.assertEqual(hf.shape(dict(hf.versions(self.ZEKE))['']), 'move')

    def test_which_clips_the_judges_see(self):
        from clipper import hookfirst as hf
        self.assertEqual(hf.judges([[10, 20], [30, 40]]), ())
        self.assertEqual(hf.judges([[100, 110], [90, 120]]), ())                    # played twice: every line in place
        self.assertEqual(hf.judges(self.ZEKE), ())                                  # the cold open of before
        self.assertEqual(hf.judges([[100, 110], [10, 20]]), ('viewer',))             # a longer hook moved: one judge
        self.assertEqual(hf.judges([[50, 60], [30, 40], [10, 20]]), hf.ROLES)       # its own order: three

    def test_the_jump_back_is_shown(self):
        from clipper import hookfirst as hf
        meta = {'jumps': [{'t': 4.4, 'gap': -12.0}, {'t': 20.0, 'gap': 7.0}, {'t': 30.0, 'gap': 45.0}]}
        with self.cfg():
            self.assertEqual((hf.shown_jump(-12), hf.shown_jump(-0.5), hf.shown_jump(7), hf.shown_jump(25)),
                             (True, False, False, True))
            self.assertEqual([j['t'] for j in plan.long_jumps(meta)], [4.4, 30.0])   # the flash and the whoosh
        with self.cfg(hook_jump_cue='long_jumps'):
            self.assertEqual([j['t'] for j in plan.long_jumps(meta)], [30.0])         # as before
        with self.cfg(hook_first='off'):
            self.assertFalse(hf.shown_jump(-12))

    def test_the_critic_reads_the_jump_back(self):
        from clipper import critic
        with tempfile.TemporaryDirectory() as d:
            pdir, words = self.project(d)
            tr = critic.Transcript(pdir)
            moved = critic.clip_block(tr, None, 'K7', [[20.0, 22.6], [10.0, 13.1]])
            self.assertIn('comes from EARLIER in the video', moved)
            after = moved.split('AFTER THE CLIP')[1]
            self.assertIn('ab agla topic', after)                 # after the hook (said last), never the hook itself
            self.assertNotIn('sher', after)
            twice = critic.clip_block(tr, None, 'K8', [[20.0, 22.6], [10.0, 22.6]])
            self.assertIn('plays again at [0:12], in its own place', twice)
            self.assertIn('comes from later', critic.clip_block(tr, None, 'K9', [[10.0, 13.1], [20.0, 22.6]]))

    def test_words_heard_elsewhere_in_the_clip_are_not_cut(self):
        words = sentence('pehle ki baat suno ek din wo aaya', 10.0) + sentence('usne sher ko dekha aur bhaag gaya.', 12.88)
        hook, setup = [12.88, 14.35], [10.0, 12.8]                     # "usne sher ko dekha" runs on: "aur bhaag gaya."
        got = lambda rs: cut.boundary_warnings(rs, words)              # noqa: E731
        kinds = lambda rs: [w.split(',')[0].split(':')[0] for w in got(rs)]   # noqa: E731
        self.assertEqual(kinds([hook]), ['starts mid-sentence', 'ends mid-sentence'])
        # played twice: the front copy really stops mid-sentence; the rest is heard later, after the jump
        twice = got([hook, [10.0, 15.5]])
        self.assertEqual(len(twice), 2)
        self.assertIn('heard later in the clip, after a jump', twice[1])
        self.assertEqual(kinds([hook, setup]), ['starts mid-sentence', 'ends mid-sentence', 'ends mid-sentence'])
        self.assertEqual(got([setup, [12.88, 15.5]]), [])               # straight on: "usne" follows "aaya"
        once = got([hook, setup, [14.35, 15.5]])                        # the rest after the setup: nothing is cut
        self.assertFalse(any('cut out' in w for w in once))
        self.assertTrue(any('play elsewhere in the clip' in w for w in once))

    def test_a_word_said_twice_in_one_sentence_is_no_false_start(self):
        sher = sentence('Sher ke den mein jaakar aap sher ko nahin maar sakte.', 10.0)
        self.assertIsNone(cut.false_start(sher, 0, len(sher) - 1))          # it opened hook-first clips with a doubt
        restart = sentence('1992 se leke, 1992 peak ho gaya tha.', 10.0)
        self.assertEqual(cut.false_start(restart, 0, len(restart) - 1)[0], '1992')
        two = sentence('ye jo hai, ye jo hai na sabse bada scam.', 10.0)
        self.assertEqual(cut.false_start(two, 0, len(two) - 1)[0], 'ye jo hai,')

    def test_trims_inside_the_later_pieces_are_kept(self):
        from clipper import critic
        with tempfile.TemporaryDirectory() as d:
            pdir, _ = self.project(d)
            tr = critic.Transcript(pdir)
            runs = [{'run': r, 'trim': [{'kind': 'lead-in', 'until': 'ek din wo aaya'}]} for r in (1, 2)] + [{'run': 3}]
            got = critic.merge_trims(tr, [[20.0, 22.6], [10.0, 13.1]], runs)
            self.assertEqual([(t['kind'], t['b']) for t in got], [('lead-in', 11.52)])
            self.assertAlmostEqual(got[0]['saves'], 4.1, places=1)            # on the clip's clock, not the video's
            runs = [{'run': r, 'trim': [{'kind': 'detour', 'from': 'sher ke den', 'to': 'ek din wo aaya.'}]} for r in (1, 2)]
            self.assertEqual(critic.merge_trims(tr, [[20.0, 22.6], [10.0, 13.1]], runs), [])   # across the jump back

    def test_the_critic_can_ask_for_a_hook_first(self):
        from clipper import critic
        with tempfile.TemporaryDirectory() as d:
            pdir, _ = self.project(d)
            tr = critic.Transcript(pdir)
            hm = {'from': 'sher ke den mein', 'to': 'sher nahi maarte.'}
            runs = [{'run': 1, 'hook_move': hm}, {'run': 2, 'hook_move': hm}, {'run': 3, 'hook_move': None}]
            with self.cfg():
                got = critic.merge_hook_move(tr, [[10.0, 22.6]], runs)
                self.assertEqual((got['a'], got['b']), (20.0, 22.58))
                self.assertEqual(got['try'], [[20.0, 22.58], [10.0, 22.6]])          # 2.6 s: played twice
                self.assertIsNone(critic.merge_hook_move(tr, [[10.0, 22.6]], runs[1:]))   # one run is not enough
                self.assertIsNone(critic.merge_hook_move(tr, [[20.0, 22.6], [10.0, 13.1]], runs))   # it opens on one already
            with self.cfg(short_hook='once'):
                self.assertEqual(critic.merge_hook_move(tr, [[10.0, 22.6]], runs)['try'], [[20.0, 22.58], [10.0, 20.0]])
            with self.cfg(hook_first='off'):
                self.assertIsNone(critic.merge_hook_move(tr, [[10.0, 22.6]], runs))

    def test_the_best_order_wins(self):
        from clipper import critic

        def r(i, shape, score, dur, of='s1'):
            return {'id': i, 'version_of': of, 'shape': shape, 'clip_score': score, 'duration': dur, 'ranges': [[0, dur]]}
        out = critic.best_orders([r('s1', 'twice', 7.5, 30), r('s1~plain', 'plain', 7.5, 26)])
        self.assertEqual(out[0]['id'], 's1~plain')                                  # a tie keeps the order said
        out = critic.best_orders([r('s1', 'twice', 7.6, 30), r('s1~plain', 'plain', 7.5, 26)])
        self.assertEqual((out[0]['id'], [v['id'] for v in out[0]['versions']]), ('s1', ['s1', 's1~plain']))
        out = critic.best_orders([r('s1', 'twice', 7.8, 30), r('s1~once', 'move', 7.8, 26), r('s1~plain', 'plain', 7.0, 26)])
        self.assertEqual(out[0]['id'], 's1~once')                                   # of two hook-first ties, the shorter
        lone = {'id': 's2', 'shape': 'plain', 'clip_score': 6.0, 'duration': 20, 'ranges': [[0, 20]]}
        self.assertEqual(critic.best_orders([lone]), [lone])

    def test_the_critic_judges_each_order(self):
        from clipper import critic
        pool = [{'id': 's1', 'ranges': self.ZEKE}, {'id': 's2', 'ranges': [[10, 20]]}]
        with self.cfg():
            got = critic.with_versions(pool)
            self.assertEqual([(c['id'], c['shape']) for c in got],
                             [('s1', 'twice'), ('s1~plain', 'plain'), ('s2', 'plain')])
            self.assertEqual({c.get('version_of') for c in got[:2]}, {'s1'})
        with self.cfg(hook_first='off'):
            self.assertEqual([c['id'] for c in critic.with_versions(pool)], ['s1', 's2'])     # as before
        with tempfile.TemporaryDirectory() as d:
            pdir, _ = self.project(d)
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'title': 'x', 'ranges': [[10.0, 20.0], [15.0, 25.0]]}]}))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                kind, pool = critic.load_pool(pdir, 'clips')        # a broken order is named; nothing is refused
            self.assertIn('WARNING', out.getvalue())
            self.assertEqual(len(pool), 1)

    def test_the_meaning_check_for_clips(self):
        from clipper import honesty
        with tempfile.TemporaryDirectory() as d:
            pdir, _ = self.project(d)
            hook, setup = [40.0, 47.9], [10.0, 13.1]                # a 7.9 s hook: longer than the cold open
            (pdir / 'clips.json').write_text(json.dumps({'clips': [
                {'id': 1, 'title': 'twice', 'ranges': [hook, [10.0, 47.9]]},          # every line in its place: none
                {'id': 2, 'title': 'moved', 'ranges': [hook, setup]},                 # one judge
                {'id': 3, 'title': 'own order', 'ranges': [[60.0, 61.5], hook, setup]}]}))   # three judges
            with contextlib.redirect_stdout(io.StringIO()) as out:
                honesty.clip_checks(pdir)
            self.assertIn('clip-2.txt', out.getvalue())
            self.assertIn('one judge, role viewer', out.getvalue())
            self.assertIn('three judges', out.getvalue())
            self.assertFalse((pdir / 'honesty' / 'clip-1.txt').exists())
            packet = (pdir / 'honesty' / 'clip-2.txt').read_text(encoding='utf-8')
            self.assertIn('the next piece was said 0:30 before the piece just heard', packet)   # 40.0 -> 10.0
            self.assertIn('(word for word, 26.9 s) sher ke den mein sher nahi maarte. ab agla topic', packet)
            self.assertIn('WHAT WAS CUT BETWEEN THE PIECES (in video order)', packet)
            self.assertIn('between piece 2 and piece 1', packet)
            ans = lambda v: json.dumps({'verdict': v, 'rules': {}, 'reason': f'{v} because'})   # noqa: E731
            (pdir / 'honesty' / 'clip-2-viewer.json').write_text(ans('fail'))
            for role, v in (('auditor', 'pass'), ('advocate', 'unsure'), ('viewer', 'pass')):
                (pdir / 'honesty' / f'clip-3-{role}.json').write_text(ans(v))
            with contextlib.redirect_stdout(io.StringIO()):
                honesty.clip_checks(pdir)
            clips = json.loads((pdir / 'clips.json').read_text())['clips']
            self.assertEqual(clips[1]['ranges'], [setup, hook])                       # back to the order said
            self.assertEqual((clips[1]['hook_check']['verdict'], clips[1]['hook_check']['was']), ('fail', [hook, setup]))
            self.assertTrue(clips[1]['honesty_note'].startswith('put back in the order said: viewer: fail because'))
            self.assertEqual(clips[2]['hook_check']['verdict'], 'check')              # one objection of three: a note
            self.assertIn('unsure because', clips[2]['honesty_note'])
            self.assertEqual(clips[2]['ranges'], [[60.0, 61.5], hook, setup])
            with contextlib.redirect_stdout(io.StringIO()) as out:
                honesty.clip_checks(pdir)
            self.assertIn('no clip needs the meaning check', out.getvalue())
            # cut --check: the order the judges chose is no "drift" from the critic's idea
            critic_list = {'s2': {'ranges': [hook, setup]}}
            self.assertEqual(cut.drift_warnings(dict(clips[1], **{'from': 's2'}), critic_list), [])
            self.assertTrue(cut.drift_warnings({'from': 's2', 'ranges': [setup, hook]}, critic_list))   # by hand: asked

    def test_a_line_touching_a_piece_is_not_marked_inside(self):
        from clipper import honesty
        lines = [{'s': 146.66, 'e': 148.982, 'text': 'Vah vahaan par sabhi Marleyans ko khatam kar sakta hai.'},
                 {'s': 148.98, 'e': 152.72, 'text': 'Second reason friend yah hua.'}]
        self.assertEqual(honesty.fmt_lines(lines, [[148.98, 165.92]]),
                         ['[146.7] Vah vahaan par sabhi Marleyans ko khatam kar sakta hai.',
                          '>>> [149.0] Second reason friend yah hua. <<<'])

    def test_the_studio_keeps_the_hook_first(self):
        from clipper import studio
        clip = {'id': 4, 'ranges': [[100.0, 104.0], [80.0, 92.0], [95.0, 99.0]], 'framing': [[80.0, 104.0, 'left']]}
        self.assertEqual(studio.framing_now(clip), 'left')                         # the whole clip, whatever the order
        c, _ = studio.change_clip(clip, {'add': [[92.0, 95.0]]}, [])
        self.assertEqual(c['ranges'], [[100.0, 104.0], [80.0, 99.0]])              # the hook stays in front
        self.assertEqual(c['framing'], [[80.0, 104.0, 'left']])
        n, _ = studio.change_clip(clip, {'order': 'normal'}, [])
        self.assertEqual((n['ranges'], n['hook_order']), ([[80.0, 92.0], [95.0, 99.0], [100.0, 104.0]], clip['ranges']))
        back, _ = studio.change_clip(n, {'order': 'hook'}, [])
        self.assertEqual((back['ranges'], 'hook_order' in back), (clip['ranges'], False))
        with self.assertRaises(ValueError):
            studio.change_clip(clip, {'add': [[97.0, 102.0]]}, [])                 # would play part of the hook twice
        with self.assertRaises(ValueError):
            studio.change_clip({'id': 5, 'ranges': [[10.0, 20.0]]}, {'order': 'hook'}, [])
        trimmed, _ = studio.change_clip(n, {'end': 103.0}, [])                    # new edges: the old order no longer fits
        self.assertEqual((trimmed['ranges'][-1], 'hook_order' in trimmed), ([100.0, 103.0], False))
        with self.assertRaises(ValueError):
            studio.change_clip(trimmed, {'order': 'hook'}, [])

    def test_more_clips_skips_an_idea_whose_normal_order_won(self):
        from clipper import more
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'critic').mkdir()
            (pdir / 'critic' / 'critic.json').write_text(json.dumps({'clips': [
                {'id': 'c3~plain', 'version_of': 'c3', 'ranges': [[10.0, 20.0], [40.0, 44.0]], 'clip_score': 5.0}]}))
            (pdir / 'candidates.json').write_text(json.dumps([
                {'id': 'c3', 'ranges': [[40.0, 44.0], [10.0, 20.0]], 'score': 8},
                {'id': 'c4', 'ranges': [[60.0, 70.0]], 'score': 6}]))
            self.assertEqual([x['id'] for x in more.ideas(pdir)], ['c3~plain', 'c4'])

    def test_a_reaction_first_clip_starts_its_story_at_the_event(self):
        from clipper import watch
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'frames').mkdir()
            (pdir / 'project.json').write_text('{}')
            (pdir / 'clips.json').write_text(json.dumps({'clips': [
                {'id': 1, 'ranges': [[120.0, 123.0], [110.0, 140.0]]}]}))          # the reaction first, then the story
            (pdir / 'frames' / 'events.json').write_text(json.dumps([
                {'spot': 1, 'event_at': 100.0, 'end': 140.0, 'where': 'game', 'title': 'A', 'why': ''}]))
            with mock.patch.object(watch, '_video', return_value=Path('v.mp4')), mock.patch.object(watch, 'exact_sheet'):
                done = watch.apply_events(pdir)
            self.assertEqual([w for w, _, _ in done], ['starts at its event'])
            ranges = json.loads((pdir / 'clips.json').read_text())['clips'][0]['ranges']
            self.assertEqual(ranges, [[120.0, 123.0], [98.5, 140.0]])                 # the story starts earlier, not the hook

    def test_sounds_and_emojis_land_both_times(self):
        from clipper import edit
        meta = {'parts': [[20.0, 22.6], [10.0, 22.6]]}
        self.assertEqual(edit.mood_marks([[21.0, 'shock']], meta), [(1.0, 'shock'), (13.6, 'shock')])
        self.assertEqual([m[2] for m in edit.emoji_times([['sher', 'x', 21.0]], meta)], [1.0, 13.6])
        self.assertEqual(edit.mood_marks([[15.0, 'funny']], {'parts': [[10.0, 15.0], [15.0, 20.0]]}), [(5.0, 'funny')])

    def test_learn_tells_hook_first_apart(self):
        from clipper import learn
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'project.json').write_text(json.dumps({'language': 'hinglish'}))
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'title': 'T', 'ranges': self.ZEKE}]}))
            f = learn.clip_facts(pdir, 1, {})
        self.assertEqual((f['order'], f['story'], f['pieces']), ('move', False, 3))   # not a "story" any more
        rows = [{'result': x, 'numbers': {'watched_pct': w}, 'facts': {'order': o}}
                for x, w, o in ((0.8, 90, 'twice'), (0.7, 80, 'move'), (0.6, 70, 'twice'), (0.2, 40, 'plain'))]
        self.assertEqual(learn.group_line(rows, 'hook first', lambda r: r['facts']['order'] != 'plain', watched=True),
                         'hook first: 3 clips, typical result 0.7, typical watched 80 %')

    def test_part_readers_may_open_on_the_hook(self):
        from clipper import topics as tp
        words = (sentence('pehle ye samjho ki unke paas koi option hi nahi bacha tha yaar.', 100.0)
                 + sentence('dono taraf se pressure aa raha tha aur time bhi kam tha bhai.', 105.0)
                 + sentence('sher ke den mein jaakar sher nahi maarte.', 110.0)
                 + sentence('isliye unhone pehle usko bahar nikala tha dekho.', 114.0))
        bounds, k = [], 0
        for n in (12, 13, 8, 8):
            bounds.append((k, k + n - 1))
            k += n
        lines = [{'s': words[a]['s'], 'e': words[b]['e'], 'i0': a, 'i1': b} for a, b in bounds]
        tr = tp.Transcript(words, lines, [])
        piece = lambda f, fl, l, ll: {'first': f, 'first_line': fl, 'last': l, 'last_line': ll}   # noqa: E731
        hook = piece('sher ke den mein jaakar', 110.0, 'jaakar sher nahi maarte.', 110.0)
        setup = piece('pehle ye samjho ki unke', 100.0, 'jaakar sher nahi maarte.', 110.0)
        part = {'part': 1, 'stretch': [0.0, 400.0], 'context': [0.0, 400.0], 'blocks': []}
        cand = {'id': 'c1', 'title': 'Sher ka den', 'hook_type': 'contrarian', 'score': 8, 'why': 'hook first',
                'pieces': [hook, setup]}                                  # the hook, then the story with it again
        pb = tp.Problems()
        _, cands, _, _ = tp.read_part(tr, pb, part, {'topics': [], 'blocks': [], 'candidates': [cand]}, 10.0)
        self.assertEqual(pb.errors, [])
        self.assertEqual(len(cands[0]['ranges']), 2)
        four = dict(cand, pieces=[hook, piece('pehle ye samjho ki unke', 100.0, 'koi option hi nahi bacha tha yaar.', 100.0),
                                  piece('dono taraf se pressure aa', 105.0, 'time bhi kam tha bhai.', 105.0),
                                  piece('isliye unhone pehle usko bahar', 114.0, 'bahar nikala tha dekho.', 114.0)])
        pb = tp.Problems()
        tp.read_part(tr, pb, part, {'topics': [], 'blocks': [], 'candidates': [four]}, 10.0)
        self.assertEqual(pb.errors, [])                                    # 4 pieces: the first is a hook said later
        flat = dict(four, pieces=four['pieces'][1:3] + [hook] + four['pieces'][3:])
        pb = tp.Problems()
        tp.read_part(tr, pb, part, {'topics': [], 'blocks': [], 'candidates': [flat]}, 10.0)
        self.assertTrue(any('at most 3 pieces' in m for _, m in pb.errors))
        overlap = dict(cand, pieces=[setup, piece('dono taraf se pressure aa', 105.0, 'bahar nikala tha dekho.', 114.0)])
        pb = tp.Problems()
        tp.read_part(tr, pb, part, {'topics': [], 'blocks': [], 'candidates': [overlap]}, 10.0)
        self.assertTrue(any('overlap' in m for _, m in pb.errors))


class CamZoom(unittest.TestCase):
    """CK-001 + CK-002 (v3.2): the webcam zooms in around the people, follows them inside a clip with instant
    switches held a few seconds, and stays whole when they fill it."""
    W_, H_ = 454, 260                       # a 16:9-ish webcam box, as on the owner's stream

    def zoom(self, box):
        return self.W_ / (box[2] - box[0])

    def check_box(self, box):
        x0, y0, x1, y1 = box
        self.assertTrue(-0.01 <= x0 and x1 <= self.W_ + 0.01 and -0.01 <= y0 and y1 <= self.H_ + 0.01)
        self.assertAlmostEqual((x1 - x0) / (y1 - y0), self.W_ / self.H_, delta=0.02)      # the webcam's own shape

    def test_people_on_one_side_zoom_in(self):
        from clipper import facecam
        box = facecam.need_box([(200, 95, 50, 64), (330, 98, 48, 62)], 63, self.W_, self.H_)
        self.check_box(box)
        self.assertGreater(self.zoom(box), 1.3)
        self.assertGreater(box[0], 100)                        # the empty left side is left out
        self.assertLessEqual(box[0], 200)                      # the left face stays whole

    def test_someone_at_the_edge_still_zooms(self):
        """CK-001 counted room beyond the webcam's edge and gave up (his clip 43)."""
        from clipper import facecam
        box = facecam.need_box([(150, 95, 52, 67), (342, 110, 70, 98)], 86, self.W_, self.H_)
        self.check_box(box)
        self.assertGreater(self.zoom(box), 1.2)
        self.assertAlmostEqual(box[2], self.W_, delta=0.5)     # it simply goes to the edge

    def test_well_framed_webcam_stays_whole(self):
        from clipper import facecam
        faces = [(30, 60, 70, 95), (350, 62, 70, 95)]
        samples = [(t + 0.5, facecam.need_box(faces, 95, self.W_, self.H_)) for t in range(10)]
        self.assertEqual(facecam.framings(samples, self.W_, self.H_, 10), [])

    def test_poster_and_one_off_faces_are_left_out(self):
        from clipper import facecam
        two = [(200, 95, 50, 64), (330, 98, 48, 62)]
        plain, ref = facecam.clean_faces([list(two) for _ in range(8)])
        poster, _ = facecam.clean_faces([two + [(20, 40, 22, 28)] for _ in range(8)])   # small, in every frame
        self.assertEqual(poster, plain)
        stray = [list(two) for _ in range(8)]
        stray[3] = two + [(30, 110, 45, 58)]                   # a face-like spot in one frame only
        self.assertEqual(facecam.clean_faces(stray)[0], plain)
        self.assertEqual(facecam.clean_faces([[] for _ in range(8)]), (None, None))

    def test_a_turned_head_is_kept_with_room(self):
        from clipper import facecam
        faces = [[(200, 95, 50, 64), (330, 98, 48, 62)], [(330, 98, 48, 62)], [(200, 95, 50, 64), (330, 98, 48, 62)]]
        kept = facecam.with_memory(faces, [0.5, 1.5, 2.5], 63)
        self.assertEqual(len(kept[1]), 2)
        lost = [b for b in kept[1] if b[0] < 300][0]
        self.assertLess(lost[0], 200)                          # more room than the face had
        self.assertEqual(len(facecam.with_memory(faces, [0.5, 9.5, 19.5], 63)[1]), 2)   # fewer than usual: kept
        moved = [[(200, 95, 50, 64), (330, 98, 48, 62)], [(80, 95, 50, 64), (330, 98, 48, 62)]]
        self.assertEqual(len(facecam.with_memory(moved, [0.5, 9.5], 63)[1]), 2)      # everyone seen: no old place

    def moving(self, at, n=20, move=60):
        """Two people; the left one moves right by `move` px at second `at` (a clip of `n` seconds)."""
        from clipper import facecam
        out = []
        for k in range(n):
            left = 150 + (move if k + 0.5 >= at else 0)
            out.append((k + 0.5, facecam.need_box([(left, 95, 52, 67), (342, 110, 70, 98)], 80, self.W_, self.H_)))
        return out

    def test_a_move_switches_the_framing(self):
        from clipper import facecam
        fr = facecam.framings(self.moving(10), self.W_, self.H_, 20)
        self.assertEqual(len(fr), 2)
        self.assertAlmostEqual(fr[1][0], 10, delta=1)
        self.assertGreater(self.zoom(fr[1][2]), self.zoom(fr[0][2]))       # tighter after the move
        self.assertEqual((fr[0][0], fr[-1][1]), (0.0, 20.0))

    def test_the_switch_goes_to_a_jump_cut_or_a_pause(self):
        from clipper import facecam
        self.assertEqual(facecam.framings(self.moving(10), self.W_, self.H_, 20, cuts=[8.9])[1][0], 8.9)
        self.assertEqual(facecam.framings(self.moving(10), self.W_, self.H_, 20, gaps=[10.6])[1][0], 10.6)
        self.assertEqual(facecam.framings(self.moving(10), self.W_, self.H_, 20, cuts=[8.9], gaps=[10.1])[1][0], 8.9)

    def test_small_moves_and_short_holds_dont_switch(self):
        from clipper import facecam
        self.assertEqual(len(facecam.framings(self.moving(10, move=12), self.W_, self.H_, 20)), 1)
        self.assertEqual(len(facecam.framings(self.moving(18), self.W_, self.H_, 20)), 1)   # too near the end
        wobble = []                                            # moving back and forth every second
        for k in range(20):
            wobble.append(self.moving(0, n=1, move=60 * (k % 2))[0][1])
        fr = facecam.framings([(k + 0.5, b) for k, b in enumerate(wobble)], self.W_, self.H_, 20)
        self.assertTrue(all(t1 - t0 >= facecam.HOLD_S * 0.5 for t0, t1, _ in fr))

    def test_two_framings_make_a_trim_and_concat_filter(self):
        from clipper import facecam
        cam = {'x': 1457, 'y': 445, 'w': 454, 'h': 260, 'shape': 'rect'}
        g = facecam.geometry(cam, 1920, 1080)
        a, b = dict(cam, x=1550, w=360, h=206), dict(cam, x=1600, w=300, h=172)
        f = facecam.filter_chain('0:v', 'v0', cam, g, 1920, 1080, 60, None, [(0, 4.5, a), (4.5, 9.0, b)])
        self.assertIn('concat=n=2:v=1:a=0', f)
        self.assertIn('trim=end=4.5000', f)
        self.assertIn('trim=start=4.5000', f)
        self.assertIn('crop=300:172:1600:445', f)
        one = facecam.filter_chain('0:v', 'v0', cam, g, 1920, 1080, 60, None, [(0, 9.0, a)])
        self.assertNotIn('concat', one)
        self.assertIn('crop=360:206:1550:445', one)

    def test_own_box_keeps_the_webcam_shape(self):
        from clipper import facecam
        cam = {'x': 1457, 'y': 445, 'w': 454, 'h': 260, 'shape': 'rect'}
        z = facecam.fit_box([1600, 500, 250, 200], cam)
        self.assertAlmostEqual(z['w'] / z['h'], 454 / 260, delta=0.03)
        self.assertTrue(cam['x'] <= z['x'] and z['x'] + z['w'] <= cam['x'] + cam['w'])
        self.assertTrue(cam['y'] <= z['y'] and z['y'] + z['h'] <= cam['y'] + cam['h'])

    def test_off_setting_and_clip_switch(self):
        fc = {'cam': {'x': 1457, 'y': 445, 'w': 454, 'h': 260, 'shape': 'rect'}, 'g': {}, 'mask': None}
        a = dict(fc['cam'], w=380, h=218, zoom=1.19)
        b = dict(fc['cam'], w=300, h=172, zoom=1.51)
        words = [{'w': 'ek', 's': 0.2, 'e': 4.0}, {'w': 'do', 's': 5.0, 'e': 9.8}]
        clip = {'ranges': [[0.0, 10.0]]}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(cut.fclib, 'clip_framings', return_value=[(0, 4.5, a), (4.5, 9.9, b)]) as found:
            pdir = Path(d)
            with mock.patch.object(cut, 'settings', return_value={'cam_zoom': 'off'}):
                self.assertIs(cut.cam_zoom_for(fc, clip, 'v.mp4', pdir, 1, words, {}), fc)
            with mock.patch.object(cut, 'settings', return_value={}):
                self.assertIs(cut.cam_zoom_for(fc, dict(clip, cam_zoom=False), 'v.mp4', pdir, 1, words, {}), fc)
                found.assert_not_called()
                with contextlib.redirect_stdout(io.StringIO()):
                    z = cut.cam_zoom_for(fc, clip, 'v.mp4', pdir, 1, words, {})        # auto, the default
                self.assertEqual(z['zooms'], [1.19, 1.51])
                self.assertEqual([x[2]['zoom'] for x in z['cam_segments'][0]], [1.19, 1.51])
                round_cam = dict(fc, cam=dict(fc['cam'], shape='circle'))
                self.assertIs(cut.cam_zoom_for(round_cam, clip, 'v.mp4', pdir, 1, words, {}), round_cam)


class CamCheck(unittest.TestCase):
    """CK-003 (v3.2): one quick look per video decides whether its clips get the webcam zoom."""

    def test_the_zoom_a_webcam_needs(self):
        from clipper import facecam
        filling = [[(30, 60, 70, 95), (350, 62, 70, 95)] for _ in range(15)]
        one_side = [[(200, 95, 50, 64), (330, 98, 48, 62)] for _ in range(15)]
        self.assertLess(facecam.needed_zoom(filling, 454, 260), facecam.CHECK_ZOOM)
        self.assertGreaterEqual(facecam.needed_zoom(one_side, 454, 260), facecam.CHECK_ZOOM)
        self.assertIsNone(facecam.needed_zoom([[] for _ in range(15)], 454, 260))

    def check(self, settings, need, project=None):
        fc = {'cam': {'x': 1457, 'y': 445, 'w': 454, 'h': 260, 'shape': 'rect'}, 'g': {}, 'mask': None}
        project = {} if project is None else project
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cut, 'settings', return_value=settings), \
                mock.patch.object(cut.fclib, 'video_check', return_value=need) as looked, \
                contextlib.redirect_stdout(io.StringIO()):
            out = cut.with_cam_check(fc, Path(d), project, 'v.mp4', {'duration': 3600})
        return out, looked, project

    def test_auto_zooms_only_a_webcam_with_empty_space(self):
        out, looked, project = self.check({}, 1.46)
        self.assertTrue(out['zoom_ok'])
        self.assertEqual(project['cam_check'], {'box': [1457, 445, 454, 260], 'zoom': 1.46})
        self.assertFalse(self.check({}, 1.06)[0]['zoom_ok'])
        self.assertFalse(self.check({}, None)[0]['zoom_ok'])

    def test_the_check_runs_once_per_video(self):
        kept = {'cam_check': {'box': [1457, 445, 454, 260], 'zoom': 1.06}}
        out, looked, _ = self.check({}, 1.46, kept)
        looked.assert_not_called()
        self.assertFalse(out['zoom_ok'])
        moved = {'cam_check': {'box': [1400, 445, 454, 260], 'zoom': 1.06}}       # another webcam box: look again
        self.assertTrue(self.check({}, 1.46, moved)[0]['zoom_ok'])

    def test_always_and_off(self):
        out, looked, _ = self.check({'cam_zoom': 'always'}, 1.0)
        self.assertTrue(out['zoom_ok'])
        looked.assert_not_called()
        self.assertFalse(self.check({'cam_zoom': 'off'}, 1.46)[0]['zoom_ok'])

    def test_a_well_framed_video_skips_the_clips_unless_one_asks(self):
        fc = {'cam': {'x': 1457, 'y': 445, 'w': 454, 'h': 260, 'shape': 'rect'}, 'g': {}, 'mask': None,
              'zoom_ok': False}
        words = [{'w': 'ek', 's': 0.2, 'e': 4.0}]
        a = dict(fc['cam'], w=380, h=218, zoom=1.19)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cut, 'settings', return_value={}), \
                mock.patch.object(cut.fclib, 'clip_framings', return_value=[(0, 4.0, a)]) as found, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertIs(cut.cam_zoom_for(fc, {'ranges': [[0.0, 4.2]]}, 'v.mp4', Path(d), 1, words, {}), fc)
            found.assert_not_called()
            z = cut.cam_zoom_for(fc, {'ranges': [[0.0, 4.2]], 'cam_zoom': True}, 'v.mp4', Path(d), 1, words, {})
            self.assertEqual(z['zooms'], [1.19])


class HighFps(unittest.TestCase):
    """v3.2: "high_fps" keeps 50/60 fps; off (the default) gives v1.1's 30 fps; live clipping stays at 30."""

    def test_off_by_default_like_v11(self):
        from clipper import common
        with mock.patch.object(common, 'settings', return_value={}):
            self.assertEqual(common.out_fps(60), 30)
            self.assertEqual(common.out_fps(59.94), 30)
            self.assertEqual(common.out_fps(25), 25)
            self.assertEqual(common.out_fps(29.97), 30)

    def test_on_keeps_60_and_50(self):
        from clipper import common
        with mock.patch.object(common, 'settings', return_value={'high_fps': True}), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('CLIPKARO_LIVE', None)
            self.assertEqual(common.out_fps(60), 60)
            self.assertEqual(common.out_fps(59.94), 60)
            self.assertEqual(common.out_fps(50), 50)
            self.assertEqual(common.out_fps(30), 30)
            self.assertEqual(common.out_fps(120), 30)           # odd rates still come down to 30

    def test_live_clipping_stays_at_30(self):
        from clipper import common
        with mock.patch.object(common, 'settings', return_value={'high_fps': True}), \
                mock.patch.dict(os.environ, {'CLIPKARO_LIVE': '1'}):
            self.assertEqual(common.out_fps(60), 30)


class SoundCleanup(unittest.TestCase):
    """CK-004 (v3.3): "voice cleaning" (Sidon) and "noise removal" (DPDFNet), off unless asked; the choice is
    remembered with the video (kit.json, as the brand); the cleaned voice goes under the edit's usual mix."""

    def jobs(self, pdir, cfg=None, ids=(1, 2), clips=None, **said):
        import argparse
        from clipper import edit
        a = argparse.Namespace(brand=None, credit=None, logo=None, outro=None, logo_corner=None, credit_corner=None,
                               clips=clips, sound=None, keep_db=None)
        vars(a).update(said)
        want = [int(x) for x in clips.split(',')] if clips else list(ids)
        jobs = [{'id': i} for i in want]
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {'CLIPKARO_BRAND': root}), \
                contextlib.redirect_stdout(io.StringIO()):
            edit.add_kits(jobs, a, dict({'logo_background': 'keep', 'sound_cleanup': 'off',
                                         'sound_cleanup_keep_db': 12}, **(cfg or {})),
                          {'kind': 'local'}, Path(pdir), None)
        return {j['id']: j for j in jobs}

    def test_off_by_default_like_v11(self):
        from clipper import edit, soundclean
        with tempfile.TemporaryDirectory() as pdir:
            jobs = self.jobs(pdir)
            self.assertEqual({j['sound'] for j in jobs.values()}, {soundclean.OFF})
            self.assertNotIn('sound', json.loads((Path(pdir) / 'kit.json').read_text()) if (Path(pdir) / 'kit.json').exists() else {})
            with mock.patch.object(soundclean, 'prepare') as prep:
                edit.clean_sound(list(jobs.values()), Path(pdir))
                prep.assert_not_called()                  # nothing is cleaned, nothing downloaded
            self.assertEqual(json.loads((Path(__file__).parent.parent / 'settings.json').read_text())['sound_cleanup'], 'off')

    def test_asked_once_then_remembered_and_turned_off(self):
        from clipper import brandkit, soundclean
        with tempfile.TemporaryDirectory() as pdir:
            jobs = self.jobs(pdir, sound=soundclean.VOICE)
            self.assertEqual(jobs[1]['sound'], soundclean.VOICE)
            self.assertFalse(jobs[1]['sound_saved'])
            self.assertEqual(brandkit.load_choices(pdir)['sound'], soundclean.VOICE)
            again = self.jobs(pdir)                                      # the review Studio edits a clip again
            self.assertEqual(again[2]['sound'], soundclean.VOICE)
            self.assertTrue(again[2]['sound_saved'])
            one = self.jobs(pdir, clips='2', sound=soundclean.NOISE)     # one clip with the other cleaner
            self.assertEqual(one[2]['sound'], soundclean.NOISE)
            self.assertEqual(self.jobs(pdir)[1]['sound'], soundclean.VOICE)
            self.assertEqual(self.jobs(pdir)[2]['sound'], soundclean.NOISE)
            off = self.jobs(pdir, sound=soundclean.OFF)                  # --no-sound-cleanup: the whole video
            self.assertEqual({j['sound'] for j in off.values()}, {soundclean.OFF})
            self.assertEqual({j['sound'] for j in self.jobs(pdir).values()}, {soundclean.OFF})

    def test_the_setting_and_keep_db(self):
        from clipper import soundclean
        with tempfile.TemporaryDirectory() as pdir:
            jobs = self.jobs(pdir, cfg={'sound_cleanup': 'noise_removal'})
            self.assertEqual((jobs[1]['sound'], jobs[1]['keep_db']), (soundclean.NOISE, 12.0))
            self.assertIsNone(self.jobs(pdir, cfg={'sound_cleanup_keep_db': None})[1]['keep_db'])
            self.assertIsNone(self.jobs(pdir, keep_db='off')[1]['keep_db'])      # saved as "off" ...
            self.assertIsNone(self.jobs(pdir)[1]['keep_db'])                     # ... and kept
            self.assertEqual(self.jobs(pdir, keep_db=18.0)[1]['keep_db'], 18.0)
        self.assertEqual(soundclean.choice('voice cleaning'), soundclean.VOICE)
        self.assertEqual(soundclean.choice('Noise-Removal'), soundclean.NOISE)
        self.assertEqual(soundclean.choice('something else'), soundclean.OFF)
        self.assertEqual(soundclean.keep_db('-12'), 12.0)

    def test_sidon_piece_follows_free_memory(self):
        from clipper import soundclean as sc
        self.assertEqual(sc.sidon_piece(10.0), 20)          # plenty: the longest piece (20 s cleans best)
        self.assertEqual(sc.sidon_piece(3.5), 12)
        self.assertEqual(sc.sidon_piece(3.0), 6)
        self.assertIsNone(sc.sidon_piece(2.5))              # not even 6 s fits: noise removal instead
        self.assertEqual(sc.sidon_piece(None), sc.DEFAULT_PIECE)
        for seconds, need in sc.SIDON_NEED_GB:              # every piece leaves 1 GB free, with room to spare
            self.assertEqual(sc.sidon_piece(need * sc.SAFETY + sc.RESERVE_GB), seconds)
        self.assertEqual(max(s for s, _ in sc.SIDON_NEED_GB), 20)   # longer pieces cost far more and clean no better

    def test_pieces_and_a_short_last_piece(self):
        from clipper import soundclean as sc
        self.assertEqual(sc.pieces(16000 * 25, 12), [(0, 192000), (192000, 400000)])   # 1 s left joins the last
        self.assertEqual(len(sc.pieces(16000 * 30, 12)), 3)
        self.assertEqual(sc.pieces(16000 * 5, 12), [(0, 80000)])

    def test_filterbank_matches_sidons_own(self):
        # the numbers of the w2v-BERT feature extractor Sidon was trained with (transformers, 21 Dec 2026)
        import numpy as np
        from clipper import soundclean as sc
        t = np.arange(16000 + 800) / 16000
        x = (0.3 * np.sin(2 * np.pi * 220 * t) + 0.1 * np.sin(2 * np.pi * 1234 * t) * (t > 0.5)).astype(np.float32)
        x[4000:6000] = 0
        f = sc.sidon_features(x)
        self.assertEqual(f.shape, (1, 53, 160))
        for (i, j), want in {(0, 0): 0.56268, (0, 85): 0.34122, (10, 7): 0.34544, (12, 100): 1.5126,
                             (30, 40): 0.5014, (50, 159): 0.06654, (51, 3): 0.32931}.items():
            self.assertAlmostEqual(float(f[0, i, j]), want, delta=2e-4)

    def test_threads_leave_room_and_live_takes_two(self):
        from clipper import soundclean as sc
        with mock.patch('os.cpu_count', return_value=16):
            with mock.patch.dict(os.environ, {'CLIPKARO_LIVE': '1'}):
                self.assertEqual(sc.threads(), 2)
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop('CLIPKARO_LIVE', None)
                self.assertEqual(sc.threads(), 4)
        with mock.patch('os.cpu_count', return_value=2):
            self.assertEqual(sc.threads(), 1)

    def test_cleaned_voice_goes_under_the_mix(self):
        # the cleaned voice (1 kHz here) replaces the clip's sound; the clip's own sound (300 Hz) stays 12 dB
        # quieter, or goes with --keep-db off; with music and sound effects the inputs still line up
        import shutil
        import subprocess
        import numpy as np
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        from clipper import edit

        def tone(path, f, d=3.0, ch=2):
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'sine=f={f}:d={d}:sample_rate=48000',
                            '-ac', str(ch), '-af', 'volume=-6dB', str(path)], check=True)

        def level(x, f):
            spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
            k = int(round(f * len(x) / 48000))
            return 20 * np.log10(spec[k - 3:k + 4].max() + 1e-12)

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            clip, voice, cue, music, out = d / 'clip.wav', d / 'voice.wav', d / 'cue.wav', d / 'music.wav', d / 'mix.wav'
            tone(clip, 300)
            tone(voice, 1000, ch=1)
            tone(cue, 2500, d=0.5)
            tone(music, 600, d=1.0)
            cues = [{'file': 'cue.wav', 'path': str(cue), 'offset': 0.0, 'length': 0.5, 'at': 2.0, 'gain_db': -6,
                     'norm_db': 0}]
            read = lambda: np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(out), '-ac', '1', '-f',
                                                         'f32le', '-'], capture_output=True).stdout, np.float32)
            edit.mix_audio(clip, [], out, 3.0, voice=voice, keep_db=12)
            x = read()[48000:96000]
            self.assertAlmostEqual(level(x, 1000) - level(x, 300), 12, delta=3)
            edit.mix_audio(clip, [], out, 3.0, voice=voice, keep_db=None)
            x = read()[48000:96000]
            self.assertGreater(level(x, 1000) - level(x, 300), 40)
            edit.mix_audio(clip, cues, out, 3.0, music=music, voice=voice, keep_db=12)
            y = read()
            self.assertAlmostEqual(len(y) / 48000, 3.0, delta=0.002)
            self.assertGreater(level(y[96000:120000], 2500), level(y[24000:48000], 2500) + 20)   # the cue at 2 s
            self.assertGreater(level(y[48000:96000], 1000), level(y[48000:96000], 300) + 6)      # the voice leads
            m4a = d / 'mix.m4a'
            edit.encode_audio(clip, cues, m4a, 3.0, voice=voice, keep_db=12)
            self.assertLessEqual(edit.true_peak(m4a), edit.MAX_PEAK_DB + 0.05)

    def prep(self, d, how):
        import numpy as np
        import subprocess
        clips = Path(d) / 'clips'
        clips.mkdir()
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=f=300:d=1:sample_rate=48000',
                        str(clips / '01-a.wav')], check=True)
        meta = clips / '01-a.json'
        meta.write_text(json.dumps({'id': 1, 'name': '01-a', 'file': '01-a.wav', 'words': []}))
        return {'id': 1, 'sound': how, 'meta': meta, 'clips_dir': clips}, np.full(48000, 0.1, np.float32)

    def test_prepare_keeps_the_cleaned_voice_and_tries_a_fallback_again(self):
        import shutil
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        from clipper import soundclean as sc
        with tempfile.TemporaryDirectory() as d:
            job, y = self.prep(d, sc.VOICE)
            work = Path(d) / '.work'
            said = []
            with mock.patch.object(sc.Cleaner, 'clean', return_value=(y, {'how': sc.VOICE, 'piece_s': 20,
                                                                          'seconds': 1.0, 'note': None})) as clean:
                sc.prepare([job], work, said.append)
                self.assertTrue(Path(job['voice']).name.endswith('.voice_cleaning.wav'))
                sc.prepare([dict(job)], work, said.append)
                self.assertEqual(clean.call_count, 1)             # the same clip: cleaned once
            book = work / 'sound' / 'sound.json'
            b = json.loads(book.read_text())
            b['01-a']['done'] = sc.NOISE                          # it fell back to noise removal last time ...
            book.write_text(json.dumps(b))
            with mock.patch.object(sc.Cleaner, 'clean', return_value=(y, {'how': sc.VOICE, 'piece_s': 12,
                                                                          'seconds': 1.0, 'note': None})) as clean:
                sc.prepare([dict(job)], work, said.append)
                self.assertEqual(clean.call_count, 1)             # ... so voice cleaning is tried again
            self.assertTrue(any('voice cleaning (Sidon)' in s for s in said))

    def test_a_failed_cleaning_keeps_the_clips_own_sound(self):
        import shutil
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        from clipper import soundclean as sc
        with tempfile.TemporaryDirectory() as d:
            job, _ = self.prep(d, sc.NOISE)
            said = []
            with mock.patch.object(sc.Cleaner, 'clean', side_effect=sc.SoundCleanError('could not download it')):
                sc.prepare([job], Path(d) / '.work', said.append)
            self.assertNotIn('voice', job)
            self.assertIn('keeps its own sound', said[-1])

    def test_low_memory_gives_noise_removal(self):
        import shutil
        import numpy as np
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        from clipper import soundclean as sc
        with tempfile.TemporaryDirectory() as d:
            job, _ = self.prep(d, sc.VOICE)
            with mock.patch.object(sc, 'free_memory_gb', return_value=2.0), \
                    mock.patch.object(sc.Cleaner, '_get', return_value=None), \
                    mock.patch.object(sc, 'dpdfnet', side_effect=lambda x, s: np.asarray(x)) as dn:
                y, info = sc.Cleaner(lambda m: None).clean(job['clips_dir'] / '01-a.wav', [], sc.VOICE)
            dn.assert_called_once()
            self.assertEqual(info['how'], sc.NOISE)
            self.assertIn('noise removal instead', info['note'])
            self.assertEqual(len(y), 48000)

    def test_models_download_only_when_asked_and_are_checked(self):
        from clipper import soundclean as sc
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(sc, 'CACHE', Path(d)):
                self.assertFalse(any(Path(d).iterdir()))          # nothing until a cleaner is used
                with mock.patch('shutil.disk_usage', return_value=mock.Mock(free=100 * 1024 * 1024)):
                    with self.assertRaisesRegex(sc.SoundCleanError, 'needs 493 MB'):
                        sc.model_files('sidon', lambda m: None)
                bad = mock.MagicMock()
                bad.__enter__.return_value.read.side_effect = [b'x' * 10, b'']
                with mock.patch('urllib.request.urlopen', return_value=bad), mock.patch('time.sleep'), \
                        mock.patch('shutil.disk_usage', return_value=mock.Mock(free=10 ** 11)):
                    with self.assertRaisesRegex(sc.SoundCleanError, 'could not download'):
                        sc.model_files('dpdfnet', lambda m: None)
                self.assertEqual(list(Path(d).glob('*.part')), [])   # no half file left behind

    def test_noise_removal_model_when_present(self):
        import numpy as np
        from clipper import soundclean as sc
        path = sc.CACHE / sc.MODELS['dpdfnet'][0][1]
        if not path.exists():
            self.skipTest('the noise removal model is not downloaded')
        rng = np.random.default_rng(0)
        t = np.arange(48000 * 2) / 48000
        x = (0.2 * np.sin(2 * np.pi * 200 * t) * (np.sin(2 * np.pi * 3 * t) > 0) + 0.05 * rng.standard_normal(len(t)))
        y = sc.dpdfnet(x.astype(np.float32), sc._session(path, 1))
        self.assertEqual(len(y), len(x))
        self.assertTrue(np.isfinite(y).all())
        self.assertLess(float(np.sqrt(np.mean(y[48000:] ** 2))), float(np.sqrt(np.mean(x[48000:] ** 2))))


class RetranscribeRedoesVoices(unittest.TestCase):
    """fetch --retranscribe: voices.json and hints.json (made from the old lines) are made again."""

    def test_word_based_files_go_with_a_new_transcript(self):
        from clipper import fetch
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / 'transcript'
            t.mkdir()
            for name in ('voices.json', 'hints.json', 'cues.json', 'words.json'):
                (t / name).write_text('{}')
            fetch.forget_word_based(Path(d))
            self.assertEqual(sorted(p.name for p in t.iterdir()), ['cues.json', 'words.json'])   # sound cues stay


class FreeMemory(unittest.TestCase):
    """common.free_memory_gb: read on Linux, Windows and Mac (voice cleaning's piece length, edit's workers)."""

    def test_reads_this_computer(self):
        from clipper import common
        gb = common.free_memory_gb()
        self.assertIsNotNone(gb)
        self.assertGreater(gb, 0)

    def test_mac_pages(self):
        from clipper import common
        out = ('Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:  100000.\n'
               'Pages active:  500000.\nPages inactive:  150000.\nPages speculative:  10000.\n'
               'Pages purgeable:  40000.\nPages wired down:  90000.\n')
        with mock.patch.object(common.sys, 'platform', 'darwin'), \
                mock.patch.object(common.subprocess, 'run', return_value=mock.Mock(stdout=out)):
            self.assertAlmostEqual(common.free_memory_gb(), 300000 * 16384 / 1e9, places=3)

    def test_unknown_gives_none(self):
        from clipper import common, soundclean
        with mock.patch.object(common.sys, 'platform', 'plan9'), mock.patch.dict('sys.modules', {'psutil': None}):
            self.assertIsNone(common.free_memory_gb())
            self.assertEqual(soundclean.sidon_piece(soundclean.free_memory_gb()), soundclean.DEFAULT_PIECE)


class CardManager(unittest.TestCase):
    """The graphics card shared and busy (card.py, CK-008): a made-up card, no real one needed."""

    FULL = RuntimeError('CUDA failed with error out of memory')

    def setUp(self):
        from clipper import card
        self.card, self.free, self.slept, self.loads, self.said = card, [3757], [], [], []
        # the free memory: the next reading each time, the last one from then on
        self.read = lambda: ((self.free.pop(0) if len(self.free) > 1 else self.free[0]), 4096)
        for p in (mock.patch.object(card, 'memory', lambda: self.read()),
                  mock.patch.object(card.time, 'sleep', self.slept.append),
                  mock.patch.object(card, 'load_model', self.load),
                  mock.patch.dict(card._FAILED, clear=True),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop('CLIPKARO_LIVE', None)
        self.fail_at = set()             # numbers of the calls that find the card full
        self.calls = []                  # (audio, device, options) of every call, also the failed ones

    def load(self, mode, progress=False):
        self.loads.append(mode)
        test = self

        class Model:
            def transcribe(self, audio, **kw):
                def heard():
                    test.calls.append((audio, mode.device, kw))
                    if mode.device == 'cuda' and len(test.calls) in test.fail_at:
                        raise test.FULL
                    yield f'words of {audio}'
                return heard(), 'info'               # like the real one: it fails while the answer is read
        return Model()

    def speech(self, minutes=0, **kw):
        c = self.card
        modes = [c.Mode('cuda', 'int8_float16', 'm', 3400), c.Mode('cuda', 'int8_float16', 'm', 2400, 1, (('best_of', 1),)),
                 c.Mode('cpu', 'int8', 'm')]
        return c.Speech(modes, c.Patience(minutes), say=self.said.append, **kw)

    def test_ask_takes_what_fits(self):
        needs = [('full', 3400), ('lighter', 2400)]
        for free, want in ((3757, 'full'), (3399, 'lighter'), (2400, 'lighter'), (900, None)):
            self.free[:] = [free]
            self.assertEqual(self.card.ask(needs, None, self.said.append), want)
        self.assertEqual(self.slept, [])

    def test_waits_until_the_card_is_free_and_never_longer_than_allowed(self):
        self.free[:] = [500, 500, 500, 3757]
        p = self.card.Patience(15)
        self.assertEqual(self.card.ask([('full', 3400)], p, self.said.append), 'full')
        self.assertEqual(sum(self.slept), 3 * self.card.LOOK_S)
        self.assertIn('waiting', self.said[0])
        self.free[:] = [500]
        self.assertIsNone(self.card.ask([('full', 3400)], p, self.said.append))
        self.assertEqual(sum(self.slept), 15 * 60)             # both waits together: one job, one limit
        self.assertIsNone(self.card.ask([('full', 3400)], p, self.said.append))
        self.assertEqual(sum(self.slept), 15 * 60)

    def test_no_wait_at_zero_live_or_on_a_card_too_small(self):
        self.free[:] = [500]
        self.assertIsNone(self.card.ask([('full', 3400)], self.card.Patience(0), self.said.append))
        with mock.patch.dict(os.environ, {'CLIPKARO_LIVE': '1'}):
            self.assertEqual(self.card.Patience().left, 0)
        self.assertIsNone(self.card.ask([('full', 9000)], self.card.Patience(15), self.said.append))
        self.assertEqual(self.slept, [])
        self.assertIn('too small', self.said[-1])

    def test_unreadable_memory_is_no_error(self):
        self.read = lambda: (None, None)
        self.assertEqual(self.card.ask([('full', 3400)], None), 'full')
        self.assertTrue(self.card.encoder_fits())
        s = self.speech()
        self.assertEqual(s.transcribe('a')[0], ['words of a'])

    def test_nvidia_smi_missing_or_odd(self):
        mock.patch.stopall()
        from clipper import card
        for answer in (OSError('no such file'), mock.Mock(returncode=0, stdout='[N/A], [N/A]\n'),
                       mock.Mock(returncode=9, stdout='')):
            with mock.patch.object(card.subprocess, 'run', side_effect=[answer]):
                self.assertEqual(card.memory(), (None, None))
        with mock.patch.object(card.subprocess, 'run', side_effect=[mock.Mock(returncode=0, stdout='100, 2048\n9, 8192\n')]):
            self.assertEqual(card.memory(), (9, 8192))

    def test_full_card_repeats_only_that_stretch(self):
        s = self.speech()
        self.fail_at = {3}
        got = [s.transcribe(x)[0][0] for x in 'abcde']
        self.assertEqual(got, [f'words of {x}' for x in 'abcde'])
        self.assertEqual([c[0] for c in self.calls], list('abccde'))         # only c again
        self.assertEqual({c[1] for c in self.calls}, {'cuda'})               # and it had room: still on the card

    def test_lighter_when_another_program_keeps_some_memory(self):
        s = self.speech()
        self.fail_at = {2}
        self.free[:] = [3757, 2500]                                          # another program came in between
        for x in 'abc':
            s.transcribe(x, beam_size=5, best_of=5)
        self.assertEqual([c[2]['best_of'] for c in self.calls], [5, 5, 1, 1])
        self.assertEqual({c[1] for c in self.calls}, {'cuda'})

    def test_a_way_that_keeps_failing_is_given_up(self):
        s = self.speech()
        self.fail_at = set(range(1, 50))                                     # the card says free, but nothing works
        self.assertEqual(s.transcribe('a')[0], ['words of a'])
        self.assertEqual([c[1] for c in self.calls], ['cuda'] * 4 + ['cpu'])

    def test_processor_while_busy_then_back_to_the_card(self):
        self.free[:] = [500]
        s = self.speech()
        clock = [1000.0]
        with mock.patch.object(self.card.time, 'monotonic', lambda: clock[0]):
            s.transcribe('a')
            s.transcribe('b')
            self.free[:] = [3757]
            s.transcribe('c')                                                # too soon to look again
            clock[0] += self.card.BACK_S + 1
            s.transcribe('d')
        self.assertEqual([c[1] for c in self.calls], ['cpu', 'cpu', 'cpu', 'cuda'])
        self.assertEqual(s.most_used(), ('m', 'cpu'))

    def test_broken_card_goes_to_the_processor_for_good(self):
        s = self.speech(minutes=15)
        self.FULL = RuntimeError('Library cublas64_12.dll is not found')
        self.fail_at = {2}
        got = [s.transcribe(x)[0][0] for x in 'abc']
        self.assertEqual((got, self.slept), ([f'words of {x}' for x in 'abc'], []))
        self.assertEqual([c[1] for c in self.calls], ['cuda', 'cuda', 'cpu', 'cpu'])

    def test_a_card_that_is_no_use_leaves_the_processor_its_own_model(self):
        alone = self.card.Mode('cpu', 'int8', 'fast')
        real = self.load

        def broken(mode, progress=False):
            if mode.device == 'cuda':
                raise RuntimeError('Library cublas64_12.dll is not found')
            return real(mode)
        with mock.patch.object(self.card, 'load_model', broken):
            s = self.speech(alone=alone)
            s.transcribe('a')
            self.assertEqual(s.mode.name, 'fast')
            with mock.patch.object(self, 'read', lambda: (None, None)):          # and no nvidia-smi either
                s = self.speech(alone=alone)
                s.transcribe('a')
                self.assertEqual(s.mode.name, 'fast')
        self.read = lambda: (1900, 2048)                                     # a 2 GB card
        s = self.speech(minutes=15, alone=alone)
        s.transcribe('a')
        self.assertEqual((s.mode.name, self.slept), ('fast', []))
        self.read = lambda: (500, 4096)                                      # only busy: the same model, slower
        s = self.speech(alone=alone)
        s.transcribe('a')
        self.assertEqual((s.mode.name, s.device), ('m', 'cpu'))

    def test_an_error_on_the_processor_is_an_error(self):
        self.free[:] = [500]
        s = self.speech()
        with mock.patch.object(self.card, 'load_model', side_effect=RuntimeError('bad file')):
            with self.assertRaises(RuntimeError):
                s.transcribe('a')

    def test_busy_when_the_processor_is_not_wanted(self):
        self.free[:] = [500]
        with self.assertRaises(self.card.Busy):
            self.speech(cpu_ok=lambda: False).transcribe('a')

    def test_the_words_modes(self):
        from clipper import fetch
        with mock.patch.object(fetch, 'settings', return_value={}):
            m = fetch.speech_modes('auto', 'hinglish', 'cuda')
            self.assertEqual({x.name for x in m}, {fetch.HINGLISH_MODEL})    # never half Roman, half Devanagari
            self.assertEqual((m[0].extra, m[-1].device), ((), 'cpu'))        # the full way: as before CK-008
            m = fetch.speech_modes('auto', 'en', 'cuda')
            self.assertEqual([(x.compute, x.name) for x in m][::3], [('float16', 'large-v3-turbo'), ('int8', 'small.en')])
            self.assertEqual(m[0].batch, 8)
            m = fetch.speech_modes('auto', 'hinglish', 'cpu')                # no card, or --device cpu: as before
            self.assertEqual([(x.device, x.name) for x in m], [('cpu', 'large-v3-turbo')])
            m = fetch.speech_modes('auto', 'en', 'cpu')
            self.assertEqual([(x.name, x.batch, x.extra) for x in m], [('small.en', 8, ())])
            self.assertIsNone(fetch.speech_modes('medium', 'en', 'cuda')[0].need)       # not measured: just tried

    def hear(self, minutes_long, before=None):
        import wave
        from clipper import hearing
        test = self

        class Whole:                                                         # the batch mode, one call a chunk
            def batched(self, audio, **kw):
                if test.free[0] < 1000:
                    raise test.card.Busy('busy')
                test.calls.append(len(audio) / 16000)
                test.free.append(test.free.pop(0))
                return [mock.Mock(start=1.0, end=2.0, text=' hello ')], None

            def close(self):
                pass
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'source').mkdir()
            (pdir / 'second-hearing').mkdir()
            if before:
                (pdir / 'second-hearing' / 'full.json').write_text(json.dumps(before))
            with wave.open(str(pdir / 'source' / 'audio16k.wav'), 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(bytes(int(minutes_long * 60 * 32000)))
            with mock.patch.object(hearing, '_speech', return_value=Whole()), contextlib.redirect_stdout(io.StringIO()):
                return json.loads(hearing.hear_full(pdir).read_text())

    def test_second_hearing_keeps_what_it_heard_and_goes_on_later(self):
        from clipper import hearing
        self.free[:] = [3757, 500]                                           # the card is taken after 10 minutes
        got = self.hear(25)
        self.assertEqual((got['complete'], got['upto'], len(got['segments'])), (False, 600.0, 1))
        self.free[:], self.calls[:] = [3757], []
        got = self.hear(25, before=got)
        self.assertEqual((got['complete'], len(got['segments'])), (True, 3))
        self.assertEqual(self.calls, [600.0, 300.0])                         # the first 10 minutes not again
        self.free[:] = [500]
        self.assertEqual(self.hear(5), {'model': hearing.SECOND, 'segments': [], 'complete': False})

    def test_encoder_falls_back_per_clip(self):
        from clipper import edit
        tried = []
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(edit.with_encoder(edit.NVENC, lambda e: tried.append(e) or e is edit.X264))
        self.assertEqual(tried, [edit.NVENC, edit.X264])
        self.assertFalse(edit.with_encoder(edit.X264, lambda e: False))      # the processor failed: a real error
        with mock.patch.dict(self.card._ENCODER, {('auto', 'edit'): 'nvenc'}):
            self.assertIs(edit.clip_encoder({}), edit.NVENC)
            self.free[:] = [100]
            self.assertIs(edit.clip_encoder({}, self.said.append), edit.X264)

    def test_the_ways_back(self):
        from clipper import edit
        with mock.patch.dict(self.card._ENCODER, clear=True), mock.patch.object(self.card.subprocess, 'run') as run:
            self.assertEqual(edit.video_encoder({'device': 'cpu'}), (edit.X264, 'libx264'))
            self.assertEqual(edit.video_encoder({'encoder': 'x264'}), (edit.X264, 'libx264'))
            run.assert_not_called()
        self.assertFalse(self.card.allowed({'device': 'cpu'}))


class ReadsSideBySide(unittest.TestCase):
    """CK-008 phase 2: cut's looks at the picture run a few at once, only with room for them."""

    def test_reads_side_by_side_only_with_room(self):
        with mock.patch.object(cut, 'SCANS', 4), mock.patch.dict(os.environ):
            for free, live, want in ((8.0, '', 4), (2.5, '', 1), (None, '', 1), (8.0, '1', 1)):
                os.environ['CLIPKARO_LIVE'] = live
                with mock.patch.object(cut, 'free_memory_gb', return_value=free):
                    self.assertEqual(cut.scans_at_once(), want)
                    self.assertEqual(cut.side_by_side(lambda x: x * 2, [1, 2, 3]), [2, 4, 6])     # in order


class ClipsAtOnce(unittest.TestCase):
    """CK-008 phase 2: cut makes two clips at once, with the same files and the same lines as one at a time."""

    def setUp(self):
        from clipper import card, common
        self.card, self.common = card, common
        for p in (mock.patch.dict(os.environ), mock.patch.object(card, 'memory', lambda: (3757, 4096)),
                  mock.patch.dict(card._ENCODER, clear=True), mock.patch.dict(card._FAILED, clear=True),
                  mock.patch.object(card, '_works', return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop('CLIPKARO_LIVE', None)
        os.environ.pop('CLIPKARO_ENCODER', None)

    def test_one_rule_for_cut_and_edit(self):
        from clipper import edit
        with mock.patch.object(self.common.os, 'cpu_count', return_value=12):
            for free, want in ((8.0, 2), (3.9, 1), (None, 1)):       # None: it can't be read
                with mock.patch.object(self.common, 'free_memory_gb', return_value=free):
                    self.assertEqual(self.common.clips_at_once({}, 5), want)
                    self.assertEqual(edit.workers({}, 5, 'python'), want)
                    self.assertEqual((edit.workers({}, 5, 'remotion'), edit.workers({}, 1, 'python')), (1, 1))
                    self.assertEqual(edit.workers({'render_workers': 3}, 5, 'remotion'), 3)
        with mock.patch.object(self.common.os, 'cpu_count', return_value=2), \
                mock.patch.object(self.common, 'free_memory_gb', return_value=8.0):
            self.assertEqual(self.common.clips_at_once({}, 5), 1)

    def test_how_many_clips_cut_makes_at_once(self):
        clip = lambda pieces: {'ranges': [[0, 1]] * pieces}          # noqa: E731
        hd, short, long = (1920, 1080), [clip(1)] * 4, [clip(1), clip(11), clip(1), clip(10)]
        with mock.patch.object(self.common.os, 'cpu_count', return_value=12), \
                mock.patch.object(self.common, 'free_memory_gb', return_value=4.5):
            self.assertEqual(cut.cut_workers({}, short, hd, True), 2)
            self.assertEqual(cut.cut_workers({}, long, hd, True), 1)       # its two biggest need more: many pieces
            self.assertEqual(cut.cut_workers({}, short, (3840, 2160), True), 1)
            self.assertEqual(cut.cut_workers({}, short[:1], hd, True), 1)
            self.assertEqual(cut.cut_workers({'render_workers': 'auto'}, short, hd, False), 1)   # libx264: hardly faster
            self.assertEqual(cut.cut_workers({'render_workers': 2}, short, hd, False), 2)
            self.assertEqual(cut.cut_workers({'render_workers': 1}, short, hd, True), 1)         # the way back
            self.assertEqual(cut.cut_workers({'render_workers': 3}, long, hd, True), 3)
            self.assertEqual(cut.cut_workers({}, long, hd, False, 2), 2)   # --workers 2
            os.environ['CLIPKARO_LIVE'] = '1'
            self.assertEqual(cut.cut_workers({'render_workers': 3}, short, hd, True, 2), 1)

    def in_order(self, work, jobs, n):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            try:
                got = cut.in_order(work, jobs, n)
            except BaseException as e:
                got = e
        return got, said.getvalue().split('\n')[:-1]

    def test_lines_and_results_keep_the_order(self):
        first = threading.Event()

        def work(job, say):
            say(f'-> clip {job}')
            if job == 1:
                self.assertTrue(first.wait(10))                      # clip 2 is done before clip 1
            say(f'   ok {job}')
            if job == 2:
                first.set()
            return job * 10
        got = self.in_order(work, [1, 2, 3], 2)
        self.assertEqual(got, ([10, 20, 30], ['-> clip 1', '   ok 1', '-> clip 2', '   ok 2', '-> clip 3', '   ok 3']))
        self.assertEqual(self.in_order(lambda job, say: say(f'clip {job}'), [], 2), ([], []))

    def test_a_clip_that_fails_ends_it_like_one_at_a_time(self):
        def work(job, say):
            begun.append(job)
            say(f'-> clip {job}')
            if job == 2:
                failed.set()
                raise SystemExit('ERROR: clip 2')
            if job == 1 and n == 2:
                self.assertTrue(failed.wait(10))                     # clip 2 fails while clip 1 is still being made
            say(f'   ok {job}')
            return job
        answers = []
        for n in (1, 2):
            begun, failed = [], threading.Event()
            got, said = self.in_order(work, [1, 2, 3, 4], n)
            answers.append((str(got), said[:3], begun))
        self.assertEqual(answers[0], ('ERROR: clip 2', ['-> clip 1', '   ok 1', '-> clip 2'], [1, 2]))
        self.assertEqual(answers[1], answers[0])                     # the clip before it is whole, none begins after it

    def test_ctrl_c_ends_the_encodes(self):
        ended = threading.Event()
        encode = mock.Mock(kill=ended.set)

        def work(job, say):
            cut._ENCODES.add(encode)
            try:
                self.assertTrue(ended.wait(10))                      # only a kill ends it
            finally:
                cut._ENCODES.discard(encode)
        with mock.patch.object(cut, 'wait', side_effect=KeyboardInterrupt):
            got, _ = self.in_order(work, [1, 2, 3, 4], 2)
        self.assertIsInstance(got, KeyboardInterrupt)
        self.assertTrue(ended.is_set())
        self.assertFalse(cut._ENCODES)

    def cut_project(self, d, workers, broken=()):
        """`cut` on a made-up project of 4 clips with a made-up ffmpeg -> ({file: content}, lines, commands)."""
        pdir = Path(d) / 'made-up'
        (pdir / 'transcript').mkdir(parents=True)
        words = [w for k in range(4) for w in sentence('so this is one more point', 10.0 + 20 * k)]
        (pdir / 'transcript' / 'words.json').write_text(json.dumps(words), encoding='utf-8')
        (pdir / 'v.mp4').write_bytes(b'video')
        (pdir / 'project.json').write_text(json.dumps({'kind': 'local', 'video': str(pdir / 'v.mp4'), 'facecam': False}),
                                           encoding='utf-8')
        (pdir / 'clips.json').write_text(json.dumps({'clips': [
            {'id': k + 1, 'title': f'Point {k + 1}', 'ranges': [[10.0 + 20 * k, 12.2 + 20 * k]]} for k in range(4)]}),
            encoding='utf-8')
        cmds = []

        def ffmpeg(*args, **kw):
            args = [str(x) for x in args]
            cmds.append(args)
            name = Path(args[-1]).name
            bad = any(name.startswith(b) for b in broken)
            if not bad:
                time.sleep(0.05 if name.startswith('01') else 0.0)   # the first one is the slowest
                Path(args[-1]).write_bytes(name.encode())
            return mock.Mock(returncode=int(bad), stderr='made-up failure')
        said, info = io.StringIO(), {'width': 1920, 'height': 1080, 'fps': 30.0, 'duration': 100.0}
        with mock.patch.object(cut, 'ffmpeg', ffmpeg), mock.patch.object(cut, 'probe', return_value=info), \
                mock.patch.object(cut, 'with_edge_trims', lambda clip, *a: clip), contextlib.redirect_stdout(said), \
                mock.patch.object(cut.sys, 'argv', ['cut', str(pdir), '--horizontal', '--no-jump-cuts', '--workers', str(workers)]):
            try:
                cut.main()
                end = None
            except SystemExit as e:
                end = str(e)
        files = {f.name: f.read_bytes() for f in sorted((pdir / 'clips').iterdir())}
        lines = [x for x in said.getvalue().replace(str(Path(d)), '').splitlines() if ' at a time' not in x]
        return files, lines, sorted(cmds), end

    def test_two_at_once_make_the_same_files(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            a, b = self.cut_project(one, 1), self.cut_project(two, 2)
        self.assertEqual(len(a[0]), 8)                               # 4 clips, each with its .json
        self.assertEqual(a[:2], b[:2])
        self.assertEqual((len(a[2]), len(b[2]), a[3], b[3]), (4, 4, None, None))
        self.assertEqual([x for x in b[1] if x.startswith('-> clip')],
                         [f'-> clip {k}: "Point {k}"  ranges=[[{20 * k - 10.0}, {20 * k - 7.8}]]' for k in (1, 2, 3, 4)])

    def test_a_clip_ffmpeg_cannot_make(self):
        for workers in (1, 2):
            with tempfile.TemporaryDirectory() as d:
                files, lines, _, end = self.cut_project(d, workers, broken=('02',))
            self.assertIn('ERROR: ffmpeg could not make this clip:\nmade-up failure', end)
            self.assertEqual([f for f in files if f < '03'], ['01-point-1.json', '01-point-1.mp4'])      # no half file
            self.assertIn('   ok 01-point-1.mp4  2.6s, 1 shot(s), horizontal', lines)
            self.assertIn('again on the processor', lines[-1])


class WebcamBlur(unittest.TestCase):
    """CK-008 phase 2: the blurred background behind the webcam, made small ("fast") or at full size ("full")."""

    def test_full_is_the_filter_of_before_and_fast_is_made_small(self):
        from clipper import facecam
        from clipper.common import DEFAULT_SETTINGS
        with mock.patch.object(facecam, 'settings', return_value={'webcam_blur': 'full'}):
            self.assertEqual(facecam.background(770), 'scale=1080:770:force_original_aspect_ratio=increase,'
                             'crop=1080:770,boxblur=30:3,eq=brightness=-0.12')
        for cfg in ({}, {'webcam_blur': 'fast'}):
            with mock.patch.object(facecam, 'settings', return_value=cfg):
                got = facecam.background(770)
                self.assertIn('crop=270:192,boxblur=7:3,eq=brightness=-0.12,scale=1080:770:flags=bilinear', got)
                self.assertNotIn('boxblur=30', got)
        self.assertEqual(DEFAULT_SETTINGS['webcam_blur'], 'fast')


class CardVideo(unittest.TestCase):
    """CK-008 phase 2: one encoder choice for cut, compilations and edit, the cheaper blur behind the webcam, and
    the way back to the processor. A made-up card: no real one needed, no video made."""

    CAM = {'x': 1580, 'y': 378, 'w': 324, 'h': 324, 'shape': 'circle'}

    def setUp(self):
        from clipper import card
        self.card, self.said, self.cmds, self.free, self.broken = card, [], [], [3757], False
        for p in (mock.patch.object(card, 'memory', lambda: (self.free[0], 4096)),
                  mock.patch.object(card, 'CHIPS_OF_LINUX', Path('no-such-folder')), mock.patch.object(card.sys, 'platform', 'win32'),
                  mock.patch.dict(card._ENCODER, clear=True), mock.patch.dict(card._FAILED, clear=True),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop('CLIPKARO_LIVE', None)
        os.environ.pop('CLIPKARO_ENCODER', None)

    def run_ffmpeg(self, *args, **kw):
        """A made-up ffmpeg: notes the arguments; the card's encoder fails when self.broken."""
        args = [str(x) for x in args]
        self.cmds.append(args)
        ok = not (self.broken and 'h264_nvenc' in args)
        if ok and args[-1].endswith('.part.mp4'):
            Path(args[-1]).write_bytes(b'x')
        return mock.Mock(returncode=0 if ok else 1, stderr='' if ok else 'no capable devices found')

    def codec(self, cmd):
        return cmd[cmd.index('-c:v') + 1]

    def test_no_card_encoder_means_the_processor(self):
        with mock.patch.object(self.card.subprocess, 'run', return_value=mock.Mock(returncode=1)) as run:
            for want, tries in (('nvenc', 2), ('auto', 5)):          # full, then simple; auto: every make
                run.reset_mock()
                for step in ('cut', 'compile', 'edit') * 2:          # once a run and step
                    self.assertEqual(self.card.video_encoder({'encoder': want}, step),
                                     (self.card.ENCODERS['x264'][step], 'libx264'))
                self.assertEqual(run.call_count, 3 * tries)

    def test_every_step_has_its_own_quality(self):
        value = lambda args, key: args[args.index(key) + 1]          # noqa: E731
        with mock.patch.object(self.card.subprocess, 'run', return_value=mock.Mock(returncode=0)):
            got = {step: self.card.video_encoder({}, step)[0] for step in ('cut', 'compile', 'edit')}
        self.assertEqual([value(got[s], '-cq') for s in ('cut', 'compile', 'edit')],
                         [str(self.card.CUT_CQ), str(self.card.COMPILE_CQ), '23'])
        x = {s: self.card.ENCODERS['x264'][s] for s in got}
        self.assertEqual([(value(x[s], '-preset'), value(x[s], '-crf')) for s in ('cut', 'compile', 'edit')],
                         [('fast', '17'), ('veryfast', '15'), ('medium', '18')])

    def old_card(self, args, **kw):
        """A made-up older card: its encoder works, but not with these options (ffmpeg says "not supported")."""
        self.cmds.append(args)
        return mock.Mock(returncode=int(any(x in args for x in ('-temporal-aq', '-b_ref_mode')) or '3' in args))

    def test_an_older_card_gets_the_simpler_way(self):
        value = lambda args, key: args[args.index(key) + 1]          # noqa: E731
        with mock.patch.object(self.card.subprocess, 'run', self.old_card):
            for step in ('cut', 'compile', 'edit'):
                self.cmds = []
                args, name = self.card.video_encoder({}, step)
                self.assertEqual((args, name), (self.card.ENCODERS['nvenc simple'][step], 'h264_nvenc'))
                full = self.card.ENCODERS['nvenc'][step]
                for cmd, tried in zip(self.cmds, (full, args)):      # tested with the step's own arguments, a clip's size
                    self.assertEqual(cmd[cmd.index('-c:v'):-3], [*tried, '-pix_fmt', 'yuv420p'])
                    self.assertIn('s=1080x1920', value(cmd, '-i'))
                self.assertEqual(len(self.cmds), 2)
                self.assertIs(self.card.video_encoder({}, step)[0], args)
                self.assertEqual(len(self.cmds), 2)                  # one choice for the whole run
                self.assertTrue(self.card.on_card(args))
            self.assertEqual(self.card.video_encoder({'encoder': 'x264'}, 'cut')[1], 'libx264')

    def test_a_full_card_is_not_judged(self):
        with mock.patch.object(self.card.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
            self.free[:] = [100]
            self.assertIs(self.card.clip_encoder({}, self.said.append, 'cut'), self.card.ENCODERS['x264']['cut'])
            self.assertIn('card is full', self.said[-1])
            run.assert_not_called()                                  # no room for the test: nothing remembered
            self.free[:] = [3757]
            self.assertIs(self.card.clip_encoder({}, self.said.append, 'cut'), self.card.ENCODERS['nvenc']['cut'])

    def test_a_card_that_keeps_failing_is_left_alone_for_a_while(self):
        c, x264, now = self.card, self.card.ENCODERS['x264']['cut'], [1000.0]

        def clip(card_works=False, clip_works=True):
            tried = []
            ok = c.with_encoder(c.clip_encoder({}, self.said.append, 'cut'),
                                lambda e: tried.append(e) or clip_works and (card_works or e is x264), self.said.append, 'cut')
            self.assertEqual(ok, clip_works)
            return ['card' if c.on_card(e) else 'processor' for e in tried]
        with mock.patch.object(c, '_works', return_value=True), mock.patch.object(c.time, 'monotonic', lambda: now[0]):
            both = ['card', 'processor']
            self.assertEqual([clip(), clip(card_works=True), clip()], [both, ['card'], both])      # not twice in a row
            clip(clip_works=False)                                   # the processor can't make it either: the clip's fault
            self.assertNotIn('in a row', self.said[-1])
            self.assertEqual(clip(), both)
            self.assertIn('2 clips in a row', self.said[-1])
            self.assertEqual([clip(), clip()], [['processor']] * 2)  # no failed try on every clip
            now[0] += c.ENCODER_REST_S + 1
            self.assertEqual([clip(), clip()], [both, ['processor']])        # one more try, and it rests again
            now[0] += c.ENCODER_REST_S + 1
            self.assertEqual([clip(card_works=True), clip(), clip()], [['card'], both, both])      # it works again

    def build(self, cfg, blur):
        words = sentence('so this is the first point', 10.0)
        from clipper import facecam
        g = facecam.geometry(self.CAM, 1920, 1080, facecam.margins(), 'face_top')
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cut, 'ffmpeg', self.run_ffmpeg), \
                mock.patch.object(cut, 'settings', return_value=cfg), \
                mock.patch.object(facecam, 'settings', return_value={'webcam_blur': blur}):
            cut.build_clip(Path('v.mp4'), {'width': 1920, 'height': 1080, 'fps': 30.0, 'duration': 60.0},
                           {'ranges': [[10.0, words[-1]['e']]]}, words, Path(d) / '01-a.mp4',
                           fc={'cam': self.CAM, 'g': g, 'mask': 'mask.png'}, say=self.said.append)
        cmd = self.cmds[-1]
        return cmd[cmd.index('-filter_complex') + 1], cmd

    def test_x264_and_full_blur_are_the_line_of_before(self):
        graph, cmd = self.build({'encoder': 'x264'}, 'full')
        self.assertIn('[v0_b]scale=1080:770:force_original_aspect_ratio=increase,crop=1080:770,boxblur=30:3,'
                      'eq=brightness=-0.12,setsar=1[v0_bg];', graph)
        i = cmd.index('[outa]') + 1
        self.assertEqual(cmd[i:-1], ['-c:v', 'libx264', '-preset', 'fast', '-crf', '17', '-pix_fmt', 'yuv420p',
                                     '-r', '30', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
                                     '-movflags', '+faststart'])

    def test_cut_goes_to_the_processor_when_the_card_fails_or_is_full(self):
        with mock.patch.object(self.card, '_works', return_value=True):
            self.build({}, 'fast')
            self.assertEqual([self.codec(c) for c in self.cmds], ['h264_nvenc'])
            self.cmds, self.broken = [], True
            self.build({}, 'fast')
            self.assertEqual([self.codec(c) for c in self.cmds], ['h264_nvenc', 'libx264'])
            self.assertIn('again on the processor', self.said[-1])
            self.cmds, self.free[:] = [], [100]
            self.build({}, 'fast')
            self.assertEqual([self.codec(c) for c in self.cmds], ['libx264'])
        self.assertEqual(self.cmds[0][self.cmds[0].index('-crf') + 1], '17')

    def test_compilation_pieces(self):
        from clipper import compile as cp
        piece = lambda cfg: cp.encode_piece(['ffmpeg', '-i', 'v.mp4'], ['p001.mkv'], cfg, self.said.append)  # noqa: E731
        with mock.patch.object(cp.subprocess, 'run', lambda a, **kw: self.run_ffmpeg(*a)), \
                mock.patch.object(self.card, '_works', return_value=True):
            piece({'encoder': 'x264'})
            self.assertEqual(self.cmds, [['ffmpeg', '-i', 'v.mp4', '-c:v', 'libx264', '-preset', 'veryfast',
                                          '-crf', '15', 'p001.mkv']])
            self.cmds, self.broken = [], True
            self.card._ENCODER.clear()
            piece({})
            self.assertEqual([self.codec(c) for c in self.cmds], ['h264_nvenc', 'libx264'])
            self.cmds, self.free[:] = [], [100]
            piece({})
            self.assertEqual([self.codec(c) for c in self.cmds], ['libx264'])


class OtherMakes(unittest.TestCase):
    """CK-008 phase 3: the videos on a graphics card of any make. Made-up cards: no real one needed, no video made."""

    STEPS = ('cut', 'compile', 'edit')

    def setUp(self):
        from clipper import card
        self.card, self.said, self.tested, self.works = card, [], [], ()
        self.free, self.asked, self.took, self.clock = 3757, 0, {}, [0.0]
        for p in (mock.patch.object(card, 'memory', self.memory), mock.patch.object(card.subprocess, 'run', self.ffmpeg),
                  mock.patch.object(card.time, 'monotonic', lambda: self.clock[0]),
                  mock.patch.object(card, 'CHIPS_OF_LINUX', Path('no-such-folder')), mock.patch.object(card.sys, 'platform', 'win32'),
                  mock.patch.dict(card.ENCODERS), mock.patch.dict(card._ENCODER, clear=True),
                  mock.patch.dict(card._FAILED, clear=True), mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        for name in ('CLIPKARO_LIVE', 'CLIPKARO_ENCODER', 'CLIPKARO_ENCODER_TOLD'):
            os.environ.pop(name, None)

    def memory(self):
        self.asked += 1
        return self.free, 4096

    def ffmpeg(self, cmd, **kw):
        """A made-up ffmpeg: only the encoders in self.works work, and self.took[encoder] says how many seconds each of
        its tests takes."""
        codec = self.card.codec_of(cmd)
        self.tested.append(cmd)
        times = self.took.get(codec) or [0.5]
        self.clock[0] += times.pop(0) if len(times) > 1 else times[0]
        return mock.Mock(returncode=int(codec not in self.works))

    def codecs(self):
        return [self.card.codec_of(c) for c in self.tested]

    def test_the_first_make_that_works_is_used(self):
        c = self.card
        self.works = ('h264_amf',)
        for step in self.STEPS:
            self.assertEqual(c.video_encoder({}, step), (c.ENCODERS['amf'][step], 'h264_amf'))
        self.assertEqual(self.codecs(), ['h264_nvenc', 'h264_nvenc', 'h264_amf'] * 3)
        c._ENCODER.clear()
        self.tested, self.works = [], ('h264_nvenc', 'h264_amf', 'h264_qsv')
        self.assertEqual(c.video_encoder({}, 'cut')[1], 'h264_nvenc')            # NVIDIA stays first, nothing else is tried
        self.assertEqual(self.codecs(), ['h264_nvenc'])
        for name in ('amf', 'qsv', 'videotoolbox', 'nvenc', 'x264'):             # named in settings.json: that one, or none
            got = c.video_encoder({'encoder': name}, 'cut')[1]
            self.assertEqual(got, {'videotoolbox': 'libx264', 'x264': 'libx264'}.get(name, f'h264_{name}'))
        self.assertEqual(self.codecs()[1:], ['h264_amf', 'h264_qsv', 'h264_nvenc'])
        c._ENCODER.clear()
        self.tested, self.works = [], ('h264_videotoolbox',)
        with mock.patch.object(c.sys, 'platform', 'darwin'):                     # a Mac: Apple's, and nothing else is tried
            self.assertEqual(c.video_encoder({}, 'cut'), (c.ENCODERS['videotoolbox']['cut'], 'h264_videotoolbox'))
            self.assertEqual(c.video_encoder({'encoder': 'amf'}, 'cut')[1], 'libx264')
        self.assertEqual(self.codecs(), ['h264_videotoolbox'])

    def test_nvidia_is_asked_letter_for_letter_as_before(self):
        self.works = ('h264_nvenc',)
        for step, cq in (('cut', '21'), ('compile', '21'), ('edit', '23')):
            want = ['-c:v', 'h264_nvenc', '-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', cq, '-b:v', '0',
                    '-spatial-aq', '1', '-temporal-aq', '1', '-bf', '3', '-b_ref_mode', 'middle']
            self.assertEqual(self.card.video_encoder({}, step)[0], want)
            self.assertEqual(self.tested[-1], ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=1080x1920:r=30:d=0.3',
                                               *want, '-pix_fmt', 'yuv420p', '-f', 'null', '-'])

    def test_a_simpler_way_for_chips_that_refuse_the_first(self):
        c, real = self.card, self.ffmpeg
        for name, refused, system in (('qsv', '-global_quality', 'win32'), ('videotoolbox', '-q:v', 'darwin')):     # an Intel Mac
            self.works = (f'h264_{name}',)
            with mock.patch.object(c.sys, 'platform', system), mock.patch.object(
                    c.subprocess, 'run', lambda cmd, **kw: mock.Mock(returncode=1) if refused in cmd else real(cmd)):
                for step in self.STEPS:
                    self.assertEqual(c.video_encoder({'encoder': name}, step)[0], c.ENCODERS[f'{name} simple'][step])

    def test_only_nvidias_encoder_is_judged_by_nvidias_memory(self):
        c, x264 = self.card, self.card.ENCODERS['x264']['cut']
        self.works, self.free = ('h264_nvenc', 'h264_amf'), 100
        self.assertIs(c.clip_encoder({}, self.said.append, 'cut'), x264)         # full: the processor, not the next card
        self.assertEqual((self.said, self.codecs()), (['   (the graphics card is full: this clip is encoded on the processor)'], []))
        self.asked = 0
        self.assertIs(c.clip_encoder({'encoder': 'amf'}, self.said.append, 'cut'), c.ENCODERS['amf']['cut'])
        self.assertEqual((self.asked, len(self.said)), (0, 1))                   # nobody looked at the NVIDIA card

    def test_only_the_encoder_that_failed_rests(self):
        c, x264, now = self.card, self.card.ENCODERS['x264']['cut'], self.clock
        self.works = ('h264_nvenc', 'h264_amf')

        def clip(cfg, card_works):
            tried = []
            self.assertTrue(c.with_encoder(c.clip_encoder(cfg, self.said.append, 'cut'),
                                           lambda e: tried.append(c.codec_of(e)) or card_works or e is x264, self.said.append, 'cut'))
            return tried
        clip({}, False)
        clip({}, False)
        self.assertEqual(clip({}, False), ['libx264'])                           # it rests: the processor, no other card
        self.assertEqual(clip({'encoder': 'amf'}, False), ['h264_amf', 'libx264'])
        self.assertEqual(clip({'encoder': 'amf'}, True), ['h264_amf'])           # ... which says nothing about NVIDIA's
        self.assertEqual(clip({}, True), ['libx264'])
        now[0] += c.ENCODER_REST_S + 1
        self.assertEqual(clip({}, True), ['h264_nvenc'])

    def test_no_card_at_all_when_the_card_is_switched_off(self):
        self.works = ('h264_nvenc', 'h264_amf', 'h264_qsv', 'h264_videotoolbox', 'h264_vaapi')
        for step in self.STEPS:
            self.assertEqual(self.card.video_encoder({'device': 'cpu'}, step)[1], 'libx264')
        self.assertEqual((self.tested, self.asked), ([], 0))
        self.assertEqual(self.card.video_encoder({'device': 'cpu', 'encoder': 'amf'})[1], 'h264_amf')      # named outright

    def test_a_name_nobody_knows_is_said_once_and_means_auto(self):
        self.works = ('h264_amf',)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            for step in self.STEPS * 2:
                self.assertEqual(self.card.video_encoder({'encoder': 'Radeon'}, step)[1], 'h264_amf')
            self.assertEqual(self.card.video_encoder({'encoder': None})[1], 'h264_amf')
            self.assertEqual(self.card.video_encoder({'encoder': ' AMF '})[1], 'h264_amf')
        self.assertEqual(len(said.getvalue().splitlines()), 1)
        self.assertIn('"radeon" is not a name ClipKaro knows (auto, x264, nvenc, amf, videotoolbox, qsv, vaapi)', said.getvalue())

    def test_a_chip_slower_than_the_processor_is_left_out_of_auto(self):
        c = self.card
        self.works, self.took = ('h264_amf',), {'h264_amf': [4.0]}
        self.assertEqual(c.video_encoder({}, 'cut')[1], 'libx264')
        self.assertEqual(c.video_encoder({'encoder': 'amf'}, 'cut')[1], 'h264_amf')          # named: it is used all the same
        c._ENCODER.clear()
        self.took = {'h264_amf': [4.0, 0.6]}                                     # it slept: only its start was slow
        self.assertEqual(c.video_encoder({}, 'cut')[1], 'h264_amf')
        c._ENCODER.clear()
        self.works, self.took = ('h264_nvenc',), {'h264_nvenc': [4.0]}           # NVIDIA: as before, never timed
        self.assertEqual(c.video_encoder({}, 'cut')[1], 'h264_nvenc')

    def test_linux_tries_every_chip_and_sends_the_pictures_to_it(self):
        c, real = self.card, self.ffmpeg
        self.works = ('h264_vaapi',)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(c, 'CHIPS_OF_LINUX', Path(d)):
            for name in ('renderD129', 'renderD128', 'card1'):
                (Path(d) / name).write_text('')
            with mock.patch.object(c.subprocess, 'run',
                                   lambda cmd, **kw: mock.Mock(returncode=1) if 'renderD128' in ' '.join(cmd) else real(cmd)):
                got, name = c.video_encoder({}, 'cut')
        self.assertEqual((name, got[0], got[1].endswith('/renderD129')), ('h264_vaapi', '-vaapi_device', True))
        test = self.tested[-1]
        self.assertEqual(test[test.index('-vf') + 1], 'format=nv12,hwupload')
        self.assertNotIn('-pix_fmt', test)
        self.assertEqual(c.told(got), 'the graphics card (AMD or Intel)')

    def test_the_finished_command_for_linux(self):
        c = self.card
        enc = c._vaapi(17, '/dev/dri/renderD128')
        got = c.line(['ffmpeg', '-i', 'a.mp4', '-filter_complex', '[0:v]null[v];[0:a]anull[a]', '-map', '[v]', '-map', '[a]',
                      *enc, '-pix_fmt', 'yuv420p', '-r', '30', Path('b.mp4')])
        self.assertEqual(got, ['ffmpeg', '-i', 'a.mp4', '-filter_complex',
                               '[0:v]null[v];[0:a]anull[a];[v]format=nv12,hwupload[chip]', '-map', '[chip]', '-map', '[a]',
                               *enc, '-r', '30', 'b.mp4'])
        got = c.line(['ffmpeg', '-pix_fmt', 'bgr24', '-i', '-', '-vf', 'ass=x.ass', '-map', '0:v', *enc, '-pix_fmt', 'yuv420p', 'b.mp4'])
        self.assertEqual(got, ['ffmpeg', '-pix_fmt', 'bgr24', '-i', '-', '-vf', 'ass=x.ass,format=nv12,hwupload', '-map', '0:v',
                               *enc, 'b.mp4'])
        for key in ('x264', 'nvenc', 'nvenc simple', 'amf', 'qsv', 'videotoolbox'):          # every other: untouched
            cmd = ['ffmpeg', '-i', 'a.mp4', '-vf', 'null', *c.ENCODERS[key]['cut'], '-pix_fmt', 'yuv420p', 'b.mp4']
            self.assertIs(c.line(cmd), cmd)

    def test_every_step_that_makes_video_uses_it(self):
        """cut, compile, edit and the wide copies: no ffmpeg line with an encoder goes past card.line."""
        folder = Path(self.card.__file__).parent
        for name, encodes in (('cut', 1), ('compile', 1), ('edit', 2), ('landscape', 1)):
            self.assertEqual((folder / f'{name}.py').read_text(encoding='utf-8').count('card.line(['), encodes, name)

    def test_two_at_once_only_where_it_was_measured(self):
        c = self.card
        self.assertEqual({k: c.two_help(v['cut']) for k, v in c.ENCODERS.items()},
                         {k: k in ('nvenc', 'nvenc simple', 'amf') for k in c.ENCODERS})

    def test_the_names_of_the_chips(self):
        c, answers = self.card, {
            'win': 'AMD Radeon(TM) Graphics\r\nNVIDIA Made-up 1\r\n',
            'mac': 'Graphics/Displays:\n\n    Apple M9:\n\n      Chipset Model: Apple M9\n      Type: GPU\n',
            'linux': '00:00.0 Host bridge: Some Bridge\n01:00.0 VGA compatible controller: NVIDIA Made-up 1 (rev a1)\n'
                     '05:00.0 Display controller: AMD Made-up 2\n05:00.1 Audio device: AMD sound\n'}
        want = {'win': ['AMD Radeon(TM) Graphics', 'NVIDIA Made-up 1'], 'mac': ['Apple M9'],
                'linux': ['NVIDIA Made-up 1 (rev a1)', 'AMD Made-up 2']}
        for system, text in answers.items():
            with mock.patch.object(c.os, 'name', 'nt' if system == 'win' else 'posix'), \
                    mock.patch.object(c.sys, 'platform', 'darwin' if system == 'mac' else 'linux'), \
                    mock.patch.object(c.subprocess, 'run', return_value=mock.Mock(stdout=text.replace('\r', ''))):
                self.assertEqual(c.chips(), want[system])
        with mock.patch.object(c.subprocess, 'run', side_effect=OSError('no such program')):
            self.assertEqual(c.chips(), [])

    def test_the_text_a_user_can_send(self):
        c = self.card
        self.works, self.free = ('h264_amf',), None
        cfg = {'encoder': 'auto'}

        def run(cmd, **kw):
            return mock.Mock(stdout='ffmpeg version 9.9-made-up Copyright') if '-version' in cmd else self.ffmpeg(cmd)
        with mock.patch.object(c.subprocess, 'run', run), mock.patch.object(c, 'settings', lambda: cfg), \
                mock.patch.object(c, 'chips', return_value=['AMD Made-up 2']):
            text = '\n'.join(c.report(words=False))
            self.assertEqual(c.video_line(), 'your videos are made on the graphics card (AMD)')
            for part in ('graphics chips in this computer: AMD Made-up 2', 'the words, careful listening: on the processor',
                         'making the videos (cut, compilations, edit): on the graphics card (AMD) ("encoder": "auto")',
                         'NVIDIA no, AMD works (2 s of video in 0.5 s), Intel no', 'ffmpeg 9.9-made-up'):
                self.assertIn(part, text)
            self.assertNotIn(str(Path.home()), text)
            self.works, cfg['encoder'] = (), 'x264'
            with mock.patch.object(c, 'chips', return_value=[]):
                text = '\n'.join(c.report(words=False))
            self.assertIn('their names could not be read', text)
            self.assertIn('on the processor ("encoder": "x264")', text)
            self.assertIn('no card here has a video encoder', c.video_line())
            cfg.update(encoder='auto', device='cpu')
            self.assertIn('switched off in settings.json', '\n'.join(c.report(words=True)))
        with mock.patch.object(c.subprocess, 'run', side_effect=OSError('no ffmpeg')):       # nothing is found, nothing breaks
            c._ENCODER.clear()
            self.assertEqual(c.video_encoder({})[1], 'libx264')


class EagleEye(unittest.TestCase):
    """CK-005 (v3.4): moments the picture shows and the words don't: quiet action, silent webcam reactions."""

    STREAM = {'title': 'GTA 6 live', 'video_kind': {'live': True, 'gaming': True}}
    PODCAST = {'title': 'My podcast with a friend', 'video_kind': {}}

    def test_when_it_runs(self):
        from clipper import eagleeye, watch
        st, pod = self.STREAM, self.PODCAST
        on = lambda p, cfg=None: eagleeye.mode(p, cfg or {})[0]                    # noqa: E731
        self.assertTrue(on(st))                                                    # gameplay/stream, standard
        self.assertTrue(on(dict(st, wish={'deep': True})))                         # deep (advanced)
        self.assertFalse(on(dict(st, wish={'mode': 'quick'})))                     # basic: only when named
        self.assertTrue(on(dict(st, wish={'mode': 'quick', 'eagle_eye': True})))
        self.assertFalse(on(pod))                                                  # other videos: only when named
        self.assertTrue(on(dict(pod, wish={'eagle_eye': True})))
        self.assertTrue(on(dict(pod, wish={'mode': 'quick', 'eagle_eye': True})))
        self.assertTrue(watch.wanted(dict(pod, wish={'eagle_eye': True}), {})[0])  # ... which then gets frame sheets
        self.assertFalse(watch.wanted(pod, {})[0])
        self.assertFalse(on(dict(st, wish={'eagle_eye': False})))                  # "no eagle eye"
        self.assertFalse(on(st, {'eagle_eye': 'off'}))
        self.assertTrue(on(dict(st, wish={'eagle_eye': True}), {'eagle_eye': 'off'}))   # the message beats the setting
        self.assertTrue(on(pod, {'eagle_eye': 'on'}))
        self.assertFalse(on(st, {'watch_gameplay': False}))                       # no frame sheets: nothing to add to
        with mock.patch.dict(os.environ, {'CLIPKARO_LIVE': '1'}):                  # never in live clipping
            self.assertFalse(on(dict(st, wish={'eagle_eye': True})))
            self.assertFalse(watch.wanted(dict(pod, wish={'eagle_eye': True}), {})[0])

    def test_the_webcam_is_measured_apart_from_the_game(self):
        import numpy as np
        from clipper import eagleeye
        cam = {'x': 1500, 'y': 400, 'w': 320, 'h': 320}
        keep, inner = eagleeye._masks(cam, 1920, 1080)
        f = np.full((3, eagleeye.H, eagleeye.W), 100, np.uint8)
        f[2][inner] = 200                                                          # only the webcam changes
        game, camc, bright = eagleeye.measure(f, keep, inner)
        self.assertTrue(np.isnan(game[0]))
        self.assertAlmostEqual(float(game[1]), 0.0)
        self.assertAlmostEqual(float(game[2]), 0.0)
        self.assertAlmostEqual(float(camc[2]), 100.0)
        self.assertAlmostEqual(float(bright[0]), 100.0)

    def _project(self, d, breaks=(), minutes=20):
        import numpy as np
        p = Path(d)
        (p / 'transcript').mkdir()
        (p / 'frames').mkdir()
        n = minutes * 60
        proj = dict(self.STREAM, breaks=[{'n': i + 1, 'start': a, 'end': b, 'where': 'middle'}
                                         for i, (a, b) in enumerate(breaks)])
        (p / 'project.json').write_text(json.dumps(proj))
        talk = [[float(t), float(t + 4), 0, 1.0] for t in range(0, n, 6) if not (480 <= t < 540 or 690 <= t < 790)]
        (p / 'transcript' / 'voices.json').write_text(json.dumps({'v': 1, 'main': 0, 'lines': talk}))
        np.save(p / 'frames' / 'loud.npy', np.zeros(n, np.float32))
        rng = np.random.default_rng(7)
        steps = n * eagleeye_fps()
        game = (10 + rng.normal(0, 1.0, steps)).astype(np.float32)
        cam = (1.0 + rng.normal(0, 0.1, steps)).astype(np.float32)
        game[700 * 4:760 * 4] *= 2.6                                               # a quiet chase: 60 s of action
        cam[500 * 4:503 * 4] = 25.0                                                # a silent jolt on the webcam
        bright = np.full(steps, 90, np.float32)
        return p, proj, {'game': game, 'cam': cam, 'bright': bright}

    def test_a_quiet_chase_and_a_silent_jolt_are_found(self):
        from clipper import eagleeye
        with tempfile.TemporaryDirectory() as d:
            p, proj, arr = self._project(d)
            sig = eagleeye.signals(p, proj, arr)
            ms = eagleeye.moments(p, proj, [], sig)
            self.assertLessEqual(len(ms), max(4, round(20 / eagleeye.MIN_PER_MOMENT)))   # the cap holds
            cams = [m for m in ms if m['where'] == 'webcam']
            games = [m for m in ms if m['where'] == 'game']
            self.assertTrue(any(495 <= m['at'] <= 510 for m in cams), ms)
            self.assertTrue(any(695 <= m['at'] <= 765 for m in games), ms)
            self.assertTrue(all(m['by'] == 'eagle' and m['why'].startswith('Eagle Eye: ') for m in ms))
            # a spot the readers already named covers the chase: no second look there
            ms2 = eagleeye.moments(p, proj, [{'at': 730.0}], sig)
            self.assertFalse(any(abs(m['at'] - 730) < eagleeye.APART_S for m in ms2))

    def test_nothing_inside_a_break_screen(self):
        from clipper import eagleeye
        with tempfile.TemporaryDirectory() as d:
            p, proj, arr = self._project(d, breaks=[(690.0, 780.0), (490.0, 515.0)])
            ms = eagleeye.moments(p, proj, [], eagleeye.signals(p, proj, arr))
            self.assertFalse([m for m in ms if 490 <= m['at'] < 515 or 690 <= m['at'] < 780], ms)

    def _marked(self, d, bursts, spots=(), breaks=(), cfg=None):
        """(today's moments, the moments with these gunfire / explosion / crash marks in cues.json)."""
        from clipper import eagleeye
        p, proj, arr = self._project(d, breaks=breaks)
        sig = eagleeye.signals(p, proj, arr)
        before = eagleeye.moments(p, proj, spots, sig, {})
        (p / 'transcript' / 'cues.json').write_text(json.dumps({'v': 1, 'bursts': bursts}))
        return before, eagleeye.moments(p, proj, spots, sig, cfg or {})

    def _free(self, moments, n, a=30, b=1170):
        """n seconds far (45 s and more) from every moment and from each other."""
        out = []
        for t in range(a, b):
            if len(out) < n and all(abs(t - x) >= 45 for x in [m['at'] for m in moments] + out):
                out.append(t)
        return out

    def test_a_long_fight_without_a_jump_is_found_by_its_gunfire(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as d2:
            t = self._free(self._marked(d, [])[0], 1)[0]
            before, after = self._marked(d2, [[t + 0.4, t + 6.0, 'gunfire', 0.8]])
            new = [m for m in after if m not in before]
            self.assertEqual([m for m in after if m in before], before)            # nothing of today's list is lost
            self.assertEqual([(m['at'], m['where'], m['by']) for m in new], [(t + 3.0, 'game', 'eagle')])
            self.assertTrue(new[0]['why'].startswith('Eagle Eye: gunfire in the sound at '), new)
            self.assertEqual(after, sorted(after, key=lambda m: m['at']))

    def test_marks_keep_away_from_breaks_reader_spots_and_each_other(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as d2:
            a, b, c = self._free(self._marked(d, [])[0], 3)
            before, after = self._marked(d2, [[a, a + 2, 'explosion', 0.9], [b, b + 2, 'crash', 0.9],
                                              [c, c + 2, 'gunfire', 0.6], [c + 8, c + 9, 'gunfire', 0.9]],
                                         spots=[{'at': float(a + 5)}], breaks=[(b - 5.0, b + 10.0)])
            new = [m['at'] for m in after if m not in before]
            self.assertFalse([t for t in new if abs(t - a) < 20 or abs(t - b) < 15], new)
            self.assertEqual([t for t in new if abs(t - c) < 20], [c + 11.0])      # the surer of two close marks

    def test_marks_have_a_limit_and_a_way_back(self):
        from clipper import common, eagleeye
        many = [[float(t), t + 1.0, 'gunfire', 0.5] for t in range(5, 1195, 10)]
        with tempfile.TemporaryDirectory() as d:
            before, after = self._marked(d, many)
            cap = max(4, round(20 / eagleeye.MIN_PER_MOMENT))
            self.assertEqual([m for m in after if m in before], before)
            self.assertTrue(0 < len(after) - len(before) <= cap // eagleeye.MARK_SHARE)
        with tempfile.TemporaryDirectory() as d:
            before, after = self._marked(d, many, cfg={'eagle_eye_marks': False})
            self.assertEqual(after, before)
        with tempfile.TemporaryDirectory() as d:
            before, after = self._marked(d, [])
            self.assertEqual(after, before)
        self.assertIs(common.DEFAULT_SETTINGS['eagle_eye_marks'], True)

    def test_a_video_without_a_webcam_gets_only_game_moments(self):
        import numpy as np
        from clipper import eagleeye
        with tempfile.TemporaryDirectory() as d:
            p, proj, arr = self._project(d)
            arr['cam'] = np.full(len(arr['cam']), np.nan, np.float32)
            ms = eagleeye.moments(p, proj, [], eagleeye.signals(p, proj, arr))
            self.assertTrue(ms)
            self.assertEqual({m['where'] for m in ms}, {'game'})

    def test_few_words_and_the_critic_frames_line(self):
        import numpy as np
        from clipper import critic, eagleeye
        talk = np.zeros(100, np.float32)
        talk[10:14] = 1                                                            # 4 s of talk in a 20 s clip
        talk[40:56] = 1                                                            # 16 s of talk in a 20 s clip
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(eagleeye.few_words(Path(d), [[0, 20]], talk))
            self.assertFalse(eagleeye.few_words(Path(d), [[38, 58]], talk))
        tr = mock.Mock(lines_in=lambda a, b: [], silent=[], words=[], after=lambda t: '')
        with mock.patch.object(critic, 'boundary_warnings', return_value=[]):
            block = critic.clip_block(tr, None, 'K7', [[0.0, 20.0]], 'output/x/critic/frames/f-1.jpg')
            self.assertIn('FRAMES (few words in this clip', block)
            self.assertNotIn('FRAMES', critic.clip_block(tr, None, 'K7', [[0.0, 20.0]]))

    def test_critic_strips_are_kept_for_a_second_round_and_old_ones_go(self):
        import numpy as np
        from clipper import eagleeye
        talk = np.zeros(200, np.float32)
        talk[60:80] = 1                                                            # the second idea is all talk
        made = []

        def fake_strip(pdir, project, ranges, f, video):
            made.append(ranges)
            f.write_bytes(b'jpg')
            return True
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d) / 'output' / 'p'
            cdir = pdir / 'critic'
            (cdir / 'frames').mkdir(parents=True)
            (cdir / 'frames' / 'f-oldround.jpg').write_bytes(b'jpg')                # an earlier round's strip
            ideas = [{'ranges': [[0.0, 20.0]]}, {'ranges': [[60.0, 80.0]]}, {'ranges': [[100.0, 115.0]]}]
            with mock.patch.object(eagleeye, 'mode', return_value=(True, '')), \
                    mock.patch.object(eagleeye, 'talk_seconds', return_value=talk), \
                    mock.patch.object(eagleeye, 'strip', side_effect=fake_strip), \
                    mock.patch('clipper.watch._video', return_value=Path(d) / 'v.mp4'):
                out = eagleeye.strips_for(pdir, {}, ideas, cdir)
                self.assertEqual(sorted(out), [0, 2])                                # the talky idea gets none
                self.assertFalse((cdir / 'frames' / 'f-oldround.jpg').exists())
                self.assertEqual(len(made), 2)
                self.assertEqual(eagleeye.strips_for(pdir, {}, ideas, cdir), out)   # a second round reuses them
                self.assertEqual(len(made), 2)

    def test_packets_list_the_game_over_screen_among_the_words(self):
        from clipper import watch
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'transcript').mkdir()
            (p / 'transcript' / 'words.json').write_text(json.dumps(
                [{'w': 'bach', 's': 2560.0, 'e': 2560.4}, {'w': 'ke', 's': 2560.4, 'e': 2560.6}]))
            (p / 'transcript' / 'sentences.json').write_text(json.dumps([{'s': 2560.0, 'e': 2560.6, 'i0': 0, 'i1': 1}]))
            self.assertEqual(watch.transcript_near(p, 2550, 2590), ['  [2560.0-2560.6] bach ke'])   # no file: as before
            (p / 'transcript' / 'gameover.json').write_text(json.dumps(
                {'v': 1, 'screens': [[2573.51, 2578.01, 'WASTED', ''], [3165.2, 3169.7, 'WASTED', '']]}))
            self.assertEqual(watch.transcript_near(p, 2550, 2590),
                             ['  [2560.0-2560.6] bach ke', '  [2573.5-2578.0] [on screen: WASTED]'])
            self.assertEqual(watch.transcript_near(p, 3100, 3120), ['  (nobody talks)'])

    def test_the_message_word_is_recorded_and_eagle_events_are_marked(self):
        import argparse
        from clipper import parts, watch
        a = argparse.Namespace(any_count=False, no_limit=False, clips=None, at_least=None, at_most=None, deep=None,
                               mode=None, eagle_eye='yes')
        self.assertTrue(parts.update_wish({}, a)['eagle_eye'])
        self.assertFalse(parts.update_wish({}, argparse.Namespace(**dict(vars(a), eagle_eye='no')))['eagle_eye'])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'frames').mkdir()
            (p / 'frames' / 'spots.json').write_text(json.dumps(
                [{'at': 100.0, 'where': 'game', 'why': 'reader'}, {'at': 3499.0, 'where': 'webcam', 'why': 'x', 'by': 'eagle'}]))
            (p / 'frames' / 'zoom-batch-01.json').write_text(json.dumps(
                [{'spot': 1, 'verdict': 'clip', 'event_at': 95.0, 'end': 120.0, 'where': 'game', 'title': 'a', 'why': 'b'}]))
            (p / 'frames' / 'eagle-batch-01.json').write_text(json.dumps(
                [{'spot': 2, 'verdict': 'clip', 'event_at': 3496.0, 'end': 3510.0, 'where': 'webcam', 'title': 'c',
                  'why': 'reaction on webcam'}]))
            ev = watch.collect(p)
            self.assertEqual([e.get('by') for e in ev], [None, 'eagle'])


def eagleeye_fps():
    from clipper import eagleeye
    return eagleeye.FPS


class FaceOnTop(unittest.TestCase):
    """CK-009: the webcam on top and the game below is the default; "game_top" is the picture of before."""
    CAMS = {'round': {'x': 1580, 'y': 378, 'w': 324, 'h': 324, 'shape': 'circle'},
            'wide': {'x': 1458, 'y': 410, 'w': 462, 'h': 260, 'shape': 'rect'},        # 16:9
            'four_three': {'x': 40, 'y': 700, 'w': 400, 'h': 300, 'shape': 'rect'}}
    # the filter text the code before CK-009 (5c82b47) really produced for these cams: round, 16:9, two framings
    BEFORE_HEAD = ('[0:v]split=3[v0_g][v0_b][v0_c];[v0_g]crop=1014:1080:{gx}:0,scale=1080:1150:flags=lanczos,'
                   'setsar=1[v0_top];[v0_b]scale=1080:770:force_original_aspect_ratio=increase,crop=1080:770,'
                   'boxblur=30:3,eq=brightness=-0.12,setsar=1[v0_bg];')
    BEFORE_TAIL = '[v0_top][v0_bot]vstack=inputs=2,setsar=1,fps=30,format=yuv420p[v0]'
    SEGMENTS = [(0, 4, {'x': 1500, 'y': 420, 'w': 320, 'h': 180}), (4, 9, {'x': 1460, 'y': 412, 'w': 400, 'h': 224})]

    def chains(self, order):
        from clipper import facecam
        m = facecam.margins()
        out = {}
        for name, cam, kw in (('round', self.CAMS['round'], {'mask_label': 'mask0'}), ('wide', self.CAMS['wide'], {}),
                              ('seg', self.CAMS['wide'], {'segments': self.SEGMENTS})):
            g = facecam.geometry(cam, 1920, 1080, m, order)
            out[name] = facecam.filter_chain('0:v', 'v0', cam, g, 1920, 1080, 30, blur='full', **kw)    # as before CK-008
        return out

    def test_game_top_is_the_filter_of_before_letter_for_letter(self):
        got = self.chains('game_top')
        self.assertEqual(got['round'], self.BEFORE_HEAD.format(gx=452) +
                         '[v0_c]crop=324:324:1580:378,scale=690:690:flags=lanczos,format=rgba[v0_cam0];'
                         '[v0_cam0][mask0]alphamerge[v0_cam];[v0_bg][v0_cam]overlay=195:50:shortest=1[v0_bot];'
                         + self.BEFORE_TAIL)
        self.assertEqual(got['wide'], self.BEFORE_HEAD.format(gx=444) +
                         '[v0_c]crop=462:260:1458:410,scale=980:550:flags=lanczos,setsar=1[v0_cam];'
                         '[v0_bg][v0_cam]overlay=50:120:shortest=1[v0_bot];' + self.BEFORE_TAIL)
        self.assertEqual(got['seg'], '[0:v]setpts=PTS-STARTPTS,' + self.BEFORE_HEAD.format(gx=444)[len('[0:v]'):] +
                         '[v0_c]split=2[v0_c0][v0_c1];[v0_c0]trim=end=4.0000,setpts=PTS-STARTPTS,crop=320:180:1500:420,'
                         'scale=980:550:flags=lanczos,setsar=1[v0_s0];[v0_c1]trim=start=4.0000,setpts=PTS-STARTPTS,'
                         'crop=400:224:1460:412,scale=980:550:flags=lanczos,setsar=1[v0_s1];'
                         '[v0_s0][v0_s1]concat=n=2:v=1:a=0[v0_cam];[v0_bg][v0_cam]overlay=50:120:shortest=1[v0_bot];'
                         + self.BEFORE_TAIL)

    def test_face_top_stacks_the_cam_first(self):
        for text in self.chains('face_top').values():
            self.assertIn('[v0_bot][v0_top]vstack', text)

    def test_both_orders_for_every_webcam_shape(self):
        from clipper import facecam
        for name, cam in self.CAMS.items():
            for order in facecam.ORDERS:
                g = facecam.geometry(cam, 1920, 1080, facecam.margins(), order)
                cam_top = 0 if order == 'face_top' else facecam.TOP_H      # the panel's y in the clip
                y0 = cam_top + g['cam_y']
                seam = g['bot_h'] if order == 'face_top' else facecam.TOP_H
                with self.subTest(cam=name, order=order):
                    self.assertGreaterEqual(g['cam_x'], 0)
                    self.assertLessEqual(g['cam_x'] + g['cam_w'], 1080)
                    self.assertGreaterEqual(g['cam_y'], 0)
                    self.assertLessEqual(g['cam_y'] + g['cam_h'], g['bot_h'])
                    self.assertEqual(g['order'], order)
                    self.assertEqual(g['caption_y'], seam - 10 if order == 'face_top' else seam + 10)
                    # the caption line's middle is outside the cam's picture, 50 px from the seam
                    if order == 'face_top':
                        self.assertEqual(seam - (y0 + g['cam_h']), 50)
                        self.assertLess(y0 + g['cam_h'], g['caption_y'])
                    else:
                        self.assertGreaterEqual(y0 - seam, 50)
                        self.assertGreater(y0, g['caption_y'])
        wide = facecam.geometry(self.CAMS['wide'], 1920, 1080, order='face_top')
        self.assertEqual((wide['cam_w'], wide['cam_h'], wide['cam_y']), (980, 550, 170))     # near the seam
        rnd = facecam.geometry(self.CAMS['round'], 1920, 1080, order='face_top')
        self.assertEqual((rnd['cam_w'], rnd['cam_h'], rnd['cam_y']), (690, 690, 30))

    def test_the_order_message_then_video_then_setting(self):
        from clipper.common import DEFAULT_SETTINGS, save_json
        self.assertEqual(DEFAULT_SETTINGS['facecam_order'], 'face_top')
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            with mock.patch.object(cut, 'settings', return_value={'facecam_order': 'face_top'}):
                self.assertEqual(cut.facecam_order(pdir, {})[0], 'face_top')
                self.assertEqual(cut.facecam_order(pdir, {}, 'game-top')[0], 'game_top')                  # message
                self.assertEqual(cut.facecam_order(pdir, {'facecam_order': 'game_top'})[0], 'game_top')   # video
                self.assertEqual(cut.facecam_order(pdir, {'facecam_order': 'game_top'}, 'face-top')[0], 'face_top')
            with mock.patch.object(cut, 'settings', return_value={'facecam_order': 'game_top'}):
                self.assertEqual(cut.facecam_order(pdir, {})[0], 'game_top')                              # setting
                self.assertEqual(cut.facecam_order(pdir, {'facecam_order': 'face_top'})[0], 'face_top')
            with mock.patch.object(cut, 'settings', return_value={'facecam_order': 'sideways'}), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cut.facecam_order(pdir, {})[0], 'face_top')
            # an old project: clips in the webcam layout, no order saved anywhere: the game stays on top
            with mock.patch.object(cut, 'settings', return_value={'facecam_order': 'face_top'}):
                save_json(pdir / 'clips' / '01-a.json', {'layout': 'facecam', 'caption_y': 1160})
                self.assertEqual(cut.facecam_order(pdir, {})[0], 'game_top')
                self.assertEqual(cut.facecam_order(pdir, {}, 'face-top')[0], 'face_top')
                # project.json lost its order (the video fetched again): the newest clip still says it
                save_json(pdir / 'clips' / '02-b.json', {'layout': 'facecam', 'facecam_order': 'face_top'})
                os.utime(pdir / 'clips' / '01-a.json', (1, 1))
                self.assertEqual(cut.facecam_order(pdir, {})[0], 'face_top')

    def test_cut_saves_the_order_in_the_project(self):
        from clipper.common import load_json
        with tempfile.TemporaryDirectory() as d:
            pdir, out = Path(d), io.StringIO()
            info = {'width': 1920, 'height': 1080, 'duration': 600}
            project = {'facecam': self.CAMS['wide']}
            with mock.patch.object(cut, 'settings', return_value={}), contextlib.redirect_stdout(out):
                fc = cut.facecam_layout(pdir, project, 'v.mp4', info, 'auto', 'game-top')
                self.assertEqual(fc['g']['order'], 'game_top')
                self.assertEqual(load_json(pdir / 'project.json')['facecam_order'], 'game_top')
                fc = cut.facecam_layout(pdir, load_json(pdir / 'project.json'), 'v.mp4', info, 'auto')
                self.assertEqual(fc['g']['order'], 'game_top')
            self.assertIn('Game on top, face below', out.getvalue())

    def test_text_stays_off_the_face(self):
        st = {'font': plan.LATIN_FONT[0], 'font_file': plan.LATIN_FONT[1], 'size': 96, 'outline': 8, 'spacing': 1, 'y': 760}
        words = sentence('the police are here now run', 0.0)
        caps = [{'start': 0.0, 'end': 2.2, 'y': 760, 'words': [{'text': 'POLICE'}]}]
        shots = [{'t0': 0.0, 't1': 8.0, 'mode': 'facecam'}]
        got, missing = plan.emoji_marks([['police', '🚨']], words, caps, shots, {}, 760, 8.0, st, face_top=True)
        self.assertEqual(len(got), 1, missing)
        self.assertGreater(got[0]['y'] - plan.EMOJI_SIZE / 2, 770)             # below the caption, over the game
        hook = plan.hook_title('Police ne pakad liya', 8.0, shots, {}, caps, True, st, face_panel=770)
        self.assertGreaterEqual(hook['y'] - hook['h'] / 2, 760 + layout.CAP_H / 2)    # under the captions
        self.assertLessEqual(hook['y'] + hook['h'] / 2, layout.SAFE_BOTTOM)
        before = plan.hook_title('Police ne pakad liya', 8.0, shots, {}, caps, True, st)
        self.assertEqual(before['y'], layout.TITLE_LINES[0])                   # game on top: as before

    def test_broll_and_label_go_under_the_webcam(self):
        from clipper import broll
        meta = {'parts': [[0.0, 10.0]], 'duration': 10.0}
        clip = {'broll': [{'at': 2.0, 'pick': 'a', 'fit': True}]}
        found = {'0': [{'id': 'a', 'type': 'image', 'file': 'x.jpg', 'credit': 'c'}]}
        with mock.patch.object(broll, '_cands', side_effect=lambda e: e or []):
            self.assertTrue(broll.pieces(clip, dict(meta, facecam_order='face_top'), found)[0]['low'])
            self.assertNotIn('low', broll.pieces(clip, meta, found)[0])
        self.assertGreater(broll.FIT_TOP_LOW, 770)

    def test_fit_broll_picture_really_lands_over_the_game(self):
        import shutil
        import subprocess
        import numpy as np
        from clipper import broll
        if not shutil.which('ffmpeg'):
            self.skipTest('no ffmpeg')
        with tempfile.TemporaryDirectory() as d:
            png = str(Path(d) / 'w.png')                        # a wide white picture
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=white:s=640x360', '-frames:v', '1', png],
                           check=True)
            for low, top in ((True, broll.FIT_TOP_LOW // 4), (False, int(1920 * broll.FIT_TOP) // 4)):
                piece = {'t0': 0, 't1': 0.1, 'type': 'image', 'file': png, 'fit': True, **({'low': True} if low else {})}
                frame = np.array(list(broll.frames(piece, 10, (1080, 1920)))[0])
                first = int(np.argmax(frame[:, 540, 1] > 240))         # the first white row
                self.assertAlmostEqual(first / 4, top, delta=1)


class FastListening(unittest.TestCase):
    """CK-011: basic mode listens the fast way; no caption is ever made from those words; standard and deep are as
    before."""

    CFG = {'model': 'auto', 'language': 'auto', 'device': 'auto', 'basic_listening': 'fast'}

    def project(self, d, fast=True, clips=((100.0, 110.0),), extra=None):
        pdir = Path(d).resolve()
        (pdir / 'transcript').mkdir(parents=True, exist_ok=True)
        words = [W(f'w{t}', t + 0.1, t + 0.5, **({'quick': True} if fast else {})) for t in range(0, 300)]
        (pdir / 'transcript' / 'words.json').write_text(json.dumps(words))
        (pdir / 'project.json').write_text(json.dumps({'language': 'hinglish', 'title': 'x', 'source': 'x.mp4',
                                                       'asr_model': 'x-hinglish', **(extra or {})}))
        (pdir / 'clips.json').write_text(json.dumps({'clips': [
            {'id': k, 'title': f'c{k}', 'ranges': [list(r)]} for k, r in enumerate(clips, 1)]}))
        if fast:
            (pdir / 'transcript' / 'heard.json').write_text(json.dumps({'quick': True, 'careful': []}))
        return pdir

    def words(self, pdir):
        return json.loads((pdir / 'transcript' / 'words.json').read_text(encoding='utf-8'))

    def hear(self, pdir, ids=None, spans_out=None):
        """The careful listen with a pretend model: one word 'careful<second>' per second."""
        from clipper import hearing, quickwords

        def fake(p, wav, spans, project, cfg=None):
            for a, b in spans:
                if spans_out is not None:
                    spans_out.append((a, b))
                new = [W(f'careful{t}', t + 0.1, t + 0.5) for t in range(int(a), int(b) + 5)]
                yield (a, b), new, ('careful-hinglish', 'cuda')
        with mock.patch.object(hearing, '_wav', return_value=pdir / 'no.wav'), \
                mock.patch.object(quickwords, '_new_word_based'), contextlib.redirect_stdout(io.StringIO()):
            return quickwords.hear_clips(pdir, ids, hear=fake)

    def test_the_way_chosen(self):
        from clipper import gpu, quickwords
        with mock.patch.object(gpu, 'pick_device', return_value='cuda'), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('CLIPKARO_LIVE', None)
            self.assertTrue(quickwords.wanted('quick', {}, self.CFG))
            self.assertFalse(quickwords.wanted(None, {}, self.CFG))                          # standard, by default
            self.assertFalse(quickwords.wanted('standard', {}, self.CFG))
            self.assertFalse(quickwords.wanted('quick', {'deep': True}, self.CFG))           # deep wins
            self.assertFalse(quickwords.wanted('quick', {}, dict(self.CFG, basic_listening='careful')))  # the way back
            self.assertFalse(quickwords.wanted('quick', {}, dict(self.CFG, device='cpu')))
            self.assertFalse(quickwords.wanted('quick', {}, self.CFG, 'cpu'))
            os.environ['CLIPKARO_LIVE'] = '1'
            self.assertFalse(quickwords.wanted('quick', {}, self.CFG))                       # live clipping as before
            os.environ.pop('CLIPKARO_LIVE')
        with mock.patch.object(gpu, 'pick_device', return_value='cpu'):
            self.assertFalse(quickwords.wanted('quick', {}, self.CFG))                       # no card

    def test_english_and_a_busy_card_go_the_careful_way(self):
        import numpy as np
        from clipper import card, fetch, quickwords
        with mock.patch('soundfile.read', return_value=(np.zeros(16000, np.float32), 16000)), \
                mock.patch.object(quickwords, 'model_at', side_effect=AssertionError('no model')):
            with mock.patch.object(fetch, 'resolve_language', return_value=('en', None)), \
                    mock.patch.object(card, 'ask', side_effect=AssertionError('the card is not asked for')):
                self.assertIsNone(quickwords.listen('x.wav', 'auto', 'auto'))
            with mock.patch.object(fetch, 'resolve_language', return_value=('hinglish', None)), \
                    mock.patch.object(fetch, 'settings', return_value={}), \
                    mock.patch.object(card, 'ask', return_value=None), contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(quickwords.listen('x.wav', 'auto', 'auto'))
            with mock.patch.object(fetch, 'resolve_language', return_value=('hinglish', None)), \
                    mock.patch.object(fetch, 'settings', return_value={'hinglish_captions': 'devanagari'}):
                self.assertIsNone(quickwords.listen('x.wav', 'auto', 'auto'))   # Hindi letters: the careful model

    def test_every_fast_word_is_marked(self):
        from clipper import fetch, quickwords
        import numpy as np

        class Model:
            def transcribe(self, audio, **kw):
                w = mock.Mock(start=0.5, end=0.9, word=' haan', probability=0.9)
                return [mock.Mock(words=[w])], None
        with mock.patch.object(fetch, 'split_points', return_value=[(0, 160000)]), \
                mock.patch.object(quickwords, 'speech', return_value=[(1.0, 1.4)]):
            words = quickwords.hear_fast(np.zeros(160000, np.float32), Model())
        self.assertEqual([(w['w'], w['s'], w['quick']) for w in words], [('haan', 1.5, True)])

    def fetch_run(self, d, argv, wish=None, fast_before=False):
        """fetch.main on a pretend local file. -> (what transcribe was called with, was the fast way tried)."""
        from clipper import fetch, gpu, hearing, hints, kind as kindmod, quickwords, sound, tidy
        pdir = self.project(d, fast=fast_before, extra={'wish': wish} if wish else None)
        if not fast_before:
            (pdir / 'transcript' / 'words.json').unlink()
        (pdir / 'source').mkdir(exist_ok=True)
        project = json.loads((pdir / 'project.json').read_text())
        project.update({'duration': 300, 'video': 'x.mp4'})
        calls, tried = [], []

        def careful(*a):
            calls.append(a[1:])
            return [W('pakka', 1.0, 1.3)], 'hinglish', 'careful-hinglish', 'cuda'

        def quick(*a):
            tried.append(a)
            return [W('jaldi', 1.0, 1.3, quick=True)], 'hinglish', quickwords.QUICK_MODEL, 'cuda'
        with mock.patch('sys.argv', ['fetch', 'x.mp4', '--no-video'] + argv), \
                mock.patch.object(fetch, 'settings', return_value=dict(self.CFG)), \
                mock.patch.object(fetch, 'local_source', return_value=(pdir, project)), \
                mock.patch.object(fetch, 'mic_track', return_value=None), \
                mock.patch.object(fetch, 'to_wav16k', side_effect=lambda s, dst, *a: dst), \
                mock.patch.object(fetch, 'transcribe', side_effect=careful), \
                mock.patch.object(quickwords, 'listen', side_effect=quick), \
                mock.patch.object(gpu, 'pick_device', return_value='cuda'), \
                mock.patch.object(sound, 'ensure'), mock.patch.object(sound, 'load', return_value=None), \
                mock.patch.object(tidy, 'tidy_words', side_effect=lambda w, c=None: (w, {})), \
                mock.patch.object(kindmod, 'run', side_effect=lambda p, pr: pr), \
                mock.patch.object(hints, 'ensure'), mock.patch.object(hearing, 'wanted', return_value=(False, '')), \
                contextlib.redirect_stdout(io.StringIO()):
            os.environ.pop('CLIPKARO_LIVE', None)
            fetch.main()
        return pdir, calls, bool(tried)

    def test_fetch_saves_the_language_check_and_a_given_language_drops_it(self):
        from clipper import fetch
        check = {'language': 'hinglish', 'why': 'count', 'hindi_pieces': 3, 'of': 5, 'close': True, 'pieces': []}
        for argv, kept in (([], True), (['--lang', 'en'], False)):
            with tempfile.TemporaryDirectory() as d:
                with mock.patch.object(fetch, 'asked') as asked:     # transcribe is pretended, so is its check
                    box = {}
                    asked.get.side_effect = box.get
                    asked.clear.side_effect = box.clear
                    asked.update.side_effect = lambda **kw: box.update(kw, **({} if argv else {'check': check}))
                    pdir = self.fetch_run(d, argv)[0]
                saved = json.loads((pdir / 'project.json').read_text())
                self.assertEqual(saved.get('language_check'), check if kept else None, argv)

    def test_standard_and_deep_take_the_same_steps_as_before(self):
        for argv, wish in (([], None), (['--mode', 'standard'], None), (['--mode', 'quick'], {'deep': True}),
                           ([], {'mode': 'quick'})):
            with tempfile.TemporaryDirectory() as d:
                pdir, calls, tried = self.fetch_run(d, argv, wish)
                self.assertFalse(tried, (argv, wish))
                self.assertEqual(calls, [('auto', 'auto', 'auto', None)], (argv, wish))   # model, lang, device, beam
                self.assertFalse((pdir / 'transcript' / 'heard.json').exists())
                self.assertFalse(any(w.get('quick') for w in self.words(pdir)))

    def test_basic_mode_listens_fast_and_knows_its_mode_first(self):
        with tempfile.TemporaryDirectory() as d:
            pdir, calls, tried = self.fetch_run(d, ['--mode', 'quick'])
            self.assertTrue(tried and not calls)
            self.assertEqual(json.loads((pdir / 'project.json').read_text())['wish']['mode'], 'quick')
            self.assertTrue(json.loads((pdir / 'transcript' / 'heard.json').read_text())['quick'])
            self.assertIn('listened the fast way', (pdir / 'transcript' / 'transcript.txt').read_text(encoding='utf-8'))

    def test_asking_for_standard_later_listens_again_in_full(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'transcript').mkdir()
            (Path(d) / 'transcript' / 'transcript.txt').write_text('old')
            (Path(d) / 'transcript' / 'words-before-fixes.json').write_text('[]')
            pdir, calls, tried = self.fetch_run(d, [], {'mode': 'quick'}, fast_before=True)
            self.assertTrue(calls and not tried)
            self.assertFalse((pdir / 'transcript' / 'heard.json').exists())
            self.assertFalse((pdir / 'transcript' / 'words-before-fixes.json').exists())
            self.assertEqual(json.loads((pdir / 'project.json').read_text())['wish']['mode'], 'standard')
        with tempfile.TemporaryDirectory() as d:                              # basic again: kept, not heard again
            (Path(d) / 'transcript').mkdir()
            (Path(d) / 'transcript' / 'transcript.txt').write_text('old')
            pdir, calls, tried = self.fetch_run(d, ['--mode', 'quick'], {'mode': 'quick'}, fast_before=True)
            self.assertFalse(calls or tried)

    def test_parts_will_not_read_quick_words_for_standard(self):
        from clipper import parts
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d, extra={'wish': {'mode': 'quick'}})
            (pdir / 'transcript' / 'sentences.json').write_text(json.dumps([{'s': 0, 'e': 1, 'text': 'x'}]))
            for argv in (['--mode', 'standard'], ['--deep', 'yes']):
                err = io.StringIO()
                with mock.patch('sys.argv', ['parts', str(pdir)] + argv), contextlib.redirect_stderr(err), \
                        contextlib.redirect_stdout(err), self.assertRaises(SystemExit) as stop:
                    parts.main()
                self.assertIn('listened the fast way', err.getvalue() + str(stop.exception))

    def stops(self, module, argv):
        out = io.StringIO()
        with mock.patch('sys.argv', ['x'] + argv), contextlib.redirect_stderr(out), \
                contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            module.main()
        self.assertIn('hear-clips', out.getvalue() + str(stop.exception))

    def test_no_caption_from_quick_words(self):
        from clipper import captions, edit, rehear, romanize
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            (pdir / 'transcript' / 'sentences.json').write_text('[]')
            for module in (romanize, cut, captions):
                self.stops(module, [str(pdir)])
            with mock.patch('clipper.hearing.wanted', return_value=(True, '')):
                self.stops(rehear, [str(pdir)])
            (pdir / 'clips').mkdir()
            (pdir / 'clips' / '01-c.json').write_text(json.dumps({'id': 1, 'words': [W('a', 0, 1, quick=True)]}))
            with mock.patch('clipper.brand.resolve', return_value={'accent': '#fff', 'source': 'x'}), \
                    mock.patch('clipper.cut.ensure_video', return_value=pdir / 'v.mp4'):
                self.stops(edit, [str(pdir)])

    def test_a_stretch_the_quick_model_left_empty_is_not_captioned_either(self):
        from clipper import quickwords
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            (pdir / 'transcript' / 'words.json').write_text(json.dumps([W('a', 5.0, 5.4, quick=True)]))
            self.assertEqual(quickwords.open_ranges(pdir, [[100.0, 110.0]]), [[100.0, 110.0]])

    def test_quick_words_are_replaced_only_around_the_picked_ranges(self):
        from clipper import quickwords
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d, clips=((100.0, 110.0), (130.0, 140.0), (250.0, 260.0)))
            spans = []
            self.hear(pdir, spans_out=spans)
            self.assertEqual(spans, [(92.0, 148.0), (242.0, 268.0)])          # near ones are heard together
            for w in self.words(pdir):
                inside = any(a <= (w['s'] + w['e']) / 2 < b for a, b in spans)
                self.assertEqual(w['w'].startswith('careful'), inside, w)
                self.assertEqual(bool(w.get('quick')), not inside, w)
            self.assertEqual(quickwords.open_clips(pdir), [])
            self.assertEqual(self.hear(pdir), 0.0)                            # nothing left to hear

    def test_a_border_moved_later_hears_only_the_new_part_and_keeps_fixes(self):
        from clipper import quickwords
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            self.hear(pdir)
            words = self.words(pdir)
            i = next(k for k, w in enumerate(words) if w['w'] == 'careful105')
            words, _ = fixword.replace_at(words, i, 1, 'theek')
            (pdir / 'transcript' / 'words.json').write_text(json.dumps(words))
            self.assertEqual(quickwords.open_ranges(pdir, [[97.0, 115.0]]), [])      # inside what was heard around
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'ranges': [[100.0, 130.0]]}]}))
            spans = []
            self.hear(pdir, spans_out=spans)
            self.assertEqual(spans, [(118.0, 138.0)])
            self.assertIn('theek', [w['w'] for w in self.words(pdir)])

    def test_a_clip_of_several_pieces(self):
        from clipper import quickwords
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'ranges': [[200.0, 205.0],
                                                                                        [20.0, 25.0]]}]}))
            spans = []
            self.hear(pdir, spans_out=spans)
            self.assertEqual(spans, [(12.0, 33.0), (192.0, 213.0)])
            self.assertEqual(quickwords.open_clips(pdir), [])

    def test_a_fixed_quick_word_stays_quick(self):
        words = [W('a', 1.0, 1.4, quick=True), W('b', 1.5, 1.9, quick=True)]
        for new in ('x y', 'x'):
            out, _ = fixword.replace_at([dict(w) for w in words], 0, 2, new)
            self.assertTrue(all(w.get('quick') for w in out), new)

    def test_the_careful_listen_takes_the_standard_steps(self):
        from clipper import card, fetch, quickwords, sound
        import numpy as np
        heard = []

        class Speech:
            def __init__(self, modes, **kw):
                heard.append([(m.name, m.device) for m in modes])

            def most_used(self):
                return 'm', 'cuda'

            def close(self):
                pass
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            with mock.patch.object(card, 'Speech', Speech), mock.patch.object(sound, 'load', return_value=None), \
                    mock.patch('soundfile.read', return_value=(np.zeros(16000 * 30, np.float32), 16000)), \
                    mock.patch.object(fetch, '_transcribe', return_value=[W('haan', 6.0, 6.4)]) as step:
                out = list(quickwords.careful_words(pdir, pdir / 'a.wav', [(100.0, 120.0)],
                                                    {'language': 'hinglish'}, {'model': 'auto', 'device': 'cuda'}))
            self.assertEqual(step.call_count, 1)
            self.assertEqual(out[0][1], [W('haan', 101.0, 101.4)])                  # on the whole video's clock
            self.assertEqual(heard[0], [(m.name, m.device) for m in fetch.speech_modes('auto', 'hinglish', 'cuda')])

    def test_the_studio_hears_a_moved_border_before_it_cuts(self):
        from clipper import studio
        ran = []

        def run(cmd, **kw):
            ran.append(cmd[2])
            return mock.Mock(returncode=0, stdout='', stderr='')
        for fast, first in ((True, 'clipper.quickwords'), (False, 'clipper.cut')):
            with tempfile.TemporaryDirectory() as d:
                pdir = self.project(d, fast=fast)
                ran.clear()
                with mock.patch.object(studio.subprocess, 'run', run), contextlib.redirect_stdout(io.StringIO()):
                    studio.render(pdir, 1)
                self.assertEqual(ran[0], first)

    def test_a_compilation_needs_careful_words(self):
        from clipper import compile as comp
        with tempfile.TemporaryDirectory() as d:
            pdir = self.project(d)
            piece = {'project': str(pdir), 'a': 100.0, 'b': 110.0, 'T': 0.0}
            out = io.StringIO()
            with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out), \
                    self.assertRaises(SystemExit) as stop:
                comp.carry_words([piece])
            self.assertIn('fast way', out.getvalue() + str(stop.exception))


class Memes(unittest.TestCase):
    """Memes for decorated gaming clips (CK-010): read only, the library first, then your own folder."""

    def test_memes_from_the_library_and_your_own_folder(self):
        from clipper import memes
        with tempfile.TemporaryDirectory() as d:
            lib, mine = Path(d) / 'lib', Path(d) / 'memes'
            (lib / 'fun').mkdir(parents=True)
            (mine / 'fail').mkdir(parents=True)
            (lib / 'fun' / 'a.mp4').write_bytes(b'x')
            (mine / 'fail' / 'my-crash.png').write_bytes(b'x')
            rows = [{'id': 'a', 'kind': 'full', 'feeling': 'fail', 'what': 'a car crash', 'file': 'fun/a.mp4'},
                    {'id': 'gone', 'kind': 'full', 'feeling': 'fail', 'file': 'fun/a.mp4', 'state': 'gone'},
                    {'id': 'lost', 'kind': 'full', 'feeling': 'fail', 'file': 'fun/none.mp4'}]
            (lib / 'things.json').write_text(json.dumps(rows))
            got = memes.items({'meme_library': str(lib)}, mine)
            self.assertEqual([r['id'] for r in got], ['a', 'my-crash'])
            self.assertEqual(memes.offer(got, 'fail', used={'my-crash'})[0]['id'], 'my-crash')
            self.assertEqual([r['id'] for r in memes.offer(got, words='what a car')], ['a'])
            self.assertEqual(memes.get('a', got)['path_here'], str((lib / 'fun' / 'a.mp4').resolve()))
            self.assertIsNone(memes.get('nothing', got))


class Decor(unittest.TestCase):
    """Decorated gaming clips (CK-010): only gameplay and entertainment, only where the rules allow."""

    GAME = {'categories': ['Gaming'], 'video_kind': {'live': True, 'gaming': True, 'facecam': True},
            'facecam': {'x': 1580, 'y': 380, 'w': 324, 'h': 324, 'shape': 'circle'}}
    PODCAST = {'title': 'My podcast', 'video_kind': {}}
    LIVE_PODCAST = {'title': 'Live podcast', 'video_kind': {'live': True, 'gaming': True, 'facecam': True}}
    TUTORIAL = {'title': 'How to', 'categories': ['Education'], 'video_kind': {'gaming': True, 'facecam': True}}

    def meta(self):
        words = sentence('is baar taiyaari hai.', 0.2) + sentence('are bhai itna bekaar kaise.', 8.0)
        return meta_for(words, duration=20.0)

    def mark(self, kind_='grey', at=4.0, after=2.0, **kw):
        return dict(at=at, after=after, kind=kind_, why='he fails', **kw)

    def check(self, *marks, events=()):
        from clipper import decor, edit
        good, notes = decor.check(list(marks), self.meta(), edit.clip_times, events)
        return good, ' / '.join(notes)

    def test_only_gameplay_and_entertainment(self):
        self.assertTrue(kind.fun_ok(self.GAME))
        for project in (self.PODCAST, self.LIVE_PODCAST, self.TUTORIAL, {'categories': ['Gaming'], 'video_kind': {}},
                        dict(self.GAME, entertainment=False), dict(self.PODCAST, entertainment=True)):
            self.assertFalse(kind.fun_ok(project), project)
        self.assertTrue(kind.fun_ok(dict(self.PODCAST, entertainment=True, entertainment_why='he reacts to reels')))

    def test_marks_are_refused_on_other_videos(self):
        from clipper import decor, edit
        said = []
        for project in (self.PODCAST, self.LIVE_PODCAST, self.TUTORIAL):
            got = decor.plan(project, {'decor': [self.mark()]}, self.meta(), edit.clip_times, {}, say=said.append)
            self.assertEqual(got, ([], []))
        self.assertIn('refused', said[0])
        things, _ = decor.plan(self.GAME, {'decor': [self.mark()]}, self.meta(), edit.clip_times, {}, say=said.append)
        self.assertEqual([(m['kind'], m['t0'], m['t1']) for m in things], [('grey', 4.0, 6.0)])

    def test_a_why_and_what_it_answers_are_needed(self):
        for m, said in ((dict(at=4, after=2, kind='grey'), 'why'), (dict(at=4, kind='grey', why='x'), 'after'),
                        (self.mark('spin'), 'not a kind'), (self.mark(at=40), 'not in the clip'),
                        (self.mark(at=19.5), 'past the end'), (self.mark(at=4, after=5), 'before what it answers')):
            good, notes = self.check(m)
            self.assertEqual(good, [], m)
            self.assertIn(said, notes)

    def test_a_render_into_another_folder_keeps_the_standing_plan(self):
        from clipper import edit
        p = Path('/x/output/v')
        self.assertEqual(edit.plan_file(p, '01-a', p / 'edited').name, '01-a.plan.json')
        for other in (p / 'plain', '/x/elsewhere/edited'):
            self.assertEqual(edit.plan_file(p, '01-a', other), p / '.work' / '01-a.other.plan.json')

    def test_no_words_cross_the_large_face_in_either_order(self):
        from clipper import decor, edit, layout
        half = layout.CAP_H // 2

        def spot(meta, **kw):
            things, _ = decor.plan(self.GAME, {'decor': [self.mark('face', at=8.0, len=1.2)]}, meta, edit.clip_times,
                                   {}, video='v.mp4', say=lambda *_: None, **kw)
            return things[0]['face_y'], things[0]['face_d']

        def clear(cy, d, line):
            return cy + d / 2 <= line - half or cy - d / 2 >= line + half

        self.assertEqual(spot(dict(self.meta(), caption_y=760)), (decor.FACE_Y, decor.FACE_D))      # as it was
        for line in (1160, 1270):                       # the game on top; no webcam layout at all
            cy, d = spot(dict(self.meta(), caption_y=line) if line != 1270 else self.meta())
            self.assertTrue(clear(cy, d, line), (line, cy, d))
            self.assertGreaterEqual(cy - d / 2, decor.FACE_TOP)
            self.assertGreaterEqual(d, 900)
        caps = [{'start': 8.2, 'end': 9.0, 'y': 500}, {'start': 15.0, 'end': 16.0, 'y': 1400}]     # moved off a face
        self.assertEqual(spot(self.meta(), captions=caps, line=1270), (decor.FACE_Y, decor.FACE_D))
        cy, d = spot(self.meta(), captions=caps[1:], line=1160)                # no words then: the usual line
        self.assertTrue(clear(cy, d, 1160))

    def test_never_over_the_second_something_happens(self):
        for at in (2.0, 2.9):
            good, notes = self.check(self.mark(at=at, after=2.0))
            self.assertEqual(good, [])
            self.assertIn('happens', notes)
        self.assertEqual(len(self.check(self.mark(at=3.0, after=2.0))[0]), 1)
        self.assertEqual(self.check(self.mark(at=4.0), events=[5.0])[0], [])        # a mood sound's moment

    def test_never_two_at_once(self):
        good, notes = self.check(self.mark(at=4.0), self.mark('face', at=5.0))
        self.assertEqual([m['kind'] for m in good], ['grey'])
        self.assertIn('at once', notes)

    def test_memes_freezes_and_jokes_keep_off_his_words(self):
        for k in ('meme', 'freeze', 'joke'):
            good, notes = self.check(self.mark(k, at=7.5, len=1.0))
            self.assertEqual(good, [], k)
            self.assertIn('words', notes)
        for k in ('face', 'grey'):                      # these leave his voice and face as they are
            self.assertEqual(len(self.check(self.mark(k, at=7.5))[0]), 1, k)

    def test_a_meme_waits_for_the_end_of_the_sentence(self):
        from clipper import decor, edit
        meta = meta_for([W('ek', 4.0, 4.2), W('minute', 4.3, 4.6), W('ruko.', 9.0, 9.3)], duration=20.0)
        good, notes = decor.check([self.mark('meme', at=4.9, len=0.5)], meta, edit.clip_times)
        self.assertEqual(good, [])
        self.assertIn('middle of a sentence', notes[0])

    def test_lengths_stay_in_their_limits(self):
        good, _ = self.check(self.mark('meme', at=4.0, len=9))
        self.assertEqual(good[0]['t1'] - good[0]['t0'], 2.5)

    def edit_plan(self, project, picked):
        """plan.json and the sound cues of one clip, as edit writes them (no video is rendered)."""
        import argparse
        from clipper import edit
        from clipper.common import settings
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'project.json').write_text(json.dumps(project))
            (pdir / 'clips.json').write_text(json.dumps({'clips': [dict(picked, id=1)]}))
            meta = dict(self.meta(), id=1, title='t', name='01-t', file='01-t.mp4', layout='facecam',
                        facecam_order='face_top')
            (pdir / 'clip.json').write_text(json.dumps(meta))
            a = argparse.Namespace(engine='python', stars=None, caption_y=None, safe_zones=False, hook_title=None,
                                   emoji=None, music=None, decor=True)
            opts = {'zoom': False, 'captions': True, 'sfx': 'auto', 'uppercase': True, 'caption_y': None,
                    'size': None, 'look': 'classic', 'jump_label': False, 'sound_onset': 'moment'}
            job = {'a': a, 'opts': opts, 'cfg': settings(), 'brand': {'accent': '#FFD60A'}, 'pdir': pdir,
                   'out_dir': pdir / 'edited', 'work': pdir / '.work', 'clips_dir': pdir, 'meta': pdir / 'clip.json', 'id': 1}
            (pdir / '.work').mkdir()
            cues = []
            with mock.patch.object(edit, 'encode_audio', lambda clip, sfx, *a, **k: cues.extend(sfx)), \
                    mock.patch.object(edit, 'render_python', lambda *a: None), \
                    mock.patch.object(edit, 'write_srt', lambda *a: None), \
                    mock.patch.object(edit, 'clip_encoder', lambda *a: []):
                edit.edit_one(job)
            return (pdir / '.work' / '01-t.plan.json').read_bytes(), cues

    def test_a_clip_without_marks_is_planned_as_before(self):
        plain = self.edit_plan(self.GAME, {})
        self.assertNotIn(b'"decor"', plain[0])
        self.assertEqual(self.edit_plan(self.GAME, {'decor': []}), plain)
        self.assertEqual(self.edit_plan(self.GAME, {'decor': [dict(at=4, after=2, kind='grey')]}), plain)   # no why
        refused = self.edit_plan(self.PODCAST, {'decor': [self.mark(sound='fail')]})
        self.assertEqual(refused, self.edit_plan(self.PODCAST, {}))
        self.assertEqual(self.edit_plan(self.GAME, {'decor': [self.mark(off=True, sound='fail')]}), plain)
        no = dict(self.GAME, wish={'decorate': False})
        self.assertEqual(self.edit_plan(no, {'decor': [self.mark(sound='fail')]}), self.edit_plan(no, {}))

    def test_a_freeze_keeps_the_length_and_the_caption_times(self):
        plain = json.loads(self.edit_plan(self.GAME, {})[0])
        froze = json.loads(self.edit_plan(self.GAME, {'decor': [self.mark('freeze', at=4.0)]})[0])
        self.assertEqual([m['kind'] for m in froze.pop('decor')], ['freeze'])
        self.assertEqual(froze, plain)

    def test_the_painter(self):
        import numpy as np
        from clipper import decor
        p = decor.Painter([{'kind': 'freeze', 't0': 0.1, 't1': 0.3}, {'kind': 'grey', 't0': 0.5, 't1': 0.6}], 10)
        frames = [np.full((8, 8, 3), (f * 20, 100, 200), np.uint8) for f in range(8)]
        out = [p.draw(x, f) for f, x in enumerate(frames)]
        self.assertEqual([int(x[0, 0, 0]) for x in out[:5]], [0, 20, 20, 60, 80])     # held, then the time ran on
        self.assertEqual(len(set(out[5][0, 0].tolist())), 1)                          # grey
        self.assertTrue((out[6] == frames[6]).all())


def twitch(*chapters, **more):
    """A Twitch stream as fetch records it: the categories as chapters, no YouTube category."""
    at, out = 0.0, []
    for name, seconds in chapters:
        out.append({'start': at, 'end': at + seconds, 'title': name})
        at += seconds
    return dict({'source': 'https://www.twitch.tv/videos/1', 'categories': [], 'chapters': out, 'was_live': True,
                 'video_kind': {'live': True, 'gaming': True, 'facecam': True}}, **more)


class DecorEverywhere(unittest.TestCase):
    """CK-010 phase 2: who gets decorated clips, the picking, the Studio's switch, the credits, the webcam shapes."""

    CAM = {'x': 1580, 'y': 380, 'w': 324, 'h': 324, 'shape': 'circle'}

    def test_a_twitch_game_stream_is_accepted(self):
        self.assertTrue(kind.fun_ok(twitch(('Grand Theft Auto VI', 9000))))
        self.assertTrue(kind.fun_ok(twitch(('Just Chatting', 1000), ('Valorant', 3000))))

    def test_a_twitch_talk_or_live_podcast_is_refused(self):
        for chapters in ([('Just Chatting', 9000)], [('Talk Shows & Podcasts', 9000)], [('Science & Technology', 60)],
                         [('Just Chatting', 5000), ('Minecraft', 1000)], []):
            self.assertFalse(kind.fun_ok(twitch(*chapters)), chapters)
        self.assertFalse(kind.fun_ok(twitch(('Minecraft', 100), entertainment=False)))
        youtube = dict(twitch(('How to install Minecraft', 600)), source='https://www.youtube.com/watch?v=x')
        self.assertFalse(kind.fun_ok(youtube))                       # YouTube's chapters are somebody's titles
        self.assertFalse(kind.fun_ok(twitch(('Minecraft', 600), was_live=False, video_kind={})))

    def test_a_talking_part_of_a_game_stream_gets_nothing(self):
        from clipper import decor
        p = twitch(('Just Chatting', 100), ('Minecraft', 900))
        self.assertFalse(decor.clip_allowed(p, {'parts': [[20, 50]]})[0])
        self.assertTrue(decor.clip_allowed(p, {'parts': [[200, 230]]})[0])

    def test_the_setting_the_words_and_the_mode_decide(self):
        from clipper import decor
        game = Decor.GAME
        ok = lambda cfg=None, wish=None, name='v', picking=True, p=game: decor.allowed(  # noqa: E731
            dict(p, wish=wish or {}), cfg or {}, name, picking)[0]
        self.assertTrue(ok())                                                  # standard: on by itself
        self.assertTrue(ok(wish={'mode': 'quick', 'deep': True}))
        self.assertFalse(ok(wish={'mode': 'quick'}))                           # basic: only when asked
        self.assertTrue(ok(wish={'mode': 'quick'}, picking=False))             # marks already there are drawn
        self.assertTrue(ok(wish={'mode': 'quick', 'decorate': True}))
        self.assertFalse(ok(wish={'decorate': False}))                         # "plain clips"
        self.assertFalse(ok(cfg={'decorate': 'off'}))
        self.assertTrue(ok(cfg={'decorate': 'off'}, wish={'decorate': True}))  # asked for this video
        self.assertFalse(ok(name='live-mystream-p03', wish={'decorate': True}))
        for project in (Decor.PODCAST, Decor.LIVE_PODCAST, Decor.TUTORIAL):
            self.assertFalse(ok(p=project, wish={'decorate': True}), project)

    def test_the_message_is_remembered(self):
        import argparse
        from clipper import parts
        a = argparse.Namespace(any_count=False, no_limit=False, clips=None, at_least=None, at_most=None, deep=None,
                               mode=None, eagle_eye=None, decorate='no')
        wish = parts.update_wish({}, a)
        self.assertIs(wish['decorate'], False)
        a.decorate = None
        self.assertIs(parts.update_wish({'wish': wish}, a)['decorate'], False)

    def test_the_studio_switch(self):
        from clipper import decor, edit, studio
        clip = {'id': 1, 'ranges': [[0.0, 20.0]], 'decor': [dict(at=4, after=2, kind='grey', why='x'),
                                                             dict(at=9, after=7, kind='face', why='y')]}
        off, _ = studio.change_clip(clip, {'decor_off': [0]}, [])
        self.assertEqual([m.get('off') for m in off['decor']], [True, None])
        meta = meta_for(sentence('are bhai.', 0.2), duration=20.0)
        self.assertEqual([m['kind'] for m in decor.check(off['decor'], meta, edit.clip_times)[0]], ['face'])
        on, _ = studio.change_clip(off, {'decor_off': []}, [])
        self.assertEqual(on['decor'], clip['decor'])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'project.json').write_text(json.dumps(Decor.GAME))
            got = studio.decor_info(Path(d), off, meta, meta['parts'])
            self.assertEqual([(x['i'], x['what'], x['on'], x['clip_t']) for x in got],
                             [(0, 'Grey moment', False, 4.0), (1, 'Your face large', True, 9.0)])
            (Path(d) / 'project.json').write_text(json.dumps(Decor.PODCAST))
            self.assertEqual(studio.decor_info(Path(d), off, meta, meta['parts']), [])
        self.assertEqual(studio.decor_label({'kind': 'meme', 'item': 'toh-rehne-do'}), 'Meme: toh rehne do')

    def test_the_credit_line(self):
        from clipper import memes, post
        self.assertEqual(memes.credit({'kind': 'full', 'from': 'A Film'}), ['piece', 'A Film'])
        self.assertEqual(memes.credit({'kind': 'sound', 'credit': 'Tune\nby X'}), ['licence', 'Tune by X'])
        for row in ({'kind': 'sticker', 'from': 'A Film'}, {'kind': 'full'}, {'kind': 'full', 'from': 'https://a.b'},
                    None):
            self.assertIsNone(memes.credit(row), row)
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / '.work').mkdir()
            (pdir / '.work' / '01-t.plan.json').write_text(json.dumps(
                {'decor': [{'kind': 'meme', 'credits': [['piece', 'A Film']]}, {'kind': 'grey'}]}))
            creds = post.decor_credits(pdir, pdir / 'edited' / '01-t.mp4')
            self.assertEqual(creds, [['piece', 'A Film']])
            self.assertEqual(post.decor_credits(pdir, pdir / 'clips' / '01-t.mp4'), [])     # the raw cut has none
        text = post.with_decor_credits({'youtube': {'title': 't', 'description': 'd'}, 'instagram': {'caption': 'c'}},
                                       creds)
        self.assertEqual(text['youtube']['description'], 'd\n\nMeme clips: A Film')
        self.assertEqual(text['instagram']['caption'], 'c\n\nMeme clips: A Film')
        self.assertEqual(post.with_decor_credits(text, creds), text)              # never twice
        self.assertEqual(post.with_decor_credits({'youtube': {}}, []), {'youtube': {}})

    def test_no_webcam_shape_is_stretched(self):
        import numpy as np
        from clipper import decor
        for w, h in ((324, 324), (640, 360), (480, 360), (300, 400)):
            cam = np.zeros((h, w, 3), np.uint8)
            side = min(w, h) // 4
            cam[h // 2 - side // 2:h // 2 + side // 2, w // 2 - side // 2:w // 2 + side // 2] = 255
            x, y, n = decor.square_box(cam)
            self.assertEqual(n, min(w, h))
            self.assertTrue(0 <= x <= w - n and 0 <= y <= h - n, (w, h, x, y))
            out = decor.face_large(cam)
            circle = out[decor.FACE_Y - 500:decor.FACE_Y + 500, 40:1040]
            ys, xs = np.nonzero(circle[:, :, 0] > 200)
            self.assertLess(abs((xs.max() - xs.min()) - (ys.max() - ys.min())), 8, (w, h))


class DecorPicking(unittest.TestCase):
    """CK-010: code narrows the moments, the picks become marks, the second look takes out."""

    def test_a_politician_is_never_offered(self):
        from clipper import memes
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'm.mp4').write_bytes(b'x')
            rows = [dict(id=i, kind=k, feeling='fail', file='m.mp4', tags=tags) for i, k, tags in
                    (('fine', 'full', ['cat']), ('leader', 'full', ['politician']),
                     ('leader-voice', 'sound', ['politician', 'sign']))]
            (folder / 'things.json').write_text(json.dumps(rows), encoding='utf-8')
            with mock.patch.dict(os.environ, {'CLIPKARO_MEME_LIBRARY': tmp}):
                got = memes.items({}, mine=folder / 'none')
        self.assertEqual([r['id'] for r in got], ['fine'])
        self.assertIsNone(memes.get('leader', got))

    def test_close_moments_become_one_and_only_a_few_stay(self):
        from clipper import decorpick
        got = decorpick.merge([(3.0, 1, 'a'), (4.0, 5, 'w'), (10.0, 3, 'e'), (20.0, 2, 'm'), (30.0, 1, 'z')])
        self.assertEqual([(m['t'], m['s']) for m in got], [(4.0, 5), (10.0, 3)])
        self.assertEqual(got[0]['what'], ['w', 'a'])

    def test_only_what_the_rules_allow_is_offered(self):
        from clipper import decorpick, edit
        meta = meta_for(sentence('are bhai itna bekaar kaise ho sakta hai yaar.', 6.0), duration=20.0)
        can = decorpick.places(4.0, meta, edit.clip_times, [], True)
        self.assertEqual(can['face'][0], 5.0)                               # a second after the moment
        self.assertEqual(can['meme'], [5.0, 1.0])                           # only until he speaks
        self.assertNotIn('face', decorpick.places(4.0, meta, edit.clip_times, [], False))
        self.assertEqual(decorpick.places(19.5, meta, edit.clip_times, [], True), {})

    def test_picks_become_marks(self):
        from clipper import decorpick
        rows = [{'id': 'short', 'kind': 'full', 's': 1.2, 'sound': True},
                {'id': 'long', 'kind': 'full', 's': 6.0, 'sound': True}]
        can = {'face': [5.0, 1.2], 'meme': [5.0, 1.5]}
        state = {'moments': {f'1{x}': {'clip': 1, 'after': 4.0, 'can': can} for x in 'abcdef'}}
        picks = [{'id': '1a', 'kind': 'meme', 'item': 'short', 'why': 'w'},
                 {'id': '1b', 'kind': 'meme', 'item': 'long', 'why': 'w'},        # its words would be cut off
                 {'id': '1c', 'kind': 'grey', 'why': 'w'}, {'id': '1d', 'kind': 'meme', 'item': 'short', 'why': 'w'},
                 {'id': '1e', 'kind': 'meme', 'item': 'short', 'why': 'w'},       # a third time
                 {'id': '1f', 'kind': 'nothing'}, {'id': '9z', 'kind': 'face'}]
        marks, notes = decorpick.marks_of({'picks': picks}, state, rows, {1: 'facecam'})
        self.assertEqual([(m['kind'], m['item'], m['len'], m['sound'], m['where']) for m in marks[1]],
                         [('meme', 'short', 1.2, 'own', 'game')] * 2)
        self.assertEqual(len(notes), 4, notes)

    def test_the_whole_step_on_a_small_clip(self):
        import subprocess
        from clipper import decorpick, edit
        with tempfile.TemporaryDirectory() as d:
            pdir = Path(d)
            (pdir / 'clips').mkdir()
            (pdir / 'transcript').mkdir()
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=270x480:r=30:d=12', '-f', 'lavfi',
                            '-i', 'anullsrc=r=16000:cl=mono', '-shortest', '-pix_fmt', 'yuv420p',
                            str(pdir / 'clips' / '01-t.mp4')], check=True)
            meta = dict(meta_for(sentence('are bhai.', 0.2), duration=12.0), id=1, name='01-t', file='01-t.mp4',
                        layout='crop', parts=[[100.0, 112.0]])
            (pdir / 'clips' / '01-t.json').write_text(json.dumps(meta))
            (pdir / 'clips.json').write_text(json.dumps({'clips': [{'id': 1, 'title': 't', 'ranges': [[100, 112]]}]}))
            (pdir / 'transcript' / 'gameover.json').write_text(json.dumps(
                {'v': 1, 'screens': [[104.0, 108.0, 'WASTED', '']]}))
            project = {'entertainment': True, 'entertainment_why': 'a game', 'title': 'v'}
            cfg = {'meme_library': str(pdir / 'none')}
            with mock.patch.object(decorpick.memeslib, 'MINE', pdir / 'none'), \
                    mock.patch.object(decorpick.memeslib, 'EDITKARO', pdir / 'none'):
                state = decorpick.make_packet(pdir, project, cfg, edit.clip_times)
                self.assertEqual(list(state['moments']), ['1a', '1b'])      # he stops talking, then WASTED
                self.assertTrue((pdir / 'decor' / 'sheet-01.jpg').exists())
                self.assertIn('the game shows WASTED', (pdir / 'decor' / 'packet.txt').read_text())
                state = decorpick.apply_picks(pdir, project, cfg, state, edit.clip_times,
                                              {'picks': [{'id': '1b', 'kind': 'grey', 'why': 'w'}]})
                self.assertEqual((state['stage'], list(state['added'])), ('check', ['1.1']))
                self.assertEqual(state['refused'], [])
                self.assertTrue((pdir / 'decor' / 'check-01.jpg').exists())
                marks = json.loads((pdir / 'clips.json').read_text())['clips'][0]['decor']
                self.assertEqual([(m['kind'], m['at'], m['after']) for m in marks], [('grey', 105.5, 104.5)])
                state = decorpick.apply_check(pdir, state, {'drop': [{'id': '1.1', 'why': 'no'}]})
                self.assertEqual((state['stage'], state['added']), ('done', {}))
                self.assertEqual(json.loads((pdir / 'clips.json').read_text())['clips'][0]['decor'], [])
                self.assertIsNone(decorpick.make_packet(pdir, project, cfg, edit.clip_times))   # looked at once


class LanguageCheck(unittest.TestCase):
    """CK-012: your Hinglish is recognised, also when the game talks English."""
    GAME, ME = [0.02, 0.97], [0.95, 0.03]                 # one place: [Hindi, English]

    def judge(self, pieces, **kw):
        from clipper import fetch
        hindi = sum(p[0] for p in pieces) / len(pieces)
        english = sum(p[1] for p in pieces) / len(pieces)
        ranked = sorted([('hi', hindi), ('en', english)], key=lambda x: -x[1])
        return fetch.judge_language(ranked, pieces, **kw)

    def test_a_streamer_under_english_game_voices(self):
        check = self.judge([self.GAME] * 12 + [self.ME] * 3)
        self.assertEqual((check['language'], check['why'], check['hindi_pieces'], check['of'], check['close']),
                         ('hinglish', 'count', 3, 15, False))
        self.assertLess(check['average']['hi'], 0.25)         # the average alone said English

    def test_a_talk_video_and_today_s_rule(self):
        self.assertEqual(self.judge([self.ME] * 6)['language'], 'hinglish')
        self.assertEqual(self.judge([[0.6, 0.35]] * 2)['language'], 'hinglish')      # short: the average alone
        self.assertEqual(self.judge([[0.3, 0.65]] * 6)['language'], 'hinglish')      # English first, Hindi 25 %

    def test_english_with_an_odd_piece_stays_english(self):
        check = self.judge([self.GAME] * 15 + [self.ME], title='Alone in the dark, part 1')
        self.assertEqual((check['language'], check['close']), ('en', True))
        self.assertEqual(self.judge([self.GAME] * 16)['close'], False)
        self.assertEqual(self.judge([self.GAME] * 16, title='Hindi gameplay')['close'], True)  # hardly any talk?
        self.assertEqual(self.judge([self.GAME] * 30 + [self.ME] * 3)['language'], 'en')    # under the share
        two = self.judge([self.GAME] * 14 + [self.ME] * 2)
        self.assertEqual((two['language'], two['close']), ('hinglish', True))                 # just enough

    def test_no_speech_says_english_only_when_heard(self):
        from clipper import fetch
        check = fetch.judge_language([('en', 0.9), ('hi', 0.05)], [])
        self.assertEqual((check['language'], check['of'], check['close']), ('en', 0, False))
        self.assertEqual(fetch.judge_language([('ta', 0.6), ('en', 0.3)], [self.ME] * 4)['language'], 'ta')

    def test_the_title_tips_a_close_case_and_never_decides_alone(self):
        one = [self.GAME] * 15 + [self.ME]
        for hint in (dict(title='Lucia ne toh had kar di'), dict(title='GTA 6 (Hindi)'), dict(page_language='hi')):
            check = self.judge(one, **hint)
            self.assertEqual((check['language'], check['why'], check['close']), ('hinglish', 'title', True), hint)
            self.assertEqual(self.judge([self.GAME] * 16, **hint)['language'], 'en', hint)
        for title in ('To me, the man is a hero', 'Kill the boss', None):
            self.assertEqual(self.judge(one, title=title, page_language='en-IN')['language'], 'en', title)

    def test_a_live_stream_is_judged_over_its_pieces(self):
        first = self.judge([self.GAME] * 9 + [self.ME])
        self.assertEqual(first['language'], 'en')
        second = self.judge([self.GAME] * 9 + [self.ME], earlier=[first])
        self.assertEqual((second['language'], second['hindi_pieces'], second['of']), ('hinglish', 2, 20))
        third = self.judge([self.GAME] * 10, earlier=[first, second])
        self.assertEqual((third['language'], third['why']), ('hinglish', 'earlier in this live stream'))
        self.assertEqual(len(third['pieces']), 10)            # only its own places are saved
        from clipper import live
        self.assertEqual(live.language_so_far([{'project': 'live-a-p01'}, {'project': 'live-a-p02'}]),
                         ['--heard-before', 'live-a-p01', '--heard-before', 'live-a-p02'])

    def test_the_message_and_the_setting_win_without_listening(self):
        from clipper import fetch
        with mock.patch.object(fetch, 'detect_language', side_effect=AssertionError('not asked')):
            self.assertEqual(fetch.resolve_language('en', None), ('en', None))
            self.assertEqual(fetch.resolve_language('Hinglish', None), ('hinglish', None))

    def test_one_video_is_listened_to_once_and_told_how_to_change_it(self):
        from clipper import fetch
        heard = mock.Mock(return_value=([('en', 0.8), ('hi', 0.1)], [self.GAME] * 12 + [self.ME] * 3))
        out = io.StringIO()
        with mock.patch.object(fetch, 'detect_language', heard), mock.patch.dict(fetch.asked, {'title': 'x'}), \
                contextlib.redirect_stdout(out):
            self.assertEqual(fetch.resolve_language('auto', None)[0], 'hinglish')
            self.assertEqual(fetch.resolve_language('auto', None)[0], 'hinglish')       # basic mode asks twice
        self.assertEqual(heard.call_count, 1)
        self.assertIn('Hindi in 3 of 15 places', out.getvalue())
        self.assertIn('--lang en --retranscribe', out.getvalue())
        self.assertIn('--lang hinglish --retranscribe', fetch.check_line(
            {'language': 'en', 'hindi_pieces': 1, 'of': 16, 'close': True}))

    def test_fetch_and_the_quick_listen_share_one_answer(self):
        import runpy
        import warnings
        from clipper import fetch
        with mock.patch.object(fetch, 'main') as main, warnings.catch_warnings():
            warnings.simplefilter('ignore')            # runpy: the module is imported already, on purpose
            runpy.run_module('clipper.fetch', run_name='__main__')
        main.assert_called_once_with()

    def test_many_places_and_only_their_speech(self):
        import numpy as np
        from clipper import fetch
        sr = fetch.SR
        for minutes, places in ((0.4, 1), (6, 6), (16, 16), (150, 16)):
            seen = []

            def speech(x, *a, **kw):
                seen.append(len(x))
                return [{'start': 0, 'end': min(len(x), 40 * sr)}]
            model = mock.Mock()
            model.model.detect_language.return_value = [[('<|hi|>', 0.7), ('<|ur|>', 0.1), ('<|en|>', 0.2)]]
            with mock.patch('faster_whisper.WhisperModel', return_value=model), \
                    mock.patch.object(fetch, 'model_path', return_value='base'), \
                    mock.patch('faster_whisper.audio.pad_or_trim', side_effect=lambda x: x), \
                    mock.patch('faster_whisper.vad.get_speech_timestamps', side_effect=speech):
                ranked, pieces = fetch.detect_language(np.zeros(int(minutes * 60 * sr), np.float32))
            self.assertEqual(len(seen), places, minutes)
            self.assertEqual(pieces, [[0.8, 0.2]] * places)
            self.assertEqual(ranked[0][0], 'hi')
            heard = model.feature_extractor.call_args[0][0]
            self.assertLessEqual(len(heard), 30 * sr)

    def test_a_video_with_almost_no_speech(self):
        import numpy as np
        from clipper import fetch
        model = mock.Mock()
        model.model.detect_language.return_value = [[('<|en|>', 0.9), ('<|hi|>', 0.05)]]
        with mock.patch('faster_whisper.WhisperModel', return_value=model), \
                mock.patch.object(fetch, 'model_path', return_value='base'), \
                mock.patch('faster_whisper.audio.pad_or_trim', side_effect=lambda x: x), \
                mock.patch('faster_whisper.vad.get_speech_timestamps', return_value=[]):
            ranked, pieces = fetch.detect_language(np.zeros(600 * fetch.SR, np.float32))
        self.assertEqual((ranked[0][0], pieces), ('en', []))


if __name__ == '__main__':
    unittest.main()
