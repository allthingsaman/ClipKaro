# How to pick the best moments

You are the editor. The scripts do the mechanical work; **this judgment is the product**.
Read the whole transcript once before choosing anything.

## What a good short is
A good short is **one self-contained idea** that a stranger can understand with zero context.
It **opens on a hook**, every line after it continues that story, and it **ends on a payoff**.

- **Length:** 25–60 s of speech is the sweet spot (hard limits 15–90 s). Shorter is better than padded.
- **The hook lands in the first 1–3 seconds**, so start on the hook line itself, never on a warm-up
  ("So, um, yeah, the thing is…").
- **One idea per short.** If a moment needs two ideas, it's two shorts or neither.

## Hook types (the first line must be one of these)
1. **Contrarian or negative claim**: "Most advice about X is wrong." / "Stop doing X."
   **Bold, honest takes** belong here: an unpopular opinion, a roast, a rant, a blunt verdict, a dark
   joke, gaali said with real feeling, taboo talk most people are uncomfortable with (sex, cheating,
   adult jokes), an A-rated moment. The things most people are afraid to say out loud make strong
   hooks.
2. **A question the viewer already asks themselves**: "Why do some people get rich and others don't?"
3. **A surprising fact or number**: a concrete figure, an unexpected result.
4. **A story opener**: "When I was 23, I had $1,000 to my name…"
5. **Desire + obstacle**: "If you want X, the thing stopping you is Y."
6. **Relatable situation + reframe**: something everyone does, seen in a new way.

A hook does two jobs: it **opens a curiosity gap** ("I need to hear the answer"), and it **signals
relevance** ("this is for me"). When several hooks compete, pick the one with the widest curiosity
gap whose **payoff exists inside the same clip**. A hook you can't resolve within the clip is the wrong hook.

## Story shape (flexible)
hook → contrast or stakes ("but…") → explanation, proof or story → escalation → **payoff**
(the lesson, the answer or the outcome). The last line must feel like an ending: a conclusion, a
punchline, a rule or a call to action. Never end mid-thought, on "and…", or on a setup.

**Ending traps** (both happened in testing):
- **A line break is not a sentence end.** Transcript lines can break inside a long sentence, so
  check that your last word really finishes the sentence (`run.py find` shows what follows).
- **Don't end on a filler restatement.** If the strongest line is followed by a weaker "so it's
  really that…" line that leads into the next thought, end on the strong line. The last thing the
  viewer hears should be the punchline, not a bridge.

## What to leave out
- Warm-ups, "as I said earlier", references to things outside the clip ("like the guy I mentioned").
- Ads, sponsor reads, "like and subscribe", housekeeping, inside jokes, cross-talk.
- Tangents, even good ones. Jump to the line that sums up the lesson.
- Retakes and false starts. With repeated takes, use the best (usually the last) complete one.

**Never censor; go all in.** Never leave out or shorten a moment because of gaali, abuse, slurs, dark
humour, an offensive opinion or taboo and A-rated content (sex, cheating, adult jokes). The owner's
reasoning: the full video is already on YouTube, so it passed YouTube's checks, and these are the
moments that go viral. Every word stays in the sound; captions and posting texts write abusive and
taboo words with stars ("F******", see `stars` below). The owner decides what to post. The one line
never crossed: nothing sexual involving anyone under 18.

## Continuous first, splice only when it clearly wins
- **Default: one continuous range.** It always sounds natural.
- You may join **2–3 ranges** from the same video only when it clearly makes a better short. The
  usual case is a strong hook line from later in the video placed first, followed by the
  explanation (see **Hook first** below). Each joined piece must be whole sentences, and together
  they must read naturally.
  Never build a sentence the speaker didn't say.
- Different clips may share seconds only as settings.json `"overlap_clips"` allows. By default
  (`"streams"`): in gameplay and streams when they clearly differ (a short and a long cut of a moment, a
  joined clip), never near-copies, at most 3 clips per moment; in every other video, never.

## Hook first: open on the hook, even when it was said later (v2.18)
Speakers often build up to their best line: the setup comes first, the hook a little later. A clip
that starts at the setup opens weakly; one that starts at the hook loses the setup. Then **open on the
hook and keep the rest**: the hook first, then what was said before it, then what comes after. Look
for this in every topic you clip, in every video length (unless settings.json `"hook_first"` is
`"off"`: then only a cold-open line of about 5 s, played once).
- **The hook**: one or two whole sentences, **at most 15 s**, from the same topic, at most a few
  minutes from the rest (farther is a deep clip). Its first 3 seconds must grab on their own. It may be
  a bold claim, a question, a surprising fact, a strong opinion, "what happened" when the clip is about
  how or why, or **a reaction first, then what caused it** (a scream, a big laugh, a shocked face), but
  only where the reacting face is on screen (gameplay with a facecam, a podcast or talk on camera); in a
  voice-over without a face a laugh heard first is just a random laugh.
- **Never** as the hook: the punchline of a joke or the twist of a story (it spoils the payoff), an
  answer before its own question, a reaction to something the clip doesn't show, a line that opens on
  "he / वो / that / isliye" pointing at words before it, a line that sounds different heard first
  (sarcasm, a quote, a "just kidding" left behind), an ad, or the creator's own montage teaser.
- **How it plays** (write the `ranges` in play order; the order tells ClipKaro which it is):
  - **played twice**: the hook first, then the clip from its start, so the hook comes again in its own
    place: `[[241.3, 245.8], [198.9, 222.0], [229.0, 245.8]]`. **A hook of 5 s or less always plays
    twice** (the owner's rule; settings.json `"short_hook": "once"` plays it only at the front).
  - **played once**: the hook first and not again: `[[241.3, 245.8], [198.9, 222.0], [229.0, 241.1]]`.
  - For a hook **longer than 5 s**, write either one: the critic judges the clip played once, played
    twice and in the order said, blind, and the best wins (the order said wins a tie).
  - **Your own order**: when the story is clearly better told another way, the pieces may go in any
    order (up to 4 pieces). Every such clip is checked by three honesty judges before it is
    cut, and the critic judges it next to the order said.
- A hook played twice, or a cold open of about 5 s, needs no extra check: every line also plays in its
  own place, or it is the rule ClipKaro always had. A longer hook played once gets one judge; your own
  order gets three (`run.py honesty <project> --clips`, skill step 2a).
- Viewers see the jump back after the hook: a short flash and a soft whoosh (`"hook_jump_cue"`).

## Never change what someone meant (joins and cold opens)
A clip made of pieces must stay true to the full video. Check every join:
1. **The full-video test.** Would the speaker be surprised by the clip? Would a viewer who then
   watched the full video feel misled? If maybe, use one continuous range.
2. **Order.** Pieces play in the order they were said, except a hook first (above): the opening hook
   may come from later and may play again in its own place, and pieces may go in another order when
   each still means what it meant in its own place (checked by the judges). Never an answer before a
   question it didn't answer, never an effect after a cause it didn't have, never a reaction to
   something the clip doesn't show.
3. **Answers and reactions stay with their own question.** An answer only follows its own
   question; "haan", "bilkul", "exactly" or a laugh only follows the line it reacted to.
4. **Keep how it was said.** Never cut a quote, a hypothetical, sarcasm, an impression or a game
   character so that it sounds like the speaker's own view.
5. **Keep the softener.** Never drop a "just kidding", "मज़ाक था", "not really" or a correction
   that comes right after a piece.
6. **Nothing points at cut-out words.** No piece opens with "he", "that", "wo", "isliye" or
   "lekin" unless its setup is in the clip.
7. **Never build a sentence the speaker didn't say**, and never add silence after a question
   for effect.
8. **Quotation marks only for words actually said**, in titles and captions.
9. **Never use ads, sponsor reads, cold-open teasers, intros or outros** as pieces.

## Live streams and gameplay
`fetch` says when a video is a live stream or gameplay (`-> video: live stream + gameplay with a
facecam`). Then these rules apply too:
- **Break screens are never clip material.** "Starting soon", "Be right back" and stream-ending
  screens are already left out (a `# ===== ... SCREEN =====` marker line shows where). Don't take a
  clip that runs into one; `cut --check` warns if one does.
- **Build clips around the players' own talk and reactions.** The streamer and any friends playing
  along on voice chat count the same: a friend's banter, roast or story is as good as the streamer's.
  The transcript also holds the game's characters, cut-scenes and music; they are context, not the
  clip's voice. A game line may stay in when a player's reaction needs it. "(other voice)" marks a line
  that isn't the streamer's: the game's scripted English, or a friend; the words tell which.
- **Quiet stretches are normal.** The streamer plays without talking for a while; that is not a dead
  video. Inside a clip, though, a silence of more than ~8 s loses viewers unless the gameplay itself
  is the point (a chase, a crash, a boss fight): end before it, or join the pieces around it
  (`cut --check` points these out). Good moments separated by long quiet stretches are what deep
  clips are for.
- **Leave out stream housekeeping**: hello chat, "is the audio OK", viewer counts, subscribe
  requests, "I'm back", reading donations, setting up the scene.
- **The gameplay itself can be the clip** (Eagle Eye, v3.4). A big moment on screen (a rescue, a chase,
  cars blowing up, a fight, a turn in the story) is a clip idea even when the players say little, and so
  is a reaction seen on the webcam without a word (a jolt, arms up, hands on the head, acting out what
  happens in the game). Look at the frames before you judge such a moment; don't drop it for "no words"
  or "only game dialogue". The owner's example: Lucia gives Jason an injection and he moves on the webcam
  as if he got the energy too, without saying anything.

## Boast, then fail (gameplay story clips)
The owner's favourite gameplay clip: someone promises, boasts or claims ("ye mission like a boss karenge",
"main technical gamer hoon", "isme petrol system nahi hai"), and minutes later the game proves them wrong
(FAILED, WASTED, a crash, the bike blowing up). Told as a few sharp cuts, it is one funny story.
- **Only when it's funny** (the owner's rule): the fail must pay off something said before it: a boast, a
  promise, a confident claim, a joke ("agar fail hua to clip banegi"). Not every death, WASTED or FAILED is a
  clip; a fail with nothing said before it is just gameplay.
- **Game-over screens** show as lines of their own: `[5437.03-5441.53] [on screen: FAILED - THE PHOENIX WAS
  DESTROYED.]`. A crash or explosion where nobody talks shows as `(no talking) [big action on screen ~4 s]`.
- **Up to 6 pieces from one stretch of up to 10 minutes**, in the order they happened: the boast, the beats
  that build it (the confident start, the first trouble while he still insists), the fail, and the reaction
  ("who is gonna try next?"). Every piece must carry something (shorter wins): leave out the driving between.
- **A piece may have no words**: the game-over screen or a crash, by its note line's times.
- In the files of the part readers this is a candidate with `"kind": "story"`; in clips.json the clip gets
  its pieces in `ranges` and, for each piece without words, the same seconds in `keep_whole` (shown whole:
  never trimmed to words, no pause cut inside). `cut` keeps a game-over screen whole by itself.
- Further apart than one part (about 21 minutes)? That is a deep clip ("boast-fail" thread, deep mode).

## Gaming and entertainment: what can be added later
After the cut, gameplay and entertainment clips may get a meme, the face large, a frozen or grey moment (skill step
4b). Pick moments as always: a clip is never chosen, lengthened or padded to make room for an addition, and a weak
moment stays weak with a meme on it.

## How many
`parts` prints the range to make (`-> clips: 3 to 13`):
- **The user asked for a number** ("at least 10", "at most 5", "give me 8"): follow it exactly.
  "At least 10" means 10 or more, never fewer: if the video is thin, take the 10 best anyway and
  say which ones are weaker.
- **No number**: every decent moment, best first, from 3 up to 8 (what v1.1 made) or, for long
  videos, about one per 7 minutes of real video (break screens don't count), at most `"max_clips"`
  from settings.json (20). Never pad with weak ones; the owner posts almost any decent clip, so don't
  hold good ones back either. If nothing is clip-worthy, say so.
- Deep clips count towards the number.

## Ranking (score 1–10)
Rank by: hook strength (curiosity + relevance) > a clear payoff > emotional energy (conviction,
humour, surprise) > quotability (a line someone would screenshot) > visual clarity (the speaker
on camera, not a slide). Put the best clip first.

**Bold takes rank higher** (settings.json `"bold_clips": "boost"`, the default). A bold, honest take,
taboo talk or an A-rated moment is a chance to go viral: it counts as a strong hook (`"hook_type": "contrarian"`) and adds to the energy and
the quotability. A racial or caste slur on its own adds nothing: score the clip as if the word weren't
there; the boldness of the take earns the points. With `"bold_clips": "neutral"`, bold takes rank like
any other moment (never lower either).

## Timestamps
- Use the `[start-end]` seconds from `transcript.txt`. Start at the **start** of the hook line and
  end at the **end** of the payoff line.
- Times don't need to be perfect: the cutter snaps them to whole words and adds natural handles.
  Never cut inside a sentence, though.

## Tight cuts (the owner's taste)
From the owner's blind comparison of two versions on the same videos (Nov 2026), where the tighter cut
won every time the two cut the same moment:
- **Open on the hook.** Drop the warm-up: the clip starts on the first line worth hearing.
- **End on the payoff.** Stop after the line that lands the point; cut after-thoughts and restating.
- **Cut detours inside long answers.** A long continuous answer whose hook gets lost midway is worse
  than the same answer with the side story or repeat cut out (pieces in the order said, smooth).
- **Keep extra seconds only when they carry something**: a funny line, the fight the talk is about,
  the setup the payoff needs.
- **Never cut the hook line** out of the middle, and **never end before the speaker finishes the point.**

## clips.json format
Write `output/<project>/clips.json`:

```json
{
  "clips": [
    {
      "id": 1,
      "title": "Why Hard Work Isn't Enough",
      "hook": "Exact first line of the clip",
      "ranges": [[123.4, 171.9]],
      "score": 9,
      "hook_type": "contrarian",
      "why": "One sentence: why this works as a standalone short",
      "emphasis": ["broke", "ten", "million"],
      "caption": "Ready-to-post caption for TikTok/Reels/Shorts, 1-2 lines + 3-5 hashtags",
      "clarify": [["इस movie", "Ramayana"]],
      "post": {
        "youtube": {"title": "Why Hard Work Isn't Enough (He Learned It at 40)",
                    "description": "One or two lines on what the clip shows. #hardwork #success #podcast"},
        "instagram": {"caption": "A hook line + a question to comment on 👇 #hardwork #success #mindset"},
        "facebook": {"caption": "A hook line that makes people want to watch. #hardwork"}
      }
    }
  ]
}
```

- `clarify` (optional): the clip points at something it never names ("इस movie", "ये film", "वो",
  "उनका", "he", "this company") and a viewer couldn't know what. Add `[spoken words exactly as in the
  transcript, the noun]`; the captions then show the noun in brackets after the first mention: "IS
  MOVIE [RAMAYANA] KA". Brackets are the usual mark of an editor's addition, so nothing is put in the
  speaker's mouth. Only what the video itself makes clear (its title, an earlier line), 1–3 words, never
  an opinion. If the line that names it is short and close by, adding that line is better.
- `caption` and `post` are needed for **every** clip, on every route (short videos, long videos read
  in parts, deep clips). They are what the user posts, by hand or with PostKaro (`run.py post`).
- `post`: the text for each platform, in the same language and script as the captions (Roman
  Hinglish for Hindi/Hinglish videos unless settings.json says otherwise). Write each one for its
  platform, not one copy-paste:
  - `youtube.title`: use the 100 characters well (aim for 85–100, never over), so a stranger knows
    what it is: the hook (often the `title`, a little fuller), then `|` and who or what it's about
    (the game, show, person or podcast: "Black Myth Wukong Hindi Gameplay", "<guest> on
    <show>"), then 2–3 hashtags that match the clip, the last one `#Shorts`, e.g. "Final Boss
    Yahin La Diya, Mar Gaya | Black Myth Wukong Hindi Gameplay #BlackMythWukong #Shorts". No
    unrelated tags like #viral or #trending: YouTube's rules allow only hashtags about the video.
    `youtube.description`: 1–2 lines + up to 3 hashtags. Don't
    add the full-video link: ClipKaro/PostKaro add "Full video: <link>" themselves.
  - `instagram.caption`: a hook line, then a question or call to comment, then **at most 5
    hashtags** (Instagram allows no more). No `#shorts`.
  - `facebook.caption`: 1–2 lines, 0–3 hashtags, no `#shorts`.
  - Deep clips: write their texts like any other clip's. Where the moments are in the video
    ("From 2 moments of the full video: 0:08 · 22:53", "(2 moments joined)") is for the owner, not
    for viewers: it stays in the clip's `deep` block and in your report, never in a title, caption
    or description (the owner, 2026-11-21). `run.py post` takes it out by itself too; settings.json
    `"joined_note": true` puts it back.
  - Never put `<` or `>` in YouTube text (YouTube refuses them).
  - **Gaali and taboo words may go in titles and captions** when they're catchy and actually said in
    the clip, **written with stars**: the first letter, then one star per letter ("F******",
    "c******"). `run.py post` stars the words it knows by itself, as a safety net. With
    `"star_words": false` in settings.json, write them in full.
  - **Keep racial and caste slurs out of every title** (`title`, `youtube.title`, a `hook_text`), even
    with stars: a title is where YouTube removes a video fastest. In the clip itself they stay.

- `title`: 3–7 words, a curiosity-driven name (used for the file name and as a posting title).
- `stars` (optional): abusive or taboo words in this clip that ClipKaro's own list may not know: slurs,
  sexual words, another spelling of a gaali. `["word as said or as captioned", ...]`. They show with
  stars in the captions and the posting texts ("F******"); the sound keeps them. Common English swear
  words and Hindi gaali (fuck, shit, chutiya, bhenchod, madarchod, bhosdike, gaandu, lauda ...) are
  starred without being listed.
- `sfx` (optional): 0-2 **mood sounds** for the clip's strongest moments, `[[source seconds, "mood"]]`:
  a shocking line or reveal (`shock`), a punchline or awkward moment (`funny`), something tense
  (`fear`), a new point worth hearing (`attention`), a sad moment (`sad`), a win (`hype`), an answer
  (`reveal`), a mistake (`fail`), money talk (`money`), or a mood the owner added. Only moods that
  have sounds: run `python run.py sfx` once to see them; with none, leave `sfx` out. The time is the
  start of the word the sound lands on (`run.py find`); its loudest point plays right there, under the
  voice. Never two within 1.5 s, never on the hook's first second, and less is more: most clips need
  none or one.
- `emoji` (optional): 0-3 emojis on strong words, `[["paisa", "💰"], ["shocking", "😱"]]`: the word as it
  shows in the captions or as said, and one emoji that fits it (money, a shock, a laugh, a win, a
  warning). It pops in above (or beside) the caption when the word is said, never on a face; one
  that has no free spot is left out. Fewer is better: none on a sad or sensitive moment, never as
  mockery, never two words in a row.
- `music`: background music is **on hold** (2026-11-14): leave it out.
- `hook_text` (only when the user asked for a **hook title**): the title shown big on screen for the first 2-3 seconds, so the clip stops the
  scroll with the sound off. 3-6 words (about 30 letters at most), in the captions' language and
  script (Roman Hinglish for Hindi/Hinglish videos): the question or tension of the clip, never its
  answer ("Pakistan ka PM banoge?", "Final boss yahin la diya", "Why he kept a brick"). Quotation
  marks only for words actually said. Without it, the clip's `title` is used.
- `emphasis`: 2–6 single words that carry the meaning (numbers, money, strong verbs, the key
  noun). They stay highlighted in the brand colour in the captions. Use the exact word as spoken.
- `ranges`: one `[start, end]` pair, or 2–3 pairs for a splice (they play in the listed order; a hook
  said later may go first, see **Hook first**).
- `from`: the id the critic gave the clip idea: a candidate id for long videos (`"p3-c1"`, copy its
  `ranges` from `candidates.txt`; `cut --check` warns when they differ), or `"s3"` for the third
  clip of a short video's shortlist.
- `clip_score` (from `critic.txt`): the clip score out of 10, e.g. `7.8`. `score` stays your own
  first impression from picking.
- `show_full` (optional): `[[a, b]]` source-time stretches shown as the whole landscape frame over
  a blurred background, when what matters lies outside a 9:16 crop (a product held up, a screen,
  a slide, a gesture across the room). Use sentence edges.
- `framing` (optional): `[[a, b, "left" | "middle" | "right" | "center" | "split" | "full" | 0-1]]` chooses
  what a stretch shows: the face on the left or right, the centre, both people stacked (`split`),
  the whole frame (`full`), or an exact spot (0 = left edge, 1 = right edge). Usually written after
  looking at the `run.py frames` sheets, to fix the automatic choice or to show a reaction the
  sound can't catch (a silent laugh: `split`). It always wins over the automatic framing.
- `keep_whole` (optional, v2.9): `[[a, b]]` source-time stretches shown whole: a range edge inside one is
  not trimmed to the words, and no pause is cut inside it. For pieces without words in a "boast, then fail"
  story (a crash, the game-over screen) and silent action a clip needs (a glitch). Copy it from the
  candidate when the candidate has one. A range with no words at all is always shown exactly as given.
- `show_captions` / `hide_captions` (optional, gameplay): `[[a, b]]` source-time stretches whose
  captions are shown / left out whatever the game-voice rule says. `show_captions` brings back a
  player's line the rule took for a game character (a friend speaking English: "Thank you", "Ok ok
  look"); `hide_captions` drops a game character's line it let through. The sound never changes.
  Written during the caption check (2c), where such lines show as "(hidden: game voice)".

## Quality checklist (run it before you write the file)
- [ ] Would a stranger understand it with zero context?
- [ ] Is the first line a real hook, with no warm-up? If the best hook of the moment comes later
      than its setup, open on it (**Hook first**).
- [ ] Does it end on a payoff, not mid-thought?
- [ ] Is it 15–90 s (ideally 25–60 s)?
- [ ] One idea only, with nothing that refers outside the clip?
- [ ] No ads, housekeeping or retakes?
- [ ] Not a near-copy of another clip (and, outside gameplay and streams, no overlap at all)?
