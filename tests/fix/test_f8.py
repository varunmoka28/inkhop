"""Fault 8. Pass mark: a too deeply nested or exploding drawing or recipe is refused with one clear
line (exit 1, "REFUSED", no crash text, nothing made); an ordinary local <use> still works."""
from common import *  # noqa: F403

t = tmp("f8")


def refused(name, body, tracks=SLIDE, **more):
    code, out, d = make(t, name, HEAD + body + "</svg>", tracks, **more)
    lines = out.strip().splitlines()
    expect(f"refused: {name}", code == 1 and len(lines) == 1 and lines[0].startswith("REFUSED")
           and not list(d.glob("out/*.webp")), lines[-1][:110] if lines else "")


unit = '<g id="a0"><rect width="1" height="1"/></g>'
bomb = unit + "".join(f'<g id="a{i}">' + f'<use href="#a{i - 1}"/>' * 10 + "</g>" for i in range(1, 9))
refused("deep-nesting", "<g>" * 3000 + BIG + "</g>" * 3000)
refused("nesting-200", "<g>" * 200 + BIG + "</g>" * 200)
refused("use-bomb", f"<defs>{bomb}</defs>{BIG}" + '<use href="#a8"/>')
refused("small-use-bomb", f"<defs>{bomb}</defs>{BIG}" + '<use href="#a5"/>')
refused("use-loop", BIG + '<g id="k"><use href="#k"/></g>')
refused("nested-svg", BIG + '<svg viewBox="0 0 1 1"/>')
refused("dash-explosion", BIG + '<path d="M0 0H1000000000" stroke="#000" stroke-dasharray="0.000001"/>')
refused("huge-recipe-number", BIG, [{"parts": ["big"], "y": [[0, 0], [12, 10**400], [25, 0]]}])
refused("huge-scale", BIG, [{"parts": ["big"], "scale": [[0, 1], [12, 1e308], [25, 1]]}])
code, out, _ = make(t, "local-use", HEAD + '<defs><circle id="d" r="4"/></defs>' + BIG
                    + '<use href="#d" x="50" y="22"/></svg>', SLIDE)
expect("an ordinary local use still works", code == 0, out.strip().splitlines()[-1])
done()
