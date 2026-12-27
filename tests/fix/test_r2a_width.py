"""Round 2, A8. Pass mark: a main line that the renderer draws thinner than 3.3 units, at rest or in any
moment of the movement, is refused (A8 FAIL or a REFUSED line), however the width is spelled; a line
that is really drawn thick enough keeps its PASS."""
from common import BIG, HEAD, SLIDE, done, expect, line, make, status, tmp

folder = tmp("r2a")
BLOCK = '<rect id="big" x="30" y="30" width="40" height="40" fill="#28222b"/>'


def drawing(style, attr=""):
    # an unfilled main line under a block that moves with it
    return (HEAD + '<g id="all"><rect x="20" y="20" width="60" height="60" fill="none" stroke="#28222b" '
            f'class="ink-main" {attr} style="{style}"/>' + BLOCK + "</g></svg>")


MOVE = [{"parts": ["all"], "y": [[0, 0], [12, 6], [25, 0]]}]
for n, (label, style) in enumerate([
        ("priority marker", "stroke-width:1.5 !important; stroke-width:4"),
        ("marker written apart", "stroke-width:1.5 ! important;stroke-width:4"),
        ("bad later value", "stroke-width:1.6;stroke-width:4 px"),
        ("bad later unit", "stroke-width:1.6;stroke-width:4 units")]):
    code, out, _ = make(folder, f"bad{n}", drawing(style), MOVE)
    expect(f"thin line, {label}: refused", code != 0 and status(out, "A8") != "PASS", line(out, "A8"))
for n, style in enumerate(["stroke-width:4", "stroke-width: 4px ; fill:none", "stroke-width:4 !important"]):
    code, out, _ = make(folder, f"good{n}", drawing(style), MOVE)
    expect(f"thick line '{style}': A8 passes", status(out, "A8") == "PASS", line(out, "A8"))

thick = HEAD + BIG + "</svg>"
for n, low in enumerate([0.5, 0.8]):
    track = [{"parts": ["big"], "y": SLIDE[0]["y"], "scale": [[0, 1], [12, low], [25, 1]]}]
    code, out, _ = make(folder, f"shrink{n}", thick, track)
    expect(f"line of 4 units shrinks to {4 * low:g} only while moving: A8 fails", status(out, "A8") == "FAIL", line(out, "A8"))
code, out, _ = make(folder, "shrink-ok", thick, [{"parts": ["big"], "y": SLIDE[0]["y"], "scale": [[0, 1], [12, 0.9], [25, 1]]}])
expect("line of 4 units shrinks to 3.6 while moving: A8 passes", status(out, "A8") == "PASS", line(out, "A8"))
done()
