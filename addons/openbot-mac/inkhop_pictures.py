"""InkHop card pictures: a six-second performance per card, drawn here.
draw(card_id, place, action, work, teams) -> one static HTML page (inline SVG and CSS, no script, no loads).
action: "approve" | "answer" | "review" | "done". Same input, same picture. Only Python's standard library.
The un-animated drawing is the key pose, so it still reads when the Mac asks for less motion. See SCRIPT.md."""
import base64, hashlib, json, os, random, re, shutil, sqlite3, sys

INK, PAPER = "#28222b", "#fffaf0"
# name: (background, colour, tempo: above 1 is slower)
CAST = {"pencil": ("#ffdae9", "#e86a9a", .96), "gear": ("#ffe3c3", "#f08a3c", 1.04), "nodes": ("#cef2e5", "#3fae8c", 1.0),
        "window": ("#ffdfd6", "#e2705f", 1.0), "flag": ("#fff0b8", "#e3b323", .94), "server": ("#e9dfff", "#8d6fd1", 1.1),
        "drop": ("#d8f0ff", "#4a9fd0", .92), "mug": ("#d8e8ff", "#5f86d6", 1.08)}
VERSION = 3   # raise it with any change to the drawing: it is part of the file name, so cards are drawn anew
# The first that fits, by whole words. Delete comes first: "delete the public repo" is not a release.
TOPICS = [(kind, rf"\b(?:{words})\b") for kind, words in (
    ("bin", r"delet(?:e|es|ed|ing|ion)|remov(?:e|es|ed|ing|al)|clean(?:s|ed|ing|up)?"),
    ("rocket", r"publish(?:es|ed|ing)?|public|releas(?:e|es|ed|ing)|github|deploy(?:s|ed|ing|ment)?"),
    ("box", r"install(?:s|ed|ing|ation)?|packages?|packaging|updat(?:e|es|ed|ing)"),
    ("tiles", r"icons?|pictures?|images?|cards?|designs?"),
    ("key", r"permissions?|admin|passwords?|keys?|sign(?: |-)?in|access|unlock"),
    ("mail", r"send(?:s|ing)?|sent|e?mails?|messages?|post(?:s|ed|ing)?|reply|replies"),
    ("flask", r"test(?:s|ed|ing)?|check(?:s|ed|ing)?|trials?"),
    ("coin", r"costs?|pay(?:s|ing|ment|ments)?|paid|spend(?:s|ing)?|spent|credits?|prices?"),
)] + [("sheet", r"")]

def p(d, fill=PAPER, extra=""):
    return f'<path d="{d}" fill="{fill}" {extra}/>'

def c_(x, y, r, fill=PAPER, extra=""):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" {extra}/>'

def g(cls, body, at=None):
    """An animated group. A position goes on an outer group: CSS would overwrite it on the same one."""
    inner = f'<g class="{cls}">{body}</g>'
    return f'<g transform="translate({at[0]} {at[1]})">{inner}</g>' if at else inner

def body(kind, c):   # feet stand on 0,0 so squash and stretch keep them on the floor
    return {
        "pencil": p("M-19 -64h38v44l-19 20l-19-20z", c) + p("M-19 -20l19 20l19-20z") + p("M-6 -6l6 6l6-6z", INK),
        "gear": "".join(f'<rect x="-7" y="-66" width="14" height="16" rx="4" fill="{c}" transform="rotate({a} 0 -32)"/>'
                        for a in range(0, 360, 45)) + c_(0, -32, 28, c),
        "nodes": p("M0 -32L-30 -58M0 -32L32 -52M0 -32L0 -4", "none") + c_(-30, -58, 8) + c_(32, -52, 8) + c_(0, -32, 27, c),
        "window": p("M-33 -62h66v60h-66z", c) + p("M-33 -48h66", "none") + c_(-25, -55, 2.6) + c_(-16, -55, 2.6),
        "flag": p("M-28 -62h56l-10 25l10 25h-56z", c) + p("M-28 -62v62", "none"),
        "server": p("M-27 -64h54v64h-54z", c) + p("M-27 -14h54", "none") + c_(15, -7, 2.4) + c_(5, -7, 2.4),
        "drop": p("M0 -70C12 -50 30 -40 30 -26a30 26 0 0 1 -60 0C-30 -40 -12 -50 0 -70z", c),
        "mug": p("M27 -40c22 0 22 28 0 28", "none") + p("M-28 -56h56v42q0 14 -14 14h-28q-14 0 -14-14z", c),
    }[kind]

def face(kind, happy):
    y = {"flag": -40, "window": -27, "mug": -32, "server": -40, "pencil": -40, "drop": -28}.get(kind, -34)
    plate = p(f"M-17 {y-11}h34v26q0 6-6 6h-22q-6 0-6-6z", PAPER, 'stroke="none"')
    if happy:
        eyes = p(f"M-12 {y+1}q4-7 8 0M4 {y+1}q4-7 8 0", "none")
        mouth = p(f"M-8 {y+7}q8 12 16 0z", INK)
    else:
        eyes = g("blink", c_(-8, 0, 3.2, INK, 'stroke="none"') + c_(8, 0, 3.2, INK, 'stroke="none"'), (0, y))
        mouth = p(f"M-4 {y+10}q4 3 8 0", "none")
    brows = g("brows", p(f"M-13 {y-9}q5-3 9-1M4 {y-10}q4-2 9 1", "none"))
    return plate + g("eyes", eyes) + brows + mouth

def thing(kind, c):   # the work, about 40 wide, centred
    return {
        "rocket": p("M0 -22c13 8 13 27 6 36h-12c-7-9-7-28 6-36z") + c_(0, -5, 5, c) + p("M-7 3l-8 13l10-3zM7 3l8 13l-10-3z", c),
        "box": p("M-18 -8h36v26h-36z", "#e8c194") + p("M-18 -8l-6-11h18l6 11l6-11h18l-6 11z", "#f3d6ae") + p("M0 -8v26", "none"),
        "tiles": "".join(p(f"M{x} {y}h16v16h-16z", c if x == y else PAPER) for x in (-18, 2) for y in (-18, 2)),
        "flask": p("M-6 -21h12v14l13 24q2 6-5 6h-28q-7 0-5-6l13-24z") + p("M-11 6h22l6 11q2 6-5 6h-24q-7 0-5-6z", c),
        "coin": c_(0, 0, 19, "#ffd34d") + c_(0, 0, 11, "none") + p("M0 -6v12", "none"),
        "bin": p("M-15 -10h30l-4 31h-22z") + p("M-20 -16h40M-6 -16v-6h12v6M-6 -2v15M6 -2v15", "none"),
        "key": c_(-8, 0, 11, "#ffd34d") + c_(-8, 0, 3, PAPER) + p("M3 0h18M13 0v9M20 0v7", "none"),
        "mail": p("M-19 -13h38v27h-38z") + p("M-19 -13l19 16l19-16", "none"),
        "sheet": p("M-16 -21h23l9 9v33h-32z") + p("M-9 -6h17M-9 3h17M-9 12h10", "none"),
    }[kind]

def hand(cls, x, y, c):
    return g(cls, c_(0, 0, 7.5, c), (x, y))

def scene(action, c, what, d, hx, px):
    """The props and hands of one moment. d is the direction from the hero to the props."""
    near, far = hx + d * 44, hx - d * 40
    if action == "approve":   # "May I?": the stamp comes down and stops short. It never lands before a yes.
        paper = (p(f"M{px-40} 100h80v18h-80z") + f"""<g class="spot">{c_(px, 109, 6, "none", 'stroke-dasharray="3 4"')}</g>"""
                 + f'<g transform="translate({px - d*24} 109) scale(.38)">{thing(what, c)}</g>')
        stamp = g("stamp", p("M-6 -30a9 9 0 1 1 12 0v12h-12z", c) + p("M-18 -18h36v14h-36z") + p("M-18 -4h36", "none")
                  + c_(-d * 20, -14, 7.5, c), (px, 78))
        return paper + g("shade", f'<ellipse cx="{px}" cy="100" rx="16" ry="2.5" fill="{INK}" stroke="none" opacity=".25"/>') \
            + stamp + hand("rest", far, 92, c)
    if action == "answer":    # "Which one?": toss the question, catch it, hold it out, tilt the head
        a = g("pickA", c_(0, 0, 14) + c_(0, 0, 5, c), (px - 2 if d > 0 else px - 26, 100))
        b = g("pickB", p("M-13 -13h26v26h-26z") + p("M-5 -5h10v10h-10z", c), (px + 34 if d > 0 else px + 10, 101))
        q = g("toss", p("M-10 -12q0-12 11-12q11 0 11 10q0 7-11 11v7", "none", 'stroke-width="8"')
              + p("M-10 -12q0-12 11-12q11 0 11 10q0 7-11 11v7", "none", f'class="core" stroke="{c}"') + c_(1, 15, 4.5, c),
              (near + d * 6, 56))
        return a + b + q + hand("catch", near, 90, c) + hand("rest", far, 92, c)
    if action == "review":    # "Have a look": present the work, sweep the glass across it, step back
        plinth = p(f"M{px-30} 118v-16h60v16z")
        work = g("swell", thing(what, c), (px, 78))
        glass = g("sweep", p("M13 13l17 19", "none", 'stroke-width="8"') + c_(0, 0, 19, "#ffffff55")
                  + p("M-11 -6q3-7 11-8", "none"), (px + d * 30, 58))
        return plinth + work + glass + hand("present", near, 82, c) + hand("rest", far, 92, c)
    bits = ""                 # done: crouch, leap, land, the tick draws itself
    for i, (x, y) in enumerate([(-46, -46), (-24, -62), (4, -68), (30, -58), (48, -38), (-52, -14), (52, -8)]):
        bits += f'<g class="burst" style="--x:{-x}px;--y:{-y}px">' + p(
            f"M{hx+x} {62+y}l{5 if i % 2 else -5} 6", "none", f'stroke="{c if i % 3 else INK}"') + '</g>'
    trophy = (p(f"M{px-30} 118v-12h60v12z") + f'<g transform="translate({px} 85)">{thing(what, c)}</g>'
              + g("badge", c_(0, 0, 15, "#7ed99a") + p("M-7 0l5 6l10-12", "none", 'pathLength="1" class="tick"'),
                  (px + d * 30, 52)))
    return bits + trophy + hand("cheer", hx - 42, 52, c) + hand("cheer", hx + 42, 52, c)

# Each list is one exposure sheet: (percent of the loop, transform). 0 and 100 are the key pose.
def keys(name, frames, prop="transform"):
    return f"@keyframes {name}{{" + "".join(f"{at}%{{{prop}:{v}}}" for at, v in frames) + "}"

def sheet(action, d):
    T, R, S = (lambda x, y=0: f"translate({x}px,{y}px)"), (lambda a: f"rotate({a}deg)"), (lambda x, y: f"scale({x},{y})")
    rest = "translate(0px,0px) rotate(0deg) scale(1,1)"
    m = lambda x=0, y=0, a=0, sx=1, sy=1: f"translate({x}px,{y}px) rotate({a}deg) scale({sx},{sy})"
    tracks = {
        "approve": {
            "act": [(0, rest), (6, rest), (11, m(a=-4*d, sx=1.05, sy=.94)), (20, m(a=7*d, sx=.96, sy=1.05)), (24, m(a=5*d)),
                    (33, m(a=10*d, sy=.97)), (46, m(a=9*d)), (54, m(a=-3*d)), (59, rest), (100, rest)],
            "stamp": [(0, rest), (10, m(y=6)), (20, m(y=-26, a=-12*d)), (26, m(y=-29, a=-14*d)), (32, m(y=15)),
                      (35, m(y=8, a=3)), (38, m(y=10, a=-3)), (41, m(y=9, a=3)), (44, m(y=10, a=-2)), (54, m(y=-3)),
                      (59, rest), (100, rest)],
            "shade": [(0, rest), (100, rest)],
            "eyes": [(0, T(0)), (5, T(0)), (9, T(4*d, 2)), (19, T(4*d, -3)), (33, T(4*d, 3)), (47, T(4*d, 3)), (52, T(0)), (100, T(0))],
            "brows": [(0, T(0)), (54, T(0)), (60, T(0, -5)), (64, T(0, -3)), (84, T(0, -3)), (90, T(0)), (100, T(0))],
        },
        "answer": {
            "act": [(0, rest), (5, m(sx=1.08, sy=.9)), (10, m(sx=.93, sy=1.09)), (18, rest), (33, rest),
                    (36, m(sx=1.07, sy=.93)), (41, rest), (54, rest), (60, m(a=12*d)), (64, m(a=9*d)), (86, m(a=10*d)), (92, rest), (100, rest)],
            "toss": [(0, rest), (6, m(y=10, sx=1.15, sy=.85)), (11, m(y=-22, a=40, sx=.85, sy=1.18)), (21, m(y=-42, a=200)),
                     (25, m(y=-40, a=260)), (33, m(y=8, a=360, sx=1.25, sy=.75)), (38, m(y=-7, a=354, sx=.95, sy=1.06)),
                     (43, m(a=360)), (100, m(a=360))],
            "catch": [(0, rest), (6, m(y=9)), (11, m(y=-12)), (20, m(y=-4)), (33, m(y=8)), (38, m(y=-3)), (43, rest), (100, rest)],
            "eyes": [(0, T(0)), (8, T(2*d, -2)), (20, T(2*d, -5)), (32, T(3*d, 3)), (44, T(3*d, 2)), (50, T(0)), (100, T(0))],
            "brows": [(0, T(0)), (20, T(0, -6)), (38, T(0)), (58, T(0)), (62, T(0, -5)), (86, T(0, -5)), (92, T(0)), (100, T(0))],
            "pickA": [(0, rest), (62, rest), (66, m(y=-12, sx=.94, sy=1.08)), (70, m(y=0, sx=1.1, sy=.9)), (73, rest), (100, rest)],
            "pickB": [(0, rest), (74, rest), (78, m(y=-12, sx=.94, sy=1.08)), (82, m(y=0, sx=1.1, sy=.9)), (85, rest), (100, rest)],
        },
        "review": {
            "act": [(0, rest), (7, m(a=-5*d)), (14, m(a=7*d, sx=.96, sy=1.04)), (40, m(a=8*d)), (50, m(x=-7*d, a=-3*d)),
                    (56, m(x=-5*d)), (90, m(x=-5*d)), (96, rest), (100, rest)],
            "present": [(0, rest), (7, m(x=-9*d, y=5)), (15, m(x=8*d, y=-7)), (19, m(x=5*d, y=-4)), (44, m(x=5*d, y=-4)), (52, rest), (100, rest)],
            "sweep": [(0, rest), (10, m(x=8*d, y=-8, a=14*d)), (24, m(x=-30*d, y=20, a=-6*d)), (34, m(x=-48*d, y=16, a=-14*d)),
                      (44, m(x=-24*d, y=22)), (54, m(x=4*d, y=-3)), (59, rest), (100, rest)],
            "swell": [(0, rest), (17, rest), (24, m(sx=1.14, sy=1.14)), (44, m(sx=1.18, sy=1.18)), (52, m(sx=.95, sy=.95)), (57, rest), (100, rest)],
            "eyes": [(0, T(0)), (7, T(3*d)), (24, T(5*d, 2)), (34, T(3*d, 2)), (44, T(5*d, 2)), (56, T(0)), (100, T(0))],
            "brows": [(0, T(0)), (30, T(0, -4)), (46, T(0, -4)), (52, T(0)), (60, T(0, -5)), (68, T(0, -2)), (90, T(0, -2)), (96, T(0)), (100, T(0))],
        },
        "done": {
            "act": [(0, rest), (7, m(sx=1.18, sy=.78)), (10, m(y=2, sx=1.2, sy=.76)), (15, m(y=-20, sx=.86, sy=1.18)),
                    (22, m(y=-34, a=6*d)), (29, m(y=-6, sx=.9, sy=1.12)), (31, m(sx=1.24, sy=.74)), (36, m(y=-5, sx=.94, sy=1.07)),
                    (41, m(sx=1.04, sy=.97)), (45, rest), (100, rest)],
            "cheer": [(0, rest), (8, m(y=34)), (11, m(y=38)), (18, m(y=-16)), (25, m(y=-32)), (33, m(y=16)), (39, m(y=-6)),
                      (46, rest), (100, rest)],
            "badge": [(0, rest), (26, rest), (27, m(sx=.01, sy=.01)), (35, m(sx=1.3, sy=1.3)), (40, m(sx=.9, sy=.9)), (45, rest), (100, rest)],
            "eyes": [(0, T(0)), (100, T(0))], "brows": [(0, T(0)), (12, T(0, -5)), (45, T(0)), (100, T(0))],
        },
    }[action]
    css = "".join(keys(f"k-{n}", f) + f".{n}{{animation-name:k-{n}}}" for n, f in tracks.items())
    names = ",".join("." + n for n in tracks)
    return css, names, tracks["act"]

def draw(card_id, place, action, work, teams=None, tempo=None):
    """teams: {word in a place name: cast name}, from the user's settings. Unknown places get a steady one."""
    if action not in ("approve", "answer", "review", "done"):
        action = "answer"
    name = place.lower()
    cast = list(CAST)
    who = next((v for k, v in (teams or {}).items() if k and k.lower() in name and v in CAST),
               cast[hashlib.sha256(name.encode()).digest()[0] % len(cast)])
    bg, c, pace = CAST[who]
    what = next(k for k, pattern in TOPICS if re.search(pattern, work.lower()))
    r = random.Random(hashlib.sha256(card_id.encode()).hexdigest())
    d = r.choice([1, -1])                             # the hero faces right or left
    hx, px = (82, 214) if d > 0 else (230, 98)
    loop = 6 * (tempo or pace * r.uniform(.94, 1.06))
    css, names, act = sheet(action, d)
    tuft = r.choice(["M0 0q-2-10 8-12", "M0 0v-11M-4 -13h8", "M0 0q9-6 4-13q-6 3-4 13", "M0 0q-9-4-8-13"])
    top = {"pencil": -64, "gear": -68, "nodes": -59, "window": -62, "flag": -62, "server": -64, "drop": -70, "mug": -56}[who]
    hero = (f'<ellipse cx="{hx}" cy="119" rx="30" ry="3.5" fill="{INK}" stroke="none" opacity=".18"/>'
            + g("act", g("breathe", body(who, c) + face(who, action == "done") + g("lag", p(tuft, "none"), (0, top))), (hx, 114))
            + p(f"M{hx-17} 118q3-7 13-2M{hx+4} 116q10-5 13 2", "none", 'stroke-width="5"'))
    air = ""
    for _ in range(r.randint(3, 5)):                  # quiet set dressing, never near a face
        x, y = r.choice([r.randint(10, 24), r.randint(140, 168), r.randint(288, 302)]), r.randint(12, 60)
        air += f'<g class="tw" style="--d:-{r.random()*3:.2f}s">' + p(
            r.choice([f"M{x-4} {y}h8M{x} {y-4}v8", f"M{x} {y}h.1", f"M{x-3} {y+3}l6-6"]), "none", f'stroke="{c}"') + '</g>'
    # A small card beside the words is too narrow for the whole stage: cut to the part that says what is needed.
    mid, span = {"approve": (px, 100), "answer": (hx + d * 24, 118), "review": (px + d * 4, 116), "done": (hx, 116)}[action]
    close = (f"@media (max-width:130px){{body{{overflow:hidden}}svg{{position:absolute;width:{31200/span:.1f}vw;"
             f"height:{13600/span:.1f}vw;left:{-100*(mid-span/2)/span:.1f}vw;top:calc(50vh - {7600/span:.1f}vw)}}}}")
    floor = p(r.choice(["M8 119q74-4 148 0t148 0", "M8 119h296", "M8 120q148-6 296 0"]), "none")
    style = f"""html,body{{margin:0;width:100%;height:100%;background:{bg}}}svg{{width:100%;height:100%;display:block}}
path,circle,rect{{stroke:{INK};stroke-width:3;stroke-linecap:round;stroke-linejoin:round}}.core{{stroke-width:3}}
.core{{stroke:{c}}}.tick{{stroke-width:4.5;stroke-dasharray:1}}
@media (prefers-reduced-motion:no-preference){{
{names},.blink,.breathe,.lag,.tw,.spot,.tick,.burst{{animation-duration:{loop:.2f}s;animation-iteration-count:infinite;
animation-timing-function:cubic-bezier(.45,.05,.35,1);animation-delay:calc(var(--d,0s) - var(--t,0s))}}
.blink{{animation-name:blink}}.breathe{{animation-name:breathe;animation-duration:{loop/3:.2f}s}}
.lag{{animation-name:lag;--d:{loop*.035:.2f}s}}.tw{{animation-name:tw;animation-duration:3s}}.spot{{animation-name:tw;animation-duration:{loop/4:.2f}s}}
.tick{{animation-name:tick}}.burst{{animation-name:burst;animation-timing-function:ease-out}}}}
{css}
@keyframes blink{{0%,2%,66%,69%,72%,93%,97%,100%{{transform:scaleY(1)}}67.5%,70.5%,95%{{transform:scaleY(.1)}}}}
@keyframes breathe{{0%,100%{{transform:scale(1,1)}}50%{{transform:scale(1.02,.978)}}}}
@keyframes tw{{50%{{opacity:.3}}}}
@keyframes tick{{0%,100%{{stroke-dashoffset:0}}27%,34%{{stroke-dashoffset:1}}44%{{stroke-dashoffset:0}}}}
@keyframes burst{{0%,29%{{opacity:0;transform:translate(var(--x),var(--y)) scale(.2)}}31%{{opacity:1}}42%{{transform:translate(0,0) scale(1.1)}}
55%{{opacity:1;transform:translate(0,6px)}}66%,88%{{opacity:0;transform:translate(0,12px)}}96%,100%{{opacity:1;transform:translate(0,0)}}}}
""" + keys("lag", [(at, "rotate(" + str(-1.6 * float(re.search(r"rotate\((-?[\d.]+)", v).group(1))
                             + (float(re.search(r"scale\([\d.]+,([\d.]+)", v).group(1)) - 1) * 90 * d) + "deg)") for at, v in act])
    style += close
    svg = (f'<svg viewBox="0 0 312 136" preserveAspectRatio="xMidYMid meet">{air}{floor}{hero}'
           f'{scene(action, c, what, d, hx, px)}</svg>')
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{style}</style></head><body>{svg}</body></html>'


# ---- A card with the channel's or the agent's own picture ----
# The picture is the hero. What the card needs from you sets how it moves and which mark sits above it; the
# object for the words of the question moves in its own way below it.
FACE_BYTES = 700 * 1024                # as a page it grows by a third and still fits the card window's limit
FACE_NAME = re.compile(r"[A-Za-z0-9-]{1,80}\.(webp|png|jpg)")
FACE_TYPES = {"webp": "image/webp", "png": "image/png", "jpg": "image/jpeg"}
# action: (colour of the mark, its drawing, how the picture moves, how the mark moves)
MOODS = {
    "approve": ("#f08a3c", p("M-3 -9h6l-1 11h-4z", INK) + c_(0, 8, 2.6, INK),
                "0%,40%,100%{transform:none}10%{transform:translateY(-6%) scale(1.06)}20%{transform:translateY(2%)}"
                "30%{transform:translateY(-4%) scale(1.04)}",
                "0%,100%{transform:scale(1)}15%{transform:scale(1.25)}30%{transform:scale(.95)}45%{transform:scale(1.15)}"),
    "answer": ("#8d6fd1", p("M-5 -4q0-6 6-6q5 0 5 5q0 3-5 6v3", "none") + c_(1, 9, 2.2, INK),
               "0%,100%{transform:none}20%,40%{transform:rotate(-12deg)}60%,80%{transform:rotate(12deg)}",
               "0%,100%{transform:rotate(0)}25%{transform:rotate(-20deg)}75%{transform:rotate(20deg)}"),
    "review": ("#4a9fd0", c_(-2, -2, 6, PAPER) + p("M3 3l6 6", "none"),
               "0%,100%{transform:none}25%{transform:translateX(-7%) rotate(-4deg)}75%{transform:translateX(7%) rotate(4deg)}",
               "0%,100%{transform:translate(0,0)}25%{transform:translate(-5px,3px)}75%{transform:translate(2px,-3px)}"),
    "done": ("#7ed99a", p("M-8 0l5 6l11-12", "none"),
             "0%,45%,100%{transform:none}8%{transform:scale(.96)}20%{transform:translateY(-14%) scale(1.04)}"
             "32%{transform:scale(1.04)}38%{transform:translateY(-3%)}",
             "0%,25%{transform:scale(1)}40%{transform:scale(1.25)}50%,100%{transform:scale(1)}"),
}
MOVES = {   # one for each object in TOPICS
    "rocket": "0%,20%{transform:none}30%{transform:translate(0,3px)}50%{opacity:1}60%{opacity:0;"
              "transform:translate(12px,-60px)}61%{opacity:0;transform:translate(0,30px)}80%,100%{opacity:1;transform:none}",
    "box": "0%,100%{transform:none}20%{transform:translateY(-12px) rotate(-8deg)}35%{transform:scale(1.18,.8)}"
           "45%{transform:scale(.94,1.08)}55%{transform:none}",
    "tiles": "0%,15%{transform:rotate(0)}35%,55%{transform:rotate(90deg)}75%,100%{transform:rotate(180deg)}",
    "flask": "0%,50%,100%{transform:rotate(0)}10%,30%{transform:rotate(-16deg)}20%,40%{transform:rotate(16deg)}",
    "coin": "0%,20%{transform:scaleX(1)}35%{transform:scaleX(.08) translateY(-8px)}50%{transform:scaleX(1) "
            "translateY(-12px)}65%{transform:scaleX(.08) translateY(-8px)}80%,100%{transform:scaleX(1)}",
    "bin": "0%,40%,100%{transform:rotate(0)}48%{transform:rotate(-12deg)}56%{transform:rotate(12deg)}"
           "64%{transform:rotate(-8deg)}72%{transform:rotate(0)}",
    "key": "0%,20%{transform:rotate(0)}40%,60%{transform:rotate(-90deg)}80%,100%{transform:rotate(0)}",
    "mail": "0%{transform:translate(-40px,14px) rotate(-18deg);opacity:0}25%,70%{transform:none;opacity:1}"
            "95%,100%{transform:translate(30px,-30px) rotate(18deg);opacity:0}",
    "sheet": "0%,100%{transform:rotate(-6deg)}50%{transform:rotate(6deg) translateY(-4px)}",
}

def topic(work):
    return next(k for k, pattern in TOPICS if re.search(pattern, work.lower()))

def draw_face(card_id, data, kind, action, work):
    """data: the bytes of a webp, png or jpg picture. Same page rules as draw(): no script, no loads."""
    if action not in MOODS:
        action = "answer"
    mark, sign, hop, beat = MOODS[action]
    what = topic(work)
    bg = CAST[list(CAST)[hashlib.sha256(card_id.encode()).digest()[0] % len(CAST)]][0]
    dy = 118 if action == "done" else 110
    fall = ('<g class="bit">' + p("M-5 -34h10v10h-10z") + "</g>") if what == "bin" else ""
    svg = ('<svg viewBox="-50 -50 100 100">'
           f'<g transform="translate(30 -30)"><g class="mark">{c_(0, 0, 15, mark)}{sign}</g></g>'
           f'<g transform="translate(27 {dy - 82}) scale(.72)">{fall}<g class="thing">{thing(what, mark)}</g></g></svg>')
    style = (f"html,body{{margin:0;width:100%;height:100%;overflow:hidden;background:{bg}}}"
             ".stage{position:absolute;left:50%;top:50%;width:96vmin;height:96vmin;margin:-48vmin 0 0 -48vmin}"
             ".face{position:absolute;left:10%;top:12%;width:72%;height:72%}"
             f".face img{{box-sizing:border-box;width:100%;height:100%;object-fit:cover;border-radius:50%;"
             f"border:2.6vmin solid {INK};background:{PAPER}}}"
             "svg{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible}"
             f"path,circle{{stroke:{INK};stroke-width:3;stroke-linecap:round;stroke-linejoin:round}}"
             ".bit{opacity:0}"
             "@media (prefers-reduced-motion:no-preference){"
             ".face{animation:hop 3.2s ease-in-out infinite}.mark{animation:beat 3.2s ease-in-out infinite}"
             ".thing{animation:move 3.2s ease-in-out infinite}.bit{animation:drop 3.2s ease-in infinite}}"
             f"@keyframes hop{{{hop}}}@keyframes beat{{{beat}}}@keyframes move{{{MOVES[what]}}}"
             "@keyframes drop{0%{opacity:0;transform:translateY(-14px)}15%{opacity:1}40%{opacity:1;"
             "transform:translateY(22px)}45%,100%{opacity:0;transform:translateY(22px)}}")
    return ('<!doctype html><html><head><meta charset="utf-8">'
            f"<style>{style}</style></head><body><div class=\"stage\"><div class=\"face\">"
            f'<img alt="" src="data:{FACE_TYPES[kind]};base64,{base64.b64encode(data).decode("ascii")}"></div>'
            f"{svg}</div></body></html>")


def openbot_faces(folder):
    """{"channels": {name: file path}, "agents": {name: file path}} from one OpenBot folder, read only.
    A name that stands for two different pictures is left out: a card never shows a guess."""
    found = {"channels": {}, "agents": {}}
    path = os.path.join(os.path.abspath(folder), "openbot.db")
    if not os.path.isfile(path):
        return found
    uri = "file:%s?mode=ro" % path.replace("%", "%25").replace("?", "%3f").replace("#", "%23").replace(" ", "%20")
    try:
        db = sqlite3.connect(uri, uri=True, timeout=5)
        try:
            for group, sql, field in (("channels", "select channel_json from projection_channels", "imageUrl"),
                                      ("agents", "select agent_json from projection_agents", "avatarUrl")):
                seen = {}
                for (raw,) in db.execute(sql):
                    try:
                        row = json.loads(raw)
                        name, ident = row["name"], row["id"]
                        if row.get("archived") or row.get("parentChannelId") or not name:  # nor a thread
                            continue
                        picture = ""
                        url = row.get(field) or ""
                        version = re.search(r"[?&]v=([A-Za-z0-9-]{1,80})(?:&|$)", url)
                        if version and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", ident):
                            # OpenBot names a channel's folder by the hash of its ID, an agent's by the ID.
                            own = hashlib.sha256(ident.encode()).hexdigest() if group == "channels" else ident
                            for kind in FACE_TYPES:
                                file = os.path.join(folder, "avatars", group, own, version[1] + "." + kind)
                                if os.path.isfile(file):
                                    picture = file
                        seen.setdefault(name.casefold(), set()).add(picture)
                    except (KeyError, TypeError, ValueError, AttributeError):
                        continue
                found[group] = {name: next(iter(files)) for name, files in seen.items()
                                if len(files) == 1 and "" not in files}
        finally:
            db.close()
    except sqlite3.Error:
        pass
    return found


def saved_faces(folder):
    """The same, from a folder that export() wrote: for the channels and agents of another computer."""
    found = {"channels": {}, "agents": {}}
    try:
        with open(os.path.join(folder, "faces.json"), "rb") as handle:
            listed = json.loads(handle.read(1024 * 1024).decode("utf-8"))
        for group in found:
            for name, file in listed[group].items():
                if isinstance(file, str) and FACE_NAME.fullmatch(file):
                    found[group][name.casefold()] = os.path.join(folder, file)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return found


def face_bytes(path):
    """(bytes, type) of one picture, or None when it is missing, too large or no plain file."""
    kind = path.rsplit(".", 1)[-1]
    try:
        if kind not in FACE_TYPES or os.path.islink(path) or not os.path.isfile(path):
            return None
        with open(path, "rb") as handle:
            data = handle.read(FACE_BYTES + 1)
    except OSError:
        return None
    return (data, kind) if 0 < len(data) <= FACE_BYTES else None


def export(openbot_folder, out):
    """Copy the pictures of one OpenBot into a new folder with their names. Returns how many."""
    os.makedirs(out, mode=0o700)       # never into a folder that is there already
    listed, count = {"channels": {}, "agents": {}}, 0
    for group, rows in openbot_faces(openbot_folder).items():
        for name, path in sorted(rows.items()):
            if face_bytes(path):
                shutil.copyfile(path, os.path.join(out, os.path.basename(path)))
                listed[group][name] = os.path.basename(path)
                count += 1
    with open(os.path.join(out, "faces.json"), "w", encoding="utf-8") as handle:
        json.dump(listed, handle, ensure_ascii=False, indent=1)
    return count


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "export":
        raise SystemExit("Use: inkhop_pictures.py export OPENBOT_FOLDER NEW_FOLDER")
    try:
        print("%d pictures written." % export(sys.argv[2], sys.argv[3]))
    except FileExistsError:
        raise SystemExit("That folder is there already. Name a new one.")
