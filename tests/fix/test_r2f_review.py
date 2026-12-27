"""Round 2, review findings. Pass marks:
clip chains written with xml:id or a prefixed id are refused within 20 seconds;
a spinning plain disc that shifts behind a still cover fails A6;
a part that cannot be seen, or a dot riding inside the main group, does not hide a freeze (A9 FAIL);
a late accent burst and two unequal parts taking turns pass A9; a dashed main line of full width
passes A8; 17 shapes sharing one clip path are still accepted."""
import subprocess
import sys

from common import BIG, HEAD, ROOT, SLIDE, done, expect, line, make, status, tmp

folder = tmp("r2f")
STALL = [[0, 0], [12, 10], [23, 10], [35, 0]]
INK = 'fill="#28222b" stroke="#28222b" stroke-width="4" class="ink-main"'


def jitter(part, amp):
    return {"parts": [part], "x": [[0, 0]] + [[n, amp if n % 2 else 0] for n in range(1, 35)] + [[35, 0]]}


def chain(attr):
    out = f'<defs><clipPath {attr}="c0"><rect width="100" height="100"/></clipPath>'
    for n in range(1, 4):
        out += f'<clipPath {attr}="c{n}">' + f'<rect width="100" height="100" clip-path="url(#c{n - 1})"/>' * 8 + "</clipPath>"
    return HEAD + out + '</defs><g clip-path="url(#c3)">' + BIG + "</g></svg>"


for name, attr in (("xmlid", "xml:id"), ("prefixed", 'xmlns:s="http://www.w3.org/2000/svg" s:id')):
    d = folder / name
    d.mkdir()
    (d / "d.svg").write_text(chain(attr))
    (d / "r.json").write_text('{"version":1,"name":"x","drawing":"d.svg","frames":25,"rest_ms":9900,'
                              '"tracks":[{"parts":["big"],"y":[[0,0],[12,10],[25,0]]}]}')
    try:
        p = subprocess.run([sys.executable, "-B", "-m", "inkhop", "make", str(d / "r.json"), "--out",
                            str(d / "out")], cwd=ROOT, capture_output=True, text=True, timeout=20)
        got = p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        got = None, "no answer in 20 s"
    expect(f"clip chain with {name}: refused", got[0] == 1 and got[1].startswith("REFUSED:"), got[1][:90])

disc = (HEAD + f'<circle id="big" cx="50" cy="50" r="28" {INK}/><circle cx="50" cy="21" r="8" fill="#ffdfca"/>'
        '<g id="flash"><rect x="6" y="43" width="10" height="14" fill="#28222b"/>'
        '<rect x="84" y="43" width="10" height="14" fill="#28222b"/></g></svg>')
_, out, _ = make(folder, "cover", disc, [
    {"parts": ["big"], "y": [[0, 0], [12, 3], [25, 0]], "rotate": [[0, 0], [12, 180], [25, 0]]},
    {"parts": ["flash"], "accent": True, "opacity": [[0, 1], [12, 0], [25, 1]]}])
expect("spinning disc behind a still cover: A6 fails", status(out, "A6") == "FAIL", line(out, "A6"))

dot = '<circle id="dot" cx="50" cy="15" r="1.5" fill="#28222b"/>'
ghost = '<rect id="ghost" x="10" y="10" width="80" height="80" fill="#28222b"/>'
for name, extra in (("opacity", {}), ("show", {"show": [1, 1]})):
    _, out, _ = make(folder, f"ghost-{name}", HEAD + ghost + BIG + dot + "</svg>",
                     [{**jitter("ghost", 6), "opacity": [[0, 0], [35, 0]], **extra},
                      {"parts": ["big"], "y": STALL}, jitter("dot", 1.5)], frames=35)
    expect(f"unseen part ({name}) jitters during a freeze: A9 fails", status(out, "A9") == "FAIL", line(out, "A9"))
_, out, _ = make(folder, "nested", HEAD + '<g id="all">' + BIG + dot + "</g></svg>",
                 [{"parts": ["all"], "y": STALL}, jitter("dot", 1.5)], frames=35)
expect("dot riding in the main group jitters during its freeze: A9 fails", status(out, "A9") == "FAIL", line(out, "A9"))

ring = '<circle id="ring" cx="50" cy="50" r="40" fill="none" stroke="#b83828" stroke-width="6"/>'
body = BIG.replace('x="30"', 'x="35"').replace('width="40" height="40"', 'width="30" height="30"')
_, out, _ = make(folder, "burst", HEAD + body + ring + "</svg>", [
    {"parts": ["big"], "y": [[0, 0], [8, 10], [17, -4], [25, 0]]},
    {"parts": ["ring"], "accent": True, "show": [9, 15], "scale": [[0, 0.5], [9, 0.5], [15, 1.05], [16, 0.5], [25, 0.5]]}])
expect("block moves throughout, ring bursts late: A9 passes", status(out, "A9") == "PASS", line(out, "A9"))

for n, (big, small, x) in enumerate(((38, 18, 10), (32, 10, 22))):
    a = BIG.replace('x="30"', f'x="{x}"').replace('width="40" height="40"', f'width="{big}" height="{big}"')
    b = BIG.replace('id="big"', 'id="small"').replace('x="30"', 'x="64"').replace('width="40" height="40"',
                                                                                  f'width="{small}" height="{small}"')
    _, out, _ = make(folder, f"turns{n}", HEAD + a + b + "</svg>", [
        {"parts": ["big"], "y": [[0, 0], [6, 10], [12, 0], [25, 0]]},
        {"parts": ["small"], "y": [[0, 0], [12, 0], [18, 10], [25, 0]]}])
    expect(f"parts of {big} and {small} units take turns: A9 passes", status(out, "A9") == "PASS", line(out, "A9"))

dashed = HEAD + BIG + ('<path d="M20 20H80" fill="none" stroke="#28222b" stroke-width="5" '
                       'stroke-dasharray="10 6" class="ink-main"/></svg>')
_, out, _ = make(folder, "dashed", dashed, SLIDE)
expect("dashed main line of width 5: A8 passes", status(out, "A8") == "PASS", line(out, "A8"))

many = ('<defs><clipPath id="c"><rect width="100" height="100"/></clipPath></defs><g id="big">'
        + "".join(f'<rect x="{10 + i * 4}" y="40" width="3" height="20" fill="#28222b" clip-path="url(#c)"/>' for i in range(17))
        + '</g><path d="M20 70H80" stroke="#28222b" stroke-width="4" class="ink-main"/>')
_, out, _ = make(folder, "clips17", HEAD + many + "</svg>", SLIDE)
expect("17 shapes share one clip path: accepted", status(out, "A8") == "PASS", out.strip()[:90])
done()
