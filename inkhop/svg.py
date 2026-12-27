"""Small SVG helpers: parse, transforms, and the shapes inside a drawing."""
import copy
import math
import re
import xml.etree.ElementTree as ET

import numpy as np

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "use", "text", "image"}
HIDDEN = {"defs", "clipPath", "mask", "pattern", "marker", "symbol"}


def tag(el):
    return el.tag.rsplit("}", 1)[-1]


def matrix(text):
    """A transform attribute as a 3 x 3 matrix."""
    out = np.eye(3)
    rest = (text or "").strip()
    for name, args in re.findall(r"([a-zA-Z]+)\s*\(([^)]*)\)", rest):
        v = [float(x) for x in re.findall(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", args)]
        m = np.eye(3)
        if name == "translate":
            m[0, 2], m[1, 2] = v[0], v[1] if len(v) > 1 else 0
        elif name == "scale":
            m[0, 0], m[1, 1] = v[0], v[1] if len(v) > 1 else v[0]
        elif name == "rotate":
            c, s = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            m[:2, :2] = [[c, -s], [s, c]]
            if len(v) == 3:
                p = np.array(v[1:])
                m[:2, 2] = p - m[:2, :2] @ p
        elif name == "matrix":
            m[:2] = [[v[0], v[2], v[4]], [v[1], v[3], v[5]]]
        elif name in ("skewX", "skewY"):
            m[(0, 1) if name == "skewX" else (1, 0)] = math.tan(math.radians(v[0]))
        else:
            raise ValueError("unknown transform: " + name)
        out = out @ m
    return out


def leaves(root):
    """Visible shapes as {position in the tree: (element, matrix, inherited attributes)}."""
    found = {}

    def walk(el, path, m, attrs):
        if tag(el) in HIDDEN:
            return
        m = m @ matrix(el.get("transform"))
        own = {k: v for k, v in el.attrib.items() if k not in ("transform", "id", "class", "opacity", "clip-path")}
        if tag(el) in SHAPES:
            found[path] = (el, m, {**attrs, **own})
            return
        for n, child in enumerate(el):
            walk(child, path + (n,), m, attrs if el is root else {**attrs, **own})

    for n, child in enumerate(root):
        walk(child, (n,), np.eye(3), {})
    return found


def alone(root, el, attrs):
    """One shape by itself, without transforms, on a wide see-through canvas."""
    out = ET.Element(f"{{{SVG}}}svg", {"viewBox": "-100 -100 300 300"})
    for k in ("stroke-linecap", "stroke-linejoin"):
        if root.get(k):
            out.set(k, root.get(k))
    for d in root.iter():
        if tag(d) == "defs":
            out.append(copy.deepcopy(d))
    shape = copy.deepcopy(el)
    for k in ("transform", "opacity", "clip-path"):
        shape.attrib.pop(k, None)
    for k, v in attrs.items():
        shape.set(k, v)
    out.append(shape)
    return ET.tostring(out, encoding="unicode")
