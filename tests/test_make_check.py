"""Make and check, end to end. Run from the repo: python tests/test_make_check.py"""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "samples" / "clapper"
FAILED = []


def run(*args):
    p = subprocess.run([sys.executable, "-B", "-m", "inkhop", *map(str, args)], cwd=ROOT,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def status(out, mark):
    """'PASS', 'FAIL' or 'NOT CHECKED' for one mark line of the printed report."""
    for line in out.splitlines():
        if line.split(" ", 1)[0] == mark:
            return line[len(mark):].strip().split("  ")[0]
    return None


def expect(label, ok, out=""):
    print(("ok   " if ok else "FAIL ") + label)
    if not ok:
        FAILED.append(label)
        print(out)


def main():
    (ROOT / ".tmp").mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="s13-", dir=ROOT / ".tmp"))
    recipe = json.loads((SAMPLE / "clapper.json").read_text())
    drawing = (SAMPLE / "clapper.svg").read_text()

    def variant(name, change=lambda r: None, svg=drawing):
        folder = tmp / name
        folder.mkdir()
        r = json.loads(json.dumps(recipe))
        change(r)
        (folder / "clapper.svg").write_text(svg)
        (folder / "r.json").write_text(json.dumps(r))
        return folder / "r.json"

    code, out = run("make", SAMPLE / "clapper.json", "--out", tmp / "good")
    expect("sample: make passes", code == 0 and all(status(out, f"A{n}") == "PASS" for n in range(1, 10)), out)
    good = tmp / "good" / "clapper.webp"
    expect("sample: sheet and report written",
           (tmp / "good" / "clapper-46.png").exists() and (tmp / "good" / "clapper-report.json").exists())
    run("make", SAMPLE / "clapper.json", "--out", tmp / "again")
    expect("sample: same bytes twice", good.read_bytes() == (tmp / "again" / "clapper.webp").read_bytes())
    code, out = run("check", good, "--recipe", SAMPLE / "clapper.json")
    expect("check with recipe passes", code == 0, out)

    code, out = run("check", good)
    expect("check without recipe: four not checked, never 'PASSED'",
           code == 3 and all(status(out, m) == "NOT CHECKED" for m in ("A4", "A6", "A8", "A9")) and "PASSED" not in out,
           out)

    with Image.open(good) as im:
        pics, times = [], []
        for n in range(im.n_frames):
            im.seek(n)
            pics.append(im.convert("RGBA").copy())
            times.append(im.info["duration"])

    def broken(name, mark, frames=pics, durations=times, loop=0, rec=SAMPLE / "clapper.json"):
        path = tmp / f"{name}.webp"
        frames[0].save(path, "WEBP", save_all=True, append_images=frames[1:], duration=durations, loop=loop,
                       lossless=True)
        code, out = run("check", path, "--recipe", rec)
        expect(f"{mark} refuses: {name}", code == 1 and status(out, mark) == "FAIL", out)

    def painted(box, which=None):
        out = [p.copy() for p in pics]
        for n, p in enumerate(out):
            if which is None or n in which:
                p.paste((40, 34, 43, 255), box)
        return out

    broken("193 px", "A1", [p.resize((193, 193)) for p in pics])
    rng = random.Random(1)
    noise = [Image.frombytes("RGB", (192, 192), rng.randbytes(192 * 192 * 3)).convert("RGBA") for _ in range(6)]
    broken("too heavy", "A2", noise, [40] * 6)
    broken("plays once", "A3", loop=1)
    broken("jump at the seam", "A3", [*pics[:-1], pics[len(pics) // 2]])
    broken("rest picture altered", "A4", painted((90, 90, 100, 100), {0, len(pics) - 1}))
    broken("blot outside the circle", "A5", painted((20, 20, 28, 28)))

    def made(name, mark, path):
        code, out = run("make", path, "--out", path.parent / "out")
        expect(f"{mark} refuses: {name}", code == 1 and status(out, mark) == "FAIL", out)

    def tiny(r):
        r["tracks"] = [{"parts": ["board", "lid"], "y": [[0, 0], [12, 2], [25, 0]]}]

    made("moves about 1 px", "A6", variant("a6", tiny))
    def speck(r):
        r["tracks"] = [{"parts": ["speck"], "x": [[0, 0], [12, 20], [25, 0]]}]

    code, out = run("make", variant("a6s", speck, svg=drawing.replace(
        "</svg>", '<circle id="speck" cx="40" cy="14" r="2.5" fill="#28222b"/></svg>')), "--out", tmp / "a6s" / "out")
    travels = [line for line in out.splitlines() if line.startswith("A6 ")]
    expect("A6 refuses: a speck travels far but changes too little of the picture",
           code == 1 and status(out, "A6") == "FAIL" and float(travels[0].split("travels ")[1].split()[0]) >= 3, out)
    made("rest of 6 s", "A7", variant("a7", lambda r: r.update(rest_ms=6000)))
    made("thin main line", "A8", variant("a8", svg=drawing.replace('class="ink-main"', 'class="ink-main" data-x="1"')
                                          .replace('stroke-width="4" class="ink-main"', 'stroke-width="2.8" class="ink-main"')))

    def stall(r, holds=()):
        r["tracks"] = [{"parts": ["board", "lid"], "y": [[0, 0], [6, 8], [16, 8], [25, 0]]}]
        r["holds"] = [list(h) for h in holds]

    made("unasked pause of 400 ms", "A9", variant("a9", stall))
    code, out = run("make", variant("a9b", lambda r: stall(r, [(6, 16)])), "--out", tmp / "a9b" / "out")
    expect("A9 allows the same pause when the recipe asks", status(out, "A9") == "PASS", out)

    hidden = drawing.replace("</svg>", '<g id="ghost"><circle cx="300" cy="300" r="4"/></g></svg>')
    made("a part that cannot be seen", "A4", variant("a4", svg=hidden))

    def refused(name, path, word):
        code, out = run("make", path, "--out", path.parent / "out")
        expect(f"refused: {name}", code == 1 and "REFUSED" in out and word in out
               and not list((path.parent).glob("out/*.webp")), out)

    refused("unknown field", variant("r1", lambda r: r.update(colour="red")), "unknown")
    refused("unknown track field", variant("r2", lambda r: r["tracks"][0].update(skew=[[0, 0]])), "unknown")
    refused("track not ending where it starts",
            variant("r3", lambda r: r["tracks"][0].update(y=[[0, 0], [25, 4]])), "end")
    refused("flow loop", variant("r4", lambda r: r.update(loop="flow")), "rest")
    refused("script", variant("r5", svg=drawing.replace("</svg>", "<script>1</script></svg>")), "script")
    refused("event handler", variant("r6", svg=drawing.replace('id="lid"', 'id="lid" onload="x()"')), "onload")
    refused("outside link", variant("r7", svg=drawing.replace(
        "</svg>", '<use href="https://example.com/a.svg#b"/></svg>')), "link")
    refused("outside paint", variant("r8", svg=drawing.replace(
        "</svg>", '<rect width="1" height="1" fill="url(https://example.com/a)"/></svg>')), "link")
    refused("oversized", variant("r9", svg=drawing.replace("</svg>", "<!--" + "x" * 200_000 + "--></svg>")), "large")
    refused("pause declared while moving", variant("r10", lambda r: r.update(holds=[[1, 5]])), "hold")
    refused("drawing outside its folder", variant("r11", lambda r: r.update(drawing="../good/x.svg")), "folder")

    sys.path.insert(0, str(ROOT))
    import numpy as np
    from inkhop import marks

    def blob(x):
        a = np.full((192, 192, 4), 255, np.uint8)
        a[70:120, x:x + 50, :3] = 0
        return a

    steady = {"frames": [blob(x) for x in (40, 60, 80, 100, 80, 60, 40)]}
    warned = marks.warnings(steady)
    expect("C3 warns on constant speed, as a warning only", any(w.startswith("C3") for w in warned), str(warned))
    snap = {"frames": [blob(x) for x in (40, 45, 50, 100, 40)]}
    warned = marks.warnings(snap)
    expect("C1 warns on a snap back", any(w.startswith("C1") for w in warned), str(warned))
    code, out = run("check", good, "--recipe", SAMPLE / "clapper.json")
    expect("warnings never change the result", code == 0, out)

    print("RESULT:", f"FAIL ({len(FAILED)})" if FAILED else "PASS", f"- temporary files in {tmp}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
