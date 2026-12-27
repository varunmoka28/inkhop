"""Reads a recipe (data, never code) and refuses anything it does not know."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .pose import state
from .safety import MAX_BYTES, MAX_NUMBER, Refused, safe_drawing
from .svg import leaves

FIELDS = {"version", "name", "gesture", "drawing", "size", "loop", "frame_ms", "frames", "rest_ms", "holds", "tracks"}
CURVES = {"x", "y", "rotate", "scale", "opacity", "draw", "path"}
TRACK_FIELDS = CURVES | {"parts", "pivot", "accent", "show"}


def need(ok, message):
    if not ok:
        raise Refused(message)


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -MAX_NUMBER <= v <= MAX_NUMBER


def whole(v, low, high):
    return type(v) is int and low <= v <= high


def pair(v, test):
    return isinstance(v, list) and len(v) == 2 and test(v[0]) and test(v[1])


def skeleton(d):
    return re.sub(r"[-+]?(?:\d*\.\d+|\d+)", "#", d).replace(" ", "").replace(",", "")


def curve(name, keys, frames):
    need(isinstance(keys, list) and len(keys) >= 2 and all(isinstance(k, list) and len(k) == 2 for k in keys),
         f"track {name}: needs [[frame, value], ...]")
    at = [k[0] for k in keys]
    need(all(whole(a, 0, frames) for a in at) and at == sorted(set(at)) and at[0] == 0 and at[-1] == frames,
         f"track {name}: frames must rise from 0 to {frames}")
    values = [k[1] for k in keys]
    if name == "path":
        need(all(isinstance(v, str) for v in values) and len({skeleton(v) for v in values}) == 1,
             "track path: every shape needs the same commands")
    else:
        need(all(number(v) for v in values), f"track {name}: values must be numbers")
        if name in ("opacity", "draw"):
            need(all(0 <= v <= 1 for v in values), f"track {name}: values must be 0 to 1")
    need(values[0] == values[-1], f"track {name}: must end where it starts")


def load(path):
    """Return (recipe, drawing text)."""
    path = Path(path)
    try:
        raw = path.read_bytes()
        need(len(raw) <= MAX_BYTES, "recipe is too large")
        r = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise Refused(f"recipe cannot be read: {type(error).__name__}")
    need(isinstance(r, dict), "recipe must be an object")
    need(not set(r) - FIELDS, "unknown field: " + ", ".join(sorted(set(r) - FIELDS)))
    missing = {"version", "name", "drawing", "frames", "rest_ms", "tracks"} - set(r)
    need(not missing, "missing field: " + ", ".join(sorted(missing)))
    r = {"size": 192, "loop": "rest", "frame_ms": 40, "holds": [], "gesture": "", **r}
    need(r["version"] == 1, "only version 1 is known")
    need(isinstance(r["name"], str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", r["name"]),
         "name: small letters, digits and hyphens only")
    need(isinstance(r["gesture"], str), "gesture must be text")
    need(r["loop"] == "rest", "only rest loops are accepted")
    need(r["size"] in (192, 272), "size must be 192 or 272")
    need(whole(r["frame_ms"], 20, 200), "frame_ms must be 20 to 200")
    need(whole(r["frames"], 2, 200), "frames must be 2 to 200")
    need(whole(r["rest_ms"], 100, 60000), "rest_ms must be 100 to 60000")

    need(isinstance(r["drawing"], str), "drawing must be a file name")
    folder = path.parent.resolve()
    source = (folder / r["drawing"]).resolve()
    need(source.is_relative_to(folder), "drawing must be in the recipe's folder")
    try:
        need(source.stat().st_size <= MAX_BYTES, "drawing is too large")
        drawing = safe_drawing(source.read_bytes())
    except OSError:
        raise Refused("drawing cannot be read")
    root = ET.fromstring(drawing)
    ids = [e.get("id") for e in root.iter() if e.get("id")]
    need(len(ids) == len(set(ids)), "drawing has the same id twice")
    by_id = {e.get("id"): e for e in root.iter() if e.get("id")}
    try:
        leaves(root)
    except (ValueError, IndexError):
        raise Refused("drawing has a transform that cannot be read")

    need(isinstance(r["tracks"], list) and 1 <= len(r["tracks"]) <= 50, "tracks: 1 to 50")
    for t in r["tracks"]:
        need(isinstance(t, dict), "each track must be an object")
        need(not set(t) - TRACK_FIELDS, "unknown track field: " + ", ".join(sorted(set(t) - TRACK_FIELDS)))
        parts = t.get("parts")
        need(isinstance(parts, list) and parts and all(isinstance(p, str) for p in parts), "track needs parts")
        need(all(p in by_id for p in parts), "track names a part that is not in the drawing")
        need(pair(t.get("pivot", [50, 50]), number), "pivot must be [x, y]")
        need(isinstance(t.get("accent", False), bool), "accent must be true or false")
        need(set(t) & (CURVES | {"show"}), "track does nothing")
        for name in CURVES & set(t):
            curve(name, t[name], r["frames"])
        if "path" in t:
            need(all(by_id[p].tag.endswith("}path") for p in parts), "track path: parts must be paths")
        if "show" in t:
            need(pair(t["show"], lambda v: whole(v, 1, r["frames"] - 1)) and t["show"][0] <= t["show"][1],
                 "show: [from, to] inside the gesture, so the loop ends where it starts")

    need(isinstance(r["holds"], list), "holds must be a list")
    for h in r["holds"]:
        need(pair(h, lambda v: whole(v, 0, r["frames"])) and h[0] < h[1], "hold: [from, to] frame numbers")
        need(all(state(r, n) == state(r, h[0]) for n in range(h[0], h[1] + 1)),
             f"hold {h} is declared while something moves")
    return r, drawing
