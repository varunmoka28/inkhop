# Source of the icons

## Make a new moving icon

One icon is one line in a file in `sets/`, for example a new file `sets/17-mine.txt`:

```text
@Developers|developer code software
my-beacon|pulse|c 50 50 34 lb;*c 50 50 18 co;*c 50 50 6 w
```

- Every file starts with an `@` line: a group and its search words. The name must be new. To include an icon in one or more industry filters, add its name and industry keys to `market/industries.json`. Use the keys in `INDUSTRIES` in `market/build.py`.
- Then `name|motion|drawing`, with more search words as an optional fourth part.
- **Motions:** hop, ring, sway, wig, tap, pop, pulse, spin, slide, lift, sink, flip, grow, rise, blink, orbit, shake, fly, nod.
- **Drawing:** commands split by `;` on a 100 x 100 square. `*` in front marks what moves (at least one), `+` a spark.
- **Shapes:** `c x y r colour`, `r x y w h colour`, `e x y rx ry colour`, `p colour PATH`, `l PATH`, `s colour width PATH`, `t x y height colour TEXT`. TEXT is in capitals; PATH takes only M, L, Q, C, Z, T and S.
- **Ready-made:** face, doc, win, cloud, gear, db, mag, man, bot, shield, lock, star, spark, heart, bolt, tick, cross, rays. See `macro()` in `engine.py`.
- **Colours:** `COL` at the top of `engine.py`.

Then draw it, from this folder:

```bash
uv run --no-project --with resvg-py==0.6.0 --with 'Pillow>=11' --with numpy python3 -B engine.py build ../entries my-beacon
```

It writes `my-beacon.webp` and `my-beacon.json` into `market/entries/` (keep the folder before the names). If it says
it changed the movement, make the `*` part bigger or keep the change. Look at the picture, then rebuild the page as below.

## How the market icons are made

How each market icon is drawn and moved, so anyone can change one and rebuild it.

| Icons | Drawing and motion code | Rebuild |
|---|---|---|
| 3,465 set icons | `engine.py`, `sets/*.txt`, `descriptions.txt` | `engine.py build [DIR]` |
| 19 letter icons | `letters.py` (uses `icons/_kit.py`) | `letters.py [DIR]` |
| server-care | `server_care.py`, `server-care.svg` | `server_care.py [DIR]` |
| 20 other icons | `icons/NAME/` or `samples/NAME/` at the top of the repository | see there |

Run from this folder:

```bash
uv run --no-project --with resvg-py==0.6.0 --with 'Pillow>=11' --with numpy python3 -B engine.py          # check
uv run --no-project --with resvg-py==0.6.0 --with 'Pillow>=11' --with numpy python3 -B engine.py words    # rewrite keywords and entries
uv run --no-project --with resvg-py==0.6.0 --with 'Pillow>=11' --with numpy python3 -B engine.py build    # redraw pictures too
```

Add search words in `keywords.txt`, then run `engine.py words`. Removing a word there does not remove it from the
40 icons that are not in `sets/`: edit their entry in `../entries/` too.

After icons or words change, rebuild the meaning search and the page (from the top of the repository):

```bash
uv run --no-project --with fastembed==0.10.0 python3 -B market/semantic.py
uv run --no-project --with 'Pillow>=11' python3 -B market/build.py
```
