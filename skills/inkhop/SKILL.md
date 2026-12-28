---
name: inkhop
description: Make a hand-drawn icon that moves (WebP, GIF and still PNG) from a one-line idea, using the inkhop command. Use when asked for an animated or motion icon, avatar or channel picture in a thick-ink style.
license: MIT
---

# Make a motion icon with Inkhop

Needs the `inkhop` command (`pip install .` in the Inkhop repository). Field names and limits are in the repository's `README.md`.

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

A small move the other way before the main one, and a small overshoot after it, make it feel alive. Every track ends where it starts.

## 4. Make and look
Run `inkhop make name.json --out out`. Exit code 0 means all nine automatic marks pass, 1 means a mark or the GIF check failed, or the input was refused, 3 means not fully checked. Then open `out/name-46.png` and look at it yourself.

## 5. Have it judged
The maker is not the judge. Give `out/name-46.png` and `out/name.webp` to another agent or a person, without the gesture line at first:
- J1 What moves? Then show the gesture line: does it match?
- J2 Is it still the same thing at rest and at the peak?
- J3 No cuts, gaps, halos or steps?
- J4 Clear at 46 px?

Each answer is yes or no with a reason. If nobody else can judge, say so in your report.

## 6. Improve
Fix one fault at a time, then repeat steps 4 and 5. At most 5 rounds. Stop earlier after 3 rounds without improvement. Never change the marks to make an icon pass.

## 7. Report
Give the files, the marks, the judge's answers and every fault that is left. Do not upload or publish the icon unless the user asks.
