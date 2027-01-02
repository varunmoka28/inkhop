"""Draws the icon sets in sets/*.txt as moving WebP files plus market entries (see README.md).

    engine.py               check the sets
    engine.py words         rewrite the .json entries only (title, sentence, keywords)
    engine.py build [DIR [NAME ...]]   redraw pictures and entries into DIR (default: ../entries), all or only NAME
"""
import json, math, re, sys, zlib
from io import BytesIO
from itertools import groupby
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import resvg_py
from PIL import Image

HERE = Path(__file__).parent
OUT = HERE.parent / "entries"
INK = "#28222b"
COL = dict(k=INK, co="#ff624a", y="#ffc044", g="#21bd94", w="#fffaf0", b="#4c8dff", v="#8b6cf0",
           pk="#ff8fb3", br="#b9784f", gr="#c9c6d3", sk="#f2c29b", dk="#4a4357", lb="#a8d4ff",
           lg="#b9ec9a", rd="#e5484d", t="#2fb8c6", o="#ff9238", n="none")
BACK = ["#b9eef2", "#caf4e6", "#ffe3c7", "#e6dcff", "#ffdbe6", "#dbeeff", "#fff0b8", "#dff3c9"]
N, STEP, REST = 28, 40, 10000
TITLES = {"env-variables": "Environment variables", "rest-request": "REST request", "x-ray": "X-ray",
          "exam-a-plus": "Exam A+", "coffee-cup-togo": "Takeaway coffee",
          "chatgpt-sprout": "ChatGPT sprout", "deepseek-diver": "DeepSeek diver",
          "openai-octopus": "OpenAI octopus", "deepmind-turtle": "DeepMind turtle",
          "xai-cosmonaut": "xAI cosmonaut", "glm-firefly": "GLM firefly",
          "ddos-attack": "DDoS attack", "mfa-fatigue": "MFA fatigue", "cve-ticket": "CVE ticket", "sbom-list": "SBOM list",
          "usb-drop": "USB drop", "p-value": "P-value", "shadow-it": "Shadow IT", "vendor-lock-in": "Vendor lock-in",
          "lgtm": "LGTM", "sub-agent": "Sub-agent", "yolo-mode": "YOLO mode", "ssh-tunnel": "SSH tunnel", "z-index-war": "Z-index war", "off-by-one": "Off-by-one",
          "one-shot-prompt": "One-shot prompt", "end-to-end-test": "End-to-end test", "big-o-notation": "Big O notation",
          "n-plus-one-query": "N+1 query", "ten-x-engineer": "10x engineer", "duct-tape-fix": "Duct-tape fix",
          "pre-commit-hook": "Pre-commit hook", "ticket-ping-pong": "Ticket ping-pong"}


def shape(kind, a):
    """Return (svg, points) for one command."""
    o = f'stroke="{INK}" stroke-width="3.8"'
    if kind == "r":
        x, y, w, h = map(float, a[:4]); rx = a[5] if len(a) > 5 else "4"
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{COL[a[4]]}" {o}/>', [(x, y), (x + w, y + h)]
    if kind == "c":
        x, y, r = map(float, a[:3])
        edge = "" if r < 5 else o
        return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{COL[a[3]]}" {edge}/>', [(x - r, y - r), (x + r, y + r)]
    if kind == "e":
        x, y, rx, ry = map(float, a[:4])
        return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{COL[a[4]]}" {o}/>', [(x - rx, y - ry), (x + rx, y + ry)]
    if kind in ("p", "l", "s"):
        if kind == "p":
            d, paint = " ".join(a[1:]), f'fill="{COL[a[0]]}" {o}'
        elif kind == "l":
            d, paint = " ".join(a), f'fill="none" stroke="{INK}" stroke-width="4"'
        else:
            d, paint = " ".join(a[2:]), f'fill="none" stroke="{COL[a[0]]}" stroke-width="{a[1]}"'
        nums = [float(n) for n in re.findall(r"-?\d+\.?\d*", d)]
        if len(nums) % 2 or re.search(r"[^MLQCZTS\d\s.\-]", d):
            raise ValueError("bad path " + d)
        return f'<path d="{d}" {paint}/>', list(zip(nums[::2], nums[1::2]))
    raise ValueError("unknown " + kind)


# 5x7 stroke letters in a 4x6 box
FONT = {
    "A": "M0 6L2 0L4 6M1 4L3 4", "B": "M0 0L0 6L3 6Q5 4.5 3 3L0 3M0 0L3 0Q5 1.5 3 3", "C": "M4 1Q0 -2 0 3Q0 8 4 5",
    "D": "M0 0L0 6L1 6Q4 6 4 3Q4 0 1 0L0 0", "E": "M4 0L0 0L0 6L4 6M0 3L3 3", "F": "M4 0L0 0L0 6M0 3L3 3",
    "G": "M4 1Q0 -2 0 3Q0 8 4 5L4 3L2 3", "H": "M0 0L0 6M4 0L4 6M0 3L4 3", "I": "M2 0L2 6M1 0L3 0M1 6L3 6",
    "J": "M4 0L4 4Q4 7 0 5", "K": "M0 0L0 6M4 0L0 3L4 6", "L": "M0 0L0 6L4 6", "M": "M0 6L0 0L2 3L4 0L4 6",
    "N": "M0 6L0 0L4 6L4 0", "O": "M2 0Q4 0 4 3Q4 6 2 6Q0 6 0 3Q0 0 2 0", "P": "M0 6L0 0L3 0Q5 1.5 3 3L0 3",
    "Q": "M2 0Q4 0 4 3Q4 6 2 6Q0 6 0 3Q0 0 2 0M2 4L4 6", "R": "M0 6L0 0L3 0Q5 1.5 3 3L0 3L4 6",
    "S": "M4 1Q0 -1 0 1.5Q0 3 2 3Q4 3 4 4.5Q4 7 0 5", "T": "M0 0L4 0M2 0L2 6", "U": "M0 0L0 4Q0 6 2 6Q4 6 4 4L4 0",
    "V": "M0 0L2 6L4 0", "W": "M0 0L1 6L2 2L3 6L4 0", "X": "M0 0L4 6M4 0L0 6", "Y": "M0 0L2 3L4 0M2 3L2 6",
    "Z": "M0 0L4 0L0 6L4 6", "0": "M2 0Q4 0 4 3Q4 6 2 6Q0 6 0 3Q0 0 2 0", "1": "M1 1L2 0L2 6M1 6L3 6",
    "2": "M0 1Q2 -1 4 1Q4 3 0 6L4 6", "3": "M0 0L4 0L2 2.5Q4 3 4 4.5Q4 7 0 5.5", "4": "M3 6L3 0L0 4L4 4",
    "5": "M4 0L0 0L0 3Q4 1.5 4 4.5Q4 7 0 5.5", "6": "M4 1Q0 -2 0 3Q0 6 2 6Q4 6 4 4.5Q4 2 0 3", "8": "M2 0Q6 1.5 2 3Q-2 4.5 2 6Q6 4.5 2 3Q-2 1.5 2 0", "7": "M0 0L4 0L1 6", "9": "M4 2Q4 0 2 0Q0 0 0 2Q0 4 4 2L4 3Q4 6 1 6",
    "<": "M4 1L0 3L4 5", ">": "M0 1L4 3L0 5", "/": "M4 0L0 6", "{": "M4 0Q2 0 2 2L0 3L2 4Q2 6 4 6",
    "}": "M0 0Q2 0 2 2L4 3L2 4Q2 6 0 6", "$": "M4 1Q0 0 0 2Q0 3 2 3Q4 3 4 4Q4 6 0 5M2 0L2 6", "#": "M1 0L1 6M3 0L3 6M0 2L4 2M0 4L4 4",
    "?": "M0 1Q2 -1 4 1Q4 3 2 3L2 4M2 6L2 6.1", "!": "M2 0L2 4M2 6L2 6.1", "+": "M2 1L2 5M0 3L4 3", "-": "M0 3L4 3",
    "%": "M4 0L0 6M0.5 0.5L1 1M3 5L3.5 5.5", "=": "M0 2L4 2M0 4L4 4", "*": "M2 1L2 5M0 2L4 4M4 2L0 4",
    ":": "M2 1.5L2 1.6M2 4.5L2 4.6", ".": "M2 6L2 6.1", "_": "M0 6L4 6", "&": "M4 6L1 2Q0 0 2 0Q4 0 2 2L0 4Q0 6 2 6L4 4",
}


def text(x, y, h, col, word):
    k = h / 6.0
    adv = 6 * k
    left = x - (adv * len(word) - 2 * k) / 2
    out = []
    width = max(2.6, min(5, h * .2))
    for i, ch in enumerate(word):
        nums = iter(range(10 ** 6))
        def move(m, i=i):
            n = float(m.group())
            return f"{(left + i * adv + n * k) if next(nums) % 2 == 0 else (y - h / 2 + n * k):.1f}"
        out.append(re.sub(r"-?\d+\.?\d*", move, FONT[ch]))
    d = "".join(out)
    svg = f'<path d="{d}" fill="none" stroke="{COL[col]}" stroke-width="{width:.1f}"/>'
    return svg, [(left, y - h / 2), (left + adv * len(word) - 2 * k, y + h / 2)]


def star(x, y, r, inner=.45, n=5):
    pts = []
    for i in range(n * 2):
        a = -math.pi / 2 + i * math.pi / n
        rr = r if i % 2 == 0 else r * inner
        pts.append(f"{x + rr * math.cos(a):.1f} {y + rr * math.sin(a):.1f}")
    return "M" + "L".join(pts) + "Z"


def macro(kind, a):
    """Ready-made objects, returned as a list of commands."""
    f = lambda i: float(a[i])
    if kind == "face":
        x, y = f(0), f(1)
        return [f"c {x-6} {y} 2.6 k", f"c {x+6} {y} 2.6 k", f"s k 3 M{x-4} {y+6}Q{x} {y+10} {x+4} {y+6}"]
    if kind == "doc":  # x y w h col
        x, y, w, h = f(0), f(1), f(2), f(3); c = a[4]
        return [f"p {c} M{x} {y}L{x+w-12} {y}L{x+w} {y+12}L{x+w} {y+h}L{x} {y+h}Z", f"l M{x+w-12} {y}L{x+w-12} {y+12}L{x+w} {y+12}"]
    if kind == "win":  # x y w h col
        x, y, w, h = f(0), f(1), f(2), f(3); c = a[4]
        return [f"r {x} {y} {w} {h} {c} 7", f"l M{x} {y+13}L{x+w} {y+13}", f"c {x+8} {y+7} 2.4 co",
                f"c {x+15} {y+7} 2.4 y", f"c {x+22} {y+7} 2.4 g"]
    if kind == "cloud":  # cx cy s col
        x, y, s = f(0), f(1), f(2); c = a[3]
        p = lambda dx, dy: f"{x+dx*s:.1f} {y+dy*s:.1f}"
        return [f"p {c} M{p(-26,14)}C{p(-42,14)} {p(-42,-8)} {p(-24,-8)}C{p(-24,-26)} {p(4,-30)} {p(10,-14)}C{p(22,-22)} {p(34,-10)} {p(28,-2)}C{p(42,-1)} {p(40,14)} {p(26,14)}Z"]
    if kind == "gear":  # cx cy r col
        x, y, r = f(0), f(1), f(2)
        pts = []
        for i in range(32):
            ang = i * math.pi / 16
            rr = r if (i % 4) < 2 else r * .76
            pts.append(f"{x + rr * math.cos(ang):.1f} {y + rr * math.sin(ang):.1f}")
        return [f"p {a[3]} M" + "L".join(pts) + "Z", f"c {x} {y} {max(5, r*.3):.1f} w"]
    if kind == "db":  # x y w h col
        x, y, w, h = f(0), f(1), f(2), f(3); c = a[4]; m = x + w / 2
        return [f"p {c} M{x} {y+7}Q{x} {y} {m} {y}Q{x+w} {y} {x+w} {y+7}L{x+w} {y+h-7}Q{x+w} {y+h} {m} {y+h}Q{x} {y+h} {x} {y+h-7}Z",
                f"l M{x} {y+7}Q{x} {y+14} {m} {y+14}Q{x+w} {y+14} {x+w} {y+7}",
                f"l M{x} {y+h*.55:.1f}Q{x} {y+h*.55+7:.1f} {m} {y+h*.55+7:.1f}Q{x+w} {y+h*.55+7:.1f} {x+w} {y+h*.55:.1f}"]
    if kind == "mag":  # cx cy r col
        x, y, r = f(0), f(1), f(2); d = r * .72
        return [f"s k 10 M{x+d} {y+d}L{x+d+r*.7} {y+d+r*.7}", f"c {x} {y} {r} {a[3]}", f"s w 3 M{x-r*.55} {y}Q{x-r*.5} {y-r*.5} {x} {y-r*.55}"]
    if kind == "man":  # cx cy col : head and shoulders, cy = head centre
        x, y = f(0), f(1); c = a[2]
        return [f"p {c} M{x-18} {y+36}Q{x-18} {y+14} {x} {y+14}Q{x+18} {y+14} {x+18} {y+36}Z", f"c {x} {y} 13 sk",
                f"c {x-4.5} {y} 2 k", f"c {x+4.5} {y} 2 k", f"s k 2.4 M{x-3} {y+5}Q{x} {y+8} {x+3} {y+5}"]
    if kind == "bot":  # cx cy s col : robot head
        x, y, s = f(0), f(1), f(2); c = a[3]
        return [f"l M{x} {y-18*s}L{x} {y-26*s}", f"c {x} {y-29*s} {5*s} co",
                f"r {x-30*s} {y-4*s} {8*s} {14*s} {c} 3", f"r {x+22*s} {y-4*s} {8*s} {14*s} {c} 3",
                f"r {x-23*s} {y-18*s} {46*s} {38*s} {c} {10*s}", f"r {x-17*s} {y-11*s} {34*s} {22*s} w {7*s}",
                f"c {x-7*s} {y-3*s} {3.2*s} k", f"c {x+7*s} {y-3*s} {3.2*s} k",
                f"s k 2.6 M{x-6*s} {y+4*s}Q{x} {y+8*s} {x+6*s} {y+4*s}"]
    if kind == "shield":  # cx cy s col
        x, y, s = f(0), f(1), f(2)
        return [f"p {a[3]} M{x} {y-30*s}L{x+27*s} {y-20*s}Q{x+27*s} {y+18*s} {x} {y+32*s}Q{x-27*s} {y+18*s} {x-27*s} {y-20*s}Z"]
    if kind == "lock":  # cx cy s col
        x, y, s = f(0), f(1), f(2)
        return [f"s k 7 M{x-10*s} {y}L{x-10*s} {y-10*s}Q{x-10*s} {y-22*s} {x} {y-22*s}Q{x+10*s} {y-22*s} {x+10*s} {y-10*s}L{x+10*s} {y}",
                f"r {x-18*s} {y-2*s} {36*s} {28*s} {a[3]} {7*s}", f"c {x} {y+9*s} {4*s} k", f"s k 3.5 M{x} {y+10*s}L{x} {y+18*s}"]
    if kind == "star":  # cx cy r col
        return [f"p {a[3]} " + star(f(0), f(1), f(2))]
    if kind == "spark":  # cx cy r col
        return [f"p {a[3]} " + star(f(0), f(1), f(2), .32, 4)]
    if kind == "heart":  # cx cy s col
        x, y, s = f(0), f(1), f(2)
        return [f"p {a[3]} M{x} {y+18*s}C{x-34*s} {y-4*s} {x-18*s} {y-30*s} {x} {y-12*s}C{x+18*s} {y-30*s} {x+34*s} {y-4*s} {x} {y+18*s}Z"]
    if kind == "bolt":  # cx cy s col
        x, y, s = f(0), f(1), f(2)
        return [f"p {a[3]} M{x+4*s} {y-22*s}L{x-13*s} {y+3*s}L{x-1*s} {y+3*s}L{x-5*s} {y+22*s}L{x+13*s} {y-5*s}L{x+1*s} {y-5*s}Z"]
    if kind == "tick":  # cx cy r : green badge with tick
        x, y, r = f(0), f(1), f(2)
        return [f"c {x} {y} {r} g", f"s w 4.5 M{x-r*.48} {y}L{x-r*.1} {y+r*.38}L{x+r*.5} {y-r*.35}"]
    if kind == "cross":  # cx cy r : red badge with cross
        x, y, r = f(0), f(1), f(2); d = r * .36
        return [f"c {x} {y} {r} co", f"s w 4.5 M{x-d} {y-d}L{x+d} {y+d}M{x+d} {y-d}L{x-d} {y+d}"]
    if kind == "rays":  # cx cy r : small accent strokes around a point
        x, y, r = f(0), f(1), f(2)
        d = "".join(f"M{x+r*math.cos(q):.1f} {y+r*math.sin(q):.1f}L{x+(r+7)*math.cos(q):.1f} {y+(r+7)*math.sin(q):.1f}"
                    for q in (-2.6, -2.05, -1.1, -.55))
        return [f"s k 3.5 {d}"]
    return None


def parse(spec):
    layers = {"base": [], "m": [], "fx": [], "all": []}
    pts = {"base": [], "m": [], "fx": []}
    for raw in spec.split(";"):
        cmd = raw.strip()
        if not cmd:
            continue
        layer = "base"
        if cmd[0] in "*+":
            layer = "m" if cmd[0] == "*" else "fx"
            cmd = cmd[1:].strip()
        kind, *a = cmd.split()
        if kind == "t":
            items = [text(float(a[0]), float(a[1]), float(a[2]), a[3], " ".join(a[4:]))]
        else:
            sub = macro(kind, a)
            items = [shape(c.split()[0], c.split()[1:]) for c in sub] if sub else [shape(kind, a)]
        for svg, p in items:
            layers[layer].append(svg)
            if layer != "fx":
                layers["all"].append((layer, svg))
            pts[layer] += p
    return layers, pts


def key(f, *kv):
    """Smooth interpolation through (frame, value) pairs."""
    for (a, va), (b, vb) in zip(kv, kv[1:]):
        if a <= f <= b:
            t = (f - a) / (b - a)
            t = t * t * (3 - 2 * t)
            return va + (vb - va) * t
    return kv[-1][1]


def move(motion, f, box, gain=1.0):
    """SVG attributes for the moving group at frame f."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    dx = dy = rot = 0.0
    sx = sy = 1.0
    op = 1.0
    px, py = cx, cy
    swing = lambda amp: key(f, (0, 0), (5, amp), (10, -amp * .8), (15, amp * .5), (20, -amp * .25), (N, 0))
    if motion == "hop":
        py = y1
        dy = key(f, (0, 0), (5, 2), (10, -9), (13, -9), (19, 1.5), (23, -1), (N, 0))
        sy = key(f, (0, 1), (5, .9), (10, 1.06), (19, .93), (23, 1.02), (N, 1))
        sx = 2 - sy
    elif motion == "ring":
        py = y0; rot = swing(15)
    elif motion == "sway":
        py = y1; rot = swing(10)
    elif motion == "wig":
        rot = swing(13)
    elif motion == "tap":
        dy = key(f, (0, 0), (5, -5), (9, 5), (13, -2), (17, 5), (22, 0), (N, 0))
    elif motion == "pop":
        sx = sy = key(f, (0, 1), (6, .78), (13, 1.18), (19, .95), (N, 1))
    elif motion == "pulse":
        sx = sy = key(f, (0, 1), (6, 1.14), (11, .98), (16, 1.1), (22, 1), (N, 1))
    elif motion == "spin":
        rot = key(f, (0, 0), (4, -20), (22, 374), (N, 360))
    elif motion == "slide":
        dx = key(f, (0, 0), (7, -7), (17, 8), (23, -2), (N, 0))
    elif motion == "lift":
        dy = key(f, (0, 0), (5, 2), (13, -10), (18, -9), (N, 0))
    elif motion == "sink":
        dy = key(f, (0, 0), (5, -3), (13, 8), (18, 6), (N, 0))
    elif motion == "flip":
        sx = math.cos(2 * math.pi * key(f, (0, 0), (N, 1)))
        sx = math.copysign(max(abs(sx), .06), sx)
    elif motion == "grow":
        py = y1
        sx = sy = key(f, (0, 1), (6, .4), (15, 1.14), (21, .96), (N, 1))
    elif motion == "rise":
        py = y1
        sy = key(f, (0, 1), (6, .25), (15, 1.12), (21, .96), (N, 1))
    elif motion == "blink":
        op = key(f, (0, 1), (5, .15), (9, 1), (14, .15), (19, 1), (N, 1))
    elif motion == "orbit":
        t = 2 * math.pi * key(f, (0, 0), (N, 1))
        dx, dy = 6 * math.sin(t), 6 * (math.cos(t) - 1)
    elif motion == "shake":
        dx = key(f, (0, 0), (3, -4), (6, 4), (9, -4), (12, 4), (15, -3), (18, 2), (N, 0))
    elif motion == "fly":
        if f < 13:
            dx, dy, op = key(f, (0, 0), (12, 22)), key(f, (0, 0), (12, -22)), key(f, (0, 1), (7, 1), (12, 0))
        else:
            dx, dy, op = key(f, (13, -18), (25, 0), (N, 0)), key(f, (13, 18), (25, 0), (N, 0)), key(f, (13, 0), (19, 1), (N, 1))
    elif motion == "nod":
        py = y1; rot = key(f, (0, 0), (6, -9), (12, 6), (18, -4), (N, 0))
    else:
        raise ValueError("motion " + motion)
    dx, dy = dx * gain, dy * gain
    if motion not in ("spin", "flip"):
        rot, sx, sy = rot * gain, 1 + (sx - 1) * gain, 1 + (sy - 1) * gain
    return (f'transform="translate({px+dx:.2f} {py+dy:.2f}) rotate({rot:.2f}) scale({sx:.3f} {sy:.3f}) '
            f'translate({-px:.2f} {-py:.2f})" opacity="{op:.2f}"')


def frame_svg(layers, pts, motion, f, back, fit=1.0, gain=1.0):
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" stroke-linecap="round" stroke-linejoin="round">'
            f'<rect width="100" height="100" fill="{back}"/>')
    xs = [p[0] for p in pts["m"]]; ys = [p[1] for p in pts["m"]]
    box = (min(xs), min(ys), max(xs), max(ys))
    at = move(motion, f, box, gain)
    body = "".join(f"<g {at}>{''.join(s for _, s in run)}</g>" if layer == "m" else "".join(s for _, s in run)
                   for layer, run in groupby(layers["all"], key=lambda x: x[0]))
    if layers["fx"] and 8 <= f <= 22:
        fx = [p[0] for p in pts["fx"]]; fy = [p[1] for p in pts["fx"]]
        a, b = (min(fx) + max(fx)) / 2, (min(fy) + max(fy)) / 2
        s = key(f, (8, .85), (14, 1.08), (22, 1))
        body += f'<g transform="translate({a} {b}) scale({s:.3f}) translate({-a} {-b})">' + "".join(layers["fx"]) + "</g>"
    if fit < 1:   # shrink towards the middle so a round avatar cuts nothing off
        body = f'<g transform="translate(50 50) scale({fit:.3f}) translate(-50 -50)">{body}</g>'
    return head + body + "</svg>"


def picture(svg, size):
    return Image.open(BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, width=size, height=size, skip_system_fonts=True)))).convert("RGBA")


def reach(seq):
    """Farthest ink from the middle, as a share of the side (InkHop's circle rule)."""
    bg = np.asarray(seq[0], dtype=int)[0, 0, :3]
    y, x = np.ogrid[:192, :192]
    far = np.hypot(x - 95.5, y - 95.5) / 192
    worst = 0.0
    for im in seq:
        ink = np.abs(np.asarray(im, dtype=int)[:, :, :3] - bg).max(axis=2) > 45
        if ink.any():
            worst = max(worst, float(far[ink].max()))
    return worst


STEPS = [(1.0, False), (1.5, False), (1.0, True), (1.5, True), (2.0, True), (2.6, True)]   # (gain, whole drawing moves)


def write_entry(icon, out):
    entry = {k: icon[k] for k in ("title", "about", "words")}
    entry.update(author="InkHop", license="CC0-1.0", file=icon["name"] + ".webp")
    (out / f'{icon["name"]}.json').write_text(json.dumps(entry) + "\n")


def build(job):
    icon, out = job
    sys.path.insert(0, str(HERE.parents[1]))   # the InkHop checks at the top of this repository
    from inkhop import marks
    layers, pts = parse(icon["spec"])
    back = BACK[zlib.crc32(icon["name"].encode()) % len(BACK)]
    path = out / f'{icon["name"]}.webp'
    for gain, whole in STEPS:
        use, at, how = layers, pts, icon["motion"]
        if whole:
            # a whole drawing must not tumble, collapse or fade away
            how = dict(spin="wig", rise="hop", grow="pop", blink="pulse").get(how, how)
            use = dict(layers, all=[("m", svg) for _, svg in layers["all"]])
            at = dict(pts, m=pts["m"] + pts["base"])
        fit = 1.0
        while True:
            seq = [picture(frame_svg(use, at, how, f, back, fit, gain), 192) for f in range(N)]
            worst = reach(seq)
            if worst <= .5:
                break
            fit *= min(.985, .495 / worst)
        seq.append(seq[0])   # clean loop: last picture is the first
        seq[0].save(path, "WEBP", save_all=True, append_images=seq[1:], loop=0,
                    lossless=True, quality=80, method=4, duration=[REST] + [STEP] * N)
        if marks.a6_share(marks.read(path))[0]:
            break
    write_entry(icon, out)
    return icon["name"], whole, how


VERB = dict(hop="hops", ring="swings", sway="sways", wig="wiggles", tap="taps twice", pop="pops", pulse="pulses",
            spin="spins round", slide="slides side to side", lift="lifts up", sink="dips", flip="flips over",
            grow="grows back", rise="rises", blink="blinks", orbit="circles", shake="shakes", fly="flies off and returns",
            nod="nods")


def keywords():
    """keywords.txt: more search words. 'name|word word' lines, '@Group name|word word' for a whole group."""
    names, groups = {}, {}
    for line in (HERE / "keywords.txt").read_text().splitlines():
        if line and not line.startswith("//"):
            name, words = line.split("|", 1)
            to = groups if name.startswith("@") else names
            to.setdefault(name.lstrip("@"), set()).update(words.split())
    return names, groups


def read():
    """sets/*.txt: '@Group name|word word' headers, then 'name|motion|spec[|extra words]' lines."""
    icons = []
    for path in sorted((HERE / "sets").glob("*.txt")):
        group, words = "", []
        for no, line in enumerate(path.read_text().splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            if line.startswith("@"):
                group, w = line[1:].split("|")
                words = w.split()
                continue
            name, motion, spec, *extra = line.split("|")
            title = name.replace("-", " ")
            title = title[0].upper() + title[1:]
            title = re.sub(r"\b(ai|api|sql|qa|ux|ui|hr|ci|llm|gpu|cpu|dns|ssl|seo|ab|iot|vr|ar|3d|id|pr|cv|url)\b",
                           lambda m: m.group().upper(), title, flags=re.I)
            title = title.replace("A b ", "A/B ")
            title = re.sub(r"\b(cdn|crm|csv|dj|dna|etl|faq|json|kpi|mcp|mvp|okr|qr|rag|yaml)\b",
                           lambda m: m.group().upper(), title, flags=re.I)
            title = TITLES.get(name, title)
            all_words = sorted(set(words + name.split("-") + (extra[0].split() if extra else []))
                               - {"a", "b", "to", "of", "and", "for", "per"})
            icons.append(dict(name=name, motion=motion, spec=spec, title=title, group=group, words=all_words,
                              about=f"{title} for {group.lower()}: it {VERB.get(motion, motion)}.".replace("ai developers","AI developers").replace("hr and recruiters","HR and recruiters").replace("devops","DevOps"), where=f"{path.name}:{no}"))
    said = HERE / "descriptions.txt"
    if said.exists():
        own = dict(l.split("|", 1) for l in said.read_text().splitlines() if "|" in l)
        for ic in icons:
            ic["about"] = own.get(ic["name"], ic["about"])
    extra, groups = keywords()
    for ic in icons:
        ic["words"] = sorted(set(ic["words"]) | extra.get(ic["name"], set()) | groups.get(ic["group"], set()))
    return icons


def taken():
    """Names of the market icons drawn outside sets/: a set line with one of these would overwrite it."""
    top = HERE.parents[1]
    folders = {p.name for d in ("icons", "samples") for p in (top / d).glob("*") if p.is_dir()}
    return folders | {p.stem for p in OUT.glob("letter-*.json")} | {"server-care"}


def sheets(icons, size=110, cols=10, per=80):
    """Still contact sheets for looking at the drawings."""
    from PIL import ImageDraw
    out = HERE / "sheets"; out.mkdir(exist_ok=True)
    for i in range(0, len(icons), per):
        part = icons[i:i + per]
        sheet = Image.new("RGB", (cols * size, ((len(part) + cols - 1) // cols) * (size + 14)), "white")
        d = ImageDraw.Draw(sheet)
        for j, ic in enumerate(part):
            layers, pts = parse(ic["spec"])
            x, y = (j % cols) * size, (j // cols) * (size + 14)
            back = BACK[zlib.crc32(ic["name"].encode()) % len(BACK)]
            sheet.paste(picture(frame_svg(layers, pts, ic["motion"], 0, back), size - 4), (x + 2, y))
            d.text((x + 3, y + size - 2), ic["name"][:18], fill="black")
        sheet.save(out / f"sheet-{i // per + 1:02d}.png")


if __name__ == "__main__":
    icons = read()
    bad = []
    used = taken()
    for ic in icons:
        if ic["name"] in used:
            bad.append(f'{ic["where"]} {ic["name"]}: this name belongs to another market icon, pick a new one')
        if not ic["group"]:
            bad.append(f'{ic["where"]} {ic["name"]}: put an @Group|words line at the top of the file')
        try:
            layers, pts = parse(ic["spec"])
            if not layers["m"]:
                raise ValueError("nothing moves")
            move(ic["motion"], 3, (0, 0, 1, 1))
        except Exception as e:
            bad.append(f'{ic["where"]} {ic["name"]}: {type(e).__name__} {e}')
    names = [i["name"] for i in icons]
    bad += [f"repeated name {n}" for n in sorted(set(names)) if names.count(n) > 1]
    seen = {}
    for ic in icons:
        if ic["spec"] in seen:
            bad.append(f'same drawing: {ic["name"]} = {seen[ic["spec"]]}')
        seen[ic["spec"]] = ic["name"]
    print(len(icons), "icons,", len(bad), "problems")
    print("\n".join(bad[:60]))
    if bad:
        sys.exit(1)
    if "sheets" in sys.argv:
        sheets(icons)
    if "words" in sys.argv:
        for ic in icons:
            write_entry(ic, OUT)
        # The icons drawn outside the sets keep their entry; keywords.txt only adds words to it.
        extra, groups = keywords()
        others = sorted(set(extra) - set(names))
        unknown = [n for n in others if not (OUT / f"{n}.json").exists()] + sorted(set(groups) - {i["group"] for i in icons})
        if unknown:
            sys.exit(f"keywords.txt names no icon or group: {unknown}")
        for name in others:
            path = OUT / f"{name}.json"
            entry = json.loads(path.read_text())
            entry["words"] = sorted(set(entry["words"]) | extra[name])
            path.write_text(json.dumps(entry) + "\n")
        print("wrote", len(icons), "entries, added words to", len(others), "more")
    if "build" in sys.argv:
        rest = sys.argv[sys.argv.index("build") + 1:]
        if rest and rest[0] in names:
            sys.exit(f"give the folder first: engine.py build ../entries {rest[0]}")
        out = Path(rest[0]) if rest else OUT
        out.mkdir(parents=True, exist_ok=True)
        only = set(rest[1:])
        if only - set(names):
            sys.exit(f"no such icon in sets/: {sorted(only - set(names))}")
        with Pool(4) as pool:
            done = pool.map(build, [(ic, out) for ic in icons if not only or ic["name"] in only], chunksize=4)
        print("built", len(done))
        asked = {i["name"]: i["motion"] for i in icons}
        for name, whole, how in done:
            if only and (whole or how != asked[name]):
                print(f"{name}: the movement was too small, so the whole drawing does '{how}' (you asked for '{asked[name]}')")
