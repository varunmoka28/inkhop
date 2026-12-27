"""Fault 4. Pass mark: A6 accepts a clear drawn-on gesture and refuses a tiny or unseen one."""
from common import *  # noqa: F403

t = tmp("f4")
draw = [{"parts": ["p"], "draw": [[0, 1], [3, 0], [22, 1], [25, 1]]}]
PATH = '<path id="p" d="{}" fill="none" stroke="#28222b" stroke-width="{}" class="ink-main"{}/>'


def a6(name, body, want):
    code, out, _ = make(t, name, HEAD + body + "</svg>", draw)
    expect(f"{want}: {name}", status(out, "A6") == want, line(out, "A6"))


a6("thick-tick", PATH.format("M22 52L42 72L80 30", 14, ""), "PASS")
a6("drawn-circle", PATH.format("M50 20a30 30 0 1 1-.1 0", 9, ""), "PASS")
big = '<rect x="20" y="20" width="60" height="30" fill="#28222b"/>'
a6("tiny-tick-beside-a-block", big + PATH.format("M45 75l2 2l3-4", 14, ""), "FAIL")
a6("unseen-tick", PATH.format("M22 52L42 72L80 30", 14, ' opacity="0"'), "FAIL")
done()
