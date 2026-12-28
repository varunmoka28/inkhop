"""GIF and still PNG: good output passes, each kind of bad GIF is refused, both samples pass."""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from inkhop.extras import check_gif  # noqa: E402

failed = 0


def expect(name, ok):
    global failed
    failed += not ok
    print(("ok    " if ok else "WRONG ") + name)


def run(*args):
    return subprocess.run([sys.executable, "-B", "-m", "inkhop", *map(str, args)], cwd=ROOT,
                          capture_output=True, text=True, timeout=120).returncode


def gif(path, colours, side=128, **options):
    pictures = [Image.new("RGB", (side, side), c) for c in colours]
    pictures[0].save(path, save_all=True, append_images=pictures[1:], duration=40, **options)
    return path


(ROOT / ".tmp").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT / ".tmp") as folder:
    t = Path(folder)
    for name in ("clapper", "pencil"):
        expect(f"{name}: all marks pass", run("make", ROOT / "samples" / name / f"{name}.json", "--out", t) == 0)
        expect(f"{name}: GIF passes", check_gif(t / f"{name}.gif") == [])
        with Image.open(t / f"{name}.gif") as im:
            times = []
            for n in range(im.n_frames):
                im.seek(n)
                times.append(im.info["duration"])
        with Image.open(t / f"{name}.webp") as im:
            total = 0
            for n in range(im.n_frames):
                im.seek(n)
                im.load()
                total += im.info["duration"]
        expect(f"{name}: GIF as long as the WebP ({sum(times)} and {total} ms)", sum(times) == total)
        with Image.open(t / f"{name}.png") as im:
            expect(f"{name}: still is a 512 px PNG", im.format == "PNG" and im.size == (512, 512))
    good = gif(t / "good.gif", ["red", "blue", "red"], loop=0)
    expect("plain good GIF passes", check_gif(good) == [])
    expect("command agrees", run("check", good) == 0)
    bad = {
        "no endless loop": gif(t / "b1.gif", ["red", "blue", "red"]),
        "ends differently": gif(t / "b2.gif", ["red", "blue"], loop=0),
        "too many pictures": gif(t / "b3.gif", ["red", "blue"] * 30 + ["red"], loop=0),
        "one picture": gif(t / "b4.gif", ["red"], loop=0),
    }
    bad["wrong size"] = gif(t / "b6.gif", ["red", "blue", "red"], side=16, loop=0)
    noise = [Image.effect_noise((128, 128), 90).convert("RGB") for _ in range(20)]
    noise[0].save(t / "b5.gif", save_all=True, append_images=noise[1:] + noise[:1], duration=40, loop=0)
    bad["too many bytes"] = t / "b5.gif"
    for name, path in bad.items():
        expect(f"refused: {name}", check_gif(path) != [] and run("check", path) == 1)
print("ALL AS EXPECTED" if not failed else f"{failed} WRONG")
sys.exit(1 if failed else 0)
