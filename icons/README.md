# Channel icons

Hand-drawn icons that move, made for channel pictures. The artwork is [CC0](LICENSE.md): use it for anything.

| Preview | Icon | Files |
|---|---|---|
| <img src="two-bubbles/two-bubbles.webp" width="96" alt="A tick bubble and a cross bubble bump and spring apart."> | **Two bubbles**<br>A tick bubble and a cross bubble bump and spring apart. | [WebP](two-bubbles/two-bubbles.webp) · [SVG](two-bubbles/two-bubbles.svg) · [source](two-bubbles/source.py) |
| <img src="puzzle-hands/puzzle-hands.webp" width="96" alt="Two hands fit a puzzle piece."> | **Puzzle hands**<br>Two hands fit a puzzle piece. | [WebP](puzzle-hands/puzzle-hands.webp) · [SVG](puzzle-hands/puzzle-hands.svg) · [source](puzzle-hands/source.py) |
| <img src="friendly-handshake/friendly-handshake.webp" width="96" alt="Two friends raise their open hands and high-five."> | **High five**<br>Two friends raise their open hands and high-five. | [WebP](friendly-handshake/friendly-handshake.webp) · [SVG](friendly-handshake/friendly-handshake.svg) · [source](friendly-handshake/source.py) |
| <img src="marker-pencil/marker-pencil.webp" width="96" alt="A pencil leaves a short thick mark."> | **Marker pencil**<br>A pencil leaves a short thick mark. | [WebP](marker-pencil/marker-pencil.webp) · [SVG](marker-pencil/marker-pencil.svg) · [source](marker-pencil/source.py) |
| <img src="puzzle-friends/puzzle-friends.webp" width="96" alt="Four puzzle friends click together."> | **Puzzle friends**<br>Four puzzle friends click together. | [WebP](puzzle-friends/puzzle-friends.webp) · [SVG](puzzle-friends/puzzle-friends.svg) · [source](puzzle-friends/source.py) |
| <img src="window-panels/window-panels.webp" width="96" alt="Layout panels lift out of a window and snap back."> | **Window panels**<br>Layout panels lift out of a window and snap back. | [WebP](window-panels/window-panels.webp) · [SVG](window-panels/window-panels.svg) · [source](window-panels/source.py) |
| <img src="learning-book/learning-book.webp" width="96" alt="A graduation cap hops above an open book."> | **Learning book**<br>A graduation cap hops above an open book. | [WebP](learning-book/learning-book.webp) · [SVG](learning-book/learning-book.svg) · [source](learning-book/source.py) |
| <img src="folder-star/folder-star.webp" width="96" alt="A star pops out of a folder."> | **Folder star**<br>A star pops out of a folder. | [WebP](folder-star/folder-star.webp) · [SVG](folder-star/folder-star.svg) · [source](folder-star/source.py) |
| <img src="branching-flask/branching-flask.webp" width="96" alt="A lab flask with a branching pattern wobbles."> | **Branching flask**<br>A lab flask with a branching pattern wobbles. | [WebP](branching-flask/branching-flask.webp) · [SVG](branching-flask/branching-flask.svg) · [source](branching-flask/source.py) |
| <img src="clapper/clapper.webp" width="96" alt="A film clapperboard claps."> | **Clapperboard**<br>A film clapperboard claps. | [WebP](clapper/clapper.webp) · [SVG](clapper/clapper.svg) · [recipe](clapper/clapper.json) |
| <img src="film-friends/film-friends.webp" width="96" alt="Three friends pop up behind a strip of film."> | **Film friends**<br>Three friends pop up behind a strip of film. | [WebP](film-friends/film-friends.webp) · [SVG](film-friends/film-friends.svg) · [source](film-friends/source.py) |
| <img src="globe-tap/globe-tap.webp" width="96" alt="A pointer taps a globe and it springs back."> | **Globe tap**<br>A pointer taps a globe and it springs back. | [WebP](globe-tap/globe-tap.webp) · [SVG](globe-tap/globe-tap.svg) · [recipe](globe-tap/globe-tap.json) |
| <img src="bell-hop/bell-hop.webp" width="96" alt="A bell hops up once and rings."> | **Bell hop**<br>A bell hops up once and rings. | [WebP](bell-hop/bell-hop.webp) · [SVG](bell-hop/bell-hop.svg) · [recipe](bell-hop/bell-hop.json) |
| <img src="card-fan/card-fan.webp" width="96" alt="The front card pops up out of a fan of three cards."> | **Card fan**<br>The front card pops up out of a fan of three cards. | [WebP](card-fan/card-fan.webp) · [SVG](card-fan/card-fan.svg) · [recipe](card-fan/card-fan.json) |
| <img src="stamp-press/stamp-press.webp" width="96" alt="A hand stamp presses once onto a card."> | **Stamp press**<br>A hand stamp presses once onto a card. | [WebP](stamp-press/stamp-press.webp) · [SVG](stamp-press/stamp-press.svg) · [recipe](stamp-press/stamp-press.json) |
| <img src="letter-hop/letter-hop.webp" width="96" alt="A smiling letter hops out of an open envelope and drops back in."> | **Letter hop**<br>A smiling letter hops out of an open envelope and drops back in. | [WebP](letter-hop/letter-hop.webp) · [SVG](letter-hop/letter-hop.svg) · [recipe](letter-hop/letter-hop.json) |

Each picture rests on its first frame for a few seconds, moves, and repeats.

## Use an icon

Download the WebP and set it as the channel picture. Some apps show only the still first frame.

## Change an icon

Icons with a `source.py` are drawn with the Linux libraries librsvg, cairo and libwebp. `branching-flask` needs `resvg_py==0.6.0` and Pillow instead. Recipe icons use Inkhop itself.

Edit the source, then rebuild into a scratch folder and look at the result.

```sh
python3 -B icons/build.py NAME --out motion-out/NAME
```

For `two-bubbles`, `puzzle-hands` and `marker-pencil`, the SVG is the drawing that `source.py` moves. For the other `source.py` icons the drawing lives in the code and the SVG is an exported still. A rebuild can differ by a few pixels with other library versions, so the published WebP is kept as approved until you replace it.

## Add or revise (required after every new or changed channel icon)

Start from a fresh copy of the current public `main` and note its full commit id.

```sh
git rev-parse HEAD
python3 -B icons/update.py add NAME --webp FILE --svg FILE --source FILE --title "TITLE" --about "ONE LINE"
python3 -B icons/update.py pending --base COMMIT
```

Use `--recipe FILE` instead of `--source` for an Inkhop recipe. Use generic artwork names, never the name of a private channel. `pending` checks the library and lists the files to upload. Publish only those, after review, then run it again with the same commit: it must report nothing waiting. If it says STALE, publish nothing: start again from a fresh copy and have the change reviewed again. It never uploads or deletes.
