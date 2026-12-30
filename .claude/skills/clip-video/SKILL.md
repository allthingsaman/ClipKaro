---
name: clip-video
description: Turn any long video (YouTube link or local file) into ready-to-post vertical short-form clips for YouTube Shorts, Instagram Reels and TikTok. It downloads and transcribes the video, picks the best self-contained moments, cuts and face-reframes them to 9:16, and optionally adds a simple clean edit (smooth zooms, word-by-word captions in the creator's brand colours, 1-2 subtle whooshes). Use whenever the user pastes a YouTube/video link or video file and wants clips, shorts, reels, TikToks, highlights or "the best moments", even if they only say "clip this", "cut this up" or "make shorts from this".
---

# Clip Video

Turns one long video into several vertical shorts. **You (Claude) are the editor who picks the
moments**; the scripts in this repo do the download, transcription, cutting and rendering.
Everything runs locally and free: no API keys and no uploads.

All commands run from the repo root with `python run.py ...` (it uses the repo's own `.venv`).
On Windows use `python`; on macOS/Linux use `python3` if `python` isn't found.

## 0. Setup (first time only)
If `.venv/` doesn't exist, run `python install.py` (it finds an NVIDIA graphics
card by itself and sets it up). If it reports a missing ffmpeg/Node, show the user the exact install command it printed,
and ask them to run it and restart the terminal.
Install Remotion (`python install.py --remotion`) only if the user asks for the Remotion engine.
`settings.json` holds the user's defaults (language, model, device, Hinglish caption script).

## Modes: standard, deep, quick
Every mode makes clips the same way after picking (posting texts, captions that fit, Roman Hinglish,
game voices, break screens, cut, edit). They differ only in how the moments are picked:
- **Standard** (the default): reader helpers for long videos, the blind critic, the repair round.
- **Deep** (the README also calls it "advanced mode"): standard plus deep clips (section 2d). When the
  user's message asks for deep clips ("deep clip this", "advanced mode", "advanced"), or
  they answer yes to the deep-clip question for a video over 21 minutes (step 1).
- **Quick**: **only when the user asks for it**, in the message or in "My preferences": "quick",
  "quick mode", "basic", "basic mode", "fast", "jaldi", "use fewer tokens", "use less usage", "save my
  limit", "kam tokens".
  Never choose it yourself. Then don't ask the deep-clip question; pass `--mode quick` to `parts`;
  read the transcript yourself (step 2, "Quick mode"), with no helpers, no critic, no repair round,
  no deep pass and no caption check (2c). About v1.1's Claude usage.
  **Basic mode also listens the fast way** (a long Hindi or Hinglish video on an NVIDIA card): pass
  `--mode quick` to `fetch` as well, and hear the picked clips carefully before anything else is made
  from them (step 2a-0). Standard and deep never: run `fetch` without `--mode quick` for them.
- Quick and deep both asked: deep clips need the standard read, so say so in one line and do deep.
- **Compilations across videos** (section 9) are deep (advanced) mode only.

## 1. Get the transcript
The user only has to say "clip this: <link>". Everything else has a default: the mode (standard),
how many clips, what kind of video it is, and (for long videos) one question about deep clips.
**Always on** (every mode, nothing to ask): pause cutting, no captions on made-up words, captions off
faces and the apps' buttons, the sound-peak limit, emojis (unless "no emojis": `edit --no-emoji`),
the "© Channel" credit bottom left on clips from a link ("© twitch.tv/name" for Twitch and Kick; unless "no credit": `edit --no-credit`),
and the user's logo (bottom right) and outro from `brand/` when the files are there (unless "no logo" /
"no outro": `edit --no-logo` / `--no-outro`). "With credit" / "with logo" / "with outro" in the message:
`edit --credit` / `--logo` / `--outro` (the credit can be off in the user's settings).
**A brand named in the message** ("Brand: mychannel", "use my anime channel's brand"): each folder inside
`brand/` is a brand with its own logo, outro and credit text.
- **First, before `fetch`:** `python run.py brands <name>` (add `--no-logo` when the message says "no logo").
  If it fails, stop and tell the user its message (the brand isn't there, or which folder its logo goes
  in). Don't download, and don't pick another brand.
- **At the edit:** `python run.py edit <project> --brand <name>`. It uses only that brand's files, and its
  credit text takes the place of "© Channel" (on the user's own files too).
- **Remembered:** the video keeps its brand, and each clip keeps a "no logo" / "no credit" / "no outro",
  so later edits of the same project need no option again. "Brand: none": `edit --brand none`.
- No brand in the message: pass no `--brand` (the files right in `brand/`, or nothing, as the user set it up).
Nothing censored: bold, taboo and A-rated moments are kept
and rank higher, every word is heard, and abusive and taboo words are written with stars in captions
and posting texts, "F******" (unless "no stars": `edit --no-stars`; `references/editing.md`).
**Only when named** (in any message, or in "My preferences"): **"hook title"** (write `hook_text` for
each clip, then `edit --hook-title`), a caption look, and **"b-roll"** (step 5b). Without "hook title": no
`hook_text`; without "b-roll": no `broll` marks.
**Decorated clips** (gameplay and unscripted entertainment only; never podcasts, interviews, talks, film reviews,
tutorials or scripted videos): a meme, the face large, a frozen or grey moment where a moment needs it (step 4b).
On by itself in standard and deep mode; in quick mode **only when the message asks** ("with decoration",
"decorate them", "with memes": `parts --decorate yes`); never in live clipping. **"No decoration"** / **"plain
clips"**: `parts --decorate no` (the video remembers it). settings.json `"decorate"`: `"auto"` / `"off"`.
**Sound cleaning, only when named, in any mode:** **"voice cleaning"** ("clean my voice", "clean the voice",
"my mic was bad"): `edit --voice-cleaning` (Sidon rebuilds the voice; about as long as the clip; downloads
493 MB the first time, say so). **"noise removal"** ("remove noise", "background remover", "remove the
background noise"): `edit --noise-removal` (DPDFNet; the voice as recorded; about 20 s a clip; 15 MB the
first time). "Only my voice" / "no game sound": add `--keep-db off`; "keep the game louder": `--keep-db 6`.
The video remembers it (kit.json): later edits of its clips need no option; "no sound cleanup":
`--no-sound-cleanup`. Never suggest or use a cleaner on your own, even when the sound is bad: at most
mention once in the report that "voice cleaning" exists. Transcription always uses the original sound.
**Eagle Eye** (moments the picture shows and the words don't: a rescue, a chase, an explosion, a silent
reaction on the webcam): **on by itself for gameplay and live streams in standard and deep mode**. Only when
named ("eagle eye", "with eagle eye") in quick mode and on every other video (a podcast, a vlog), in any
mode: pass `parts --eagle-eye yes`; that video then gets frame sheets, close-ups and `events` like gameplay.
"No eagle eye": `parts --eagle-eye no`. Never in live clipping. settings.json `"eagle_eye"`: `"auto"` /
`"on"` / `"off"`.

**First, a quick look** (a few seconds, nothing is downloaded):
```
python run.py info "<youtube url or path to a video file>"
```
It prints the length, whether YouTube says it was a live stream or gameplay, and a `deep clips:`
line. Then start `fetch` (below) in the background, and while it runs:
- **Deep clips.** If the `deep clips:` line says **ASK THE USER NOW**, the user didn't ask for quick
  mode, and their message didn't already say (yes: "deep clip", "go deeper", "use deep clipping",
  "deep pass"; no: "no deep", "only normal clips"), ask once with AskUserQuestion: "This video is 1:40:09 long. Do you
  want deep clips too? They join moments that are far apart into one story (a question and its
  answer 40 minutes later). It takes about 10-15 more minutes." Options: "Yes, deep clips too" /
  "No, regular clips only". If you can't ask (no answer comes), make regular clips only and say at
  the end that "deep clip this too" adds them later. settings.json `"deep_clips"`: `"ask"`
  (default), `"always"` or `"never"`.
- **How many clips.** Read the user's message (and "My preferences" in CLAUDE.md) for a number: "at
  least 10" / "kam se kam 10" / "minimum 10" -> `--at-least 10`; "at most 5" / "max 5" / "only the 3
  best" -> `--at-most 5` / `--at-most 3`; "give me 8 clips" / "8 clips" -> `--clips 8`; "no limit" / "as many
  as possible" / "jitne ho sake" / "100+" / "more than 100" -> `--no-limit` (with a number too:
  `--no-limit --at-least 100`): every decent moment with no cap, and each reader brings up to 20 ideas. No number ->
  nothing: every decent moment, from 3 up to 8 (as v1.1) or, for long videos, about one per 7
  minutes, at most `"max_clips"` from settings.json. You pass these to `parts` in step 2.

```
python run.py fetch "<youtube url or path to a video file>"
python run.py fetch "<...>" --mode quick      # only when the user asked for quick / basic mode (and not deep)
```
- **`--mode quick`** (basic mode): a long Hindi / Hinglish video is heard the fast way, in about a quarter
  of the time (the picked clips are heard carefully later); `fetch` prints `listened: the FAST way`. Those words only serve to find the moments: they can
  miss words, mostly shouts, and no caption is ever made from them (step 2a-0). English videos, a computer
  without an NVIDIA card (or a card with no room) and `"basic_listening": "careful"` in settings.json
  listen as in every mode. When the same video is later asked for in standard or deep, run `fetch` again
  without `--mode quick`: it says so and listens to the whole video again, carefully; say so in one line.
- A **local file** works the same as a link: pass its full path in quotes, e.g.
  `python run.py fetch "C:\Users\me\Videos\my talk.mp4"`. Nothing is uploaded or copied; `cut`
  reads the file in place, so it must stay where it is until the clips are done.
- **Only part of the video** ("only the first hour", "ignore everything after 1 hour", "from 20:00 to
  1:10:00", "pehle ek ghante ka hi"): add `--to 1:00:00`, or `--from 20:00 --to 1:10:00`. Only that part
  is written down (faster, and nothing outside it can become a clip); every time stays on the full video's
  clock, so the rest of the steps are the same. The transcript's header says which part.
- This downloads the audio and transcribes it with word timestamps (Whisper). On an
  NVIDIA GPU it takes a few minutes even for a long video; on the CPU, roughly 1/4 to 1/2 of the
  video's length for English and 1-4x the video's length for Hindi/Hinglish (bigger
  model). Run it in the background for long videos and tell the user roughly how long it will take.
  For a YouTube link the video (max 1080p) downloads at the same time; `cut` needs it anyway.
- At the end it looks at the picture (`run.py kind`, about 30 s per hour of video) and prints what
  kind of video it is:
  - **live stream** (YouTube says it was live, or a break screen sits in the middle) and/or
    **gameplay** (YouTube's Gaming category, or a webcam overlay near the side);
  - **break screens**: "Starting soon", "Be right back", stream ending: the picture stands still and
    nobody is on cam. Their lines (often song lyrics from the break music) are left out of
    transcript.txt and the parts, with one `# ===== BREAK SCREEN ... =====` marker line instead. A
    pause menu or map with the streamer talking in the cam is real video and stays.
  When breaks were found, look at `output/<project>/breaks.jpg` once (one picture per break).
  **Private details** (an email address spelled out, a phone number said out loud; gameplay and streams,
  or every video with `"private_details": "all"`) are left out the same way (`# ===== PRIVATE DETAILS ...
  =====`), and `cut` takes those seconds out of any clip that touches them; say where they were in your
  report, without repeating them. If one
  is real video after all, `python run.py kind <project> --keep 2` shows its lines again.
  Live streams and gameplay get the **stream rules** (section "Live streams and gameplay" in
  `references/picking-moments.md`); the part files carry them too.
- It prints the project name, the detected language and the transcript path:
  `output/<project>/transcript/transcript.txt`.
- If YouTube blocks the download ("confirm you're not a bot"): ClipKaro tries again by itself with a
  cookies file in the ClipKaro folder (`cookies.txt`, the extension's `www.youtube.com_cookies.txt`, or
  settings.json `"cookies_file"`), only when YouTube asks. Without one, the error prints the 3 steps to make
  it: give the user those steps, wait, then run `fetch` again. Never read a browser's cookies yourself.
  On Windows, `--cookies-from-browser` fails for Chrome, Edge and Brave (they lock their logins: "DPAPI");
  only Firefox works there. On Mac/Linux, `--cookies-from-browser chrome` (or firefox / edge) works too:
  ask which browser they use. Details: `docs/troubleshooting.md` ("YouTube asks you to sign in").
- The language is detected automatically. **Hindi/Hinglish** gets `language: hinglish`: Hindi in
  Devanagari, English words in Roman. Read `docs/hinglish.md` for those videos. If the user
  says what language the video is in, pass it: `--lang hinglish` or `--lang en`.
- `fetch` also prints a `language check:` line ("Hindi in N of M places"). When it says **a close one** (and the
  user didn't name the language), read the first 20 or so lines of transcript.txt before going on. When they make
  no sense for the title (made-up sentences, a language the channel doesn't speak), run `fetch` again with the
  other language it names and `--retranscribe`. Never ask the user about it.

## 2. Pick the moments (your job)
Read `references/picking-moments.md` first (plus `docs/hinglish.md` for a Hindi/Hinglish
video). Then plan how to read the transcript:
```
python run.py parts <project>                    # no number asked: ClipKaro decides
python run.py parts <project> --at-least 10      # or --at-most 5, or --clips 8 (exactly)
python run.py parts <project> --deep yes         # record the user's deep-clip answer (yes / no)
python run.py parts <project> --mode quick       # only when the user asked for quick mode
python run.py parts <project> --eagle-eye yes    # the message said "eagle eye" ("no eagle eye": --eagle-eye no)
python run.py parts <project> --decorate no      # "no decoration" / "plain clips" (asked for in quick mode: yes)
```
`parts` remembers the number, the deep answer, the mode and the Eagle Eye word in project.json, and prints
`-> clips: 3 to 13`, `-> mode: ...`, `-> deep clips: ...` and `-> eagle eye: ...`. When it says
**`eagle eye: on ... Start python run.py eagle <project> in the background NOW`**, start that first (in the
background, no Claude usage; a few minutes for a long stream) and go on with the readers while it runs. **Deliver every decent clip in that range, best first** (deep clips count
too): at least the lower number, more up to the higher one when the video has them, never padded
with weak ones. The owner posts almost any decent clip, so don't hold good ones back. With "at
least N" from the user, never fewer than N.

**One part** (up to about 28 minutes of Hinglish, longer for English): read `transcript.txt` in
full. Look at the words around the **lively spots** `parts` printed (laughs, both talking at once;
the detector can be wrong, so judge them only by the words). Lines may carry **hints** from the sound
and picture: `[laughter ~2 s]`, `[voice raised]`, `[shouting]`, `[explosion]`, `[big action on screen]`,
`[a silent laugh on screen ~2 s]` (podcasts: someone on camera cracks up without a sound; cut shows both people then),
and in gameplay `(other voice)` before a line that isn't the streamer's (a game character, or a friend on voice chat). They show where to look; the words
decide; never quote them, and no hint is no reason to skip a moment. In gameplay, build clips around
the players' own lines (friends on voice chat count like the streamer), not the game's scripted ones. A
line of its own like `[on screen: FAILED]` or `[on screen: WASTED]` is the game's game-over screen: look
for a **"boast, then fail" story** it pays off (`references/picking-moments.md`, that section: only when
it's funny; up to 6 pieces within 10 minutes, the screen a piece by its own times, in `keep_whole`). A video
fetched before v2.9 gets the screens with `python run.py gameover <project>`. A video fetched before v2.3 gets them with
`python run.py hints <project>` (skip it in quick mode). Write a **shortlist of about twice
the clips you'll make** (`parts` prints the number) to clips.json, in the normal format, then
let the critic judge them (section 2a).

**Several parts** (long videos): don't read the whole transcript at once. The file reader stops at
256 KB, and long reads get skimmed; never use `allow_large` for it. Instead:
1. Tell the user, e.g. "Reading the video in 6 parts at once; this takes a few minutes."
2. Start one **`clipkaro-part-reader`** helper per part, **all in one message** (Agent tool,
   subagent type `clipkaro-part-reader`, prompt e.g. "Part 3 of 6:
   output/<project>/parts/part-03.txt"). Don't run them while `fetch`, `cut` or `edit` is running
   (memory). Without helpers, read the parts one at a time as `references/reading-parts.md` says,
   writing each `part-NN.json` before reading the next.
3. `python run.py topics <project>` joins the answers and checks every quote. If it names a part
   to redo, run only that part's helper again and pass it the problem lines. If it lists **focus
   files** (a line from the creator's teaser, or a "most replayed" peak, that no candidate covers),
   start one `clipkaro-part-reader` per focus file, all at once, then run `topics` again. Videos
   without a teaser or a replay curve simply have none.
3b. **Frame sheets (gameplay and live streams, or any video with Eagle Eye; `parts` printed `-> frame sheets`).**
   The readers got a sheet of frames (one every 10 s) with their part and named spots worth a closer look. Run
   `python run.py zoom <project>`: it makes close-ups (one frame a second) and packets, and with **Eagle Eye**
   also `frames/eagle-batch-NN.txt`: the moments the picture scan found that no reader named (loud and busy
   with few words, the webcam moving while the streamer is quiet, gunfire or a blast in the sound), three to a sheet (it waits for the scan if
   it still runs). Start one **`clipkaro-eventfinder`** helper per packet, zoom and eagle packets alike, all at
   once (without that helper type, a general helper told to follow `.claude/agents/clipkaro-eventfinder.md`;
   they can run next to the critic), then `python run.py zoom <project>` again: it lists the events worth a
   clip (frames/events.json). After the final clips.json comes `run.py events` (section 2a-1).
4. Read `topics.txt` (the topic map; look at its CHECK FIRST list). Then let the critic judge
   **all** candidates (section 2a) and pick from its list.

Good clip ideas are self-contained (hook → story → payoff, 25–60 s ideal), in the clips.json
format of `references/picking-moments.md`. Prefer continuous ranges; splice only when it clearly
makes a better short. **Hook first** (`references/picking-moments.md`, that section; every mode and
video length): when a moment's best hook was said after its setup, open on the hook, then the setup,
then the rest; a hook of 5 s or less plays twice (again in its own place). **"No hook first"** in the
message: every clip of this video keeps the order said (pick the critic's `~plain` versions; for every
video: settings.json `"hook_first": "off"`). **"Clip 3 in normal order"** after the clips are made:
`echo '{"order": "normal"}' | python run.py studio <project> --clip 3 --apply -` makes only that clip
again in the order said (`{"order": "hook"}` puts the hook back; `--undo` works too).

**Quick mode** (only when the user asked for it): no helpers and no critic. One part: read
`transcript.txt` in full. Several parts: read the part files yourself, one at a time and in order
(only each file's YOUR STRETCH is new; the rest is overlap), and note the best moments as you go,
with their exact times. Then pick straight into the **final** clips.json, following
`references/picking-moments.md` (hook first, payoff last, tight cuts, its quality checklist), with
every clip's `caption`, `post` and `clarify` as in step 6 of 2a. Also list up to 8 runner-up ideas
you'd cut next under `"spare"` in clips.json (`[{"title", "ranges", "score"}]`, no posting text), so
"more clips" later works without reading again (section 7). Skip 2a and 2d; apply the misheard
words you noticed yourself (2e); then 2b, 3, 5 and 6 as usual. In the results table give your own
score (1-10) instead of a clip score. Hook first in quick mode: only hooks of 5 s or less (played
twice, or once with settings.json `"short_hook": "once"`); a longer hook or your own order needs the
critic and the judges, so not in quick mode.

**When `fetch` listened the fast way**, this first clips.json holds only what picking needs: `id`,
`title`, `ranges` (and `keep_whole`) and your score, plus `"spare"`. The words are rough: don't quote
them anywhere. Step 2a-0 comes next, and after it the rest of each clip.

## 2a-0. Basic mode: the picked clips heard carefully (only when `fetch` listened the fast way)
Right after clips.json (and after `events`, step 2a-1, when there are events):
```
python run.py hear-clips <project>
```
It hears every picked range, and 8 s around it, with the same steps as a standard run (from a few minutes
to about 20 for 30 clips of a gameplay stream; run it in the background), puts those words in place of the quick ones, and prints each clip's words and
any border warning. **Now** write each clip's `hook`, `caption`, `post`, `emphasis`, `emoji`, `clarify`
and `sfx` from those words, and fix a range that starts or ends badly (`run.py find`, then
`cut --check`). Run `hear-clips` again after any change to a range and after `more --add` (it only hears
what is new). `romanize`, `captions`, `rehear`, `cut` and `edit` stop with a message until it has run.

## 2a. The critic: a blind second opinion (standard and deep modes)
```
python run.py critic <project>
```
It writes 3 packets in `output/<project>/critic/`: every clip idea (all candidates of a long
video, or the shortlist in clips.json) in a different random order each time, with neutral
labels, sound markers like `[laughter ~2 s]` and the words right after each clip. The critic never
sees your scores, titles, the replay curve or anything about the channel.
1. Tell the user, e.g. "A second editor is checking all 20 ideas, three times; a few minutes."
2. Start **3 `clipkaro-critic` helpers at once, in one message** (Agent tool; prompt e.g.
   "Run 2 of 3: output/<project>/critic/run-2.txt"). If that helper type isn't available, start
   general helpers with: "You are the ClipKaro critic. Read .claude/agents/clipkaro-critic.md;
   everything after its front matter is your instructions. Run 2 of 3: <file>". Don't run them
   while `fetch`, `cut` or `edit` is running (memory). Without helpers, judge the runs yourself
   one at a time, writing each `run-N.json` before reading the next packet.
3. Run `python run.py critic <project>` again. If it names a run with problems, run only that
   helper again and pass it the problem lines. It writes `critic.txt`: every idea **ranked by clip
   score, best first**, with the critic's reasons, and notes: `fix?` (needs earlier context, or the
   payoff comes after the cut) and `check` (the runs disagreed). Notes are for the repair round;
   the critic never throws a clip away (in the user's blind check, clips it would have dropped were
   ones they'd post). The score ranks clips **within this video**; calm, informative clips are fine.
4. Pick the final clips from the top: every decent one within the range `parts` printed
   (`-> clips: 3 to 13`), at least the lower number. An idea that opens on a hook said later was judged
   in each of its orders; `critic.txt` lists only the winner, marked `[hook first, played twice]` etc.,
   with an `orders:` line: copy its ranges and its id as `"from"` (e.g. `"s3~plain"`). **Overlaps** (settings.json `"overlap_clips"`, default
   `"streams"`, the owner's choice): in **gameplay and streams** two clips may share seconds when they clearly
   differ (a short and a long cut of one moment, a joined clip): keep both, the owner picks what to post;
   never near-copies (most of the longer one the same) and at most 3 clips per moment (`cut --check` names
   both). In **every other video** (podcasts, talks), of clips that overlap at all, keep the better one.
   `"allow"` / `"avoid"` make it the same everywhere. At most one per topic unless the ideas clearly differ; if a third of a long video has no pick but
   holds one ranked in the top quarter, swap it in for the weakest pick. A confident voice is not
   content: read close calls yourself.
5. **Repair round (once, when it helps).** Like an editor after notes, fix the clips you'd pick (or
   good ones just below) that have a `fix?` or `trim?` note, a false start, or a weak hook:
   - "never says who / what" or a teaser with no answer: add the short line that names it or
     gives the answer, as a second piece in the order it was said (or as the hook first); when that
     line is far away, add a `clarify` note instead ("इस movie" -> [Ramayana] in the captions);
   - **`hook?` note** (a stronger opening line is said later in the clip, and what comes before it is
     worth keeping), or the same by your own read: add the `try` version it prints to the shortlist,
     with the same `"from"` (the hook first, then the clip; a hook of 5 s or less plays twice). The
     critic then judges it in each order next to the clip as it was, and the best wins. When what comes
     before is only warm-up, start later instead (next point);
   - opens on "जो / वो / so my point was", a false start or a slow line: start where the subject
     is named, at the second take, or at the suggested stronger start;
   - the payoff comes after the cut, or the sentence goes on: end at the end of **that** thought,
     its last sentence, not later; if that is more than ~10 s away, end the first piece earlier and
     add only the payoff line as a second piece;
   - two halves of one story: join them (2–3 pieces, in the order said);
   - **tighten** (`trim?` notes, and your own read of every clip you pick): start on the hook (cut a
     warm-up lead-in), end on the payoff (cut after-thoughts and restating), and cut detours out of
     a long answer as pieces in the order said, so it still plays like one take. Never cut the hook
     line, a line the payoff needs, a funny line or a reaction; never end before the speaker
     finishes the point.

   **Every second you keep or add must carry something.** Of two cuts that say the same thing, keep
   the shorter. (The owner's blind test, Nov 2026: where both versions cut the same moment, the
   tighter cut won 8 of 8; the longer one only wins when its extra seconds are funny or needed.)
   Follow "Never change what someone meant" in `references/picking-moments.md`. When you changed
   any clip, write a shortlist to clips.json (your picks, with the repaired versions; at most 16, or
   twice the lower number of the range when that is more), **each with `"from": "<its id in
   critic.txt>"`**, repaired versions included: a repaired clip then keeps its place in the new
   ranking (a second look never costs a clip its rank; critic.txt says "kept its place") and
   `cut --check` knows the new ranges are on purpose,
   run `python run.py critic <project> --fresh --from clips`, start the 3 helpers again and pick
   from the new `critic.txt`. Skip the round when the top clips have no notes.
6. Write the final clips.json: each clip with `"from": "<id>"` (e.g. `"p3-c1"`, or `"s3"` for the
   third clip of a shortlist; after a repair round, the original id it had in the shortlist), its `ranges` exactly as listed (and its `keep_whole` when the candidate has one: the pieces without words of a "boast, then fail" story), `"clip_score"`, its `"hook_text"` only when the user asked for a hook title (the 3-6 word title on screen for the first seconds), and its posting text:
   `"caption"` and `"post"` (YouTube title + description, Instagram caption, Facebook caption;
   `references/picking-moments.md`). Every clip needs them, long videos included: the part
   readers' candidates have none, so write them here. A clip that says "इस movie" / "he" / "वो" and
   never names it gets a `clarify` note (`references/picking-moments.md`). The critic's caption fixes
   come last (2e).
7. **The meaning check for hook-first clips** (v2.18): `python run.py honesty <project> --clips`. It
   makes a packet for each clip that opens on a hook of more than about 6 s played only once (one judge)
   or plays its pieces in its own order (three judges); clips played twice and short cold opens need none
   ("no clip needs the meaning check": go on). Start the judges it lists, all at once
   (`clipkaro-honesty`, prompt e.g. "Role: viewer. Packet: output/<project>/honesty/clip-3.txt"), then
   run it again: a rejected clip goes back to the order it was said, in clips.json, by itself (tell the
   user which and why; its `honesty_note` keeps the judges' reason: if that names a piece opening on a word
   that points at cut words, "vah", "isliye", fix its range in the order said too); one objection of three
   keeps the clip with an `honesty_note` (say it in your final message). `cut --check` warns about a
   hook-first clip that hasn't had its check.

## 2d. Deep clips (when the user said yes)
When the user asked for them ("deep clip this: <link>", "clip this, then go deeper", "use deep
clipping"), said yes to the question in step 1, or settings.json says `"deep_clips": "always"`
(`parts` prints `-> deep clips: yes`): first make the
regular clips as usual, then join moments that are far apart into one story (a question and its
own answer 40 minutes later, a narrator's opening line and the story's payoff). Rules and formats:
`references/deep-clips.md`. A short video needs a topic map first: start one `clipkaro-part-reader`
for `parts/part-01.txt`, then `python run.py topics <project>`.
1. `python run.py deep <project>` writes `deep/map.txt`. Start one **`clipkaro-thread-finder`**
   helper on it (prompt: the map's path). It writes `deep/threads.json`.
2. `python run.py deep <project>` again: it checks the threads and writes one `deep/thread-NN.txt`
   per thread. Start one **`clipkaro-composer`** per thread file, all at once.
3. `python run.py deep <project>` again: it checks the joined clips (quotes, order, no ads or
   montage teasers, not a regular clip's core) and writes `deep/candidates.json`, each deep clip
   with its own best continuous version ("twin").
4. `python run.py critic <project> --from deep` and 3 `clipkaro-critic` helpers, as in 2a. A deep
   clip goes on only if it scores at least as high as its twin.
5. `python run.py honesty <project>`: for each packet, start 3 **`clipkaro-honesty`** helpers at
   once, one per role (prompt e.g. "Role: viewer. Packet: output/<project>/deep/honesty/d1-c1.txt").
   Run it again to merge: two or more fail / unsure reject the clip (never override that); one
   keeps it with a `check` note quoting that judge.
6. `python run.py deep <project>` again: `deep/report.txt` lists the kept deep clips. If it
   ends with **REPAIR ROUND**, do it once: for each listed clip whose judges name something a few
   seconds fix (a cut "but..." or "just kidding", the question it answers, a piece starting on
   "he / वो"), write `deep/repairs.json` (`references/deep-clips.md`, "Repair round"), run `deep`
   again, then `critic --from deep --fresh` with 3 critics, `honesty` (judges for the new packets
   only) and `deep` once more. Never repair a repair; skip clips the judges call twisted at heart.
7. Add the kept deep clips to
   clips.json as extra clips (a boast-fail story with its `keep_whole`), each with `"deep": {"moments": [...], "source_line": "From 2 moments of
   the full video: 0:08 · 22:53"}`, a real `caption` that ends with "Full video: <link>", and a
   `post` block written like any other clip's. The source line is for the owner (say it in your
   report); it never goes in a title, caption or description (`"joined_note": true` puts it back).
   `cut` shows each jump across time with a short flash. When a kept clip has an
   `honesty_note` (one judge objected), tell the user that judge's reason in your final message.
New helper types appear after Claude Code restarts; until then start general helpers and tell
them to read `.claude/agents/<name>.md` (everything after its front matter is their instructions).
"No deep clip" is a normal, honest answer: say so plainly.

**Get exact times.** A transcript line can hold several sentences. When your hook or payoff
starts or ends **inside** a line, look up the exact word time instead of using the line's time:
```
python run.py find <project> "the thing that separates"     -> start 457.35 ...
python run.py find <project> "never give it to you"         -> ... end 474.95
```
Use the `start` of the hook's first words and the `end` of the payoff's last words. Otherwise a
clip can open with leftover words from the previous sentence.

Before moving on, show the user a short table: #, title, length, hook line, clip score (e.g.
"8/10 Strong"), and for a clip that opens on a hook said later, its order ("hook first, played twice"). Below it, one line on what the repair round fixed (e.g. "2 clips repaired: one
now names who he is, one ends on the answer"), and this line: "Clip scores judge how well-made
each clip looks from its words and sound; they are not a prediction of views."
List clips the critic tagged `check-facts` with the claim to check (the user decides before
posting). Don't wait for approval unless they asked to review picks first. Keep going.

## 2e. Caption fixes (last, after the deep pass if there is one)
Apply the critic's **caption fixes** (misheard words, e.g. "farts" -> "fads") for the picked clips,
and any misheard word you notice yourself (a game's own on-screen subtitles are the best check):
```
python run.py fixword <project> "farts" "fads"              # every place it was heard
python run.py fixword <project> "cycle path" "psychopath"   # a phrase, even into fewer words
python run.py fixword <project> "bow" "boat" --at 2107.5    # only the place nearest that second
```
It keeps the times, rebuilds the sentences and transcript.txt, and names the clips to cut and edit
again. The first fix saves `words-before-fixes.json`: the deep pass and the topic map match quotes
against the words as first heard, so fixes never break them.

## 2a-1. Events into the clips (gameplay and live streams with frame sheets; every mode)
After the final clips.json, when `run.py zoom` found events:
```
python run.py events <project>
```
A picked clip that starts on a reaction now starts 1.5 s before its event (the event plays whole, with no
pause cuts in it); an event no clip shows becomes a new clip. For each, look at `frames/exact-<id>.jpg`
(4 frames a second around the event): set the clip's `"event_at"` to the frame where it starts and put its
`"sfx"` cue on that second; write the posting text (title, hook, caption, post) of every new clip.
**Keep the new event clips** (with Eagle Eye on, v3.4): a big moment on screen, or a reaction seen on the
webcam, is a clip idea like a spoken one, even with few or no words from the streamer. Never drop one for "no
reaction in the words" or "only game dialogue"; drop only a near-copy of another clip or one the frames show
is nothing (walking, a menu). Its words may be few: give it emojis and sound on what is seen.
In quick mode, read the sheets yourself with the parts, write `frames/look_closer.json` (a list of
`{"at", "where", "why"}`), and look at the close-ups yourself: write each packet's answer in the
eventfinder's format (with Eagle Eye named in quick mode, its eagle packets too).

## 2a-2. Careful listening (noisy Hindi / Hinglish streams and gameplay; every mode, never in live clipping; after the final clips.json, before 2b)
(In basic mode with the fast listen, `fetch` says `careful listening: the picked clips are checked after
hear-clips`: there is no second hearing of the whole video then, and these two commands run as always.)
When `fetch` printed `-> careful listening:` with a second hearing, three voices and game sound have
garbled the transcript, so the words get checked properly before the caption check:
```
python run.py rehear <project>       # two more speech models hear every picked clip; writes wordcheck/batch-NN.txt
```
Start one **`clipkaro-wordcheck`** helper per packet, all at once (prompt: the packet's path; without that
helper type, a general helper told to follow `.claude/agents/clipkaro-wordcheck.md`). Then:
```
python run.py wordcheck <project>    # fixes where the hearings agree; no captions on the doubts
```
It never writes a fix that adds or drops a "nahin" (those words get no caption instead), brings back
the captions of players' English lines the game-voice rule hid, and drops game lines it let through.
Report the counts it prints. `"careful_listening": false` in settings.json turns this off; with
`"unsure_words": "ask"` the doubts go to `word-check.json` for the owner instead of losing their captions:
tell the owner how many, and that he writes what was really said in "correct" ("-" for no caption, empty
if it was right). When he says **"word check done"**: `python run.py wordcheck <project> --answers`, then
romanize (Hinglish), cut and edit only the clips it names.
Then romanize (2b) and do the caption check (2c) as usual.

## 2b. Roman Hinglish captions (Hindi/Hinglish projects only)
Skip this for other languages, or if settings.json has `"hinglish_captions": "devanagari"`.
```
python run.py romanize <project>
```
It adds every Hindi word of the picked clips to `output/<project>/romanize.json` with an empty
value and prints the clips' text. Fill in every value following the spelling style in
`docs/hinglish.md` (write the whole file back, keys unchanged), then run it again until it
prints the finished Roman caption text. If you change clips.json later, run it again.
A video written down by the **Hinglish model** (with an NVIDIA card, since v2.3) is already in English
letters: `romanize` then lists its rarer English-letter words once. Add the ones the house style spells
differently to romanize.json (`"vichaar": "vichar"`), and run `python run.py romanize <project> --checked`.

## 2c. Caption check (standard and deep mode; skip it in quick mode)
Speech models mishear, most of all Hinglish with an accent: "sorry" comes out as सारी ("saari"), a
name comes out wrong, a word is bent by the accent. Before cutting, read every picked clip's captions
the way a viewer will:
```
python run.py captions <project>
```
It prints each clip's captions as they will show (English letters for Roman Hinglish; made-up words and
game characters' lines already left out), one line per transcript line with its start time, and the
transcript's own words in brackets when they look different. With what the video is about in mind (its
title, the game, the people in it), fix **only clear mishearings**:
```
python run.py fixword <project> "सारी" "sorry" --at 898.6
```
- an English word heard as a Hindi look-alike ("sorry" -> सारी, "phone" -> फून), or the other way round;
- a name: a game, a game character (GTA, Wukong, Franklin, Trevor), a person (a host's or guest's name),
  a place or a brand (PS5, iPhone), spelled the way it is really written; the video's title helps;
- a number said in words, when it is an amount, a count, a year, a price, a score or a percentage:
  write the digits ("दो हजार तेरा" -> 2013, "पांच लाख" -> 5 lakh, "eleven kills" -> 11 kills,
  "चालीस percent" -> 40%). A phrase becomes one word: `fixword <project> "दो हजार तेरा" "2013" --at <s>`.
  Never when it isn't a number in meaning: "एक दिन" (one day, a day), "ek baar", "do-teen log" (a few
  people) stay as they are;
- a word bent by the accent where the meaning is certain.
- in gameplay, a line marked **"(hidden: game voice)"** gets no caption. When it is clearly one of the
  players (a friend speaking English, a reply in the conversation: "Thank you", "Ok ok look"), add
  `"show_captions": [[start, end]]` to that clip in clips.json; when a shown line is clearly a game
  character's English (cutscene dialogue), add `"hide_captions"` the same way. Leave it when unsure.

Use the word exactly as the transcript writes it (in the brackets, when shown), and `--at` the line's
time. Write the right word in English letters for Roman captions. Never rewrite what was really said,
never fix grammar or slang, and leave a word alone when you aren't sure. Quick mode skips this step
(it saves Claude usage); say so in your report.

## 3. Cut to vertical
First check the boundaries (it takes a second and cuts nothing):
```
python run.py cut <project> --check
```
It warns when a clip starts or ends mid-sentence, falls outside 15–90 s, or (for a clip joined
from pieces) a later piece opens on "he / वो / that" or "haan / exactly", which may point at or
answer words that were cut. For every warning, look at the quoted words. Fix the range with `run.py find` unless the cut is clearly intentional
(e.g. a splice point, or a start right after "but"). Then cut:
```
python run.py cut <project>
```
This downloads the video (max 1080p) the first time, snaps every range to whole words, reframes
each camera shot around the speaker's face (9:16, 1080x1920), and writes `clips/NN-title.mp4`.
Shots with no detectable face (slides, b-roll) get a blurred-background "fit" layout.
Inside each piece, pauses of 0.55 s+ are shortened and "um" / "uh" cut out (always; never across a
laugh, in gameplay only pauses up to 2 s and never one where the picture moves a lot, like a takedown
or a crash; it prints `jump cuts: N` and `N pause(s) kept: something happens on screen there`).
**Gameplay with a webcam overlay** is detected automatically and stacked instead: the cam enlarged on
top, the gameplay below, captions on the seam (`-> layout: facecam` in the output, which also names the
order). When the message asks for an order, pass it to `cut`: "game on top", "face below", "me below",
"webcam at the bottom" -> `--order game-top`; "face on top", "me on top", "webcam above" -> `--order face-top`.
Without such words pass nothing: the video keeps the order it was cut with, else settings.json
`"facecam_order"` (face on top). "From now on" / "always": write `"facecam_order": "game_top"` (or
`"face_top"`) into settings.json. `--layout crop`
turns the layout off; a wrong cam position is fixed with `"facecam"` in settings.json (see README). If `cut` warns
`! the webcam box is taller than a camera picture`, look at `frames/facecam-box.jpg` before editing: when
the red box holds game picture too, write the webcam's real box in the project's `project.json` as
`"facecam": {"x", "y", "w", "h"}` (pixels, `"shape": "rect"`) and cut again (the owner wants the webcam
big: a small one inside blurred game is a fault). When the people sit to one side of the camera (a quick look once per video decides:
`-> webcam zoom: ...`), each clip zooms into the webcam by itself and follows them (`webcam zoom 1.3x-1.5x (2 framings ...)`; the framings in `frames/cam-zoom/NN.jpg`; "no webcam
zoom" on a clip: `"cam_zoom": false` on it in clips.json, for every video `"cam_zoom": "off"`; "zoom the
webcam on clip 3" when the check said well framed: `"cam_zoom": true` on it). In gameplay
videos, pick moments from the players' commentary and reactions (the streamer and friends on voice chat
alike), not the game characters' dialogue.
Use `--horizontal` to keep 16:9, and `--clips 2,4` to redo only some.

**Two people on screen (podcasts, interviews)** are framed automatically when they sit too far
apart for one 9:16 crop (a side-by-side picture or a wide shot of the room). `cut` listens to who
is talking and frames each moment like an editor:
- one person talks, the other listens: a crop on the speaker;
- around a laugh (from 2 s before it, when the punchline lands, to 2 s after), both laughing,
  talking over each other, a quick back-and-forth, or when it can't tell who is talking: both
  people stacked in a split screen, the one who talks most on top, the captions on the seam;
- a wide shot of the room: split screen, unless one person talks alone for 6 s or more.
It never guesses a face. `cut` prints one line per clip (`clip 4: right 31s`, `clip 1: split 26s`).
The first time it downloads small voice and laughter models (~50 MB).

**Check what the crop keeps** (for podcasts, product videos, anything where something is shown):
```
python run.py frames <project> --clips 1,3
```
It writes `output/<project>/frames/NN-title.jpg`: frames with the crop box, SPEAKER / BOTH (split)
labels, a FULL border for whole-frame stretches, red borders where something moves outside the
crop, orange dots where words point at something ("ye dekho", "look at this"), and FOLLOWS where the
crop moves with a person who walks (v2.15; a `framing` you set there holds it still). Look at the
sheets of every clip with a two-person shot or a red border. Fix only what is wrong, in clips.json
(source seconds, at word gaps), then `cut --clips N` again:
- `"framing": [[a, b, "split"]]`: show both people, e.g. the listener visibly laughs or reacts
  while the other talks (a silent laugh, an "impressed" face). Sound can't catch these; you can.
- `"framing": [[a, b, "left" | "middle" | "right" | "center" | 0-1]]`: show that person (or point; `middle`: the
  middle one of three people); e.g. a big
  reaction shot of the one laughing while the speaker pauses, or the wrong face in any crop.
- `"show_full": [[a, b]]` (or `"framing": [[a, b, "full"]]`): the whole landscape frame over a
  blurred background, when what is shown or talked about lies outside the crop (a product held up,
  a screen, a gesture across the room).
Hand-picked framing always wins over the automatic choice.

**These raw cuts are already postable.** If the user only wanted clips, stop here and report.

## 4. Brand colours for captions (quick, don't overthink)
The captions use white text, a black outline, and **one accent colour** for the spoken word and
the emphasis words. Choose the accent like this:
1. **If you know the creator's signature caption or brand colour** (from your knowledge, or a
   quick web search if you have that tool), set it:
   `python run.py brand <project> --accent "#RRGGBB" --note "creator brand colour"`.
   Only do this when you're confident; don't guess.
2. Otherwise do nothing: the edit step picks the strongest non-skin colour from the video itself
   (graphics, set lighting, clothing) and brightens it for readability, or falls back to a
   classic short-form yellow.
3. Sanity-check the printed colour. It must read clearly over the footage and not clash. If it
   looks off (e.g. muddy brown or near-grey), override it with a clean colour from the printed
   palette or with `#FFD60A`.

## 4b. Decorate gaming and entertainment clips (after `cut`, before `edit`)
For **gameplay and unscripted entertainment only**, in standard and deep mode (quick: only when asked; live
clipping: never). Code narrows the moments, one helper chooses, a fresh one checks:
```
python run.py decor <project>        # run it again after each helper: it does the next step by itself
```
1. It prints `-> decoration: none (why)` when the video gets none: go on to step 5. **One exception to check:** it
   says "only gameplay and entertainment videos get it" but the video clearly is gameplay (your own recording has
   no category), or an unscripted stream where the person mostly watches and reacts to funny videos: `python run.py
   decor <project> --entertainment yes --why "GTA 6 gameplay, own recording"`, then run it again. In doubt, no. A
   podcast, interview, talk, film review, tutorial or scripted video is **never** yes, also when it is funny. A game
   channel's tutorial or talk that the rule let through: `--entertainment no`.
2. Otherwise it looks at the cut clips (a WASTED screen, a mood sound, what the frames showed, a laugh, a jump in the
   sound, a big move in the webcam, the end of a thought; a minute or two, no Claude) and writes `decor/packet.txt`
   with picture sheets. Start **one `clipkaro-decor` helper** for all clips (prompt: the packet's path; without that
   helper type, a general helper told to follow `.claude/agents/clipkaro-decor.md`, using only Read and Write).
3. `python run.py decor <project>` again: the picks become `"decor"` marks in clips.json (only what the rules allow)
   and check sheets are written. Start **one fresh `clipkaro-decor-check` helper** (prompt: `decor/check.txt`'s
   path; `.claude/agents/clipkaro-decor-check.md`).
4. `python run.py decor <project>` again: what it takes out is removed. It prints how many clips got something.
**"Nothing" is the normal answer:** most clips get nothing, and there is no number to reach. Don't add marks to
make the count up. Say in the report how many clips got something and which kinds. Without a meme library it still
works (large face, frozen and grey moments, drawn jokes); say in one line: "to add memes, put pictures or short
videos in `memes/fail/`, `memes/funny/` ..., or point `"meme_library"` at EditKaro's library."
New clips later ("more clips"): run `decor` again after their `cut`; it looks only at those. A change the user asks
for ("take the meme off clip 3"): set `"off": true` on that mark in clips.json and `edit --clips 3`. "Choose the
decoration again": `decor <project> --redo`. "Plain clips" after they were made: `decor <project> --wish no`, then
`edit`. Short film clips as memes can bring a copyright claim on YouTube: say it once when a meme went in (the
posting texts get a "Meme clips: ..." line by themselves).

## 5. Simple edit (optional, recommended)
```
python run.py edit <project>
```
For each clip this adds:
- **Zooms**: it opens on a quick zoom-out, then alternates wide and punched-in framing about
  every 3–5 s on sentence ends, with one or two smooth emphasis zooms and a slow push in between.
  It always scales around the face. Camera cuts and splices get a framing change, which hides
  the jump.
- **Captions**: 1–3 words at a time, bold, popping in word by word. The spoken word lights up in
  the accent colour, and the `emphasis` words from clips.json stay highlighted. An `.srt` is also
  written. Hinglish projects use the Roman spellings from romanize.json; any word still in
  Devanagari switches that clip to the Poppins font (it has Hindi letters) in normal case.
- **Sound**: at most 2 subtle whooshes: one on the opening zoom and one on an emphasis zoom (in a
  joined clip that jumps in time, a softer one on the jump instead, with the flash). The voice is lightly compressed, and the
  whole mix is normalised to -14 LUFS.

**Caption looks**: `--look classic` (default, or settings.json `"caption_look"`), `box` (on a dark box),
`karaoke` (each word fills with colour as it's said), `minimal` (smaller, normal case), `bold`
(Anton, big), `comic` (Bangers, tilted). Use the one the user asks for ("box captions", "karaoke
style"), or what "My preferences" say; otherwise classic. Hindi-letter captions always use Poppins.
**Emojis** come from clips.json (`emoji`; `references/picking-moments.md`). Background music is on
hold: write no `music` mood. "Add this sound as shock: <file>" -> `python run.py sfx add "<file>"
shock`.
**Landscape copy** (only when the user asks: "landscape copy", "16:9 copy too", "YouTube video version";
always for a compilation longer than 1:30): after `edit`, `python run.py landscape <project> [--clips N]`. It
cuts a wide copy on the same timeline (`cut --landscape-copy`, into `clips-landscape/`) and draws the standing
edit's captions, credit, logo and emojis for 1920x1080 with its sound: `edited/NN-title-landscape.mp4`. Name
it in the report next to the standing clip. (Different from `cut --horizontal`, which makes the clips wide
instead of standing.)
**Export to Resolve** (only when the user asks: "export to resolve", "open clip 3 in Resolve"): after `edit`,
`python run.py resolve <project> [--clips N]` writes `resolve/NN-title/` per clip: a DaVinci Resolve timeline
(`.xml`, Final Cut Pro 7 format), `captions.srt` and `HOW-TO.txt`. Tell the user the folder and the two import
steps (File > Import > Timeline, then File > Import > Subtitle). On Linux it first makes edit copies (about
6 MB a second of clip).
Options: `--sfx light|none`, `--no-zoom`, `--no-captions`, `--no-upper` (sentence case),
`--caption-y 1270` (higher number = lower on screen), `--size 96`, `--engine remotion`,
`--jump-label` (a small "27 MIN LATER" where a joined clip jumps in time; only if the user asks,
or `"jump_label": true` in settings.json), `--hook-title` (only when the user said "hook title", or
`"hook_title": true`; clips.json `hook_text`, else the clip's title), `--no-credit`, `--no-logo`,
`--no-outro` (only when the user says "no credit", "no logo", "no outro"; `--credit`, `--logo`, `--outro`
for "with credit" ...), `--brand <name>` (only when the user names a brand; section 1), `--no-stars` (only for "no
stars": rude words in full in the captions), `--voice-cleaning` / `--noise-removal` / `--no-sound-cleanup`
and `--keep-db 12|off` (only when named; section 1), `--logo-corner`,
`--credit-corner` (`top-left|top-right|bottom-left|bottom-right`, when the user names a corner for one
video; for good: `"logo_corner"` / `"credit_corner"` in settings.json).
Read `references/editing.md` if the user wants a different look.

## 5b. B-roll (only when the user asks: "add b-roll", "with b-roll", "b-roll on clip 3")
For 2-3 seconds a picture or a short trailer piece of what is named covers the speaker; the captions carry on.
1. **Mark** in clips.json (source seconds, like `ranges`), per clip, only clear, concrete things the words
   name: a film, a place, a famous person, a product. One to three a minute, never on vague words, never
   on the hook line's first seconds or the payoff. `at` = the start of the word that names it (`run.py find`):
   ```
   "broll": [{"at": 4815.2, "len": 2.5, "kind": "film", "what": "Animal (2023)", "query": "Animal 2023"},
             {"at": 4830.0, "len": 2.0, "kind": "place", "what": "Kedarnath in snow", "query": "Kedarnath snow"}]
   ```
   Kinds: `film` (its official trailer on YouTube; a piece is at most 5 s, the owner's rule), `place` /
   `person` / `thing` (pictures from Wikimedia Commons, free with credit; at most 3 s), `stock` (free stock
   video, only with `"pexels_key"` or `"pixabay_key"` in settings.json). More cover means more marks, never
   one long piece.
2. `python run.py broll <project> [--clips N]` searches and writes one contact sheet per mark,
   `broll/NN-M.jpg` (T1.. trailer frames, P1.. pictures, S1.. stock clips). The bright middle of a tile is
   what fills the standing screen.
3. **Look at every sheet** and write the mark's `"pick"`: the id that clearly shows **that** thing (the
   right film, the right person or place), else `"none"`. Never a near miss: a different film or person is
   worse than no b-roll. Add `"fit": true` when what matters lies outside the bright middle (a title card,
   a wide shot): the whole picture then shows in the upper half over a blurred copy, above the captions.
4. `python run.py edit <project> --clips N` cuts it in, with its credit at the top ("Trailer: T-Series",
   "Photo: author, licence, Wikimedia Commons"); `post` adds a "B-roll: ..." credit line to the posting
   texts. The python engine only.
5. In the report: which b-roll went in (credit), which marks found nothing ("no guessing"), and one line:
   "Trailer pieces can get a YouTube copyright claim (usually the ad money goes to the studio); switch a
   piece off in PostKaro's Studio (B-roll) if that happens."

## 5a. Quality check (every time, before showing anything)
```
python run.py qa <project>
```
It checks every finished clip by code and writes `qa.txt`. **Fix every FAIL before you report**, then
run it again: Hindi letters left in Roman captions -> fill `romanize.json` and edit again; a cut inside
a word -> fix the range (`run.py find`), cut and edit again; loudness far off, a black stretch or a stale
edit -> edit (or cut) that clip again. CHECK lines are for your judgment: a caption over a face, a
frozen picture, a flash at the end (end the range a little earlier), a short clip, a gameplay clip
whose game voices have no captions (fine when the game shows its own subtitles). Mention any CHECK
you leave in one line of your report.

## 6. Deliver
Run `python run.py post <project>`. It writes `post.json` (the clips with each platform's text)
and, when PostKaro (the posting app) is installed, prints **`Post them: <link>`**. Lines starting
with `?` name clips without posting text: add their `caption` / `post` in clips.json and run it
again.

Report the results as a short table: clip, length, clip score (your own score in quick mode), file path.
When `fetch` listened the fast way, always add: "Basic mode listened to the video the fast way to find
the moments, so a moment can be missed (mostly one that is only a shout). The clips' captions come from
the careful listen. Say 'clip it in standard' to hear the whole video carefully."
If `post` printed "N more good ideas not cut yet", add one line: "N more good ideas are saved: say
'more clips' to get them" (section 7). Under each clip, give
two or three of the critic's reasons that quote the clip (from `critic.txt`). Point to
`output/<project>/edited/` (or `clips/` if not edited) and include each clip's posting caption
from clips.json. Repeat the line that clip scores are not a prediction of views.
**Flags** (one line each, under the table): a clip with a racial or caste slur, a hateful line, or a
sexual scene or nudity on screen gets a **platform risk** line, e.g. "Clip 3, platform risk: YouTube
may remove it and give a strike; Instagram may stop recommending it." It is a note only: it never
stops, changes or drops the clip (nothing is censored; the owner decides what to post). If `post` printed
a link, end with it: "Post them: <link>" (it opens PostKaro with every clip filled in; it only works
on this computer). If it printed **"No PostKaro: ..."** (PostKaro is not installed), end with that
reminder, every time (unless "My preferences" in CLAUDE.md says no PostKaro reminder), in your own
simple words: there is no "Post them" link yet because it opens PostKaro, which isn't installed;
saying "install PostKaro" adds it (posting to YouTube Shorts, Instagram Reels and Facebook at the
times they pick, and the Studio to fix a clip by clicking; its page is the link `post` printed);
until then the files in `edited/` are ready to upload by hand. When they
say "install PostKaro": install it (README.md, "For AI agents installing ClipKaro", step 7), then run
`python run.py post <project>` again and give the "Post them" link.
With PostKaro 0.9+, add one line: "To fix a clip yourself (start, end, a caption word, framing, emojis,
sounds), press **Fix** on it in PostKaro." When the user asks you for such a change, make it as usual
(clips.json, `fixword --at`, cut/edit `--clips N`); `run.py studio <project> --clip N` (`--apply` / `--undo`)
is the same thing for PostKaro's page.

## 7. More clips later (without reading the video again)
The critic scores every clip idea of a video, often 15-30, and only the best are cut. The others are
kept: `post` ends with a line like "6 more good ideas not cut yet". Tell the user that in your final
message ("6 more good ideas are saved: say 'more clips' to get them").

When the user later asks for more clips from a video already clipped ("3 more clips from the cricket
podcast", "clips 9-12 too", "more clips", "add idea 2 and 5"), find its project in `output/` and
**don't read the transcript again**:
```
python run.py more <project>              # the ideas not cut yet, best first (also in more.txt)
python run.py more <project> --add 3      # "3 more clips"
python run.py more <project> --upto 12    # "clips 9-12 too": enough for 12 clips in all
python run.py more <project> --pick 2,5   # "add idea 2 and 5" (numbers from the list)
```
"More clips" with no number: add the next 3 and say how many are left. The new clips are added to
clips.json after the last one, and their words are printed. (A video listened the fast way: run
`hear-clips <project> --clips ...` first and write the texts from what it prints.) For each: write `caption`, `post` and
`clarify` as in step 6 of 2a; if it has a `fix?` or `trim?` note, repair it as in the repair round
(`run.py find`), without a new critic run. Then only for the new clips: `romanize` (Hindi/Hinglish),
`cut --check --clips 12,13,14`, `cut --clips ...`, `decor` (step 4b, gaming only), `edit --clips ...`, and `post` (it adds them to
post.json; clips already posted stay as they are). Report them like the others. When `more` says
nothing is left, say so: a fresh read ("find more clips in this video") is the only way to more.

## 8. Live clipping (only when the user asks: "live clip my stream", "start live clipping")
Clips posted **while the stream is still running**: OBS records in pieces of ~10 minutes, a watcher
writes down each finished piece, and every 10 minutes a helper clips the new pieces and posts them at
once (the owner chose auto-posting for live streams). Setup and what the user does:
`docs/live-clipping.md`; the OBS multistream settings: `docs/streaming-setup.md`.
0. **The user's own settings first.** settings.json ships `"live_folder"` and `"twitch_channel"` as
   `"<...>"` placeholders (ClipKaro treats a placeholder as not set). If either is still a placeholder
   or `null`, ask the user before anything else (one AskUserQuestion, or plainly if you can't):
   - the folder OBS records into (OBS: Settings > Output > Recording > Recording Path);
   - their Twitch channel name, or "none" (no Twitch: the clips then come from the words alone).
   Write the answers into settings.json yourself (edit only those two values; "none" stays a
   placeholder), confirm in one line, and go on. Don't ask again once they are filled in.
1. **Check once:** OBS splits its recording every 10 minutes (Settings > Output > Recording >
   "Automatically split file") and records while streaming (Settings > **General** > Output >
   "Automatically record when streaming"; older OBS versions had it under Advanced > Recording), its
   recording folder, PostKaro installed with its accounts connected (`python run.py status` in the
   PostKaro folder; live clips go to each platform's **default** account),
   and, for Twitch hints, the channel name (`"twitch_channel"`) and the developer app keys
   (`python run.py live keys --client-id ... --client-secret ...`). Missing keys only turn off the
   viewer-clip notes; chat is read anyway.
2. **Start the watcher in the background** (it keeps running; never stop it yourself):
   `python run.py live start <name> --folder "<OBS recording folder>" --twitch <channel>`
   (or `"live_folder"` / `"twitch_channel"` from settings.json). Add `--voice-cleaning` or `--noise-removal`
   only when the user named it ("live clip my stream with voice cleaning"): every piece's clips then get it.
   "Game on top" for a live stream: tell each `clipkaro-live` helper to cut with `--order game-top`.
3. **Start the loop:** invoke the `loop` skill with `10m live clip <name>`. If you can't, ask the user to
   type `/loop 10m live clip <name>`.
4. **Each "live clip <name>" run:** `python run.py live next <name>`. While it names a piece, start ONE
   `clipkaro-live` helper (prompt: "Session: <name>") and wait for it, then ask `live next` again. When it
   says NONE READY, write one status line (`python run.py live status <name>`) and end the run. Before
   Claude Code restarts, the helper type may not exist yet: start a general helper with "You are the
   ClipKaro live helper: read .claude/agents/clipkaro-live.md (everything after its front matter is
   your instructions). Session: <name>". **Never two helpers at once** (memory, and the graphics card
   belongs to OBS).
5. **When the user says the stream is over:** keep running until `live status` shows every piece done
   (the last piece is taken ~2 minutes after OBS stops writing), then `python run.py live stop <name>`
   and end the loop. Report: clips posted, any `!` lines, the time from piece to post.

While a live session runs, `run.py` lowers the priority of every heavy step and edits with the
processor's encoder, and the watcher uses the graphics card for the words only when OBS leaves it
enough memory: don't override that.

## 9. Compilations across videos (advanced mode only: "compilation of every glitch from my last 4 streams")
One clip made of moments from several videos on one topic. Only in deep (advanced) mode: in another mode,
say in one line that compilations are an advanced-mode feature and ask whether to go ahead in advanced mode.
Say up front that it takes a while (every moment is checked on its frames). The source videos must be clipped
projects in `output/` (their words checked); paste a link that isn't one yet and clip it first.
1. **The topic**: the user names it ("every glitch", "every time Jason dies"), or you suggest 2-4 topics
   from the projects' topic maps (`topics.txt`) and clips, and the user picks.
2. `python run.py compile <name> --from <project>,<project>,...` (folder names in `output/`). It writes
   `output/<name>/compile/sources.txt`: each video's topics, clips, game-over screens and frame sheets.
3. **Find the moments** in the topic maps, transcripts (`run.py find`) and frame sheets of those videos
   (gameplay: `run.py zoom` for a closer look). A moment is the thing itself plus the players' reaction to it,
   whole sentences, usually 5-15 s; leave out moments that don't really fit (on 22 November the owner dropped
   two that weren't glitches). Write `output/<name>/moments.json`: `{"topic", "title", "moments": [{"project",
   "ranges": [[a, b], ...], "what"}]}` in the order they should play (the strongest first and last).
4. `python run.py compile <name> --check`: look at every `compile/moment-NN.jpg`. Is the moment really there,
   from its start? Fix the ranges, then check again.
5. `python run.py compile <name> --build`: the compilation project, with clips.json holding the one clip
   (every piece kept whole: no pause cuts). Write its `title`, `hook`, `emphasis`, `caption`, `post`, `sfx` and
   `emoji` (times on the compilation's clock: `run.py compile <name> --at <project> <seconds>`).
6. Then as usual: `romanize <name> --checked` (Hinglish), the caption check (2c), `cut`, `edit`, `qa`. The
   words were checked in their own projects: no second careful listening.
7. **Format** (the owner's choice): up to 1:30 a vertical Short; longer, also the landscape copy
   (`python run.py landscape <name>`). Post the vertical one through PostKaro as usual; the landscape one
   is for a normal YouTube video (say where it is).

## 10. How the clips did (when the user asks: "how are my clips doing?", "learn from my views")
`python run.py learn` reads how every posted clip did from PostKaro (installed and posting is needed), ranks each
on its own channel, writes `output/_learn/report.md`, and tunes the critic's weights (only with 30+ clips that
have a critic score and a result; gameplay and talk apart; slowly). Tell the user the report in a few plain
lines: the best clips, what length and kind do best per channel, how well the clip score matched. When it lists
numbers PostKaro can't read yet, give the steps it names (switch on the YouTube Analytics API, Reconnect).
The weights only change the ranking: never drop or skip a clip because of them. `learn --show` only reports.

## Rules
- Never invent words. Clips only contain what the speaker actually said.
- Never commit anything in `output/` (it's gitignored). Don't upload anything anywhere yourself:
  posting only happens in PostKaro, when the user presses Schedule there.
- Remind users to clip only videos they own or have permission to use.
- If a step fails, read the error. The scripts print the fix (missing tool, cookies, etc.).
