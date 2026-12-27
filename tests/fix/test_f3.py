"""Fault 3. Pass mark: A8 judges the main line as drawn (style settings, scaling, opacity). A thin or
unseen main line fails; a line made thick enough by the same means passes; the clapper passes."""
from common import *  # noqa: F403

t = tmp("f3")
RECT = ('<rect id="big" x="30" y="30" width="40" height="40" fill="#fff" stroke="#28222b" '
        'stroke-width="4" class="ink-main"{}/>')
FILL = '<rect id="big" x="30" y="30" width="40" height="40" fill="#28222b"/>'


def a8(name, body, want):
    code, out, _ = make(t, name, HEAD + body + "</svg>", SLIDE)
    expect(f"{want}: {name}", status(out, "A8") == want, line(out, "A8"))


a8("thinned-by-style", RECT.format(' style="stroke-width:0.6"'), "FAIL")
a8("thinned-by-style-with-unit-and-important", RECT.format(' style="fill:#fff; stroke-width : 0.6px !important"'), "FAIL")
a8("thinned-by-scale", RECT.format(' transform="translate(25 25) scale(0.5) translate(-25 -25)"'), "FAIL")
a8("thinned-by-uneven-scale", RECT.format(' transform="matrix(1 0 0 0.4 0 30)"'), "FAIL")
a8("opacity-zero-line", FILL + '<path d="M40 40h9" stroke="#000" stroke-width="5" stroke-opacity="0" class="ink-main"/>',
   "FAIL")
a8("faint-line", RECT.format(' stroke-opacity="0.08"'), "FAIL")
a8("faint-group", '<g opacity="0.08">' + RECT.format("") + "</g>", "FAIL")
a8("no-stroke-by-style", RECT.format(' style="stroke:none"'), "FAIL")
a8("see-through-colour", RECT.format(' style="stroke:#28222b00"'), "FAIL")
a8("background-colour", RECT.format("").replace('stroke="#28222b"', 'stroke="#ffdfca"').replace('fill="#fff"', 'fill="#ffdfca"'),
   "FAIL")
a8("covered-line", RECT.format("") + '<rect x="24" y="24" width="52" height="52" fill="#ffdfca"/>', "FAIL")
a8("thin-marked-group", '<g class="ink-main">' + RECT.format("").replace('stroke-width="4" class="ink-main"', 'stroke-width="1"')
   + "</g>" + RECT.format("").replace('id="big"', 'id="other"'), "FAIL")
a8("thick-by-style", RECT.format(' style="stroke-width:5"').replace('stroke-width="4"', 'stroke-width="1"'), "PASS")
a8("plain-good-line", RECT.format(""), "PASS")
a8("ink-line-on-ink-fill", BIG, "PASS")
# found in review
thin = '<path id="big" d="M20 85H80" stroke="#28222b" fill="none" stroke-width="{}" class="ink-main"{}/>'
a8("capital-letters-style-fakes-width", thin.format("1.6", ' style="STROKE-WIDTH:4"'), "FAIL")
a8("nearly-all-gaps-dash", thin.format("4", ' stroke-dasharray="0.5 40"'), "FAIL")
code, out = cli("make", SAMPLE / "clapper.json", "--out", t / "clapper")
expect("clapper still passes", status(out, "A8") == "PASS", line(out, "A8"))
done()
