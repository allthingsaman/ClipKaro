# ClipKaro user guide

**For everyone. No coding needed.** This guide explains, step by step and in simple words, how to
set up ClipKaro and make your first short videos.

---

## What ClipKaro does

You give it a **long video**: a YouTube link, or a video file on your computer.

ClipKaro then:
1. listens to the whole video and writes down every word,
2. finds the **best short moments** (the parts that grab attention and make sense on their own),
3. turns each moment into a **standing (vertical) video** for YouTube Shorts, Instagram Reels and
   TikTok, keeping the speaker's face in the middle,
4. adds **captions** (the words appear on screen as they are spoken), **zoom effects** and a few
   **sound effects**,
5. writes a **ready-to-post caption** (text and hashtags) for each video.

It works with English, Hindi and Hinglish (Hindi mixed with English), and more.

Everything happens **on your own computer**. Your videos are not uploaded anywhere.

---

## What you need

| | |
|---|---|
| **A computer** | Windows, Mac or Linux, with at least 8 GB of memory (RAM) and about 20 GB of free space |
| **An NVIDIA graphics card** | **Strongly recommended.** With one, a video is ready in minutes. Without one, ClipKaro still works, but it is **very slow**: one video can take a couple of hours. Macs don't have NVIDIA cards, so on a Mac it's always the slow way. (That is about writing down the words. Making the videos can use cards of other makes too: ClipKaro looks for them by itself.) |
| **An AI helper** | the AI that does all the work for you. **Claude Code** is what ClipKaro is made with (it needs a Claude plan that includes Claude Code, Pro or higher: see [claude.com/claude-code](https://claude.com/claude-code)). **Google Antigravity** also works and has a free plan (weekly limits; usually enough for about one video per session). Claude's free plan is only a chat and can't reach your computer, so it can't run ClipKaro. |
| **Internet** | for the first setup (it downloads a few GB once) and for YouTube links |

**Do I have an NVIDIA graphics card?**
- **Windows**: press `Ctrl + Shift + Esc` to open Task Manager → click **Performance** → look at the
  **GPU** entries. If one says **NVIDIA**, you have one.
- **Linux**: open a terminal and type `nvidia-smi`. If it shows a table with your card's name, you
  have one and it's ready.

---

## A few words you will see

| Word | What it means |
|---|---|
| **Claude Code** | An AI helper. You type what you want in normal words, and it does the steps on your computer. |
| **Folder** | A place on your computer that holds files (like "Documents" or "Videos"). |
| **Terminal** | A window where you type commands. Claude uses it for you. Sometimes it asks you to type one command yourself (see Step 2). |
| **Repo** | Short for "repository": the ClipKaro files on the GitHub website. |
| **Path** | The full address of a file on your computer, like `C:\Users\you\Videos\talk.mp4`. |
| **GPU** | The graphics card. An NVIDIA one makes ClipKaro much faster. |

---

## Step 1: Get Claude Code

(Using Google Antigravity instead? Install it from Google, open the ClipKaro folder in it, and type
the same sentences as below: it follows the same steps.)

1. Go to **[claude.com/claude-code](https://claude.com/claude-code)**.
2. Download it for your computer and sign in with your Claude account. On **Windows** and **Mac**,
   the **desktop app** is the easiest. On **Linux**, follow the instructions there for the terminal
   version.

---

## Step 2: Ask Claude to install ClipKaro

1. Open Claude Code in the folder where you want ClipKaro to live, for example your **home folder**
   (on Windows `C:\Users\<your name>`). On Windows, not **Documents** or **Desktop** if OneDrive backs
   them up: the videos would fill your OneDrive.
2. Type this and press Enter:

   > **install this repo: https://github.com/allthingsaman/ClipKaro**

3. Claude now:
   - downloads ClipKaro into a new folder called **ClipKaro**,
   - checks your computer and installs what's missing,
   - **finds out by itself whether you have an NVIDIA graphics card** and sets it up if you do,
   - tests that everything works.

**While it works:**
- **Claude asks before it does things on your computer.** Read the short message and allow it.
- **Sometimes Claude asks you to run a command yourself.** That happens for things that need your
  computer's password. Do this:
  1. Open a terminal:
     - **Windows**: press the Start button, type `Terminal`, press Enter.
     - **Mac**: press `Cmd + Space`, type `Terminal`, press Enter.
     - **Linux**: press `Ctrl + Alt + T`.
  2. Copy the command from Claude and paste it into the terminal (Windows: `Ctrl + V`;
     Mac: `Cmd + V`; Linux: `Ctrl + Shift + V`), then press Enter.
  3. If it asks for your password, type it and press Enter. **The letters don't show while you type.
     That's normal.**
  4. When it's finished, go back to Claude and type **done**.
- **Windows only:** if Claude says a program "isn't found" right after installing it, close Claude
  Code, open it again in the same folder, and type **continue the installation**.
- **It takes a while**: about 10-30 minutes, depending on your internet speed. Most of it is
  downloading.

When Claude says the setup is complete, go on to Step 3.

---

## Step 3: Open the ClipKaro folder in Claude Code

**This step matters.** Claude only knows how to make clips when it is opened **inside the
ClipKaro folder**.

- **Desktop app**: open the **ClipKaro** folder (for example `ClipKaro` in your home folder) as the
  folder to work in.
- **Terminal version**: type `cd ClipKaro`, press Enter, then type `claude` and press Enter.

Do this every time you want to make clips.

---

## Step 4: Make your clips

In Claude Code (inside the ClipKaro folder), type:

> **clip this video: https://youtu.be/...**

(paste your YouTube link after the colon)

**For a video on your computer**, paste its path inside quotes:

> **clip this video: "C:\Users\you\Videos\my podcast.mp4"**

How to copy a file's path:
- **Windows**: hold **Shift**, right-click the video file, choose **Copy as path**.
- **Mac**: right-click the file, hold the **Option** key, choose **Copy "…" as Pathname**.
- **Linux**: right-click the file and choose **Copy**, then paste it, or drag the file into the
  Claude Code window.

Keep the video file where it is until the clips are finished.

**Now wait.** Claude tells you what it's doing. Before anything is cut, a second AI editor checks
every clip idea, like a fair friend who didn't pick them, ranks them, and points out what to
fix (for example a clip that needs earlier context); Claude then fixes those. It judges only how
the clip is made (its start, its end, whether it makes sense alone), and it never marks a clip down for
its topic or its words: a clip about politics or religion, or one full of gaali, is judged like any
other. A bold, honest take (an unpopular opinion, a roast, a rant, taboo talk) even counts extra,
because those clips get shared; set `"bold_clips": "neutral"` in settings.json if you'd rather not.
Nothing is bleeped: you hear every word, and the captions write rude words with stars ("F******"). What
to post is always your choice. Then Claude shows a table of the moments it picked, each with a **clip score**
out of 10 (for example "8/10 Strong") and the reasons. The score says how well-made the clip looks,
not how many views it will get. At the end it shows your finished clips, each with a caption you
can copy when you post.

---

## Step 5: Find your clips

Your finished videos are in:

**ClipKaro folder → `output` → (a folder named after your video) → `edited`**

Or just ask Claude: **"open the folder with my clips"**.

The `edited` videos are ready to upload to YouTube Shorts, Instagram Reels and TikTok.

**Want ClipKaro's partner to post them for you?** PostKaro is a separate app that posts your clips to
YouTube Shorts, Instagram Reels and your Facebook Page, each at the time you choose. Once it is
installed, Claude ends with a **"Post them"** link: click it, check the titles and captions, and press
Schedule. When Claude installs ClipKaro for you, it asks whether you want PostKaro too. If you said no, every
clipping run ends with a short reminder; just say **"install PostKaro"** whenever you're ready.

---

## Asking for something different

Write your wishes in the same message, in normal words. English, Hindi or Hinglish all work.
Some examples:

- "clip this video: (link), but only the 3 best" · "at least 10 clips" · "at most 5 clips"
- "clips under 30 seconds"
- "only the parts about money"
- "show me the moments before you cut them"
- "no sound effects" · "no zooms" · "no captions"
- "captions a bit lower" · "bigger captions" · "captions not in capital letters"
- "use yellow captions" · "use #00E5FF as the caption colour"
- "Hindi captions in Hindi letters" (instead of English letters)
- "it's a gameplay video" (usually not needed: see below)
- "voice cleaning" (your mic was bad or far away: the voice comes out clean and close) · "noise removal"
  (noise and game sound go down, your voice stays as it was)
- "eagle eye" (also look at the picture for moments, on any video) · "no eagle eye"

**Long videos** need no special words either. A video of an hour or more is read in parts of
about 20 minutes, all at the same time (Claude says, for example, "Reading the video in 6 parts at
once"), so the middle of a long podcast gets the same attention as the start. It takes a few
minutes more. Afterwards you can ask "show me the topic map" to see every topic with its time.

**How many clips?** If you don't say, ClipKaro makes every good moment into a clip: 3 to 8, like
before, and more for long videos (up to about one for every 7 minutes: a 2-hour stream can give 17).
Say "at least 10" or "at most 5" and it follows that, or "no limit" for every good moment, however
many (a long stream with friends can give over 100). In gameplay and streams the same funny moment may
come as a short and a longer version, so you can choose which one to post; two clips are never almost the
same. Podcasts and talks keep one clip per moment.

**Live streams and gameplay** need no special words. ClipKaro sees by itself when a video was a
live stream or is gameplay with your webcam in a corner (also when two or three of you sit in the
webcam). It then leaves out the "Starting soon",
"Be right back" and stream-ending screens, builds clips around what *you* say (not the game's
characters), and doesn't mind the quiet stretches where you just play.

**Quick (basic), standard or deep (advanced).** Normally ClipKaro uses *standard*: a second AI editor
checks every clip idea before anything is cut, and Claude checks the captions for misheard words. If
you want to save your Claude plan, say "quick clip this" or "basic mode": Claude then picks the clips
alone, like the first versions did. It's faster and much lighter, but the picks get no second opinion
and the captions no check. "Deep clip this" (or "advanced mode") adds clips that join moments far
apart. The README has a chart of all three.

**Hook first.** People decide in the first second or two whether to keep watching. When the
strongest line of a topic was said *after* you set it up ("Sher ke den mein jaakar sher ko nahin maar
sakte" at 4:01, after the story that leads to it), the clip can now open on that line, then go back
and play the story. This works in every mode and for videos of every length.
- A hook of 5 seconds or less plays at the start **and again in its own place**, so the story still
  ends on it. (`"short_hook": "once"` in settings.json plays it only at the start.)
- A longer hook (up to 15 seconds): the second AI editor scores the clip in each order (hook once,
  hook twice, the order you said it) and the best one is made. When they score the same, the
  normal order wins.
- In gameplay with your webcam, and in podcasts and talks on camera, your reaction can open the
  clip, then what caused it.
- A white flash and a soft whoosh show where the clip jumps back in time.
- A clip that changes order more than that (a longer hook played once, or pieces in their own
  order) first goes to the same honesty judges as deep clips. If they say the order changes what
  you meant, the clip goes back to the order you said it, by itself.
- "No hook first" in your message keeps every clip in the order said; `"hook_first": "off"` in
  settings.json does it for every video. After the clips are made, "clip 3 in normal order" makes
  that one clip again in the order said.

**Want more clips later?** ClipKaro judges every possible clip in a video, often 15 to 30, and
makes only the best ones. The rest are saved. Days later you can say "3 more clips from the cricket
podcast" and get them in a few minutes, without the video being read again.

**Checked before you see them.** After editing, code checks every clip: no Hindi letters left in
English-letter captions, captions inside the screen and off the apps' buttons, no word cut in half,
the right loudness, no black frames. Claude fixes what fails before showing you the clips.

**Caption looks and emojis.** The captions use the classic look. Say "box captions", "karaoke
captions", "minimal captions", "bold captions" or "comic captions" for another one (the fonts come
with ClipKaro). Emojis pop in on a few strong words (💰 on "paisa"), never on a face; say "no emojis"
if you don't want them. (Background music is on hold for now.)

**Sound effects.** ClipKaro comes with a free set of sound effects (a boom, a boing, a record
scratch, a wrong-answer buzzer, a ta-da, coins ...), sorted by mood in the `sounds` folder inside the
ClipKaro folder: `shock`, `funny`, `fear`, `attention`, `sad`, `hype`, `reveal`, `fail`, `money`.
Claude adds one where a clip calls for it, like a boom on a shocking line. Want your own? Put them in
the mood's folder (any file name, and delete the ones you don't like), or tell Claude "add this sound
as shock: (path to the file)".

**ClipKaro watches your gameplay.** In a game, the best moment is often seen first and talked about
after: the bike catches fire, the chair breaks, the car flips. For gameplay and live streams, Claude's
helpers look at the video too (a frame every 10 seconds, with the loud moments marked), take a closer look
where something happens, and the clip then starts at the moment itself, not when the talking starts.
Podcasts and talks are not affected.

**Eagle Eye: moments nobody talks about.** Sometimes the game itself is the clip: Lucia drags Jason to a
boat while a police car blows up, and you hardly say a word. Or you react on your webcam without a sound.
Since 3.4, while Claude reads the words, your computer scans the whole video (no Claude, a few minutes)
and marks the moments where the game gets busy and loud while you are quiet, where guns fire or something
blows up, or where your webcam moves much more than usual. Claude's helpers look at frames of each one, and the good ones become clips. It is
on by itself for gameplay and live streams in standard and deep mode. In quick mode, or on a podcast or
any other video, say "eagle eye" to use it; say "no eagle eye" to skip it. It uses about 7 to 9 percent
more of your Claude plan on a long stream.

**Your webcam, framed.** In gameplay clips your webcam sits on top and the game below, so the apps' title text
at the bottom of a Short never covers your face. Say "game on top" if you want it the other way round. When you sit to one
side of your camera and the rest is empty room, the webcam zooms in on you by itself and follows you when
you move (a quick look once per video decides; no Claude).

**Careful listening on noisy streams.** When you and your friends talk over game sound in Hindi or
Hinglish, one speech model gets many words wrong. With an NVIDIA graphics card, ClipKaro has two more
models listen too, and Claude's helpers compare all three for every clip: words they agree on are fixed,
and words nobody can make out get no caption (the sound stays). A wrong caption is worse than none.

**Private details stay out.** When someone spells out an email address or says a phone number on
stream or in gameplay, ClipKaro leaves those seconds out of every clip by itself and tells you where they
were. Everyday talk about numbers ("number one", "2019 mein") is left alone.

**In every clip, by itself.** Pauses inside a clip are shortened and "um" / "uh" are cut out, so it
feels quick (laughs are never cut, and in gameplay a long quiet stretch stays). Words Whisper made up
during laughter or noise get no caption (the sound stays). The captions keep clear of faces and of the
apps' buttons (TikTok's like and share column, the text at the bottom). The loudest moments stay
under the apps' limit, so they don't crackle after upload.

**It listens to how things are said, not only what.** While it writes down the words, ClipKaro also
notes a laugh, a raised voice or a shout, an explosion or gunfire in a game, and big action on the
screen, and in gameplay which lines are the game's characters rather than you. Claude sees these notes
next to the words, so a great reaction isn't missed, and your own commentary is what the clips are
built on. In gameplay, the game characters' lines get no captions (the game shows its own subtitles),
while you and your friends on voice chat keep yours,
and before cutting Claude reads every clip's captions and fixes words the speech model clearly misheard
("sorry" written as "saari", a wrong name). Quick mode skips that check to save your Claude plan. Recording with OBS? Put your microphone on its own audio track: ClipKaro then writes down
your words from the microphone alone.

**A title on screen, only when you name it.** Say "hook title" ("clip this video: (link) hook
title"), or later "add a hook title to clip 3": a big 3-6 word title for the first 2-3 seconds, in the
upper part of the picture, never on a face.

**B-roll, only when you name it.** Say "add b-roll": when someone names a film, a place, a famous
person or a product, a picture of it (or a short piece of the film's trailer) covers the speaker for 2-3
seconds while the captions carry on, with a small credit at the top. If nothing right is found, there's
simply no b-roll there. A trailer piece can get a copyright claim on YouTube; in PostKaro's Studio you can
switch any piece off again.

**People who walk around stay in the picture.** A teacher moving along the board or a speaker
crossing a stage used to walk out of the standing crop. Now the crop follows them smoothly, also when
they turn their back. People who sit or stand still are framed exactly as before.

**A wrong word in the captions?** Say "in clip 4, 'bow' should be 'boat'". It is fixed everywhere
the word was heard, and the clips that have it are made again.

**Deep clips**: for a video longer than 21 minutes, Claude asks you once at the start whether you
want them. You can also say so in your first message: "deep clip this: (link)" or "clip this,
use deep clipping". After the normal clips, Claude looks for a story that is spread across the video, like a
question at minute 3 and its answer at minute 41, and joins those moments into one short, in the
order they were said (or opening on the strongest line when that came later, as above). Three separate checks make sure the joined clip doesn't change what
anyone meant (if only one of them has a doubt, Claude keeps the clip and tells you why, so you can
decide), and a short white flash with a soft whoosh shows where it jumps in time (ask "show how
much time was skipped" to also see a small "27 MIN LATER"). Often no deep clip is good
enough, and Claude tells you so. It takes about 10-15 minutes more.

**Podcasts and interviews with two people** need no special words. ClipKaro shows the person who
is talking. When someone laughs, or both talk at once, it shows both of them, one above the other
(a "split screen"), with the captions in between.

After you see the clips, you can ask for changes:
- "clip 2 starts too early"
- "make clip 1 shorter"
- "the spelling of 'Juyal' in clip 3 is wrong"
- "make the captions bigger in all clips"
- "in clip 4, show both of them when he laughs" · "show the other person there"

You can ask for anything in your own words. If ClipKaro can't do something yet (for example
translated subtitles), Claude will tell you.

More examples: [usage.md](usage.md).

---

## Your logo and outro

Want your own logo on every clip, and your own short ending? Open the **`brand`** folder inside the
ClipKaro folder and put in:
- **`logo.png`**: your logo. It appears small, right in the bottom-right corner of every clip. If it
  sits on a plain black or white square, ClipKaro removes the square by itself. If it is a picture
  with its own background (like a channel picture), it is made round, so no square sits in the corner.
- **`outro.mp4`**: a short standing (9:16) video, **3 to 5 seconds**, that plays after every clip
  ("thanks for watching", your channel name...). Longer than 10 seconds is left out, so the outro is
  never longer than the clip itself.

That's all: every clip you make from then on gets them. There's no intro, so every clip still starts
with its best line.

Clips made from a **YouTube link** also get a small **"© Channel name"** in the bottom-left corner, a
credit to the person whose video it is. A **Twitch** or **Kick** video gets "© twitch.tv/name" (or
"© kick.com/name"), so nobody mistakes it for a YouTube channel. Your own video files never get one.
Don't want it? Tell Claude "no credit", or ask Claude to turn off `source_credit` in your settings.
Want different words? Ask Claude to set `credit_text`, for example "clipped from {channel}".

**More than one channel?** Make a folder for each inside `brand`, named after the channel, for example
`brand/mychannel`. Put that channel's `logo.png` in it, an `outro.mp4` if you have one, and a file
`credit.txt` with one line, for example `@my.channel`. Then write "Brand: mychannel" in your message:
the clips get that channel's logo and outro, and its credit text in place of "© Channel name". If the
brand has no logo yet, ClipKaro stops and tells you where to put it. It never borrows another channel's
logo. More: [usage.md](usage.md#several-brands-more-than-one-channel).

Want them in another corner? Ask Claude ("put my logo top right"), or change `logo_corner` and
`credit_corner` in `settings.json` to `top-left`, `top-right`, `bottom-left` or `bottom-right`.

---

## Saving your own preferences

If you always want the same things (for example "always 5 clips" or "my videos are in English"),
save them once, and Claude will follow them every time.

**The easiest way:** ask Claude, for example:

> **add to my preferences: my videos are in English, and I always want 5 clips of 30-45 seconds**

**Or do it yourself:** in the ClipKaro folder, open the file **`CLAUDE.md`** with a text editor
(Notepad on Windows, TextEdit on Mac). At the bottom there's a part called **"My preferences"**.
Write each wish on its own line, starting with `- `, for example:

```
- My videos are in English.
- Always give me 5 clips, 30-45 seconds long.
- My brand colour is #00E5FF.
- No sound effects.
```

Save the file. The next time you start Claude Code in the ClipKaro folder, it follows them.

---

## How long it takes

| | With an NVIDIA graphics card | Without one (not recommended) |
|---|---|---|
| Writing down the words of a 10-minute video | 1-2 minutes | English: a few minutes. Hindi/Hinglish: 10-40 minutes |
| A 30-minute podcast, from link to finished clips | about 25 minutes | can take **a couple of hours** |
| A 30-minute gameplay stream, from link to finished clips | about 35-40 minutes (ClipKaro also listens twice and looks at the picture) | can take **a couple of hours** |

The very first time also includes downloading (once). Measured: a 37-minute Hindi gameplay stream with
deep clips took 42 minutes on a laptop with an RTX 3050.

**How much of your Claude plan a video uses** (measured on real videos; "tokens" are the pieces of
text Claude reads and writes):

| | 30-minute podcast | 30-minute gameplay stream |
|---|---|---|
| Quick ("quick clip this") | about 0.3 million tokens | about 0.45 million |
| Standard (the default) | about 0.6 million | about 0.8 million (with Eagle Eye) |
| Deep ("deep clip this") | about 1.1 million | about 1.3 million (with Eagle Eye) |

To see what that means for your own plan, type `/usage` in Claude Code before and after your first
video. On Claude's Pro plan, quick mode is the everyday choice. More numbers:
[What computer you need](requirements.md#how-much-claude-usage).

---

## If something goes wrong

1. **Ask Claude.** Copy the error message, paste it into Claude Code and add "please fix this".
   Claude can usually solve it.
2. Some common ones:
   - **YouTube says "Sign in to confirm you're not a bot"**: YouTube wants your login. Save it once as
     a cookies file in the ClipKaro folder, using a browser extension (2 minutes; steps in
     [troubleshooting.md](troubleshooting.md#youtube-asks-you-to-sign-in)), then tell Claude "try again".
     On a Mac or Linux, "use my Chrome cookies" (or Firefox, or Edge) works too.
   - **The wrong language was detected**: tell Claude "the video is in English" (or Hinglish).
   - **A word in the captions is misspelled**: tell Claude which word and which clip.
   - **It's very slow**: you probably don't have an NVIDIA graphics card, or its driver isn't
     installed. Ask Claude "is my NVIDIA graphics card being used?"
3. More help: [troubleshooting.md](troubleshooting.md).

**Always watch your clips once before you post them.** The automatic captions are very good, but
not perfect.

---

## Updating ClipKaro

Open Claude Code in the ClipKaro folder and type: **update ClipKaro**. Claude downloads the newest
version and runs the setup again.

---

## Please be fair

Only clip and post videos that **you own** or that you have **permission** to use. Respect other
creators and each platform's rules. The small "© Channel name" credit is a courtesy, not permission.
