# Inkhop

Inkhop turns one hand-drawn SVG and a small recipe into an icon that moves: it rests, makes one short gesture, and rests again.

![A pencil jumps back and draws its curl](samples/pencil/out/pencil.gif) ![A clapperboard claps once](samples/clapper/out/clapper.gif)

It runs on your own computer, needs no AI model, and gives the same picture for the same input. An AI agent can write the drawing and the recipe for you with the skill in `skills/inkhop`.

## Install

You need Python 3.10 or newer. Download this repository, open a terminal in its folder, and run:

```
python3 -m venv .venv
. .venv/bin/activate
pip install .
inkhop make samples/pencil/pencil.json --out motion-out/pencil
```

## What you get

| File | Use |
|---|---|
| `pencil.webp` | the icon, 192 px (or 272 px), lossless |
| `pencil.gif` | 128 px, for apps that take no moving WebP |
| `pencil.png` | one still picture, 512 px, for apps that show no movement |
| `pencil-46.png` | every picture at 46 px, to judge the movement at sidebar size |
| `pencil-report.json` | the result of each mark |

Some apps turn a moving picture into a still one. Try yours first.

## Make your own

1. Draw an SVG with `viewBox="0 0 100 100"` and a full flat background. Give every part that moves an `id`. Mark the thick outlines `class="ink-main"`.
2. Write a recipe next to it. [`samples/clapper/clapper.json`](samples/clapper/clapper.json) is a short example.
3. Run `inkhop make my-icon.json --out my-folder` and look at the 46 px sheet.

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

## The checks

`make` checks nine marks. A1, A2, A3, A5 and A7 are read from the finished file. A4 compares the file with the drawing and recipe. A6, A8 and A9 also use the drawing and recipe.

To check a finished file again, run `inkhop check my-icon.webp --recipe my-icon.json`. Without the recipe, A4, A6, A8 and A9 are not fully checked.


| Mark | Question |
|---|---|
| A1 | right format and size |
| A2 | at most 512,000 bytes |
| A3 | loops for ever, and ends as it begins |
| A4 | every picture matches the recipe |
| A5 | all ink stays inside the circle |
| A6 | the movement can be seen at 46 px |
| A7 | gesture of 0.7 to 1.5 s, rest of 9 to 15 s |
| A8 | main lines are thick enough at 46 px |
| A9 | no pause that nobody asked for |

The GIF gets a smaller check: 128 by 128 px, at most 128,000 bytes, 2 to 50 pictures, an endless loop, and an end that matches the start. Its pictures and timing are not compared with the recipe. Its colours are reduced.

Passing does not make an icon good. Four questions need a person, or an agent that did not make the icon:

- **J1** What moves, and does it match the gesture?
- **J2** Is it still the same thing at rest and at the peak?
- **J3** Are there no cuts, gaps, halos or steps?
- **J4** Is it clear at 46 px?

## Limits

- Flat backgrounds only. No see-through icons.
- Rest loops only: one gesture, then a long rest.
- No gradients and no blur. A drawing that uses them fails mark A8.
- A drawing with very many heavy effects can take minutes. There is no time limit, so do not run drawings from strangers on a server without one.
- Tested on Linux with Python 3.12 only. macOS and Windows are not tested.
- Drawings with scripts, outside links or very large contents are refused. This is a safety measure, not a guarantee.
- Do not use characters or logos you have no right to.

## Test

```
python tests/test_extras.py
python tests/test_make_check.py
for t in tests/fix/test_*.py; do python "$t" || break; done
```

## Licence

Code: [MIT](LICENSE). Samples: [CC0](samples/LICENSE.md).
