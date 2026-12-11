# Background music by mood

This folder holds your own background music for clips, one folder per mood.

Only this README is on GitHub. The tracks you put here stay on your computer. ClipKaro ships no music.

**On hold:** background music is built, but clips get no music for now, because it doesn't suit
podcasts. `"music": true` in settings.json switches it on.

## The moods

| Folder | For | Kind of music |
|---|---|---|
| `chill/` | calm talk, explanations, a relaxed story | lo-fi, soft beats |
| `upbeat/` | light, positive, quick | pop, happy beats |
| `hype/` | gaming wins, sport, big energy | trap, EDM, rock |
| `suspense/` | mystery, tension, true crime | dark ambient, pulses |
| `emotional/` | sad or touching stories | piano, strings |
| `funny/` | comedy, awkward moments | quirky, playful |
| `inspiring/` | motivation, success stories | cinematic, uplifting |

`python run.py music` makes these folders and shows how many tracks each has.

## Adding or changing tracks

- **Add a track:** put it in the folder of its mood. Any file name works (`.mp3`, `.wav`, `.m4a`,
  `.ogg`, `.flac`). Or, from the ClipKaro folder:

      python run.py music add "C:\Downloads\lofi.mp3" chill

  A folder full of tracks works too. Or just tell Claude: "add this music as chill: C:\Downloads\lofi.mp3".
- **Take a track out:** delete the file, or `python run.py music remove lofi.mp3`.
- **A new mood:** make a new folder, for example `music/romantic/`, and put tracks in it.

## Use only music you may use

YouTube, Instagram and Facebook mute or block clips with copyrighted songs. Free sources: the YouTube
Audio Library (check each track's licence) and Pixabay Music.
