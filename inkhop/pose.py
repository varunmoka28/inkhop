"""Applies the recipe's tracks to the drawing for one frame.

A track is applied on top of the drawing's own transform. Order for a part: move, turn, size.
Tracks listed first are outermost. Motion eases in and out between keyframes (smoothstep).
"""
import re
import xml.etree.ElementTree as ET

from .svg import SHAPES, tag

NUMBER = r"[-+]?(?:\d*\.\d+|\d+)"


def value(keys, frame):
    for (a, x), (b, y) in zip(keys, keys[1:]):
        if a <= frame <= b:
            u = (frame - a) / (b - a)
            u = u * u * (3 - 2 * u)
            if isinstance(x, str):
                other = iter(re.findall(NUMBER, y))

                def move(m):
                    text = fmt(float(m[0]) + (float(next(other)) - float(m[0])) * u)
                    # In "10-5" or ".5.5" the sign or dot is also the separator. Keep the numbers apart.
                    glued = x[:m.start()].endswith(tuple("0123456789.")) and not text.startswith("-")
                    return " " + text if glued else text

                return re.sub(NUMBER, move, x)
            return x if x == y else x + (y - x) * u
    return keys[-1][1]


def fmt(v):
    return f"{round(v, 4):g}"


def state(recipe, frame):
    """Everything the tracks say at one frame; equal states mean nothing moves."""
    out = []
    for t in recipe["tracks"]:
        now = {k: value(t[k], frame) for k in ("x", "y", "rotate", "scale", "opacity", "draw", "path") if k in t}
        if "show" in t:
            now["show"] = t["show"][0] <= frame <= t["show"][1]
        out.append(now)
    return out


def pose(drawing, recipe, frame):
    root = ET.fromstring(drawing)
    by_id = {e.get("id"): e for e in root.iter() if e.get("id")}
    moves = {}
    for t, now in zip(recipe["tracks"], state(recipe, frame)):
        px, py = t.get("pivot", [50, 50])
        steps = []
        if "x" in now or "y" in now:
            steps.append(f"translate({fmt(now.get('x', 0))} {fmt(now.get('y', 0))})")
        if "rotate" in now:
            steps.append(f"rotate({fmt(now['rotate'])} {fmt(px)} {fmt(py)})")
        if "scale" in now:
            steps.append(f"translate({fmt(px)} {fmt(py)}) scale({fmt(now['scale'])}) translate({fmt(-px)} {fmt(-py)})")
        for name in t["parts"]:
            el = by_id[name]
            moves.setdefault(name, []).extend(steps)
            if "opacity" in now and now["opacity"] != 1:
                el.set("opacity", fmt(float(el.get("opacity", 1)) * now["opacity"]))
            if now.get("show") is False:
                el.set("display", "none")
            if "path" in now:
                el.set("d", now["path"])
            if "draw" in now and now["draw"] < 1:
                for shape in el.iter():
                    if tag(shape) in SHAPES:
                        shape.set("pathLength", "1")
                        shape.set("stroke-dasharray", f"{fmt(now['draw'])} 2")
                        if now["draw"] <= 0:
                            shape.set("stroke-opacity", "0")
    for name, steps in moves.items():
        if steps:
            own = by_id[name].get("transform", "")
            by_id[name].set("transform", " ".join([*steps, own]).strip())
    return ET.tostring(root, encoding="unicode")
