"""Fault 2. Pass mark: A6 distance counts only movement that can be seen. Unseen parts and a round
shape turning on itself give a FAIL; seen movement and the clapper still pass."""
from common import *  # noqa: F403

t = tmp("f2")
blink = {"parts": ["big"], "opacity": [[0, 1], [12, 0.2], [25, 1]]}
go = {"parts": ["g"], "x": [[0, 0], [12, 20], [25, 0]]}


def a6(name, extra, tracks, want):
    code, out, _ = make(t, name, HEAD + extra + "</svg>", tracks)
    expect(f"{want}: {name}", status(out, "A6") == want, line(out, "A6"))


a6("invisible-accent-mover", BIG + '<circle id="g" cx="30" cy="20" r="3" opacity="0"/>',
   [{**go, "accent": True}, blink], "FAIL")
a6("see-through-paint-mover", BIG + '<circle id="g" cx="30" cy="20" r="8" fill="#000" fill-opacity="0"/>',
   [go, blink], "FAIL")
a6("background-colour-mover", BIG + '<circle id="g" cx="15" cy="15" r="4" fill="#ffdfca"/>', [go, blink], "FAIL")
a6("mover-hidden-behind", '<circle id="g" cx="12" cy="15" r="3"/><rect x="6" y="8" width="30" height="14" fill="#777"/>'
   + BIG, [{"parts": ["g"], "x": [[0, 0], [12, 10], [25, 0]]}, blink], "FAIL")
a6("off-canvas-mover", BIG + '<circle id="g" cx="200" cy="200" r="8"/>', [go, blink], "FAIL")
round_ = '<circle id="c" cx="50" cy="50" r="25" fill="#28222b" stroke="#28222b" stroke-width="4" class="ink-main"/>'
turn = {"parts": ["c"], "pivot": [50, 50], "rotate": [[0, 0], [12, 180], [25, 0]]}
fade = {"parts": ["c"], "opacity": [[0, 1], [12, 0.2], [25, 1]]}
a6("spinning-plain-circle", round_, [turn, fade], "FAIL")
a6("spinning-ring", round_.replace('fill="#28222b"', 'fill="none"'), [turn, fade], "FAIL")
a6("visible-slide", BIG, SLIDE, "PASS")
a6("turning-square", BIG, [{"parts": ["big"], "rotate": [[0, 0], [12, 45], [25, 0]]}], "PASS")
a6("two-identical-layers-slide", BIG + BIG.replace('id="big"', 'id="copy"'),
   [{"parts": ["big", "copy"], "y": [[0, 0], [12, 10], [25, 0]]}], "PASS")
# found in review: one disc made of two halves that turn together
half = '<path id="{}" d="M25 50A25 25 0 0 {} 75 50Z" fill="#28222b"/>'
a6("spinning-disc-of-two-halves", '<g id="c">' + half.format("h1", 1) + half.format("h2", 0) + "</g>"
   + '<rect id="big" x="28" y="6" width="44" height="18" fill="#28222b" stroke="#28222b" stroke-width="4" class="ink-main"/>',
   [{"parts": ["c"], "pivot": [50, 50], "rotate": [[0, 0], [12, 90], [25, 0]]},
    {"parts": ["big"], "opacity": [[0, 1], [12, 0.2], [25, 1]]}], "FAIL")
code, out = cli("make", SAMPLE / "clapper.json", "--out", t / "clapper")
expect("clapper still passes", code == 0, line(out, "A6"))
done()
