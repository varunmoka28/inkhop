"""Round 2, A9. Pass mark: a main part that stands still for more than 80 ms while something small
keeps moving gives A9 FAIL, also with a late start, with the main part marked accent, and with a
jittering second part a bit over a tenth of its size. What is main is judged from the pictures.
Two equally large parts that take turns still pass."""
from common import BIG, HEAD, done, expect, line, make, status, tmp

folder = tmp("r2b")


def dot(r):
    return f'<circle id="dot" cx="50" cy="15" r="{r}" fill="#28222b"/>'


def jitter(start, amp, frames=35):
    """The dot stays until frame start - 1, then flips every frame."""
    return {"parts": ["dot"], "x": [[0, 0]] + ([[start - 1, 0]] if start > 1 else []) + [[n, amp if (n - start) % 2 == 0 else 0]
                                             for n in range(start, frames)] + [[frames, 0]]}


STALL = [[0, 0], [12, 10], [23, 10], [35, 0]]              # still in frames 12-23
LATE = [[0, 0], [12, 0], [17, 10], [23, 4], [32, 4], [35, 0]]   # starts after 12, still in 23-32, at the very end


def run(name, r, tracks, **more):
    code, out, _ = make(folder, name, HEAD + BIG + dot(r) + "</svg>", tracks, frames=35, **more)
    return status(out, "A9"), line(out, "A9")


got, text = run("late", 1.5, [{"parts": ["big"], "y": LATE}, jitter(13, 1.5)], holds=[[0, 12]])
expect("late start, freeze near the end: A9 fails", got == "FAIL", text)
for name, amp in (("accent", 1.5), ("accent-wide", 5)):
    got, text = run(name, 1.5, [{"parts": ["big"], "accent": True, "y": STALL}, jitter(1, amp)])
    expect(f"main part marked accent, dot jitters {amp}: A9 fails", got == "FAIL", text)
for name, r, amp in (("second", 8, 1.5), ("second-wide", 8, 4), ("second-bigger", 10, 2)):
    got, text = run(name, r, [{"parts": ["big"], "y": STALL}, jitter(1, amp)])
    expect(f"second part radius {r} jitters {amp}: A9 fails", got == "FAIL", text)
got, text = run("late-smooth", 8, [{"parts": ["big"], "y": [[0, 0], [12, 0], [23, 10], [35, 0]]}], holds=[[0, 12]])
expect("late start without a freeze: A9 passes", got == "PASS", text)

two = HEAD + BIG.replace('x="30"', 'x="10"').replace('width="40"', 'width="35"') + \
    BIG.replace('id="big"', 'id="big2"').replace('x="30"', 'x="55"').replace('width="40"', 'width="35"') + "</svg>"
code, out, _ = make(folder, "turns", two, [{"parts": ["big"], "y": [[0, 0], [6, 10], [12, 0], [25, 0]]},
                                           {"parts": ["big2"], "y": [[0, 0], [12, 0], [18, 10], [25, 0]]}])
expect("two equal parts take turns: A9 passes", status(out, "A9") == "PASS", line(out, "A9"))
done()
