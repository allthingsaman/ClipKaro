<p align="center">
  <img src="https://res.cloudinary.com/amanupadhyay1211/image/upload/f_auto,q_auto,w_600/v1793979523/Cheerful_Bluebird_Filmstrip_Sticker_ugg1n5.png" alt="ClipKaro mascot: a cheerful bluebird in yellow sneakers snipping a film strip with yellow scissors, next to a phone with a play button" width="260">
</p>

# ClipKaro ✂️

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10-3.14](https://img.shields.io/badge/python-3.10--3.14-blue.svg)](docs/requirements.md)
[![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)](docs/installation.md)

**Turn a long video into short videos, ready to post.** Give it a YouTube link or a video file.
ClipKaro finds the best moments and makes standing (9:16) videos for **YouTube Shorts, Instagram
Reels and TikTok**: framed on whoever is talking, opening on the best line, with captions that appear
word by word. It's free, it runs on your own computer, and it works just as well for **Hindi and
Hinglish** as for English.

> 🆕 **ClipKaro 3.4.2 is out:** lips and voice stay together at every cut, and "more clips" shows every good idea.
> Also new: Eagle Eye watches the picture, so quiet action, long fights and your silent reactions on the webcam
> become clips; voice cleaning for a bad mic; the webcam zooms in on you.
> [What's new](#whats-new). Already using ClipKaro? Tell Claude "update ClipKaro".

> 💡 **Use it smartly:** [BE-SMART-USER.md](BE-SMART-USER.md) shows which mode fits which video (quick, standard,
> deep), what to type for each kind of video, and how to get the best clips with the least of your Claude plan.

<p align="center">
  <a href="https://youtu.be/Dlq4z26w1QM"><img src="https://img.youtube.com/vi/Dlq4z26w1QM/maxresdefault.jpg" alt="Watch the video guide on YouTube: I Built an AI That Clips Your GTA 6 Stream While You're Live (Windows Setup + Installation)" width="640"></a>
</p>
<p align="center"><b>▶ <a href="https://youtu.be/Dlq4z26w1QM">Watch the video guide</a></b> (16 min): how to install ClipKaro and
<a href="https://github.com/allthingsaman/PostKaro">PostKaro</a> on Windows and use them yourself.</p>

*"Clip karo" is Hinglish for "clip it".*

```
you:  clip this video: https://youtu.be/...
      → listens to the video → picks the best moments → cuts them standing (9:16) → edits them
      → output/<video>/edited/01-why-hard-work-isnt-enough.mp4  (+ a caption to post with each one)
```

> **New to all this?** Start with the **[user guide](docs/user-guide.md)**: simple steps, no coding
> needed.

## What's new

Everything below works by itself unless it says "ask". Every change has a way back:
[docs/since-v1.1.md](docs/since-v1.1.md). Details of each version: [CHANGELOG.md](CHANGELOG.md).

**New in 3.2 to 3.4.2**
- 🦅 **[Eagle Eye](#eagle-eye)** (3.4): ClipKaro watches the picture, not only the words. A quiet chase,
  a crash with nobody talking, or your silent reaction on the webcam can now become a clip. On by itself
  for gameplay and live streams. Since 3.4.1 it finds long shootouts too.
- 🎧 **Voice cleaning and noise removal** (3.3, ask): "voice cleaning" makes a bad or far-away mic sound
  clean and close; "noise removal" takes noise and game sound down and leaves your voice as it is.
- 🔍 **The webcam zooms in on you** (3.2): when you sit to one side of your camera, gameplay clips zoom into
  the webcam around you and follow you when you move. **60 fps clips** when you switch them on
  (`"high_fps": true`).
- 🔧 **Two fixes** (3.4.2): lips and voice stay together at a cut on newer ffmpeg versions, and "more clips"
  shows every good idea that is still left.

**In 3.0**
- 🪝 **[Hook first](#hook-first)**: a clip can open on its best line even when it
  was said later, then go back and tell the story.
- 🖱️ **[The review Studio](#studio)** in PostKaro: fix a clip by
  clicking (start, end, a word, framing, an emoji, a sound, a part cut out) and only that clip is made again.
- 📈 **[It learns from your views](#learn)**: "how are my clips doing?" compares your
  clips' real views with their scores, and the critic learns what works for your channel.
- 🏷️ **[A brand per channel](#brand)**, with round logos: "Brand: mychannel".
- 🎞️ **[Compilations across streams](#compilations)** ("every glitch from my
  last 4 streams") and **boast-then-fail** clips in gameplay.
- 🎙️ **[Podcasts](#podcasts)**: three people in one shot, a listener's silent laugh, people
  who walk around followed, and **b-roll** when you ask.
- 📐 **[A landscape copy](#landscape)** (16:9) next to the standing clip, and **export to
  DaVinci Resolve** to finish a clip by hand.
- ✂️ **Only part of a video** ("only the first hour"), a **bigger webcam** in gameplay clips, game-over
  screens (WASTED, FAILED) read, and English streamers' game lines left without captions.

## See it work

Every picture below is **real ClipKaro output**, not a mock-up: most from the owner's own videos and
streams, three from public podcasts, shown as demos. The GIFs are silent: the captions carry the words.

### 🔴 Live clipping: clips posted while you stream

<p align="center">
  <img src="docs/media/live-clipping.gif" alt="An illustration, sped up: a live GTA 6 stream with a LIVE badge; below it OBS's 10-minute pieces fill up, the piece with the moment is written down and clipped, and on the right the finished vertical clip appears with the banner 'Posted: Shorts, Reels, Facebook', about 20 minutes after the moment." width="800">
</p>
<p align="center"><sub>How it works, sped up. The footage and the clip are real ClipKaro output from the owner's GTA 6 stream.</sub></p>

Made for game launches, where the first clips get the views. OBS records your stream in 10-minute
pieces; every 10 minutes Claude clips the finished ones, and PostKaro posts them to YouTube Shorts,
Instagram Reels and your Facebook Page, **about 15-30 minutes after the moment**.
- **Your own OBS recording**, never a download: full quality, with your cam in it. Twitch chat and the
  clips viewers make only hint where people reacted.
- **Your stream stays smooth.** ClipKaro works at low priority and leaves the graphics card to OBS.
- **No review step.** Clips go out at once, and one that fails the quality check is never posted. For a
  test stream, `"live_post": "dry"` only shows what it would post.
- **What you need:** OBS, [PostKaro](https://github.com/allthingsaman/PostKaro) with your accounts
  connected, and Claude Code left open. About 150-250k Claude tokens per hour of stream: comfortable on
  Max, a few hours on Pro.
- **Start and stop.** Say **"start live clipping gta6"**, and **"the stream is over"** when you end.

**Set it up:** [docs/live-clipping.md](docs/live-clipping.md) (OBS settings, Twitch keys, a test stream,
going live). Streaming to YouTube, Twitch and Kick at once: [docs/streaming-setup.md](docs/streaming-setup.md).
Posting: [docs/postkaro.md](docs/postkaro.md).

### 🧵 Deep clips: one story from moments far apart

<p align="center">
  <img src="docs/media/deep-clip.gif" alt="Left: a 1-hour-8-minute podcast with a timeline; the playhead jumps from minute 35 to minute 63. Right: the vertical short ClipKaro made from those two moments, with yellow word-by-word captions." width="800">
</p>
<p align="center"><sub><b>Real ClipKaro output, not a mock-up.</b> Left: the real video, and where each moment sits in it.
Right: the short ClipKaro made. Footage: a public podcast on YouTube, shown as a demo.</sub></p>

Ask for them on a long podcast ("deep clip this"). The question at minute 8 and its answer at minute
52, or a point and the moment that proves it, become **one short**, in the order they were said (or
opening on the strongest line when it came later), with a white flash where it jumps. Three AI judges
check that no join changes what anyone meant, and a deep clip is only kept when it scores at least as
well as the best single stretch around it. In every mode, a clip can also join moments a few minutes
apart when they tell one story.

<a id="podcasts"></a>

### 🎙️ Two people, and more

<p align="center">
  <img src="docs/media/two-people.gif" alt="Left: a wide shot of a podcast host and his guest side by side. Right: the vertical clip shows the guest while he talks, then both of them stacked when the host laughs, then the guest again." width="800">
</p>
<p align="center"><sub>Real output. Footage: a public podcast on YouTube, shown as a demo.</sub></p>

It listens to who is talking and shows that person. When someone laughs, both talk at once or the
talk goes quickly back and forth, it shows **both**, stacked, with the captions on the seam. Since 3.0:
- **Three people in one shot** (a panel): the one talking, the one in the middle too.
- **A listener's silent laugh** is seen in the picture, so both are shown even when nobody makes a sound.
- **People who walk around** (a teacher at the board) are followed, smoothly.
- **B-roll when you ask** ("add b-roll"): a picture or a short trailer piece over the speaker when a film,
  place or person is named, each credited on screen.

<a id="hook-first"></a>

### 🪝 Hook first: open on the best line

<p align="center">
  <img src="docs/media/hook-first.gif" alt="Left: the owner's 5-minute anime explainer with a timeline; the playhead starts at 4:01 (the hook), jumps back to 3:19 where the story starts, and at the end plays the 4:01 line again. Right: the vertical clip ClipKaro made, opening on that line." width="800">
</p>
<p align="center"><sub><b>New in 3.0.</b> From the owner's own anime explainer: the clip opens on "sher ke den mein sher
nahi maarte", said at 4:01, then a white flash takes it back to where the story starts.</sub></p>

The strongest line of a story is often said near its end. ClipKaro now notices that and **opens the clip
on it**, then goes back and plays the setup and the rest, so viewers stay to find out why.
- **A short hook (5 s or less) plays twice:** at the start, and again in its own place, so the story
  still ends on it.
- **A longer hook (up to 15 s):** the AI critic scores the clip in each order (hook once, hook twice, and
  the order it was said), without knowing which is which, and only the best one is made. A tie keeps the
  order said.
- **Reaction first:** in gameplay with your webcam and in talks on camera, the reaction can open the clip,
  then what caused it.
- **Never twisted:** a white flash and a soft whoosh show every jump back, and a clip that plays its pieces
  in its own order is checked first by three AI honesty judges. If the order would change what someone
  meant, the clip goes back to the order said, by itself.
- **The way back:** "no hook first" in your message, "clip 3 in normal order" for one clip, or the
  **Open on the hook** switch in the Studio.

### 🎮 Gameplay with friends, done by itself

<p align="center">
  <img src="docs/media/gameplay-friends.gif" alt="Left: the owner's 4-hour GTA 6 stream with two friends on the webcam; at 2:46:56 he says he is a technical gamer and falls off his bicycle. Right: the vertical clip ClipKaro made, with the game on top and the webcam below, starting on the boast and showing the fall; the mumbled words after it have no captions." width="800">
</p>
<p align="center"><sub>Real output from the owner's own GTA 6 stream with friends on voice chat (Twitch). ClipKaro saw the
fall in the picture; the mumbled words after it get no caption rather than a wrong one.</sub></p>

A long stream where you and your friends play and talk on voice chat needs nothing but the link:
- **It watches the game, not just the words.** A clip starts at the crash or the fall, not at the shout
  after it, and a quiet second where something happens on screen stays in.
- **Eagle Eye** (3.4) also finds the moments nobody talks about: [see below](#eagle-eye).
- **Careful listening.** On noisy Hinglish streams two more speech models check every caption word (with
  an NVIDIA card); words nobody can make out get no caption.
- **Your friends count like you.** Their banter and roasts become clips, with captions; the game
  characters' lines get none (the game shows its own).
- **Sound effects included** and on time, lots of clips when you ask ("no limit"), a "© twitch.tv/name"
  credit, and an email address or phone number said on stream cut out.

Podcasts and talks aren't touched by any of this.

<a id="eagle-eye"></a>

### 🦅 Eagle Eye: the moments nobody talks about (3.4)

<p align="center">
  <img src="docs/media/eagle-eye.gif" alt="Left: the owner's 2.5-hour GTA 6 stream at 58:23 to 59:03, an ambulance chase: he grins on the round webcam without a word, police cars chase the ambulance, Jason fires back from its rear doors, sparks fly and a police car goes up in flames. Right: the vertical clip ClipKaro made of it, the game on top and his webcam below, with Hinglish captions." width="800">
</p>
<p align="center"><sub>Real output from the owner's own GTA 6 stream, recorded on a laptop mic. He hardly talks in this chase:
Eagle Eye caught his silent grin on the webcam, and ClipKaro's look at the game caught the police car blast.</sub></p>

In gameplay the game itself is often the clip: a rescue, a chase, cars blowing up, while you hardly say a word. Or
you react on your webcam without a sound. ClipKaro used to find clips through the words, so these could be missed.
- **It watches the picture.** While Claude reads the words, your computer scans the whole video (no Claude, about
  6 minutes for a 2-hour stream, done before the reading is): where the game is busy and loud while you say
  little, and where your webcam moves far more than usual while you are quiet.
- **It hears long fights** (3.4.1). A long shootout is loud from start to end, so no single moment stands out. The
  helpers now also look at the gunfire, explosions and crashes heard in the game's sound. When friends talk over
  the game, their voices can hide the shots, so it may add nothing there.
- **Claude's helpers look at each moment** as a row of frames (a frame every 1.5 seconds for a webcam moment, your
  webcam drawn big), and the good ones become clips that start at the moment itself.
- **Wordless clips get a fair score:** a clip idea with few words shows its frames to the second opinion.
- **On a real 2.5-hour stream** it found 8 clips the words had missed: a police car blast and a boat escape, a
  shootout, a burning house that blows up, a WASTED with the streamer throwing himself back in his chair, and his
  laugh at a smoking car. With 3.4.1 it also found a hospital shootout of three and a half minutes on that stream.
- **When:** by itself for gameplay and live streams in standard and deep mode. Say **"eagle eye"** in quick mode
  or on any other video (a podcast, a vlog), **"no eagle eye"** to skip it. Never in live clipping. It adds about
  7 to 9 percent to your Claude usage on a long stream.

<a id="compilations"></a>

### 🎞️ Compilations and boast-then-fail clips

<p align="center">
  <img src="docs/media/compilation.gif" alt="Left: the three glitches of the compilation listed, the one playing in yellow. Right: the vertical compilation clip, GTA 6 glitches from two of the owner's streams, the webcam below." width="800">
</p>
<p align="center"><sub>A compilation from two of the owner's own GTA 6 streams with friends.</sub></p>

- **Compilations across videos** (advanced mode): "a compilation of every glitch from my last 4 streams"
  becomes one clip made of moments from all of them, each checked on its frames first. Longer than 1:30,
  it also comes wide, for a normal YouTube video.
- **Boast, then fail:** "main technical gamer hoon" ... and he falls. In gameplay ClipKaro reads the
  game-over screens (WASTED, FAILED, BUSTED) and makes these clips by itself when they're funny (like the
  boast and the fall in the GIF above), or when you ask: "make a boast-then-fail clip of the Phoenix mission".

### 🕹️ Gameplay with a webcam: you on top, the game below

<p align="center">
  <img src="docs/media/gameplay.gif" alt="Left: the owner's GTA 6 stream with a round webcam in the corner. Right: the vertical clip with the webcam enlarged on top, the game below and Hinglish captions between them." width="800">
</p>
<p align="center"><sub>Real output from the owner's own GTA 6 stream.</sub></p>

It notices a webcam overlay by itself: **you on top, the game below** (bigger since 3.0), the captions in
between. The apps write the title and your channel's name over the bottom of a Short or Reel, so your face is
clear on top. Want the game on top and you below? Say "game on top" for one video, or set
`"facecam_order": "game_top"` in `settings.json` for good. (The other gameplay pictures on this page show that
order.) It sees that a video was a live stream, leaves out "Starting soon", "Be right back" and the
ending screen, and builds clips around **your** commentary and reactions, not the game characters'
lines. Game characters' lines get **no captions** (the game shows its own subtitles, so they'd appear
twice); their sound stays, and a great game scene can still be in a clip.

<a id="decorated"></a>

### 🎉 Gaming clips with a little extra (not released yet)

<p align="center">
  <img src="docs/media/decorated.gif" alt="The same GTA 6 clip twice, side by side: on the left plain, on the right the picture turns grey for two seconds after the game shows WASTED, while the owner holds his hand over his mouth." width="640">
</p>
<p align="center"><sub>Real output from the owner's own GTA 6 stream: plain on the left, decorated on the right.</sub></p>

In gameplay and entertainment videos, ClipKaro can add a little where a moment needs it: a meme, your face made
large at a big reaction, a frozen or grey moment at a fail, now and then a drawn joke, with a fitting sound. Code
finds the few moments worth a look, one helper chooses, a second one who didn't choose takes out what doesn't work.
**Most clips get nothing, on purpose.** On the owner's 2.5-hour stream, 6 of 44 clips got something.

- **Where:** gameplay, and streams where you mostly watch and react to funny videos. **Never** podcasts, interviews,
  talks, film reviews, tutorials or any other normal or scripted video.
- **When:** by itself in standard and advanced mode; in basic mode only when you ask ("with memes"); never in live
  clipping.
- **No thanks:** "plain clips" or "no decoration" for one video, `"decorate": "off"` in `settings.json` for good,
  or switch one added thing off in the Studio.
- **Memes are not part of ClipKaro.** Without any it still does the large face, the grey and frozen moments. Put
  your own pictures or short videos in `memes/fail/`, `memes/funny/` ..., or point `"meme_library"` at
  [EditKaro](https://github.com/allthingsaman/EditKaro)'s library. A piece of a film or show can bring a copyright
  claim on YouTube; its name goes into the posting text by itself.

### 💬 Captions that stay off faces and out of the apps' buttons

<p align="center">
  <img src="docs/media/captions-clear.png" alt="Three frames of finished clips with the apps' button areas marked in red: a close-up with the caption below the chin, a split screen with the caption on the seam, and gameplay with the caption between the game and the webcam." width="800">
</p>

Captions keep out of the like and share buttons and the apps' top and bottom texts, and move to a
free line when they would cover a face or a chin. Made-up words (the speech model inventing text during
a laugh or game music) get no caption at all. Before cutting, Claude reads every clip's captions like a
viewer and fixes clear mishearings ("sorry" heard as "saari", a wrong name) *(standard and deep mode;
quick mode skips it)*.

### 🎨 Six caption looks, emojis and a hook title

<p align="center">
  <img src="docs/media/caption-looks.png" alt="The same moment of one of the owner's clips in seven versions: the classic caption, box, karaoke, minimal, bold and comic looks, and a big hook title at the top." width="800">
</p>

Zoom-ins on the beat, captions that pop in word by word in a colour that fits the video, a couple of
soft whooshes, emojis on a few strong words (say "no emojis" to skip them), pauses and "um"s cut out,
and the volume set right for phones without crackling peaks. Every clip is checked by code before you
see it. The caption look is classic unless you say "box", "karaoke", "minimal", "bold" or "comic
captions"; "hook title" adds a big title for the first seconds.

<a id="studio"></a>

### 🖱️ Fix a clip by clicking: the review Studio

<p align="center">
  <img src="docs/media/studio.png" alt="PostKaro's Studio page for one clip that opens on a hook: the clip playing on the left; on the right, the words around its start and its end as buttons, to pick the word the clip starts on and the last word it keeps, and the Hook first switch, Open on the hook, switched on." width="800">
</p>
<p align="center"><sub>PostKaro's Studio, on the owner's hook-first clip: pick the first and last word, or switch the hook off.</sub></p>

In [PostKaro](https://github.com/allthingsaman/PostKaro), every clip has a **Fix** button. Click the word
the clip should start on or end on, fix a caption word, cut a part out, add a moment, change the framing,
an emoji or a sound, or switch the hook off, then **Make the clip again**: only that clip is made again,
in about a minute. No commands to type.

<a id="landscape"></a>

### 📐 One clip, two shapes

<p align="center">
  <img src="docs/media/landscape.png" alt="The same GTA stream clip twice: standing (9:16) with the webcam below the game, and wide (16:9) with the webcam in the corner." width="800">
</p>

Say "landscape copy" and every clip also comes wide (16:9), for a YouTube video or a feed that isn't
vertical. Want to finish a clip by hand? "export to resolve" makes a timeline for DaVinci Resolve (free): the clip
in its pieces, its sound and sound effects, and the captions as a subtitle file.

### 🧐 A blind second opinion on every clip

Claude picks about twice as many ideas as you need. Then an AI critic, who never sees the titles or the
first scores, judges every idea three times, ranks them, and says what to fix: a slow start, an
unfinished ending, seconds nobody needs. Clips with a note get repaired before you see them. A real
report, from the hook-first clip above:
```
 1. s1   5.5/10 OK     0:00-0:05 + 2:17-2:59 (47 s)  "Zeke ne Liberio mein plan kyun nahi chalaya"
    hook 3.0 "Clear why-question fans want answered." · payoff 3.0 "Two reasons, landed with a witty line"
 2. s3   4.8/10 Weak   4:01-4:05 + 3:18-3:42 + 3:49-4:01 + 4:01-4:05 (44 s)  "Sher ke den mein sher nahi maarte"  [hook first, played twice]
    orders: hook first, played twice 4.8 (chosen) · normal order 4.1
```

<a id="learn"></a>

### 📈 It learns from your views

Post with PostKaro, and it reads your clips' real views and watch time back. Ask **"how are my clips
doing?"**: you get, in plain words, which lengths, kinds and openings do best on each channel (hook first
or not, too), and once 30 or more clips have numbers, the critic weighs what works for **your** viewers. `"learn_from_views": false` turns it off.

<a id="brand"></a>

### 🏷️ Your brand on every clip

Put your logo and a 3-5 s outro in the `brand` folder: the logo goes in the bottom-right corner of every
clip (a picture with its own background, like your channel picture, is made round), the outro at the
end. Clips from a YouTube link get a small "© Channel name" in the bottom-left corner, Twitch videos
"© twitch.tv/name" (`"source_credit": false` turns it off). **More than one channel?** Give each brand its
own folder with its logo, outro and credit text, and say "Brand: mychannel". Your brand files stay on your
computer: git never uploads them.

### 🇮🇳 Hindi and Hinglish, for real

Found by itself. Captions in English letters ("aaj hum business ki baat karenge") or in Hindi
letters, spelled the way people write Hinglish online. With an NVIDIA card, a **speech model trained
on Hinglish** writes the words down: on public tests it got half as many words wrong as before, and
its text costs Claude about 40 % fewer tokens to read. Skipped words are heard again,
so a line isn't lost to one stretched "word".

### 👂 It hears what the words can't show

Some of the best moments live in **how** something is said or shown. Claude reads short notes next to
the words: `[laughter ~2 s]`, `[voice raised]`, `[shouting]`, `[explosion]`, `[big action on screen]`,
`[a silent laugh on screen]`, and in gameplay `(other voice)` on lines spoken by a game character, not
the streamer, and a line of its own for big action where nobody talks. They show where to look; the
words decide. A recording with your microphone on its own track (OBS can do that) is written down from
your voice alone.

### And more
- 🔢 **The right number of clips.** Every good moment: 3 to 8, more for long videos, or "at least 10" /
  "at most 5". 💾 The good moments that weren't cut stay saved: "3 more clips from that video" later.
- ⏱️ **Only part of a video:** "only the first hour", "from 20:00 to 1:10:00".
- 🔥 **Nothing held back.** The moments people are afraid to say out loud go viral, so ClipKaro keeps
  them and ranks them higher: a rant, a roast, a blunt verdict, gaali said with real feeling, taboo talk,
  an A-rated moment. Nothing is bleeped; captions and titles write rude words with stars ("F******").
  `"bold_clips": "neutral"` and `"star_words": false` turn that off.
- ⚡ **Three modes** to match your Claude plan: Quick, Standard and Deep ([see below](#three-modes-quick-standard-and-deep)).
- 📤 **Posting.** With **PostKaro** (a separate app) the clips go to YouTube Shorts, Instagram Reels and
  your Facebook Page, each with its own text, from your own laptop.
- 🔒 **Free and private.** No extra accounts, keys or subscriptions for ClipKaro, nothing uploaded.
  Fast with an NVIDIA graphics card (a 7-minute Hinglish video is written down in about a minute).

## Which AI helper do you need?
ClipKaro is driven by an **AI coding agent**: an AI helper that can work on your computer (run its
programs, read and write its files). The AI is the editor that picks the moments; ClipKaro's own
programs do the downloading, cutting and editing. It was built with **Claude Code**, but it doesn't
depend on it: any agent that can work on your computer can drive it.

| AI helper | Cost | Does it work? |
|---|---|---|
| **Claude Code** (what ClipKaro is made with) | a Claude plan that includes Claude Code (Pro or higher) | ✅ best: every feature, helpers working at the same time |
| **Google Antigravity** | has a **free plan** (weekly limits, which Google changes now and then) | ✅ the free limits are usually enough for about one video per session |
| Codex, Cursor, Gemini CLI, GitHub Copilot and other agents that read [AGENTS.md](AGENTS.md) | their own plans | ✅ they follow the same steps (helpers may run one after another) |
| **Claude's free plan** (the chat on claude.ai or the Claude app) | free | ❌ the chat can't reach your computer, so it can't run ClipKaro's programs |

Short on usage? Say **"quick clip this"** (basic mode): it uses about half of the default.
How much a video uses, measured on real runs, and whether it fits a small creator's plan:
[How much Claude usage](docs/requirements.md#how-much-claude-usage).

## ClipKaro or a paid clipper inside Claude?
Some paid online clippers can also be used from inside Claude, as a "connector". It looks the same from
the outside, since you ask Claude for clips either way, but it works very differently:
- **With a clipper's connector, the clipper makes the clips** on its own servers. Claude only sends the
  link and brings the clips back. You pay the clipper's own plan and credits on top of your Claude plan,
  and your video is uploaded to it.
- **With ClipKaro, your AI helper is the editor.** It reads every word of the video and chooses the
  moments, a second, blind AI critic checks every idea, and ClipKaro's own programs cut and edit them on
  your computer. You pay nothing on top of your AI helper's plan, and your video stays with you.

ClipKaro is built for what online clippers do least well: **Hindi and Hinglish** (a Hinglish speech
model, captions in English letters), **gameplay and live streams**, stories told across a whole video,
and full control. More: [how ClipKaro compares with other AI clippers](docs/roadmap-v2.md).

## Three modes: Quick, Standard and Deep
ClipKaro uses your AI helper's plan (Claude Code, Antigravity ...) to choose the best moments. The three
modes only change **how carefully the moments are chosen**, and so how much of your plan a video uses. Everything else is
the same in every mode: the framing, the captions, the edit, Hinglish, gameplay and the posting texts.

| | ⚡ **Quick** (basic) | ⭐ **Standard** (the default) | 🧵 **Deep** (advanced) |
|---|---|---|---|
| **How you ask** | "quick clip this: (link)" or "basic mode" | just "clip this: (link)" | "deep clip this: (link)" or "advanced mode" |
| **Who reads the video** | Claude alone, once | Claude, plus helpers that read a long video in parts at the same time, so nothing in the middle is skimmed | same as Standard |
| **A second opinion** (a blind AI critic scores every idea 3 times; weak starts and endings are repaired) | no | yes | yes |
| **Hook first** (open on the best line said later) | short hooks only (5 s or less) | yes, the critic picks the order | yes |
| **Listening** (a long Hindi or Hinglish video, NVIDIA card) | the fast way, to find the moments; the picked clips are heard again carefully. A moment can be missed | the careful way, the whole video | same as Standard |
| **Caption check** (Claude fixes misheard words, like "sorry" written as "saari") | no | yes | yes |
| **Deep clips** (two moments far apart joined into one story, checked by 3 honesty judges) | no | no | yes |
| **Eagle Eye** (gameplay and streams: moments the picture shows, like a silent reaction on your webcam) | when you say "eagle eye" | yes | yes |
| **How much of your Claude plan** (measured, for a 30-minute video) | about 0.3 million tokens | about 0.6 million | about 1.1 million |
| **How long it takes** | fastest | a few minutes more | the longest |
| **Best for** | short videos, many videos a day, saving your plan, a quick first look | most videos: the best clips without thinking about it | long podcasts and interviews (40 minutes or more) where a question and its answer are far apart |

Gameplay and live streams add about 0.15 million tokens for 30 minutes (the word check and the frame
sheets), in every mode. Times, usage per video length and plan advice:
[What computer you need](docs/requirements.md#how-long-it-takes).

**Which one is for you?**
- **Not sure? Use Standard.** Just say "clip this". It's the default for a reason.
- **On Claude's Pro plan and clipping a lot?** Use **Quick**, and look over the captions yourself
  before posting (Quick doesn't check them).
- **A long Hindi or Hinglish stream and you want the clips soon?** Quick also listens faster (in all
  about a third less waiting on a 2.5 hour stream, more with fewer clips). It can miss a moment, mostly one that is only a shout.
- **A long podcast with a great story spread across it?** Use **Deep**. For any video longer than 21
  minutes, ClipKaro asks you once whether you want deep clips too.
- Want one of them every time? Write "always use quick mode" (or deep) under "My preferences" at the
  end of [CLAUDE.md](CLAUDE.md), or tell Claude "add to my preferences: always use quick mode".

## How it works
1. **Listen**: it downloads the sound and writes down every word with its exact time, with notes for
   laughs, a raised voice and big action on screen.
2. **Pick**: the AI (Claude Code) reads the words and chooses the best moments, and where the best line
   of a story comes later, whether to open on it. A long podcast is read in parts of about 20 minutes,
   all at once, so nothing in the middle gets skimmed.
3. **Judge**: a blind AI critic scores every idea three times and repairs the weak ones; joined clips go
   to the honesty judges.
4. **Captions**: for Hindi/Hinglish, it writes every Hindi word in English letters, and checks the words.
5. **Cut**: each moment is cut to a standing video, framed on the speaker's face (your webcam on top and the
   game below in gameplay).
6. **Edit**: zooms, captions, emojis and sound effects are added, your logo and outro, and the volume is
   evened out.

The computer does the mechanical work; the AI only makes the choices an editor would make.
How it works inside: [docs/architecture.md](docs/architecture.md).

## Quick start

### 1. Check your computer
Any 64-bit Windows, Mac or Linux computer with **8 GB of memory (RAM)** can run it. An **NVIDIA
graphics card (4 GB or more)** is **strongly recommended**: with it a video takes minutes, without it
a video can take a couple of hours. Details: [docs/requirements.md](docs/requirements.md).

### 2. Install (once)

**The easy way: let Claude Code install it.** Open [Claude Code](https://claude.com/claude-code) in
the folder where you want ClipKaro (for example your home folder. On Windows, not Documents or Desktop when OneDrive backs them up: the videos and ClipKaro's own files (a few GB) would fill your OneDrive) and type:

> **install this repo: https://github.com/allthingsaman/ClipKaro**

Claude downloads ClipKaro, checks your computer, installs what's missing and finds out by itself
whether you have an NVIDIA graphics card (and sets it up if you do). Anything that needs your
computer's password, it gives you to run yourself. When it's done, **open Claude Code inside the
new `ClipKaro` folder** (step 3). Every step explained simply: [docs/user-guide.md](docs/user-guide.md).

Using **Google Antigravity** or another agent instead? Open the folder in it and type the same
sentence; it follows the same steps ([AGENTS.md](AGENTS.md)).

**Or install it yourself.** You need: an AI helper ([Claude Code](https://claude.com/claude-code), or
another one from [the table above](#which-ai-helper-do-you-need)), **Python 3.10-3.14**, **ffmpeg** and
**Node.js** (recommended).

**Windows** (in PowerShell; open a new window after the `winget` lines):
```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Gyan.FFmpeg
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Git.Git
git clone https://github.com/allthingsaman/ClipKaro.git
cd ClipKaro
python install.py
```

> [!IMPORTANT]
> **Windows: one more step for YouTube links, a cookies file (2 minutes, once).**
> YouTube sometimes stops a download with **"Sign in to confirm you're not a bot"**. On Windows,
> ClipKaro can't read your YouTube login from Chrome, Edge or Brave (Windows locks it, so
> `--cookies-from-browser` fails there with "Failed to decrypt with DPAPI"). Give ClipKaro your login as
> a **cookies file** instead:
> 1. In the browser where you're logged in to YouTube, add the extension **"Get cookies.txt LOCALLY"**.
> 2. Open youtube.com, click the extension and press **Export**. It saves `www.youtube.com_cookies.txt`
>    to your Downloads folder.
> 3. Move that file into the **ClipKaro folder** (next to `run.py`). Keep its name, or call it `cookies.txt`.
>
> That's all: ClipKaro uses it by itself, **only when YouTube asks**. Treat the file like a password:
> git never uploads it. When YouTube stops accepting it after a while, export it again and replace the
> file. More: [docs/troubleshooting.md](docs/troubleshooting.md#youtube-asks-you-to-sign-in).

**Mac** (with [Homebrew](https://brew.sh)):
```bash
brew install python@3.13 ffmpeg-full node git
git clone https://github.com/allthingsaman/ClipKaro.git
cd ClipKaro
python3.13 install.py
```
(`brew install python` now gives Python 3.15, which is too new for the speech engine, and Homebrew's plain
`ffmpeg` can't draw captions: `ffmpeg-full` can, and ClipKaro finds it by itself.)

**Linux** (Ubuntu/Debian shown; Fedora needs the full ffmpeg from RPM Fusion, see the guide):
```bash
sudo apt install python3 python3-venv python3-pip ffmpeg nodejs git
git clone https://github.com/allthingsaman/ClipKaro.git
cd ClipKaro
python3 install.py
```

`install.py` checks your computer, tells you the exact command for anything that's missing, finds an
NVIDIA graphics card by itself and sets it up, and puts everything else in a private `.venv`
folder inside ClipKaro. You can run it again any time. Full guide for every system:
[docs/installation.md](docs/installation.md).

### 3. Make clips
Open Claude Code **inside the ClipKaro folder** (terminal: `cd ClipKaro`, then `claude`; desktop
app or VS Code: open the `ClipKaro` folder). Claude only knows how to make clips when it's started
there. Then type:

> **clip this video: https://youtu.be/...**

or, for a file on your computer (put the path in quotes):

> **clip this video: "C:\Users\you\Videos\my podcast.mp4"**

Claude does the rest by itself and shows you a table of finished clips, each with a caption you can
copy when you post.

**On Windows, with a YouTube link?** Make the YouTube cookies file first ([the Windows note
above](#2-install-once)), or a video YouTube asks about can't be downloaded.

Using a different AI helper (Google Antigravity, Codex, Cursor, Copilot, Gemini CLI, ...)? Open the
ClipKaro folder in it and type the same sentence; it follows [AGENTS.md](AGENTS.md).

### For AI agents installing ClipKaro
If a user asked you to install this repo, follow these steps (details per system in
[docs/installation.md](docs/installation.md)).

**First, ask the user one question**, before step 1, so the rest of the install can run without stopping:
*"Do you also want PostKaro, ClipKaro's free posting app? It posts your clips to YouTube Shorts, Instagram
Reels and Facebook for you, at the times you pick, and its Studio lets you fix a clip by clicking. Yes or
no? (You can add it later too: just say "install PostKaro".)"* Skip the question only when PostKaro is
already installed (a `PostKaro` folder next to ClipKaro). The answer decides step 7.

1. Clone it where the user is working (or where they ask):
   `git clone https://github.com/allthingsaman/ClipKaro.git`. No git? Download
   `https://github.com/allthingsaman/ClipKaro/archive/refs/heads/main.zip` and unpack it as `ClipKaro`.
   On Windows, don't clone into a folder OneDrive backs up (often Documents and Desktop): use the home
   folder (`C:\Users\<you>\ClipKaro`).
2. Check the system: OS, `python --version` (3.10-3.14; 3.15 is too new for the speech engine; use
   `python3` on macOS/Linux), ffmpeg with **libx264** and **libass** (`ffmpeg -hide_banner -encoders`,
   `-filters`), `node --version` (20+ recommended), and `nvidia-smi` (an NVIDIA GPU?). On a Mac,
   Homebrew's `python` is 3.15 and its plain `ffmpeg` has no libass: install `python@3.13` and
   `ffmpeg-full` (`install.py` and `run.py` find ffmpeg-full by themselves) and run
   `python3.13 install.py`. On Windows, if `python` is 3.15, run `py -3.12 install.py`.
3. Install what's missing, using the commands in [docs/installation.md](docs/installation.md) for
   that system. **Don't run commands that need admin rights (`sudo`) yourself:** give the user the
   exact commands in one block and wait until they say they're done. On Windows, `winget` may show a
   permission prompt; programs it installs only appear on the PATH of new terminals, so if `python`
   or `ffmpeg` still isn't found, ask the user to restart Claude Code (or call the program by its full
   path). Watch for the traps: Fedora's default `ffmpeg-free` has no libx264 (use RPM Fusion's
   `ffmpeg`), and Ubuntu/Debian need `python3-venv`. If the PC has an NVIDIA card but `nvidia-smi`
   fails, the driver is missing: help the user install it (docs/installation.md) before step 4.
4. From inside the ClipKaro folder run `python install.py`. It detects an NVIDIA GPU by itself and
   then installs the GPU libraries and the speech models too. Run it again until every line is
   `[ok]` (interrupted downloads resume). Without an NVIDIA GPU, tell the user that clipping works
   but writing down the words is slow on the CPU; the videos can be made on a card of another make
   (it prints where they are made).
5. NVIDIA only: `python run.py gpu large-v3-turbo` must print `[ok] GPU ...`.
6. Report what was installed, then tell the user to **start Claude Code inside the ClipKaro folder**
   and type `clip this video: <link or file>`. A session started in another folder doesn't load
   ClipKaro's clipping skill (`.claude/skills/clip-video/`). **On Windows, also tell them to make the
   YouTube cookies file once** (the Windows note under "Install"): without it, a YouTube link can stop
   with "Sign in to confirm you're not a bot", and `--cookies-from-browser` can't read Chrome, Edge or
   Brave on Windows.
7. **PostKaro, if the user said yes** to the first question. If they said no, end your report with one
   line: they can add it any time by saying "install PostKaro" (every clipping run reminds them). For
   yes: clone
   `https://github.com/allthingsaman/PostKaro.git` next to ClipKaro (not inside it) and run its
   `install.py` with the same Python. It sets PostKaro to start at login. Connecting the YouTube,
   Instagram and Facebook accounts is done by the user, once, with its `docs/connect-accounts.md`
   ([docs/postkaro.md](docs/postkaro.md) explains it all simply). Tell the user that PostKaro only
   opens with its own link (`python run.py open` in the PostKaro folder): the bare
   `http://127.0.0.1:8765` shows "Open PostKaro with its link".

## What you can ask for
Add your wishes to the same message, in normal words (English, Hindi or Hinglish):

- "quick clip this" / "basic mode" (uses the least of your Claude plan) · "deep clip this" / "advanced mode" · later: "3 more clips from that video"
- "clip this, but only the 3 best" · "at least 10 clips" · "clips under 30 seconds" · "only the parts about money" · "only the first hour"
- "show me the moments before you cut them" · "don't edit them, just cut"
- "no hook first" (every clip in the order said) · after the clips are made: "clip 3 in normal order"
- "no sound effects" · "no zooms" · "captions lower" · "bigger captions" · "not in capital letters"
- Caption looks: "box captions" · "karaoke captions" · "minimal captions" · "bold captions" · "comic captions" (classic otherwise)
- "hook title" (a big 3-6 word title for the first seconds; only when you ask) · "no emojis"
- "add b-roll" (a picture or a short trailer piece over the speaker when a film, place or person is named)
- Gaming clips: "plain clips" / "no decoration" (no memes or effects) · in basic mode "with memes" (ask for them)
- "Brand: mychannel" (that channel's logo, outro and credit) · "no logo" · "no outro" · "no credit"
- "voice cleaning" (a clean, close voice from a bad mic) · "noise removal" (noise and game sound down, your voice as it is)
- "eagle eye" (also find the moments the picture shows, on any video or in quick mode) · "no eagle eye"
- "use #00E5FF as the caption colour" · "Hindi captions in Hindi letters"
- "it's a gameplay video" · "game on top" (your webcam below) · "keep it wide (16:9)" · "landscape copy" (a wide copy next to the standing clip) · "export to resolve" (finish a clip in DaVinci Resolve) · "the video is in English"
- After you see the clips: "clip 2 starts too early" · "make clip 1 shorter" · "use yellow captions"
- Podcasts: "in clip 4, show both of them when he laughs" · "show the whole picture when he holds up the box"
- Gameplay: "make a boast-then-fail clip of the mission" · advanced mode: "a compilation of every glitch from my last 4 streams"
- Later: "how are my clips doing?" (what worked, from your real views)

The full list, and what each one changes: [docs/usage.md](docs/usage.md).

**Your own lasting wishes** ("always 5 clips", "my videos are in English", "my brand colour is
#00E5FF"): write them under "My preferences" at the bottom of [CLAUDE.md](CLAUDE.md), or just tell
Claude "add to my preferences: ...". See the [user guide](docs/user-guide.md#saving-your-own-preferences).

## What you get
```
output/<video>/
    edited/01-title.mp4     the finished short videos: upload these
    edited/01-title.srt     the captions as a separate subtitle file
    clips/01-title.mp4      the cut videos without the edit (also fine to post)
    clips.json              the chosen moments, with the text to post on each platform
    post.json               the finished clips with their posting text, for PostKaro
    transcript/             everything that was said, with times
```

Want them posted for you? **[PostKaro](https://github.com/allthingsaman/PostKaro)**, ClipKaro's partner
app (a separate install, on Windows, Mac and Linux), posts them to YouTube Shorts, Instagram Reels and
your Facebook Page from your laptop, each at its own time, and its Studio fixes a clip by clicking. With
PostKaro installed, Claude ends with a "Post them" link that opens every clip ready to schedule. To
install it, tell Claude "install PostKaro too", or see
[docs/installation.md](docs/installation.md#postkaro-the-posting-app-optional).

## Languages
| Language | How well |
|---|---|
| English | ✅ fully supported |
| Hindi and Hinglish (and spoken Urdu) | ✅ fully supported: captions in English letters or Hindi letters ([docs/hinglish.md](docs/hinglish.md)) |
| Spanish, French, German, Portuguese, Russian and others written in Latin or Cyrillic letters | 🟡 works, not fine-tuned yet |
| Other scripts (Bengali, Tamil, Arabic, Chinese, ...) | 🔧 the words are written down, but the captions need a font added |

Details: [docs/languages.md](docs/languages.md). Add a language: [docs/adding-a-language.md](docs/adding-a-language.md).

## NVIDIA graphics card
`install.py` finds an NVIDIA card by itself and sets it up: it puts NVIDIA's helper files inside
ClipKaro's own folder (you only need a recent NVIDIA driver, nothing else) and runs a quick test. You
can test it again any time with `python run.py gpu large-v3-turbo`. ClipKaro uses the card
automatically; if it ever fails, it tells you why and carries on without it (slower).
Without an NVIDIA card (including all Macs), the words are written down on the processor (CPU): it works, but
it's slow and not recommended for long videos. **Making the videos** can use a card of almost any make (AMD, Intel, a
Mac's own chip): ClipKaro finds it and tests it by itself. Only NVIDIA and AMD on Windows were tried on a real computer so
far; the list, and how you can help:
[docs/requirements.md](docs/requirements.md#making-the-videos-a-card-of-any-make).

## Settings
Your defaults are in `settings.json`: the language (`auto`), the speech model (`auto`), whether to
use the graphics card (`auto`), how Hindi captions are written (`roman` = English letters, or
`devanagari` = Hindi letters), the gameplay layout (`auto`), whether to ask about deep clips (`ask`),
memes and effects on gaming clips (`decorate`, `auto`) and where the memes are (`meme_library`), the most clips to
make when you don't give a number (`20`), hook first (`hook_first`, `auto`; a short
hook played twice, `short_hook`; the flash at the jump back, `hook_jump_cue`), the caption look
(`caption_look`, `classic`), whether bold, honest takes count extra (`bold_clips`, `boost`; nothing is
ever censored), rude words written with stars in captions and titles (`star_words`, on), the "©
Channel" credit on clips from a YouTube link (`source_credit`, on) and round logos (`logo_shape`,
`circle`). Private settings (your brand's handle, for example) go in `settings.local.json`, which git
never uploads. You can also just ask Claude to change them. Details:
[docs/usage.md](docs/usage.md#5-your-defaults-settingsjson).

## Running it by hand (optional)
Every step is a plain command you can run yourself:
```bash
python run.py fetch "<link or file>"          # sound + written words
# write output/<project>/clips.json (format in docs/architecture.md)
python run.py romanize <project>              # Hindi/Hinglish: English-letter spellings for the captions
python run.py cut <project>                   # standing videos
python run.py edit <project>                  # the edit
python run.py find <project> "exact phrase"   # exact time of a phrase
python run.py learn                           # how your posted clips are doing
```
All commands and options: [docs/usage.md](docs/usage.md#command-reference).

## If something goes wrong
| Problem | Fix |
|---|---|
| `ffmpeg not found` | install ffmpeg ([docs/installation.md](docs/installation.md)), then open a **new** window |
| `your ffmpeg has no libx264` | install the full ffmpeg (Fedora: from RPM Fusion) |
| `Sign in to confirm you're not a bot` | put your YouTube cookies in the ClipKaro folder as `cookies.txt` ([how](docs/troubleshooting.md#youtube-asks-you-to-sign-in)) and run it again; on Mac/Linux `--cookies-from-browser chrome` (or firefox / edge) works too |
| Wrong language detected | tell Claude "it's in English" (or Hinglish); by hand: `python run.py fetch <link> --lang en --retranscribe` (or `--lang hinglish`) |
| Very slow / graphics card not used | `python run.py gpu` tells you why; `python install.py` sets up the card |
| A clip opens on a line you don't like | "clip 3 in normal order", or the Studio's **Open on the hook** switch |

Or simply paste the error into Claude Code and ask it to fix it. More help: [docs/troubleshooting.md](docs/troubleshooting.md).

## Documentation
| | |
|---|---|
| [User guide](docs/user-guide.md) | **start here if you're new**: simple steps, no coding |
| [Be a smart user](BE-SMART-USER.md) | which mode for which video, what to type, saving your Claude plan |
| [Installation](docs/installation.md) | setup on Windows, Mac and Linux, NVIDIA graphics cards, updating |
| [Requirements](docs/requirements.md) | what computer you need, and how long things take |
| [Usage](docs/usage.md) | what to type, all the options, the files you get, settings |
| [Languages](docs/languages.md) | which languages work and how well |
| [Hindi / Hinglish](docs/hinglish.md) | how Hindi videos and English-letter captions work |
| [Troubleshooting](docs/troubleshooting.md) | common problems and questions |
| [Architecture](docs/architecture.md) | how it works inside, and how it picks moments (for developers) |
| [Adding a language](docs/adding-a-language.md) | step by step, for developers |
| [Posting with PostKaro](docs/postkaro.md) | install, open, connect your accounts, default accounts, posting every day |
| [Live clipping](docs/live-clipping.md) | clips posted while you stream: how it works, the OBS setup, going live, cost |
| [Streaming setup](docs/streaming-setup.md) | multistream on OBS: YouTube, Twitch and Kick at once, encoder settings, checking you're live |
| [Everything since v1.1](docs/since-v1.1.md) | every change since the first stable version, and the way back for each |
| [Guide to every 3.0 part](docs/test-list.md) | every part new in 3.0: what it is, what to say, what to check |
| [Roadmap](docs/roadmap-v3.md) | what's next, in order |
| [Compared with other clippers](docs/roadmap-v2.md) | how ClipKaro compares with other AI clippers |
| [Changelog](CHANGELOG.md) | what's new in each version |

## Folder layout
```
.claude/skills/clip-video/   the instructions Claude follows to make clips
.claude/agents/              the helpers Claude starts: part readers, the critic, the honesty judges, ...
clipper/                     the program's steps: fetch, sound, voices, hints, reactions, parts, topics, critic,
                             hookfirst, honesty, deep, romanize, wordcheck, cut, reframe, director, speakers,
                             follow, frames, facecam, brandkit, broll, plan, edit, landscape, resolve, compile,
                             studio, learn, live, qa, sfx, find, gpu
remotion/                    an optional second way to draw the edit
assets/                      fonts, the face-finding model, sound effects
docs/                        documentation (docs/media: the README's demo pictures and the script that makes them)
CLAUDE.md                    rules for Claude + your own preferences
settings.json                your defaults (settings.local.json: your private ones, never uploaded)
brand/                       your logo and outro, or a folder per brand (yours, never uploaded)
sounds/                      sound effects by mood: the free starter set and your own (never uploaded)
music/                       your background music by mood, on hold (never uploaded)
run.py / install.py          starts each step / the setup
output/                      your projects (never uploaded)
```

## Please clip fairly
Only clip and post videos you own or have permission to use. Respect other creators and each
platform's rules. Watch your clips once before posting: automatic captions are good, not perfect.
The small "© Channel name" credit ClipKaro adds is a courtesy to the creator, not permission.

The demo pictures for deep clips, two people and the captions use a few seconds of public podcasts, only to
show what the tool does; nothing is offered for download. If you own one of them and want it replaced, open an
issue and it will be swapped within a day. The other demos are the owner's own videos and streams.

## Contributing
Bug reports, fixes and new languages are welcome: [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits
- Created and maintained by **Aman Upadhyay** ([@allthingsaman](https://github.com/allthingsaman)).
- Based on [Claude-Video-Clipper](https://github.com/Plextrang/Claude-Video-Clipper) (MIT).
- Fonts: [Montserrat](https://github.com/JulietaUla/Montserrat) and
  [Poppins](https://github.com/itfoundry/Poppins) (Hindi + English letters), SIL Open Font License 1.1.
- Face finding: [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (MIT).
- Following a person who moves: [YOLOX-Nano](https://github.com/Megvii-BaseDetection/YOLOX) (Megvii, Apache 2.0).
- Pitch of the voice (the "voice raised" hint): [SwiftF0](https://github.com/lars76/swift-f0) (MIT).
- A listener's silent laugh or shock (podcasts): [EmotiEffLib](https://github.com/sb-ai-lab/EmotiEffLib) (HSEmotion,
  Apache 2.0) expression model, trained on the AffectNet research dataset.
- Who is talking, and laughter (podcasts): [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0)
  running [pyannote segmentation 3.0](https://huggingface.co/pyannote/segmentation-3.0) (MIT),
  [3D-Speaker ERes2Net](https://github.com/modelscope/3D-Speaker) (Apache 2.0) and Google's
  [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) (Apache 2.0);
  the same voice model tells a streamer from the game's characters.
- Reading a game's own subtitles (English streamers): [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache 2.0)
  with the English [PP-OCRv5](https://github.com/PaddlePaddle/PaddleOCR) models (Apache 2.0).
- Careful listening on noisy Hindi / Hinglish streams: [Trelis Research](https://huggingface.co/Trelis)'s
  Hinglish Whisper ([CTranslate2 build](https://huggingface.co/nikh360pro/capsbro-hinglish-ct2)) and
  [Oriserve](https://huggingface.co/Oriserve)'s Whisper-Hindi2Hinglish-Swift
  ([CTranslate2 build](https://huggingface.co/MSpider3/whisper-hindi2hinglish-swift-ct2)), both Apache 2.0.
- B-roll (only when asked): pictures from [Wikimedia Commons](https://commons.wikimedia.org) (each credited with
  its author and licence on screen and in the posting texts), films' official trailers on YouTube (the channel
  credited), and, with your own free key, stock video from [Pexels](https://www.pexels.com) or
  [Pixabay](https://pixabay.com).
- Starter sound effects: [Mixkit](https://mixkit.co/free-sound-effects/) (Mixkit Sound Effects Free License).
- Demo footage in the README: the owner's own videos and streams, and a few seconds of public podcasts
  (deep clips, two people, captions), shown as demos.
- Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
  OpenAI's [Whisper](https://github.com/openai/whisper) models, [OpenCV](https://opencv.org),
  [FFmpeg](https://ffmpeg.org) and, optionally, [Remotion](https://www.remotion.dev) (free for individuals and
  small companies; [larger companies need a Remotion license](https://www.remotion.dev/license)).
- Works with [Claude Code](https://claude.com/claude-code). ClipKaro is an independent project and
  isn't affiliated with Anthropic.

## License
[MIT](LICENSE) © 2026 Aman Upadhyay. Fonts, the face model and sound effects keep their own
licences; see [LICENSE](LICENSE).
