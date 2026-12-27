"""Round 2, A9. Pass mark: a short delay at rest before a smooth movement passes A9 with no declared
hold; a freeze after such a delay still fails, and so does a delay while something else already moves."""
from common import BIG, HEAD, done, expect, line, make, status, tmp

folder = tmp("r2e")
one = HEAD + BIG + "</svg>"


def run(name, keys, **more):
    _, out, _ = make(folder, name, one, [{"parts": ["big"], "y": keys}], frames=30, **more)
    return status(out, "A9"), line(out, "A9")


for delay in (3, 5, 8):
    got, text = run(f"delay{delay}", [[0, 0], [delay, 0], [delay + 11, 10], [30, 0]])
    expect(f"delay of {delay} frames, then smooth: A9 passes", got == "PASS", text)
got, text = run("freeze", [[0, 0], [5, 0], [14, 10], [21, 10], [30, 0]])
expect("delay, then a freeze of 7 frames: A9 fails", got == "FAIL" and "frames 14-21" in text, text)
spark = '<circle id="spark" cx="50" cy="15" r="2" fill="#28222b"/>'
_, out, _ = make(folder, "spark-first", HEAD + BIG + spark + "</svg>",
                 [{"parts": ["big"], "y": [[0, 0], [8, 0], [19, 10], [30, 0]]},
                  {"parts": ["spark"], "x": [[0, 0], [15, 8], [30, 0]]}], frames=30)
expect("main part waits while a spark already moves: A9 fails", status(out, "A9") == "FAIL", line(out, "A9"))
done()
