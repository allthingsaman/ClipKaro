# Sound effects by mood

This folder holds the sound effects ClipKaro plays in a clip: a boom on a shocking line, a "boing" on a
punchline, a cheer on a big win. There is one folder per mood. Claude marks 0-2 moments in a clip that
call for a sound, and only for moods that have sounds in them.

Only this README is on GitHub. The sounds in the mood folders stay on your computer.

## The default sounds (the free starter set)

`python install.py` fills the mood folders with a free starter set: 33 short sounds from
[Mixkit](https://mixkit.co/free-sound-effects/). They are free to use in your videos, also commercial
ones, and no credit is needed. Each file comes straight from Mixkit to your computer while ClipKaro is set up.
Mixkit's terms let you use the sounds in your videos, but not share the sound files themselves, so they
are not stored on GitHub.

After the download, `sounds/SOURCES.txt` lists every sound and where it came from.

| Folder | For | Starter sounds |
|---|---|---|
| `attention/` | a new point, "listen to this" | bell dings, a pop alert |
| `shock/` | a shocking line or reveal | bass hits, a cinematic drum impact |
| `fear/` | something scary or tense | a horror impact, a suspense hit |
| `funny/` | a punchline, an awkward moment | boings, a record scratch, a clown horn |
| `sad/` | a sad or emotional moment | a slow sad trombone, a sad party horn |
| `hype/` | a big win | crowd cheers |
| `reveal/` | an answer, a result | a fanfare "ta-da", a magic sparkle |
| `fail/` | a mistake | wrong-answer buzzers, a sad trombone |
| `money/` | money talk | coins, a money bag drop |

Setup ends with one line about the sounds: `[ok]` when they are all there, `[!]` when some could not be
downloaded (no internet, for example). Skipped them at setup (`python install.py --no-sounds`), or some
failed? Run `python install.py` again later, or just:

    python run.py sfx starter

It fills the mood folders that are still empty and fetches only the starter sounds that never came. A
starter sound you deleted doesn't come back, and your own sounds are never touched.

## Changing the sounds

- **See what you have:** `python run.py sfx` shows every mood and how many sounds it has.
- **Add a sound:** put the file in the folder of its mood. Any file name works (`.mp3`, `.wav`, `.m4a`,
  `.ogg`, `.flac`). A short sound, under 2.5 seconds, works best.
  Or, from the ClipKaro folder:

      python run.py sfx add "C:\Downloads\boom.mp3" shock

  A folder full of sounds works too. Or just tell Claude: "add this sound as shock: C:\Downloads\boom.mp3".
- **Take a sound out:** delete the file, or `python run.py sfx remove boom.mp3`.
- **Swap a default sound for your own:** delete the starter sound you don't like and add yours next to the
  others.
- **A new mood:** make a new folder, for example `sounds/romantic/`, and put sounds in it.
- **Get the default sounds back:** empty a mood folder, then run `python run.py sfx starter`.
- **No sound effects for one video:** say "no sound effects". For a specific one, say for example
  "a boom when he says the number".

## Use only sounds you may use

Pixabay, Mixkit and the YouTube Audio Library give permission to use their sounds in videos. A sound
taken from someone else's video usually is not allowed.
