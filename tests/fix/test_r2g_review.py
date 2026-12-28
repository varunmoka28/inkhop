"""Round 2, second review. Pass marks:
a clip chain whose ids hold a bracket or a quote is refused within 20 seconds;
a plain disc that spins and pulses fails A6;
a second part that only shakes, or a flickering dot, does not hide a freeze of the main part,
also when the main part is very pale (A9 FAIL);
checking 60 moving parts over 50 frames for A9 stays under 250 MB of memory."""
import json
import resource
import subprocess
import sys

from common import BIG, HEAD, ROOT, done, expect, line, make, status, tmp

folder = tmp("r2g")
STALL = [[0, 0], [12, 10], [23, 10], [35, 0]]


def jitter(part, amp):
    return {"parts": [part], "x": [[0, 0]] + [[n, amp if n % 2 else 0] for n in range(1, 35)] + [[35, 0]]}


for name, pre in (("bracket", "c)"), ("quote", "c&quot;")):
    out = f'<defs><clipPath id="{pre}0"><rect width="100" height="100"/></clipPath>'
    for n in range(1, 4):
        ref = f"url('#{pre}{n - 1}')"
        out += f'<clipPath id="{pre}{n}">' + f'<rect width="100" height="100" clip-path="{ref}"/>' * 8 + "</clipPath>"
    d = folder / name
    d.mkdir()
    (d / "d.svg").write_text(HEAD + out + f"</defs><g clip-path=\"url('#{pre}3')\">" + BIG + "</g></svg>")
    (d / "r.json").write_text('{"version":1,"name":"x","drawing":"d.svg","frames":25,"rest_ms":9900,'
                              '"tracks":[{"parts":["big"],"y":[[0,0],[12,10],[25,0]]}]}')
    try:
        p = subprocess.run([sys.executable, "-B", "-m", "inkhop", "make", str(d / "r.json"), "--out",
                            str(d / "out")], cwd=ROOT, capture_output=True, text=True, timeout=20)
        got = p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        got = None, "no answer in 20 s"
    expect(f"clip chain with a {name} in its ids: refused", got[0] == 1 and got[1].startswith("REFUSED:"), got[1][:90])

disc = (HEAD + '<circle id="big" cx="50" cy="50" r="28" fill="#28222b" stroke="#28222b" stroke-width="4" class="ink-main"/>'
        '<g id="flash"><rect x="6" y="43" width="10" height="14" fill="#28222b"/>'
        '<rect x="84" y="43" width="10" height="14" fill="#28222b"/></g></svg>')
_, out, _ = make(folder, "pulse", disc, [
    {"parts": ["big"], "scale": [[0, 1], [12, 1.12], [25, 1]], "rotate": [[0, 0], [12, 180], [25, 0]]},
    {"parts": ["flash"], "accent": True, "opacity": [[0, 1], [12, 0], [25, 1]]}])
expect("plain disc spins and pulses: A6 fails", status(out, "A6") == "FAIL", line(out, "A6"))

for r, amp in ((8, 8), (8, 16), (10, 10), (10, 16)):
    _, out, _ = make(folder, f"shake-{r}-{amp}", HEAD + BIG + f'<circle id="dot" cx="45" cy="15" r="{r}" fill="#28222b"/></svg>',
                     [{"parts": ["big"], "y": STALL}, jitter("dot", amp)], frames=35)
    expect(f"dot of radius {r} shakes {amp} units during a freeze: A9 fails", status(out, "A9") == "FAIL", line(out, "A9"))

pale = ('<rect id="big" x="30" y="30" width="40" height="40" fill="#f2c4a4"/>'
        '<circle id="dot" cx="50" cy="15" r="1.5" fill="#28222b"/>'
        '<path d="M20 80H80" stroke="#28222b" stroke-width="4" class="ink-main"/></svg>')
_, out, _ = make(folder, "pale", HEAD + pale, [{"parts": ["big"], "y": STALL}, jitter("dot", 1.5)], frames=35)
expect("pale main block freezes while a dot flickers: A9 fails", status(out, "A9") == "FAIL", line(out, "A9"))

d = folder / "memory"
d.mkdir()
rects = "".join(f'<rect id="p{i}" x="{30 + i % 20 * 2}" y="{30 + i // 20 * 3}" width="1.6" height="2" fill="#28222b"/>' for i in range(60))
(d / "d.svg").write_text(HEAD + BIG + rects + "</svg>")
(d / "r.json").write_text(json.dumps({"version": 1, "name": "x", "drawing": "d.svg", "frames": 50, "rest_ms": 9900,
                                      "tracks": [{"parts": [f"p{i}" for i in range(60)] + ["big"],
                                                  "y": [[0, 0], [25, 10], [50, 0]]}]}))
code = ("import resource;from inkhop.recipe import load;from inkhop.pose import pose;"
        "from inkhop.still import a9_main;"
        f"r,dr=load({str(d / 'r.json')!r});a9_main(r,dr,[pose(dr,r,k) for k in range(r['frames']+1)]);"
        "print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)")
p = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=200)
peak = int(p.stdout.strip() or 10**6)
expect("60 parts over 50 frames: A9 under 250 MB", p.returncode == 0 and peak < 250, f"{peak} MB {p.stderr[-80:]}")
done()
