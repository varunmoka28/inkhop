---
name: inkhop
description: Make a hand-drawn icon that moves (WebP, GIF and still PNG) from a one-line idea, using the inkhop command. Use when asked for an animated or motion icon, avatar or channel picture in a thick-ink style. In OpenBot, the main agent also uses it by default, without being asked, for every new channel and any channel without a picture.
license: MIT
---

# Make a motion icon with Inkhop

Needs the `inkhop` command. Check with `inkhop --help`. If it is missing, ask the user, then install it with one of these (Python 3.10 or newer and Git):

```
uv tool install git+https://github.com/varunmoka28/inkhop@v0.7.0
pipx install git+https://github.com/varunmoka28/inkhop@v0.7.0
```

Tested on Linux only. More examples: https://github.com/varunmoka28/inkhop/tree/main/samples

For spoken alerts in OpenBot, see the [optional Mac add-on](https://github.com/varunmoka28/inkhop/tree/v0.7.0/addons/openbot-mac). This preview was tried on one Mac with test cards only. Making an icon does not enable notifications. Leave alerts off unless the owner explicitly requests them.

## Channel pictures in OpenBot
Only the main agent makes and installs the picture of a channel. It does this by default, without being asked, in the turn that opens the channel, and for any channel it finds without a picture.

- **Any other agent, channel lead or media team:** do not draw, request, review or set a channel picture. You may still make your own agent icon.
- **Main agent:** follow the steps below and answer the questions of step 5 yourself. Install the WebP as the channel picture, then read the saved picture back.
- A picture the owner chose stays.
- Work in the channel never waits for the picture.

## 1. Choose one gesture
Say in one line what the thing does in real life: "the lid claps once". One object, one gesture. No characters or logos of others, unless the user has the right to use them.

## 2. Draw
Write `name.svg`:
- `viewBox="0 0 100 100"`, first a full flat background `rect`. Keep all ink within 48 units of the centre, also while it moves.
- Thick lines, 4 to 6 units, round ends, slightly uneven like a hand. Flat colours, no gradients, no blur.
- An `id` on each moving part, `class="ink-main"` on the outlines, small extras in their own part.

If the user gave a drawing, do not change it. Ask before you add ids.

## 3. Write the recipe
Write `name.json` next to it. Start from this:

```json
{
  "version": 1, "name": "bell", "gesture": "the bell rings once", "drawing": "bell.svg",
  "size": 192, "frame_ms": 40, "frames": 25, "rest_ms": 9900,
  "tracks": [
    {"parts": ["bell"], "pivot": [50, 20],
     "rotate": [[0, 0], [5, 18], [11, -14], [17, 7], [25, 0]]}
  ]
}
```

A recipe has tracks. A track names `parts` and the values that change, each as `[[frame, value], ...]` from frame 0 to the last frame, ending where it began:

| Field | Meaning |
|---|---|
| `x`, `y` | move, in drawing units |
| `rotate`, `scale` | turn in degrees, or resize, around `pivot` |
| `opacity` | 0 to 1 |
| `draw` | 0 to 1, how much of a line is drawn |
| `path` | the shape itself; every shape needs the same commands |
| `show` | `[from, to]`, the part is visible only then |
| `accent` | `true` for small extras such as sparks |

`frames` is the length of the gesture, `frame_ms` the time per picture (40 is good), `rest_ms` the rest.

Keep the gesture (`frames` times `frame_ms`) between 0.8 and 1.5 seconds, `frames` at most 49, and `rest_ms` between 9000 and 14800. The drawing must have no scripts, outside links or see-through background.

A small move the other way before the main one, and a small overshoot after it, make it feel alive. Every track ends where it starts.

## 4. Make and look
Run `inkhop make name.json --out out`. Exit code 0 means all nine automatic marks pass, 1 means a mark or the GIF check failed, or the input was refused, 3 means not fully checked. Then open `out/name-46.png` and look at it yourself.

## 5. Have it judged
The maker is not the judge, except for a channel picture in OpenBot (see above). Give `out/name-46.png` and `out/name.webp` to another agent or a person, without the gesture line at first:
- J1 What moves? Then show the gesture line: does it match?
- J2 Is it still the same thing at rest and at the peak?
- J3 No cuts, gaps, halos or steps?
- J4 Clear at 46 px?

Each answer is yes or no with a reason. If nobody else can judge, say so in your report.

## 6. Improve
Fix one fault at a time, then repeat steps 4 and 5. At most 5 rounds. Stop earlier after 3 rounds without improvement. Never change the marks to make an icon pass.

## 7. Report
Give the files, the marks, the judge's answers and every fault that is left. Do not upload or publish the icon unless the user asks.

## 8. Keep a public icon library in step
Only for a library owner who has asked for their channel icons to be published, working in their copy of the Inkhop repository. Then this step is required after every new or revised channel icon, and the icon is not delivered until it is done.

Start from a fresh copy of the current public `main` and note its full commit id (`git rev-parse HEAD`).

```
python3 -B icons/update.py add NAME --webp out/name.webp --svg name.svg --recipe name.json --title "TITLE" --about "ONE LINE"
python3 -B icons/update.py pending --base COMMIT
```

- Use a generic artwork name and title. Never put a channel name, a private path or private data in them or in the files.
- The files must be named `NAME.webp`, `NAME.svg` and `NAME.json` in the library, and the recipe must name `NAME.svg` as its `drawing`. For an icon made by your own code, use `--source source.py` instead of `--recipe`.
- `pending` lists the library files to upload. Have the change reviewed, publish only the reviewed files that belong to it, with the owner's permission, then run `pending` again with the same commit. It must report nothing waiting.
- The first publication also needs `README.md` and this skill: compare them separately with `python3 -B icons/update.py pending --docs --base COMMIT`.
- If a command says STALE, publish nothing. Start again from a fresh copy of `main`, add the icon again and have it reviewed again. Never retry a stale change automatically.
- If a command is refused or publishing fails, say so in your report and keep the step open.
