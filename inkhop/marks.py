"""The automatic marks A1 to A9, measured on the decoded file.

The numbers were tried on real icons and are frozen: change the icon, not the marks.
"""
import copy
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageFilter

from .render import render
from .svg import SVG, leaves, tag

LIMITS = {
    "a1_sides": (192, 272),      # px
    "a2_bytes": 512_000,
    "a5_radius": 0.50,           # share of the side: the circle itself (was 0.48)
    "a5_ink": 45,                # of 255 against the background
    "a6_diff": 30,               # of 255
    "a6_share": 0.08,            # of the circle's pixels
    "a6_travel": 3.0,            # px at 46
    "a6_turn": 1.5,              # px at 46: a turn can be seen when the shape itself looks this different
    "a7_gesture": (700, 1500),   # ms (was 800 to 1500)
    "a7_rest": (9000, 15000),    # ms
    "a8_width": 3.3,             # drawing units of 100 (1.5 px at 46)
    "a8_seen": 0.40,             # of a 3.3 unit line must show (a line on a fill of its colour shows half)
    "a8_painted": 0.97,          # of a 3.3 unit line must be painted by the shape as the renderer draws it
    "a9_hold": 80,               # ms
    "a9_main": 0.50,             # a part below this share of the most changed pixels is main only if it travels
    "a9_seen": 20,               # of 255: how much a part must change the picture to count as seen
    "a9_reversals": 4,           # a part that turns back this often is shaking
}


def read(path):
    """Decode a picture file into what a viewer sees."""
    with Image.open(path) as im:
        info = {"format": im.format, "size": im.size, "loop": im.info.get("loop"),
                "frames": [], "durations": [], "bytes": path.stat().st_size,
                "profile": bool(im.info.get("icc_profile") or im.info.get("exif"))}
        for n in range(getattr(im, "n_frames", 1)):
            im.seek(n)
            info["frames"].append(np.asarray(im.convert("RGBA")).copy())
            info["durations"].append(int(im.info.get("duration", 0)))
    return info


def circle(side, radius):
    y, x = np.ogrid[:side, :side]
    c = (side - 1) / 2
    return (x - c) ** 2 + (y - c) ** 2 <= (radius * side) ** 2


def diff(a, b):
    return np.abs(a[:, :, :3].astype(int) - b[:, :, :3].astype(int)).max(axis=2)


def small(frame):
    return np.asarray(Image.fromarray(frame).resize((46, 46), Image.Resampling.LANCZOS))


def a1(f):
    w, h = f["size"]
    ok = f["format"] == "WEBP" and len(f["frames"]) > 1 and w == h and w in LIMITS["a1_sides"]
    return ok, f"{f['format']} {w}x{h}, {len(f['frames'])} stored pictures"


def a2(f):
    return f["bytes"] <= LIMITS["a2_bytes"], f"{f['bytes']} bytes"


def a3(f):
    same = bool(np.array_equal(f["frames"][0], f["frames"][-1]))
    return f["loop"] == 0 and same, f"loop count {f['loop']}, first and last {'identical' if same else 'differ'}"


def a5(f):
    """Ink is what differs from the flat background (the top left pixel)."""
    high, wide = f["frames"][0].shape[:2]
    y, x = np.ogrid[:high, :wide]
    far = np.hypot(x - (wide - 1) / 2, y - (high - 1) / 2) / min(high, wide)
    worst = 0.0
    for frame in f["frames"]:
        ink = diff(frame, frame[:1, :1]) > LIMITS["a5_ink"]
        if ink.any():
            worst = max(worst, float(far[ink].max()))
    return worst <= LIMITS["a5_radius"], f"farthest ink at {worst:.1%} of the side"


def a6_share(f):
    inside = circle(46, 0.5)
    rest = small(f["frames"][0])
    peak = max(float((diff(small(x), rest)[inside] > LIMITS["a6_diff"]).mean()) for x in f["frames"])
    return peak >= LIMITS["a6_share"], f"peak {peak:.1%} of circle pixels differ from rest"


def a6_travel(px):
    return px >= LIMITS["a6_travel"], f"moving part travels {px:.2f} px at 46 px"


def timing(f):
    """(rest ms, gesture ms, index after the last gesture picture)."""
    end = len(f["frames"])
    while end > 1 and np.array_equal(f["frames"][end - 1], f["frames"][0]):
        end -= 1
    rest = f["durations"][0] + sum(f["durations"][end:])
    return rest, sum(f["durations"][1:end]), end


def a7(f):
    rest, gesture, _ = timing(f)
    (g0, g1), (r0, r1) = LIMITS["a7_gesture"], LIMITS["a7_rest"]
    return g0 <= gesture <= g1 and r0 <= rest <= r1, f"gesture {gesture / 1000:.2f} s, rest {rest / 1000:.2f} s"


STROKE = ("stroke", "stroke-width", "stroke-opacity", "opacity")


def declared(el):
    """The element's line settings as drawn: style="" wins over the plain attributes."""
    out = {k: el.get(k).strip() for k in STROKE if el.get(k) is not None}
    for part in re.sub(r"/\*.*?\*/", " ", el.get("style", ""), flags=re.S).split(";"):
        name, colon, value = part.partition(":")
        name = name.strip()     # the renderer ignores a name in capitals, so it must not count here
        if name in STROKE:
            out[name] = re.sub(r"!\s*important", "", value, flags=re.I).strip()
        elif part.strip() and (not colon or "/*" in part):
            raise ValueError(part.strip())
    return out


def number(text):
    found = re.fullmatch(r"\s*([-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?)\s*(px)?\s*", text)
    if not found:
        raise ValueError(text)
    return float(found[1])


def lines(root):
    """Shapes marked ink-main (themselves or through a group): (position, element, width in units, scale)."""
    for path, (el, m, _) in leaves(root).items():
        chain = [root]
        for n in path:
            chain.append(chain[-1][n])
        if not any("ink-main" in e.get("class", "").split() for e in chain):
            continue
        settings = {}
        for e in chain:
            own = declared(e)
            own.pop("opacity", None)
            settings.update({k: v for k, v in own.items() if v != "inherit"})
        scale = float(np.linalg.svd(m[:2, :2], compute_uv=False).min())   # the thinnest direction
        stroked = settings.get("stroke", "none").lower() not in ("none", "transparent")
        yield path, el, number(settings.get("stroke-width", "1")) * scale if stroked else 0.0, scale, settings


def unseen(root, path, scale, settings):
    """Share of a just thick enough line that shows in the finished picture (opacity, colour, cover)."""
    side = 460
    full = np.asarray(render(ET.tostring(root, encoding="unicode"), side))
    bare = copy.deepcopy(root)
    el = bare
    for n in path:
        el = el[n]
    el.set("style", "; ".join(x for x in (el.get("style", "").strip().rstrip(";"), "stroke:none") if x))
    changed = diff(full, np.asarray(render(ET.tostring(bare, encoding="unicode"), side))) > LIMITS["a5_ink"]

    only = ET.Element(root.tag, {"viewBox": root.get("viewBox", "0 0 100 100")})
    for k in ("stroke-linecap", "stroke-linejoin"):
        if root.get(k):
            only.set(k, root.get(k))
    only.extend(copy.deepcopy(d) for d in root.iter() if tag(d) == "defs")
    chain, el, transforms, inherited = [], root, [], {}
    for n in path:
        el = el[n]
        chain.append(el)
    for e in chain:
        transforms.append(e.get("transform", ""))
        inherited.update({k: v for k, v in e.attrib.items() if k.startswith("stroke-")})
    shape = copy.deepcopy(chain[-1])
    for k in ("transform", "opacity", "clip-path", "class", "style"):
        shape.attrib.pop(k, None)
    for k, v in inherited.items():
        shape.set(k, v)
    for k, v in (("stroke-dasharray", "none"), ("fill", "none"), ("stroke", settings["stroke"]), ("stroke-opacity", "1"),
                 ("stroke-width", f"{LIMITS['a8_width'] / scale:.6g}")):
        shape.set(k, v)
    ET.SubElement(only, f"{{{SVG}}}g", {"transform": " ".join(t for t in transforms if t)}).append(shape)
    line = np.asarray(render(ET.tostring(only, encoding="unicode"), side))
    band = line[:, :, 3] > 127
    if not band.any():
        return 0.0
    # Also shown: where the picture has the line's own colour anyway (it runs over ink of that colour).
    # Not for a faded line: on a fill of its own colour, a line that is not painted would count.
    paint = number(settings.get("stroke-opacity", "1"))
    for e in [root, *chain]:
        paint *= number(declared(e).get("opacity", "1"))
    ink = (paint >= 0.5) & (diff(full, line) <= LIMITS["a5_ink"]) & (diff(full, full[:1, :1]) > LIMITS["a5_ink"])
    return float((band & (changed | ink)).sum() / band.sum())


def painted(root, path, scale):
    """Share of a just thick enough line that the renderer really paints for this shape.

    No setting is read: the shape is drawn with everything it and its groups declare, and compared
    with the bare outline at 3.3 units. So any spelling that makes the renderer draw thinner shows.
    """
    chain = [root]
    for n in path:
        chain.append(chain[-1][n])

    dash = {}
    for e in chain:
        own = {k: e.get(k) for k in ("stroke-dasharray", "stroke-dashoffset") if e.get(k) is not None}
        for text in re.sub(r"/\*.*?\*/", " ", e.get("style", ""), flags=re.S).split(";"):
            name, _, value = text.partition(":")
            if name.strip() in ("stroke-dasharray", "stroke-dashoffset"):
                own[name.strip()] = re.sub(r"!\s*important", "", value, flags=re.I).strip()
        dash.update({k: v for k, v in own.items() if v != "inherit"})

    def build(bare):
        first = {} if bare else dict(root.attrib)
        first["viewBox"] = root.get("viewBox", "0 0 100 100")
        out = here = ET.Element(root.tag, first)
        out.extend(copy.deepcopy(d) for d in root.iter() if tag(d) == "defs")
        for e in chain[1:]:
            if e is chain[-1]:
                shape = copy.deepcopy(e)
                shape.tail = None
            else:
                shape = ET.Element(e.tag, dict(e.attrib))
            if bare:
                for k in list(shape.attrib):
                    if k in ("style", "class", "opacity", "clip-path", "fill", "paint-order") or k.startswith("stroke"):
                        del shape.attrib[k]
            else:
                shape.attrib.pop("clip-path", None)     # cover and clipping are judged by unseen()
                if shape.get("style"):
                    shape.set("style", re.sub(r"clip-path\s*:[^;]*", "", shape.get("style")))
            here.append(shape)
            here = shape
        if bare:
            for k, v in (("fill", "none"), ("stroke", "#000"), ("stroke-linecap", "butt"),
                         ("stroke-linejoin", "bevel"), ("stroke-width", f"{LIMITS['a8_width'] / scale:.6g}"),
                         *dash.items()):     # gaps are wanted gaps; unseen() judges how much shows
                here.set(k, v)
        return np.asarray(render(ET.tostring(out, encoding="unicode"), 460))[:, :, 3]

    band = build(True) > 127
    if not band.any():
        return 0.0
    return float((band & (build(False) > 16)).sum() / band.sum())


def hidden(root, path):
    """Not drawn at all at this moment: the part or a group around it is switched off."""
    el, chain = root, [root]
    for n in path:
        el = el[n]
        chain.append(el)
    return any(e.get("display") == "none" or number(declared(e).get("opacity", "1")) == 0 for e in chain)


def a8(drawing, posed=()):
    """Takes the drawing text and, when known, every moment of the movement.

    Main lines are shapes marked class="ink-main", judged as drawn."""
    root = ET.fromstring(drawing)
    bad = sorted({tag(e) for e in root.iter()
                  if tag(e) in ("linearGradient", "radialGradient", "meshgradient", "filter")}
                 | {"filter" for e in root.iter()
                    if e.get("filter") or "filter" in e.get("style", "") or "blur(" in e.get("style", "")})
    if bad:
        return False, "drawing uses " + ", ".join(bad)
    try:
        found = list(lines(root))
        judged = [(path, scale, settings) for path, el, _, scale, settings in found
                  if scale and tag(el) != "use"]
        shares = [unseen(root, *x) for x in judged]
        drawn = [painted(root, path, scale) for path, scale, _ in judged]
        moving = []
        for svg in posed:
            now = ET.fromstring(svg)
            moving += [width for path, _, width, _, _ in lines(now) if not hidden(now, path)]
    except ValueError as error:
        return False, f"a line setting cannot be read: {str(error)[:40]}"
    if not found:
        return False, 'no line is marked class="ink-main"'
    if any(tag(el) == "use" for _, el, _, _, _ in found):
        return False, "a main line is a <use> copy; its width cannot be checked"
    thin = min(width for _, _, width, _, _ in found)
    detail = f"thinnest main line {thin:.2f} units ({thin * 0.46:.2f} px at 46 px)"
    if thin < LIMITS["a8_width"] - 1e-6:
        return False, detail
    if min(drawn) < LIMITS["a8_painted"]:
        return False, (f"a main line is drawn thinner than it reads, or broken: only {min(drawn):.0%} "
                       f"of a {LIMITS['a8_width']} unit line is painted")
    if moving and min(moving) < LIMITS["a8_width"] - 1e-6:
        return False, f"a main line thins to {min(moving):.2f} units while moving"
    share = min(shares)
    if share < LIMITS["a8_seen"]:
        return False, f"a main line can hardly be seen: {share:.0%} of a {LIMITS['a8_width']} unit line shows"
    return True, detail


def a9(f, holds=(), frame_ms=40, lead=0):
    """While something moves, no picture stays longer than 80 ms, unless the recipe asks.

    holds are (from, to) frame numbers; frame 0 is the rest picture, frame 1 starts the gesture.
    lead is the number of frames at rest before anything moves; the file stores them with picture 0.
    """
    _, _, end = timing(f)
    at, worst, stalls = 0, 0, []
    for n in range(1, end):
        d = f["durations"][n]
        first = 1 + lead + at // frame_ms
        last = first + d // frame_ms - 1
        at += d
        if d > LIMITS["a9_hold"] and not any(a <= first and last <= b for a, b in holds):
            stalls.append(f"frames {first}-{last} held {d} ms")
            worst = max(worst, d)
    return not stalls, "; ".join(stalls) if stalls else "no unasked pause"


def warnings(f):
    """C1 and C3 from trial 4, on heavily blurred pictures. Warnings only, never a fail."""
    soft = [np.asarray(Image.fromarray(x).convert("RGB").resize((192, 192), Image.Resampling.LANCZOS)
                       .filter(ImageFilter.GaussianBlur(14)), dtype=np.float32) for x in f["frames"]]
    far = max(float(np.abs(x - soft[0]).mean()) for x in soft)
    if far == 0:
        return []
    steps = [float(np.abs(soft[n] - soft[(n + 1) % len(soft)]).mean()) for n in range(len(soft))]
    moving = [x for x in steps if x > 0.02 * far]
    out = []
    if max(steps) / far > 0.7:
        out.append(f"C1 snap back: one step is {max(steps) / far:.2f} of the farthest distance from rest")
    if len(moving) >= 4 and max(moving) / min(moving) < 1.3:
        out.append(f"C3 constant speed: biggest and smallest step differ only {max(moving) / min(moving):.2f} times")
    return out
