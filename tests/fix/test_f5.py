"""Fault 5. Pass mark: A9 fails when the main part stands still longer than 80 ms during the gesture,
whatever small things flicker; it passes a declared hold, unbroken motion and the clapper."""
from common import *  # noqa: F403

t = tmp("f5")
dot = '<circle id="dot" cx="50" cy="18" r="{}" fill="#28222b"/>'
stall = {"parts": ["big"], "y": [[0, 0], [6, 8], [16, 8], [25, 0]]}
flicker = [[0, 1]] + [[n, 0.3 if n % 2 else 1] for n in range(5, 17)] + [[25, 1]]
jitter = [[0, 0]] + [[n, 8 if n % 2 else 0] for n in range(5, 17)] + [[25, 0]]


def a9(name, extra, tracks, want, **more):
    code, out, _ = make(t, name, HEAD + BIG + extra + "</svg>", tracks, **more)
    expect(f"{want}: {name}", status(out, "A9") == want, line(out, "A9"))


fading = {"parts": ["dot"], "opacity": flicker}
a9("flickering-dot", dot.format(1), [stall, fading], "FAIL")
a9("bigger-flickering-dot", dot.format(4), [stall, fading], "FAIL")
a9("jittering-small-dot", dot.format(2), [stall, {"parts": ["dot"], "x": jitter}], "FAIL")
a9("blinking-accent", dot.format(4), [stall, {"parts": ["dot"], "accent": True, "x": jitter}], "FAIL")
a9("main-part-fades-while-still", "", [stall, {"parts": ["big"], "opacity": flicker}], "FAIL")
a9("moving-with-flicker", dot.format(1), [{"parts": ["big"], "y": [[0, 0], [12, 10], [25, 0]]}, fading], "PASS")
a9("declared-hold", "", [stall], "PASS", holds=[[6, 16]])
# found in review: a freeze at the end of the gesture, hidden by a small part that keeps moving
spin = {"parts": ["dot"], "accent": True, "x": [[0, 0]] + [[n, 6 if n % 2 else 1] for n in range(1, 35)] + [[35, 0]]}
a9("freeze-at-the-end", dot.format(2), [{"parts": ["big"], "y": [[0, 0], [5, 10], [10, 0], [35, 0]]}, spin], "FAIL",
   frames=35)
# found in review: a slow turn-around of a pale part is not a freeze
pale = BIG.replace("#28222b", "#c9966f").replace('id="big"', 'id="pale"')
code, out, _ = make(t, "pale-easing", HEAD + pale + "</svg>",
                    [{"parts": ["pale"], "y": [[0, 0], [18, 9], [37, 0]]}], frames=37)
expect("PASS: pale-easing", status(out, "A9") == "PASS", line(out, "A9"))
code, out = cli("make", SAMPLE / "clapper.json", "--out", t / "clapper")
expect("clapper still passes", status(out, "A9") == "PASS", line(out, "A9"))
done()
