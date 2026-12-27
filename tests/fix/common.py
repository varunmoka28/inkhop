"""Shared helpers for the fix-round tests. Run each test from the repo: python tests/fix/test_fN.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SAMPLE = ROOT / "samples" / "clapper"
FAILED = []
HEAD = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<rect width="100" height="100" fill="#ffdfca"/>')
BIG = ('<rect id="big" x="30" y="30" width="40" height="40" fill="#28222b" stroke="#28222b" '
       'stroke-width="4" class="ink-main"/>')
SLIDE = [{"parts": ["big"], "y": [[0, 0], [12, 10], [25, 0]]}]


def tmp(name):
    base = ROOT / ".tmp"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"fix-{name}-", dir=base))


def cli(*args):
    p = subprocess.run([sys.executable, "-B", "-m", "inkhop", *map(str, args)], cwd=ROOT,
                       capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout + p.stderr


def status(out, mark):
    for line in out.splitlines():
        if line.split(" ", 1)[0] == mark:
            return line[len(mark):].strip().split("  ")[0]
    return None


def line(out, mark):
    return next((x for x in out.splitlines() if x.split(" ", 1)[0] == mark), out.strip()[-200:])


def make(folder, name, drawing, tracks, **more):
    d = folder / name
    d.mkdir()
    recipe = {"version": 1, "name": "x", "drawing": "d.svg", "frames": 25, "rest_ms": 9900, "tracks": tracks, **more}
    (d / "d.svg").write_text(drawing)
    (d / "r.json").write_text(json.dumps(recipe))
    code, out = cli("make", d / "r.json", "--out", d / "out")
    return code, out, d


def expect(label, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {label}" + (f"  [{detail}]" if detail else ""))
    if not ok:
        FAILED.append(label)


def decode(path):
    with Image.open(path) as im:
        pictures, times = [], []
        for n in range(im.n_frames):
            im.seek(n)
            pictures.append(im.convert("RGBA").copy())
            times.append(im.info["duration"])
    return pictures, times


def done():
    print("RESULT:", f"FAIL ({len(FAILED)})" if FAILED else "PASS")
    sys.exit(1 if FAILED else 0)
