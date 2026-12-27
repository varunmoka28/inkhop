"""Fault 1. Pass mark: check --recipe fails A4 when the file differs from the recipe at any moment
(picture or timing), and passes a true file, also one whose identical pictures were merged."""
from common import *  # noqa: F403

t = tmp("f1")
recipe = SAMPLE / "clapper.json"
code, out = cli("make", recipe, "--out", t / "good")
expect("true file passes", code == 0, line(out, "A4"))
P, T = decode(t / "good" / "clapper.webp")

stall = [{"parts": ["board", "lid"], "y": [[0, 0], [6, 8], [16, 8], [25, 0]]}]
code, out, d = make(t, "merged", (SAMPLE / "clapper.svg").read_text(), stall, holds=[[6, 16]])
pictures, _ = decode(d / "out" / "x.webp")
expect("a file with merged identical pictures passes A4", len(pictures) < 26 and status(out, "A4") == "PASS",
       f"{len(pictures)} stored of 26; {line(out, 'A4')}")


def refused(name, pictures, times):
    path = t / f"{name}.webp"
    pictures[0].save(path, "WEBP", save_all=True, append_images=pictures[1:], duration=times, loop=0, lossless=True)
    code, out = cli("check", path, "--recipe", recipe)
    expect(f"refused: {name}", code == 1 and status(out, "A4") == "FAIL", line(out, "A4"))


def painted(which, box, colour=(255, 223, 202, 255)):
    out = [p.copy() for p in P]
    for i in which:
        out[i].paste(colour, box)
    return out


refused("half the clapper vanishes at the peak", painted(range(9, 15), (20, 20, 172, 110)), T)
refused("flashing square instead of the motion",
        [P[0], *[painted([0], (60, 60, 130, 130), (40, 34, 43, 255) if i % 2 else (255, 223, 202, 255))[0]
                 for i in range(1, len(P) - 1)], P[-1]], T)
refused("one 40 ms picture altered", painted([13], (90, 100, 110, 120), (40, 34, 43, 255)), T)
refused("one picture dropped, its time given to the one before",
        P[:5] + P[6:], T[:4] + [T[4] + T[5]] + T[6:])
refused("rest is one second longer", P, [T[0] + 1000] + T[1:])
refused("two pictures in the wrong order", P[:7] + [P[8], P[7]] + P[9:], T)
refused("an extra flash of 1 ms", P[:5] + painted([5], (0, 0, 192, 192))[5:6] + P[5:], T[:5] + [1] + T[5:])
done()
