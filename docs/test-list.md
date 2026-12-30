# Testing guide for v3.0 to v3.4.2

Everything built after **v2.7.1** (the stable version before 3.0) is tested here, by you. It was released as
**v3.0** on 10 December 2026, and **v3.1** (PostKaro offered at install, sound effects at setup: section 3) on
11 December 2026, and **v3.2** (the webcam zooms in on you, 60 fps clips: section 3) on 19 December 2026; **v3.3**
(voice cleaning and noise removal: section 3) and **v3.4** (Eagle Eye: section 3) on 21 December 2026; **v3.4.1**
(Eagle Eye finds long fights: section 3) on 22 December 2026; **v3.4.2** (two fixes: lips and voice at a cut, and
the "more clips" list) on 23 December 2026; your notes become the fixes of **v3.4.3**. That is ClipKaro **v2.8 to v3.1** and PostKaro **0.9.0 to 0.10.1** (plus the Studio's hook
switch, PostKaro 0.18.1, and its header fix, 0.18.2).

How it goes (decided 2026-11-23):
1. You test with your own videos, using this guide.
2. You tick a box when it works. When it doesn't, write a note under the box (see "Writing down a problem" at the
   end).
3. Your notes become the **finishing touches**: Claude fixes each gap, and you check the fixes.
4. When you're happy with everything, the fixes are released as **v3.4.3**.

**The marks** (Claude's own testing while building, 2026-11-23, all on the Fedora laptop):
- ✅ **Claude tested it, you can skip it.** The box is already ticked, with a note on how it was tested.
- 👀 **Quick look.** Tested, but on one video only, or only from still frames: a short check from you.
- 🧪 **You must test it.** Claude couldn't (Windows, DaVinci Resolve, a real English stream, your accounts, a
  real clipping chat) or only automatic tests cover it.
- ❓ **Needs your answer.**

Of the 113 checks: **38 ticked** (✅), **28 quick looks** (👀), **46 to test** (🧪) and **1 answer** (❓).
(Hook first, v2.18, was added on 2026-12-10: section 4. v3.1, PostKaro at install and sound effects at setup, on
2026-12-11: section 3. v3.2, the webcam zoom and 60 fps clips, on 2026-12-19: section 3 too. v3.3, voice cleaning
and noise removal, on 2026-12-21: section 3 too. v3.4, Eagle Eye, on 2026-12-21 as well, and v3.4.1, long
fights, on 2026-12-22: section 3 too. v3.4.2, two fixes, on 2026-12-23: nothing new to test.
Built after it and not released yet, on 2026-12-30: the face on top in gameplay clips, and fast listening in basic
mode: section 5.)

The automatic tests (`python run.py test --full`: 278 tests, including a tiny made-up video from start to end) all
pass. They prove the code works, not that the clips look right.

---

## 1. Before you start

**Where to test.** Everything is on GitHub: ClipKaro **v3.1** and PostKaro **0.18.2**. To test on Windows, update
there first: open Claude Code in the ClipKaro folder and say "update ClipKaro", or in each of the two folders
(ClipKaro, PostKaro):
```
git pull
python install.py
```

**Once, on every computer you test on:**
- [ ] Run `python install.py` in the ClipKaro folder (`python3` on Fedora). It adds the small text reader for
  game subtitles. You should see `[ok] rapidocr (game subtitles for English streamers)`, and nothing about a
  second OpenCV.
- [ ] Restart PostKaro so it runs the new version. In the PostKaro folder, when nothing is uploading:
  `python run.py service off`, then `python run.py service on`. Then `python run.py status` starts with
  "PostKaro 0.18.2 · running".
- Some parts download a small model the first time they are used (nothing to do, just a short wait): the text
  reader (about 10 MB), the face-expression model (16 MB) and the body finder (3.6 MB).

**Once, for the numbers in PostKaro (v2.11):**
1. In Google Cloud (your PostKaro project): **YouTube Analytics API** → **Enable**. PostKaro's Posted page has
   the direct link. In Google Auth platform → Data Access, also tick `.../auth/yt-analytics.readonly`.
2. In PostKaro → Accounts: **Reconnect** YouTube, then **Reconnect** Facebook and Instagram (allow everything).

**Videos to have ready.** A few videos cover almost everything:

| Video | Tests |
|---|---|
| A long **Hinglish GTA stream** of yours with deaths, failed missions and a boast ("like a boss") | action pauses, game-over screens, boast-then-fail, only part of a video, bigger webcam, word check |
| Your **last 3-4 streams**, already clipped | compilation |
| An **English gameplay stream** with the game's subtitles on (yours, or a public one) | captions only for the streamer |
| A **two-person podcast** (a host and a guest) | silent laughs, Studio framing, nothing changed for podcasts |
| A **panel or podcast with three people** in one wide shot | three people |
| A talk or podcast that **names films, places or famous people** | b-roll |
| Someone **walking around in front of a still camera** (a class at the board, a stage talk, a vlog) | following people who move |

---

## 2. At a glance: on by itself, or do you ask for it?

**"By itself"** means you clip as usual ("clip this: link") and it just happens. **"Ask"** means you put the
words in your message.

| What | Version | How it's switched on | Way back (if you don't like it) |
|---|---|---|---|
| Only part of a video | v2.8 | **Ask:** "only the first hour", "from 20:00 to 1:10:00", "pehle ek ghante ka hi" | (just don't ask) |
| Smarter action pauses (gameplay) | v2.8 | **By itself** | `"action_pauses": "keep"` (v2.7.1's way) |
| Bigger webcam in gameplay clips | v2.8 | **By itself** | `"facecam_margins"` in settings.json |
| No captions for game characters, English streamers | v2.8 | **By itself** (English gameplay; turn the game's subtitles on when you stream) | `"game_subtitles": false` |
| Landscape (16:9) copy | v2.8 | **Ask:** "landscape copy", "16:9 copy too", "YouTube video version bhi" | (just don't ask) |
| Export to DaVinci Resolve | v2.8 | **Ask:** "export to resolve", "open clip 3 in Resolve" | (just don't ask) |
| Word check done | v2.8 | **Setting** `"unsure_words": "ask"`, then **ask:** "word check done" | `"unsure_words": "hide"` (the normal setting) |
| Game-over screens read (WASTED, FAILED, BUSTED) | v2.9 | **By itself** (gameplay) | `"game_over_screens": false` |
| "Boast, then fail" clips | v2.9 | **By itself** (gameplay, standard and deep mode, only when it's funny). You can also **ask:** "make a boast-then-fail clip of the Phoenix mission" | (comes with the game-over screens) |
| Compilation across videos | v2.9 | **Ask, in advanced mode:** "advanced mode: a compilation of every glitch from my last 4 streams" | (just don't ask) |
| Review Studio in PostKaro | v2.10 | **By itself:** a **Fix** button on every clip, and a **Studio** tab | (just don't use it) |
| Your own cuts, moments, emojis, sounds in the Studio | v2.10.1 | **By itself**, in the Studio | (Undo) |
| Numbers of your posts in PostKaro | v2.11 | **By itself** (read in the background), after the one-time steps above | — |
| "How are my clips doing?" report, and the critic learning | v2.11 | **Ask:** "how are my clips doing?" or "learn from my views". The critic uses what was learned from then on, by itself | `"learn_from_views": false` |
| Silent laughs in podcasts | v2.12 | **By itself** (talk videos, not gameplay) | `"silent_reactions": false` |
| Three people in one shot | v2.13 | **By itself** | a `framing` in clips.json |
| B-roll | v2.14 | **Ask:** "add b-roll", "b-roll on clip 3" | (just don't ask); the Studio switches a piece off |
| Following people who move | v2.15 | **By itself** | `"follow_moving": false` |
| Hook first: open on the best line, even when it was said later | v2.18 | **By itself** (every mode but live clipping) | "no hook first" in your message; `"hook_first": "off"`; "clip 3 in normal order" for one clip |
| Sound effects that failed to download come on the next setup | v3.1 | **By itself**, at setup | (none needed; `--no-sounds` still skips them) |
| PostKaro asked about at install; a reminder after clipping without it | v3.1 | **By itself** | "add to my preferences: no PostKaro reminder" |
| Eagle Eye: moments the picture shows (quiet action, silent webcam reactions) | v3.4 | **By itself** for gameplay and streams in standard and deep mode; **ask** "eagle eye" in quick mode or on any other video | "no eagle eye"; `"eagle_eye": "off"` |

Everything else you already know (captions, emojis, credit, logo, outro, careful listening, live clipping) works as
in v2.7.1.

---

## 3. New in v3.1 to v3.4.2

### Sound effects at setup
**What it is.** Setup (`python install.py`, which Claude runs when someone says "install this repo") downloads the
33 free starter sound effects from Mixkit into the mood folders. Before 3.1, if the internet dropped halfway, a mood
folder that got only some of its sounds stayed that way. Now the next `python install.py` (or `python run.py sfx
starter`) fetches only the missing ones. A starter sound you deleted on purpose never comes back. Setup ends on one
line about the sounds: `[ok]`, or `[!]` with how many failed. Also new: the `sounds` and `music` folders are on
GitHub, each with a README (only the README: the sounds still come from Mixkit, and yours stay on your computer).
- [x] ✅ *Claude's test: a real download from Mixkit into an empty test folder.* All 33 came, the same files as yours,
  and setup said `[ok] sound effects: 33 starter sounds downloaded`.
- [x] ✅ *Claude's test: in the same folder, one download made to fail and one sound deleted by hand.* The next run
  fetched only the failed one (`[ok] sound effects: 1 starter sound downloaded`), the deleted one stayed deleted, and
  the run after that said `nothing new to download`. An automatic test checks the same, plus an older install.
- [ ] 👀 On your laptop, run `python3 install.py` once. Near the end it says `[ok] sound effects: nothing new to
  download`, and your `sounds` folders are exactly as before (nothing you deleted is back).
- [ ] 👀 On GitHub, open the `sounds` and `music` folders of ClipKaro. Each shows its README. Is it clear how to
  add, swap or take out a sound?
- [ ] 🧪 The way a new user installs, best on Windows (your laptop's disk is nearly full): in an empty folder, open
  Claude Code and say "Install this repo for me: https://github.com/allthingsaman/ClipKaro". Setup ends with
  `[ok] sound effects: 33 starter sounds downloaded`, and `sounds/funny/` has 8 sounds.

### PostKaro: asked at install, a reminder after clipping
**What it is.** When Claude (or another AI agent) installs ClipKaro fresh, it first asks whether you want PostKaro
too. Setup ends with a line about PostKaro: `[ok] PostKaro ... is installed`, or how to add it. Without PostKaro,
every clipping run ends with a reminder: there is no "Post them" link yet, because that link opens PostKaro, and
"install PostKaro" adds it. Say it, and Claude installs PostKaro and gives the link for the clips just made.
- [x] ✅ *Claude's test: an automatic test, and `run.py post` on a test project with PostKaro made to look missing.*
  It printed the reminder (`No PostKaro: ... Say "install PostKaro" to add it ...`, with PostKaro's GitHub page) and
  no link; with PostKaro there, the "Post them" link as before. On your laptop, setup's line says
  `[ok] PostKaro (the posting app) is installed`.
- [ ] 🧪 On the same fresh install as above (Windows): before installing anything, Claude asks "Do you also want
  PostKaro ...?". Say **no**. The install runs to the end without stopping, and the report says you can add
  PostKaro any time by saying "install PostKaro".
- [ ] 🧪 On that computer, clip a short video. Claude's last message says there is no "Post them" link yet because
  PostKaro isn't installed, and how to add it. Clip a second one: the reminder comes again.
- [ ] 🧪 Then say "install PostKaro". Claude installs it, runs `post` again and gives a "Post them" link that opens
  PostKaro with the clips you just made.

### v3.2: the webcam zooms in on you (by itself)
**What it is.** In gameplay clips the whole webcam has its own part of the clip. Once per video, ClipKaro takes a quick look
at the webcam (about 4 seconds, no Claude). If you sit to one side and the rest is empty room, every clip zooms into
the webcam around you, and the framing follows you: when you move, it switches at once to a new crop (at a jump cut
where it can) and holds each framing at least 4 seconds. If you already fill the webcam, nothing changes. `cut`
prints one line about it: `-> webcam zoom: empty space in the webcam ...` or `... the webcam is well framed ...`.
- [x] ✅ *Claude's test: your GTA 6 stream of 19 December (you two on the right two-thirds of the webcam).* The check
  said the webcam needs 1.46x, all 47 clips zoomed (81 framings), faces whole, the backpack and empty wall gone; you
  reviewed clip 43 yourself.
- [ ] 👀 Watch three zoomed clips of that stream in PostKaro. Is anyone's head cut, or does a switch feel jumpy? Say
  "no webcam zoom on clip N" for one that is wrong.
- [ ] 🧪 Clip a stream where you sat well in the camera. `cut` says `the webcam is well framed`, and the clips show
  the whole webcam, as before.

### v3.2: 60 fps clips (you ask for it)
**What it is.** `"high_fps": true` in settings.json (yours has it in `settings.local.json`) keeps a 60 fps video at
60 fps in its clips instead of 30: smoother gameplay. Editing takes longer and files are bigger. Live clipping always
stays at 30 fps.
- [ ] 🧪 Post one clip of the GTA 6 stream and check on your phone that the game moves smoothly (YouTube shows
  "1080p60" in the quality menu).

### v3.3: voice cleaning and noise removal (you ask for it)
**What it is.** Say **voice cleaning** and the clips' voice is rebuilt clean and close (the Sidon model): for a bad
mic, such as the laptop's own. Say **noise removal** for a lighter clean-up (DPDFNet, EditKaro's model): noise and
game sound go down, the voice stays as recorded. The game stays in the clip, 12 dB quieter. Each model is
downloaded the first time you ask for it, and kept. The video remembers it, so the Studio's re-edits keep it.
- [x] ✅ *Claude's test: the four stretches of your laptop-mic stream you heard on 20-21 December.* ClipKaro's
  noise removal gives exactly EditKaro's sound, and its voice cleaning gives the same speech, at the same time,
  as the Sidon files you liked (loudness 0.975 alike; the waveform differs a little because the pieces are
  20 s now). 75 s took 36 s (noise removal, 0.4 GB) and 65-73 s (voice cleaning, 2.6 GB).
- [x] ✅ *Claude's test: 16 clips of that stream (deep clips, Brand: gamingthings), made with voice cleaning on
  21 December.* Every clip was cleaned, all in 20 s pieces (7 GB was free), in 10 to 36 s per clip (5½ minutes for
  6½ minutes of clips: about the clip's own length), with 2.7 GB of memory at most. The whole edit took 10½ minutes,
  and the quality check found nothing to fix.
- [ ] 👀 Watch three clips of that stream (made with voice cleaning). Is your voice clear, does the game still come
  through, and does any word sound wrong? Say "noise removal on clip N" for one you like less.
- [ ] 🧪 On a video with a good mic but a loud game or fan, say "noise removal". The noise goes, your voice sounds
  as it did.

### v3.4: Eagle Eye (by itself for gameplay and streams)
**What it is.** Moments the picture shows and the words don't: a quiet chase, a crash with nobody talking, you
reacting in the webcam without a word. While the readers read, ClipKaro scans the whole picture (no Claude) and
picks about one moment per 2½ minutes where the game gets busy and loud, or the webcam moves much more than in the
minutes around while you are quiet. Each moment becomes one row of 7 frames, and the same eventfinder helpers say
"clip" or "no". The critic also gets a strip of frames for a clip with few words, so it judges what is seen.
On by itself for gameplay and live streams in standard and advanced mode. In quick mode, and on every other video
(podcasts, talks), only when you say **eagle eye**. "No eagle eye" turns it off for one video,
`"eagle_eye": "off"` in settings.json for good. Never in live clipping.
- [x] ✅ *Claude's test: the picture scan of your laptop-mic stream of 20 December (2 h 14 min).* It took 5½ to 6 minutes
  (two runs), with no Claude usage and 0.3 GB of memory at most, so it was done before the readers (8 minutes on that
  run). The break screen was skipped.
- [x] ✅ *Claude's test: the 52 moments it picked on that stream, in 2 packets ($1.28, 0.16M new tokens; the whole
  clipping run was 3.36M).* The helpers found 8 clips the words had missed, among them the police car blast at the
  dock and the boat escape (24:51), the standoff, fight and shootout (15:34 to 17:00), the burning house (30:39), the
  WASTED moment where you throw yourself back in the chair (42:49) and your laugh at the smoking car in the garage
  (1:58:13).
- [x] ✅ *Claude's test: the injection moment you asked about (58:23, Lucia's shot and your grin).* The first try
  said "no" (its frames were 3 s apart and missed your 1-2 s gesture). Webcam rows now take a frame every 1.5 s with
  the webcam drawn big, and the helper said "clip" (58:15 to 58:35). `parts` was checked too: on in standard, off in
  quick mode, on in quick mode with "eagle eye", off with "no eagle eye".
- [ ] 👀 Look at the 3 webcam moments and 5 game moments above in your stream (the times are in the list). Would
  you post them? A "no" here tells Claude what Eagle Eye should skip.
- [ ] 🧪 Clip a new gameplay stream in standard mode. `parts` says `-> eagle eye: on`, Claude starts the scan in the
  background, and the report has clips no line of talk led to. Note how long the whole run took.
- [x] ✅ *Claude's test: long fights (v3.4.1, CK-006), on a copy of the same stream.* All 52 moments of before are still
  there, and 15 more come from gunfire and crashes in the sound. A fresh helper called 4 of them clips: 3 parts of the
  hospital shootout (50:46, 53:43, 54:13) and the garage fight (1:48:53). It said no to the kayak chase (44:27).
- [x] ✅ *Claude's test: a stream without such marks* (your four-hour stream with friends). It gets no extra moments.
- [ ] 👀 Watch clip 44 of that stream, the hospital shootout. Is it the kind of fight you want found by itself?
- [ ] 🧪 Clip a podcast with "eagle eye" in your message (it gets frame sheets too, which podcasts never get
  otherwise), and one in quick mode with "eagle eye".

---

## 4. Every video: hook first (v2.18, by itself)

**What it is.** When the strongest line of a topic was said *after* its setup, the clip opens on that line, then
goes back and plays the setup and the rest. A hook of 5 s or less plays at the start **and again in its own
place**. For a longer hook (up to 15 s) the critic scores the clip in each order (hook once, hook twice, the order
you said it) and the best one is made; a tie keeps the order said. In gameplay with your webcam and in talks on
camera, your reaction can open the clip, then what caused it. A white flash and a whoosh show the jump back. A clip
that moves more than that (a longer hook played once, or pieces in their own order) goes to the honesty judges
first; if they say the order changes what you meant, it goes back to the order said by itself.
**Needs:** a video of yours where the best line comes after its setup (most explainers have one); for reaction
first, a stream with your webcam or a podcast.
- [x] ✅ *Claude's test: three of your explainers already on the laptop (Zeke, the Marvel food one, Eren), with the
  same critic helpers.* Every hook-first idea beat its normal order in the blind scoring (4.8 vs 4.1, 5.5 vs 4.9,
  5.3 vs 4.2, 6.7 vs 5.6). Where hook once and hook twice tied, the shorter one was picked.
- [x] ✅ *Claude's test: 7 test clips from those videos, 2 fair and 5 made to twist the meaning (an answer before its
  question, a line moved so it seems to be about Levi, Zeke's plan made to sound like Eren's, the effect played
  before its cause, a group's view made to sound like yours).* The judges passed both fair ones and rejected all
  five, each for the right reason; the rejected clips went back to the order said by themselves.
- [x] ✅ *Claude's test: the Zeke clip cut and edited, frames and brightness checked.* The flash and whoosh are at
  the jump back (0:04), there is no flash where the hook plays again in its own place (0:40), and the captions
  show both times.
- [x] ✅ *Claude's test: on the same clip, from the command line.* "Clip 1 in normal order" made it again in the
  order said (40 s), and `{"order": "hook"}` put the hook back.
- [ ] 👀 Watch Claude's test clip: `output/zz-hf-zeke/edited/01-sher-ke-den-mein-sher-nahi-maarte.mp4`. Does the
  hook first, played twice, feel natural? Is the flash at 0:04 right, or too much?
- [ ] 👀 Blind test, 4 pairs: `output/zz-hf-pairs/`. Each pair is the same clip twice, once hook first and once
  in the order said, named A and B at random. Watch both, pick the one you would post, and only then open
  `key.txt`. If you pick the order said most of the time, tell Claude: hook first can be made rarer.
- [ ] 🧪 Clip a new video of yours in standard mode where the best line comes after its setup. Claude's summary
  marks the hook-first clips ("hook first, played twice"). Watch two or three: hook, flash and whoosh, the story,
  the hook again in its place. Would you post them? If one feels wrong, write down the clip and the time.
- [ ] 🧪 A hook longer than 5 s: `critic.txt` has an `orders:` line under that clip. Does the chosen order look
  right to you?
- [ ] 🧪 Gameplay with your webcam: when Claude makes a reaction-first clip (your reaction, then what caused it),
  does it work?
- [ ] 🧪 A podcast or a talk on camera: a hook-first clip shows the right person on every piece.
- [ ] 🧪 When Claude says a clip went back to the order said (the meaning check), read why. Do you agree?
- [ ] 🧪 Quick mode: only short hooks (5 s or less) open a clip, played twice; nothing longer.
- [ ] 🧪 Deep mode on a long video: a deep clip may open on its hook too.
- [ ] 🧪 "no hook first" at the end of your message: every clip in the order said.
- [ ] 🧪 After clipping, say "clip 3 in normal order" in the chat: only clip 3 is made again, in the order said.
- [ ] 👀 *Claude's test: the switch is in the page's code and a test shows PostKaro sends the change to ClipKaro,
  but nobody has clicked it in a browser yet.* In PostKaro's Studio, a hook-first clip has an **Open on the hook**
  switch under Start and End. Off, then **Make the clip again**: the order said. On again: the hook is back.
- [ ] 🧪 Live clipping: no hook-first clips, as before.
- [ ] 🧪 Later, after about 10 hook-first clips are posted and have numbers: "how are my clips doing?" compares them
  with clips in the order said.
- [ ] 👀 The ways back, if you don't like something: `"short_hook": "once"` (the hook only at the start),
  `"hook_jump_cue": "long_jumps"` (no flash on short jumps back), `"hook_first": "off"` (exactly as before).

---

## 5. Gameplay and streams

### Smarter action pauses (v2.8, by itself)
**What it is.** ClipKaro cuts quiet pauses out of clips. In v2.7.1, a pause where the picture changed a lot was
always kept (so a takedown before "ye kya ho gaya" stayed), but plain camera swings stayed too. Now such a pause
stays only when something shows it mattered: a game sound (explosion, crash, gunshot), or right after it a laugh, a
shout, a reaction word ("ye kya", "bhaag"), "arre", "oye", or a much louder voice.
- [ ] 👀 *Claude's test: measured on one GTA stream (124 kept pauses down to 36, the police takedown kept); which ones stay is your call.* In a few gameplay clips, watch the quiet moments. A takedown, crash or explosion before a reaction stays in;
  a plain camera turn with nobody reacting is cut. If too much action is cut, write it down.

### Bigger webcam (v2.8, by itself)
**What it is.** In the gameplay layout with a webcam, the webcam is a little bigger (50 px from the sides,
50 px towards the captions, 30 px at the outer edge). And when your faces sit low in the webcam, ClipKaro no longer
takes a strip of the game for part of the webcam.
- [ ] 👀 *Claude's test: checked on one GTA 6 stream when it was built.* The webcam fills its part of the clip; the webcam box holds only the webcam, no line of the game.
- [ ] 👀 If `cut` says "the webcam box is taller than a webcam picture", look at `frames/facecam-box.jpg`.

### Face on top, game below (not released yet, by itself)
**What it is.** Gameplay clips with a webcam now show your face on top and the game below, with the captions on the
line between, because the apps write the title over the bottom of a clip. "Game on top" in your message gives the old
way for that video.
- [ ] 👀 *Claude's test: three clips of your GTA 6 stream with a round webcam, and one made-up video with a wide webcam,
  looked at in still frames.* Post one clip and look at it **on your phone**: is your face free of buttons and text, and
  can you still read the game's own subtitles? They now sit at the very bottom, where the app writes the title.

### Decorated gaming clips (not released yet, by itself on gaming videos)
**What it is.** Gameplay and entertainment clips can get a meme, your face large, or a frozen or grey moment. Most
clips get nothing. "Plain clips" in your message gives none.
- [ ] 👀 *Claude's test: the whole step once on a copy of your 2 h 34 min GTA 6 stream: 6 of 44 clips got something; six
  clips rendered and looked at in still frames.* Watch them with sound. Is each addition worth it, is the meme's sound
  at a good level, and does anything hide something you wanted seen?
- [ ] 👀 *Claude's test: one unit test only, never clicked in a real browser.* In PostKaro, press **Fix** on a
  decorated clip: under **Added things**, switch one off, **Make the clip again**: it is gone.
- [ ] 🧪 *Claude's test: the rules only.* Clip a podcast: no addition anywhere, and no "Added things" in the Studio.

### Fast listening in basic mode (not released yet, only in basic mode)
**What it is.** Say "basic mode" for a long Hinglish stream: ClipKaro listens with a smaller, faster speech model to find
the moments, then hears only the picked clips again carefully for their captions. It can miss a moment that is only a
shout. Standard and advanced listen as before.
- [ ] 👀 *Claude's test: your 2 h 34 min GTA 6 stream was written down in 13.5 minutes, and three clips were finished.*
  Clip one stream in basic mode. Are the captions as good as always, and are the clips good enough for the shorter wait?

### Your Hinglish under English game voices (not released yet, by itself)
**What it is.** A story game talks English most of the time. ClipKaro still notices that you speak Hinglish.
- [ ] 👀 *Claude's test: a 2.5-hour story-game stream (its first 20 minutes through `fetch`) and public videos in
  English and Hinglish.* Clip a story-game stream of yours without saying the language. `fetch` prints
  `detected language: hinglish`, and the captions are what you said.

### Faster clips with a graphics card (not released yet, by itself)
**What it is.** `cut`, compilations and the edit now make the video on your graphics card, two clips at a time when there
is room, and the blurred background behind your webcam is made a cheaper way. `cut` says
`encoded on the graphics card (NVIDIA)`. An AMD chip works too; Intel, Macs and AMD on Linux were never tried.
- [ ] 👀 *Claude's test: ten webcam clips of your GTA 6 stream on Windows, measured against a perfect copy, some looked at in
  still frames.* Clip a stream as usual. Do fast rides look as sharp as before on your phone?
- [ ] 🧪 *Claude's test: only single pieces of a compilation.* Make one compilation: every join plays, with picture and sound
  together.

### Captions only for the streamer, also in English (v2.8, by itself)
**What it is.** In gameplay, game characters' lines get no captions (the game shows its own subtitles). Hinglish
streams already had this. Now English streams have it too: ClipKaro reads the game's subtitles on screen, and a
line shown there is the game's.
**Needs:** an English stream with the game's subtitles switched on.
- [ ] 🧪 *Claude's test: only tested on a made-up clip with drawn subtitles, never on a real English stream.* Game characters' lines have no ClipKaro captions; every line of yours and your friends' has captions. Goal:
  at least 9 of 10 game lines without captions, none of yours missing.

### Game-over screens and "boast, then fail" (v2.9, by itself)
**What it is.** ClipKaro reads WASTED / FAILED / BUSTED from the picture (about a minute for a 4-hour stream) and
shows them to Claude as lines of their own. When someone boasts ("mission like a boss karenge") and the game then
says FAILED, Claude can tell it as one clip in a few sharp cuts: the boast, the fail screen shown whole, the
reaction. Only when it's funny: never a clip for every random death.
- [x] ✅ *Claude's test: tested on your 4-hour GTA stream: 6 real screens (WASTED, FAILED, BUSTED) in about 1.5 minutes, none false.* `fetch` prints `-> game-over screens in ...s: N (WASTED, FAILED)`, and `transcript.txt` has lines like
  `[5437.03-5441.53] [on screen: FAILED - THE PHOENIX WAS DESTROYED.]`. No false ones (a sign or a menu read as a
  game over)?
- [ ] 🧪 *Claude's test: the story clip was made directly; Claude never found one by itself in a normal clipping run.* On a stream with a boast and a fail a few minutes apart, Claude finds the story by itself: up to 6 cuts, the
  boast first, the FAILED screen whole, the reaction last.
- [ ] 🧪 Asking works too: "make a boast-then-fail clip of the Phoenix mission".
- [ ] 🧪 Deep mode: a boast and its fail more than about 20 minutes apart are found as one deep clip.
- [x] ✅ *Claude's test: checked on the "like a boss ... FAILED" story clip, and by unit tests.* In any clip showing WASTED or FAILED, the screen plays whole (no pause cut inside it).

### Only part of a video (v2.8, ask)
**What it is.** For a stream that kept recording after you stopped playing: only the part you name is written down
and clipped (faster). All times stay on the full video's clock.
- [x] ✅ *Claude's test: used twice (a GTA stream, and a teacher's class: only 2:00 to 6:00 written down, clip times on the full clock).* Say "clip this: link, only the first hour". The transcript's first lines say which part was written down,
  and every clip comes from that part.

### Word check done (v2.8, setting + ask)
**What it is.** On noisy Hinglish streams, careful listening normally hides words it can't be sure of (no caption).
With `"unsure_words": "ask"` in settings.json, it lists them in `word-check.json` instead, so you can correct them
by ear.
- [ ] 🧪 *Claude's test: unit tests only; no real run with your answers.* Clip a noisy stream with that setting. Fill a few answers in `word-check.json` (the right word, or "-" for no
  caption) and say "word check done". The right words show in the captions, "-" words have none, and only those
  clips are made again.

### Reaction words on frame sheets (v2.8, by itself)
- [ ] 🧪 *Claude's test: unit tests only. Low priority: needs a computer without an NVIDIA card.* On a computer without an NVIDIA card (Hindi letters in the transcript), look at a gameplay frame sheet
  (`frames/`): yellow reaction words show where someone reacts, and "aage" is never shown as "AAG".

---

## 6. Podcasts and talks

### Silent laughs (v2.12, by itself)
**What it is.** ClipKaro hears laughs, but missed a listener who cracks up without a sound. Now it also reads faces.
A strong silent laugh becomes a hint for picking moments, and in a two-person clip both people are shown while the
listener laughs. Only strong reactions count. It adds about 4 minutes per hour of video to `fetch`.
- [ ] 👀 *Claude's test: tuned on 6 minutes of one Hindi podcast; check on another podcast.* After fetch, `transcript.txt` has a few lines with `[a silent laugh on screen ~2 s]`. Are they real?
- [ ] 👀 In a clip where the listener laughs silently while the other talks, the split screen shows both, then goes
  back to the speaker.
- [ ] 👀 People simply talking or smiling a little never trigger it.

### Three people in one shot (v2.13, by itself)
**What it is.** Before, a wide shot of three people was framed as if only two were there, so the third was never
shown, even when talking. Now the one talking gets the crop (left, middle or right), and laughs or talking over each
other show all three stacked.
- [ ] 👀 *Claude's test: tested on one 3-minute panel only.* When one person talks for a while, the clip shows them, also the one in the middle.
- [ ] 👀 Laughs and cross-talk show all three stacked; captions sit between the 2nd and 3rd person, never on a face.
- [ ] 👀 "In clip 2, show the middle person at 0:14" works.

### Following people who move (v2.15, by itself)
**What it is.** Each camera shot used to get one fixed standing crop, so a teacher walking along the board walked
out of the clip. Now, only when the person would leave the crop, it follows them like a camera operator. It holds
still for small moves and pans smoothly when they move away, also when they turn their back to the camera (a body
finder fills in for the face). People who sit or stand still are framed exactly as before.
- [ ] 👀 *Claude's test: tested on one teacher's class, from still frames every 0.5 s. Watch `output/zz-follow/clips/03-the-ias-officers-dog.mp4` playing.* The person stays in the clip while they walk, also with their back to the camera.
- [ ] 👀 *Claude's test: only still frames were seen; only your eyes can judge jitter.* Smooth, not shaky: no jitter, no sudden jumps.
- [x] ✅ *Claude's test: on a Hindi podcast and the panel, no shot started following.* A seated podcast looks exactly as before.
- [x] ✅ *Claude's test: covered by a unit test: a framing you set always holds still.* "In clip 2, keep the left side from 0:14 to 0:20" holds the crop still there.
- [x] ✅ *Claude's test: seen on the class's sheets.* On frame sheets (`run.py frames`), shots that follow say **FOLLOWS** and the green box moves.

### B-roll (v2.14, ask)
**What it is.** Say "add b-roll". When the words name a film, a place, a famous person or a product, a picture of it
(from Wikimedia Commons, free with credit) or a short piece of the film's official trailer covers the speaker for
2-3 seconds; the captions carry on. A small credit shows at the top ("Trailer: T-Series", "Photo: author, licence,
Wikimedia Commons") and goes into the posting texts. Your rules: trailer pieces at most 5 seconds, and nothing
right found = no b-roll there (never a wrong picture). A trailer piece can get a YouTube copyright claim (usually
the ad money goes to the studio); you can switch any piece off in PostKaro's Studio.
- [ ] 👀 *Claude's test: one test clip, the two b-roll spots placed by hand, not chosen in a real "add b-roll" run.* Each cutaway shows the thing named (the right film, place or person), 2-3 seconds, captions on top.
- [ ] 🧪 *Claude's test: needs a real "add b-roll" run.* Where nothing right was found, Claude's report says so and the speaker stays on screen.
- [ ] 🧪 *Claude's test: the credit at the top was checked; the "B-roll:" line in the posting texts needs a real run.* Credits at the top; the posting texts end with a "B-roll: ..." line.
- [x] ✅ *Claude's test: checked on the Animal trailer (letterbox bands cut off, the title card shown whole).* No trailer piece over 5 seconds; no black bands; a film's title card shows whole.
- [ ] 🧪 *Claude's test: needs a real clipping run.* A normal "clip this" (no "b-roll" in it) makes no b-roll.
- [ ] 🧪 *Claude's test: optional; never tested (no key).* Optional: stock video needs your own free key (`"pexels_key"` or `"pixabay_key"` in settings.json).

---

## 7. Extras you ask for

### Landscape copy (v2.8, ask)
**What it is.** The clips stay standing, and a wide 1920x1080 copy is made next to each, for normal YouTube
videos. Compilations longer than 1:30 always get one.
- [x] ✅ *Claude's test: frames of the wide copy checked.* Say "landscape copy" for a clip: `edited/NN-title-landscape.mp4` has the same moment and sound, captions low
  in the middle, credit and logo in their corners. PostKaro still posts the standing clip.

### Round logos (v2.17, by itself)
**What it is.** A logo that is a picture with its own background is made round in the corner; a logo with a
shape of its own (see-through) keeps it. Way back: `"logo_shape": "square"`.
- [x] ✅ *Claude's test: three real logos on a test clip, and two real videos' clips made again, frames
  checked.* Two square channel pictures came out round; a badge on plain black kept its own shape.
- [ ] 👀 Watch one finished clip on your phone: the round logo looks clean at the edge.

### Several brands (v2.16, ask)
**What it is.** A folder per brand inside `brand`, each with its own logo, outro and credit text. "Brand:
mychannel" in your message puts that brand on the clips. Way back: name no brand.
- [x] ✅ *Claude's test: a small test clip made five ways with the real brand folder, frames checked.* No
  brand: nothing added. "with credit": "© Channel name". A brand: its logo and its credit text. A brand
  with no logo yet: the edit stops with the folder to put it in, and nothing is made. The same brand with
  "no logo": its credit only.
- [ ] 🧪 Clip one real video with "Brand: <one of yours>" at the end of your message. Every clip has that
  brand's logo and credit, and no other brand's.
- [ ] 🧪 Fix one of those clips in PostKaro's Studio: the fixed clip still has the same logo and credit.
- [ ] 🧪 Say "no logo" for one clip, then fix that clip in the Studio: the logo stays off.
- [ ] 🧪 A live test stream with `"live_brand"` set: the live clips carry that brand.

### Export to DaVinci Resolve (v2.8, ask)
**What it is.** To finish a clip by hand in the free DaVinci Resolve: a timeline with the clip in its pieces, its
sound, the sound effects on their own track, and the captions as a subtitle file.
- [ ] 🧪 *Claude's test: the timeline file was only checked with a reader program, never opened in Resolve itself.* Say "export clip 2 to resolve". In Resolve: File > Import > Timeline (the `.xml` in `resolve/NN-title/`) and
  File > Import > Subtitle (`captions.srt`). The clip shows in its pieces, the sound on A1, the sound effects on
  A2 at the right moments, the captions as a subtitle track, no "media offline".
- [ ] 🧪 Try on Fedora (it makes edit copies first) and on Windows (no copies needed).

### Compilation across videos (v2.9, ask in advanced mode)
**What it is.** One clip made of moments from several clipped videos on one topic (you name it, or Claude suggests
some). Every moment is checked on its frames first, so it takes a while and uses more of your Claude plan.
- [ ] 👀 *Claude's test: a 2-video test only (`output/zz-comptest`).* Say "advanced mode: a compilation of every glitch from my last 4 GTA streams". Claude says up front that it
  takes a while and shows the frame sheets it checked (`compile/moment-NN.jpg`). The clip has no silent glitch cut
  out, no jump in loudness between moments, and captions and credit as usual. Over 1:30 there is also a
  landscape copy.
- [ ] 🧪 In quick or standard mode, Claude says compilations are advanced mode only.
- [ ] 🧪 Streams with the webcam in different places: Claude warns that the layout follows the first video.
- [ ] ❓ **Your answer, please:** compilations of 1:30 or less come out standing only. Is that what you meant? (You
  wrote "keep it on landscape" for the short ones.)

---

## 8. PostKaro

### The Studio: fix a clip by clicking (v2.10, PostKaro 0.9.0)
**What it is.** Every clip of a ClipKaro video has a **Fix** button, and there is a **Studio** tab. You change a
clip by clicking, then **Make the clip again**: only that clip is cut and edited again (about a minute), with no
Claude usage. **Undo last change** puts it back.
- [x] ✅ *Claude's test: clicked through in a test copy of PostKaro (on Fedora).* **Start and end:** click an earlier (grey) word under Start and a later one under End. The new clip plays
  from the word you picked to the word you picked.
- [x] ✅ **A caption word:** click a wrong one, type the right one; fixed, the sound the same. Also try "No caption
  for this word".
- [x] ✅ **Framing (podcast):** **Both people**, then **Left person**: the whole clip shows that.
- [x] ✅ **Emojis, sounds, whooshes:** switch one of each off: gone; back on: back.
- [x] ✅ **Undo last change** puts the clip back exactly as before.
- [ ] 🧪 *Claude's test: never done (Claude doesn't post publicly).* **Posting after a fix:** the fixed version is the one that goes out. A clip already uploaded but not live yet
  says to cancel that post first.
- [x] ✅ *Claude's test: 52 s for a 43-second clip on the Fedora laptop.* **Speed:** is "about a minute" true on your laptop? Note the time it shows.

### Your own cuts (v2.10.1, PostKaro 0.9.1)
- [x] ✅ *Claude's test: clicked through in a test copy of PostKaro (on Fedora).* **Cut a part out:** under **Words**, click a word → "Cut out from here…" → click a later word → make the clip
  again. That part is gone (a short flash at the join).
- [x] ✅ **Add a moment:** **Find** words said anywhere in the video (or "The 2 minutes after the clip"), click the
  first and last word, **Add**. The moment plays in its place in time, with captions.
- [x] ✅ **Your own emoji:** click a word, pick 🔥 (or type any emoji). It shows on that word, even when the clip
  already had 3 of Claude's.
- [x] ✅ **Your own sound:** click a word, pick a mood (funny, shock …). The sound plays on that word.
- [x] ✅ **Undo** after these puts the clip back.

### B-roll switches (PostKaro 0.10.1)
- [x] ✅ *Claude's test: clicked through in a test copy of PostKaro: the trailer piece went, the photo stayed.* On a clip with b-roll, the Studio has a **B-roll** section. Switch one piece off and make the clip again: the
  speaker is back there, the other pieces stay.

### How your posts did (v2.11, PostKaro 0.10.0)
**What it is.** PostKaro reads every live post's numbers in the background, about 1, 3, 7 and 28 days after it went
live (views, how much people watched, shares, likes), and shows them on Posted. Asking Claude "how are my clips
doing?" gives a plain report per channel. With 30+ posted clips that have results, the critic's ranking slowly
leans towards what really did well on your channels. It only changes the order; no clip is ever dropped.
- [ ] 🧪 *Claude's test: views, likes and comments were read for your 394 live posts; the rest needs your one-time steps first.* Posted shows numbers under each live post. After the one-time steps, the "no … yet" notices are gone.
- [ ] 🧪 The numbers match YouTube Studio / Instagram Insights for two or three posts.
- [ ] 👀 *Claude's test: the report ran on 79 of your YouTube clips; whether it sounds right is for you to say.* "How are my clips doing?" gives the best clips, which lengths and kinds do best, and how well the clip score
  matched. Does it sound right to you?
- [ ] 🧪 *Claude's test: not enough clips with a critic score yet for the learning to start.* After the report says "Weights now used", the next video's `critic.txt` says "Weights: learned from N posted
  clips".

---

## 9. Nothing you liked should have changed

v1.1 and v2.7.1 are the baseline: everything new must be an upgrade.
- [ ] 👀 A normal two-person podcast clip looks like before (framing, captions, emojis, sounds).
- [ ] 🧪 Quick mode still makes clips with little Claude usage.
- [ ] 🧪 *Claude's test: everything ran on Fedora only.* **On Windows:** install, one clipping run, and the Studio (Fix a clip, make it again) all work.
- [ ] 🧪 Live clipping on a stream works as in v2.7.1 (no frame sheets, auto-posting through PostKaro).
- [ ] 🧪 Clips without "b-roll", "landscape copy" or "export to resolve" in the message have none of those.
- [x] ✅ *Claude's test: every test run on the Fedora laptop used your own settings.json (it has none of the new settings).* Your settings.json from before works unchanged (every new setting starts with a sensible default).

---

## 10. Claude's own test runs, if you want to look first

Claude tested each part on public YouTube videos while building it. You can look at the results (they are scratch
projects; delete them whenever you like):

| Folder in `output/` | Shows | Look at |
|---|---|---|
| `zz-follow` | following people who move (a map class: the teacher walks across the screen and points at the board) | `clips/` (cut, not edited): clip 3 from 0:15 to 0:27, clip 2 from 0:00 to 0:20; `frames/` |
| `zz-panel` | three people (a panel podcast) and b-roll (the Taj Mahal photo at 0:20; the Animal trailer piece at 0:05 is switched off from the Studio test) | `edited/01-panel-test.mp4` |
| `zz-landtest` | landscape copy, and the "like a boss ... FAILED" story clip | `edited/159-...-landscape.mp4`, `clips/161-...` |
| `zz-comptest` | a compilation from 2 videos | `edited/01-test-glitches.mp4` |
| `zz-subtest` | game subtitles read on an English test clip | `clips/01-subtitle-test.mp4` |
| `zz-parttest` | only part of a video | its `transcript/` |
| `zz-hf-zeke` | hook first, played twice ("Sher ke den mein", the flash at 0:04, the hook again at 0:40) | `edited/01-sher-ke-den-mein-sher-nahi-maarte.mp4`, `critic.txt` |
| `zz-hf-food`, `zz-hf-eren` | the critic comparing the orders; a `hook?` suggestion (food, the shawarma clip) | `critic.txt` |
| `zz-hf-honesty`, `zz-hf-honesty-eren` | the meaning check: the test clips and the judges' answers | `honesty/`, `clips.json` (`hook_check`) |
| `zz-hf-pairs` | the 4 blind pairs, hook first vs the order said (links to the clips above, no extra space) | `pair-N-A.mp4`, `pair-N-B.mp4`, then `key.txt` |

---

## 11. Writing down a problem

Under the box that failed, write:
- **the video** (link or file) and the **clip number**;
- **the time** in the clip (e.g. 0:14);
- **what you saw**, and **what you expected**.

For example: "Following, clip 3 of the class video, 0:21: he walks off the right side for a second, the camera
catches up late." These notes are the finishing touches. Claude fixes them one by one, you check the fixes, and
then the fixes are released as v3.4.3.
