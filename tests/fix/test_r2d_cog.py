"""Round 2, A6. Pass mark: an 8-tooth cog turning 22.5 or 45 degrees passes A6 (farthest point of a turn,
when the turn can be seen); a spinning plain disc, ring or two-half disc still fails, also while it
shifts a little."""
import math

from common import HEAD, done, expect, line, make, status, tmp

folder = tmp("r2d")


def point(r, a):
    return f"{50 + r * math.cos(math.radians(a)):.3f} {50 + r * math.sin(math.radians(a)):.3f}"


pts = []
for k in range(8):
    a = k * 45
    pts += [point(26, a - 14), point(32, a - 9), point(32, a + 9), point(26, a + 14)]
cog = HEAD + f'<path id="big" d="M{"L".join(pts)}Z" fill="#28222b" stroke="#28222b" stroke-width="4" class="ink-main"/></svg>'
for turn in (22.5, 45):
    _, out, _ = make(folder, f"cog{int(turn)}", cog, [{"parts": ["big"], "rotate": [[0, 0], [12, turn], [25, 0]]}])
    expect(f"cog turns {turn}: A6 passes", status(out, "A6") == "PASS", line(out, "A6"))

SPIN = [[0, 0], [12, 90], [25, 0]]
HALF = 'fill="#28222b" stroke="#28222b" stroke-width="4" class="ink-main"'
for name, body in (("disc", f'<circle id="big" cx="50" cy="50" r="28" {HALF}/>'),
                   ("ring", '<circle id="big" cx="50" cy="50" r="28" fill="none" stroke="#28222b" stroke-width="6" class="ink-main"/>'),
                   ("halves", f'<g id="big"><path d="M50 22A28 28 0 0 1 50 78Z" {HALF}/><path d="M50 78A28 28 0 0 1 50 22Z" {HALF}/></g>')):
    for bob in (0, 3):
        track = {"parts": ["big"], "rotate": SPIN, "y": [[0, 0], [12, bob], [25, 0]]}
        _, out, _ = make(folder, f"{name}{bob}", HEAD + body + "</svg>", [track])
        expect(f"spinning {name}, shifting {bob}: A6 fails", status(out, "A6") == "FAIL", line(out, "A6"))
done()
