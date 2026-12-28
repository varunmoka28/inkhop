"""Refuses drawings that could run code, reach outside or are too big."""
import re
import xml.etree.ElementTree as ET

from .svg import SVG

MAX_BYTES = 100_000
MAX_DEPTH = 32          # groups inside groups
MAX_SHAPES = 2000       # elements after every <use> and clip path copy is written out
MAX_CLIPS = 32          # clip paths applied, copies counted; each one costs a whole extra picture
MAX_NUMBER = 100_000    # the canvas is 100 wide
NUMBERS = ("d", "points", "x", "y", "cx", "cy", "r", "rx", "ry", "width", "height", "x1", "y1", "x2", "y2",
           "transform", "stroke-width", "stroke-dasharray", "stroke-dashoffset", "pathLength", "style")
ALLOWED = {"svg", "g", "defs", "title", "desc", "clipPath", "path", "rect", "circle", "ellipse", "line", "polyline",
           "polygon", "use", "linearGradient", "radialGradient", "stop", "filter", "feGaussianBlur"}


# The only url() a drawing may use. Anything fancier could be followed by the renderer and missed by
# the copy count in size().
PLAIN_URL = r"""url\s*\(\s*(['"]?)\s*#[\w.:-]+\s*\1\s*\)"""


class Refused(ValueError):
    pass


def size(root):
    """Refuse too deep, self-copying or exploding drawings. Walks without recursion.

    A reference to a clip path counts as a copy of it, like <use>, however it is spelled.
    """
    by_id = {e.get("id"): e for e in root.iter() if e.get("id")}
    stack, count, clips = [(root, 1, ())], 0, 0
    while stack:
        el, depth, copied = stack.pop()
        count += 1
        if depth > MAX_DEPTH:
            raise Refused(f"drawing is nested too deeply (more than {MAX_DEPTH} levels)")
        if count > MAX_SHAPES:
            raise Refused(f"drawing grows too large (more than {MAX_SHAPES} elements with its copies)")
        stack.extend((child, depth + 1, copied) for child in el)
        href = next((v for k, v in el.attrib.items() if k.rsplit("}", 1)[-1] == "href"), "")
        if el.tag.endswith("}use") and href[1:] in by_id:
            if href[1:] in copied or by_id[href[1:]] is el:
                raise Refused("drawing copies itself with <use>")
            stack.append((by_id[href[1:]], depth + 1, (*copied, href[1:])))
        for value in el.attrib.values():
            for name in re.findall(r"url\s*\(\s*['\"]?\s*#([^'\")]*)", value, re.I):
                target = by_id.get(name.strip())
                if target is None or not target.tag.endswith("}clipPath"):
                    continue
                clips += 1
                if name.strip() in copied or target is el:
                    raise Refused("drawing has a clip path that refers to itself")
                if clips > MAX_CLIPS:
                    raise Refused(f"drawing uses too many clip paths (more than {MAX_CLIPS} with their copies)")
                stack.append((target, depth + 1, (*copied, name.strip())))


def numbers(el):
    for key, value in el.attrib.items():
        if key not in NUMBERS:
            continue
        found = re.findall(r"(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", value)
        if any(float(x) > MAX_NUMBER for x in found):
            raise Refused(f"drawing has a number that is far too large in {key}")
        dashes = value if key == "stroke-dasharray" else " ".join(re.findall(r"stroke-dasharray\s*:([^;]*)", value))
        if any(0 < float(x) < 0.1 for x in re.findall(r"(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", dashes)):
            raise Refused("drawing has dashes too small to draw")
        if key == "pathLength" and any(float(x) < 1 for x in found):
            raise Refused("drawing has a pathLength below 1")


def safe_drawing(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise Refused(f"drawing is too large ({len(data)} bytes, at most {MAX_BYTES})")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused("drawing is not UTF-8 text")
    if re.search(r"<!DOCTYPE|<!ENTITY|<\?xml-stylesheet", text, re.I):
        raise Refused("drawing has a document type, entity or outside style sheet link")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise Refused(f"drawing is not valid SVG: {error}")
    if root.tag != f"{{{SVG}}}svg" or root.get("viewBox") != "0 0 100 100":
        raise Refused('drawing must be an SVG with viewBox="0 0 100 100"')
    size(root)
    for el in root.iter():
        if el is not root and el.tag == root.tag:
            raise Refused("drawing has a drawing inside the drawing (nested <svg>)")
        numbers(el)
        namespace, _, name = el.tag[1:].rpartition("}")
        if namespace != SVG or name not in ALLOWED:
            raise Refused(f"drawing has an element that is not allowed: {name}")
        for key, value in el.attrib.items():
            short = key.rsplit("}", 1)[-1].lower()
            if short == "id" and key != "id":   # the renderer follows it, the size check does not
                raise Refused("drawing has a prefixed id (such as xml:id); use a plain id")
            if short.startswith("on") or short == "base":
                raise Refused(f"drawing has an attribute that is not allowed: {short}")
            if short == "href" and not value.startswith("#"):
                raise Refused("drawing has an outside link")
            if re.search(r"url\s*\(\s*['\"]?(?!['\"]?#)", value, re.I) or "@" in value or "\\" in value:
                raise Refused("drawing has an outside link")
            if len(re.findall(r"url\s*\(", value, re.I)) != len(re.findall(PLAIN_URL, value, re.I)):
                raise Refused("drawing has a link that is not a plain #id")
    return text
