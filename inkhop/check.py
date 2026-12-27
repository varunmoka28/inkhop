"""Marks A1 to A9 on a finished file, with the recipe and drawing when given."""
import xml.etree.ElementTree as ET

import numpy as np

from . import marks
from .pose import pose
from .render import render
from .still import a9_main
from .svg import SVG, tag
from .travel import travel_at_46


def differs(f, recipe, posed):
    """Where the file first shows something else than the recipe, at any moment in time, or None.

    Both are read as timelines, so a file that stores identical neighbours as one longer picture is fine.
    """
    if f["profile"]:
        return "file carries a colour profile or camera data that can change the colours"
    if min(f["durations"]) < 20:
        return "a stored picture is shorter than 20 ms; browsers would stretch it"
    frames = [np.asarray(render(svg, recipe["size"])) for svg in posed]
    wanted = [recipe["rest_ms"]] + [recipe["frame_ms"]] * recipe["frames"]
    a = b = at = 0
    left_a, left_b = f["durations"][0], wanted[0]
    while a < len(f["frames"]) and b < len(frames):
        if not np.array_equal(f["frames"][a], frames[b]):
            return f"picture at {at} ms differs from the recipe (frame {b})"
        step = min(left_a, left_b)
        at, left_a, left_b = at + step, left_a - step, left_b - step
        if not left_a:
            a += 1
            left_a = f["durations"][a] if a < len(f["frames"]) else 0
        if not left_b:
            b += 1
            left_b = wanted[b] if b < len(frames) else 0
    if a < len(f["frames"]) or b < len(frames):
        total = sum(f["durations"])
        return f"file lasts {total} ms, the recipe {sum(wanted)} ms"
    return None


def a4(f, recipe, posed):
    """The file shows the recipe at every moment, and every part with an id can be seen at rest."""
    wrong = differs(f, recipe, posed)
    if wrong:
        return False, wrong
    rest = posed[0]
    picture = render(rest, recipe["size"])
    accents = {p for t in recipe["tracks"] if t.get("accent") for p in t["parts"]}

    def names(el, skip=False):
        skip = skip or tag(el) in ("defs", "clipPath") or el.get("id") in accents or el.get("display") == "none"
        if not skip and el.get("id"):
            yield el.get("id")
        for child in el:
            yield from names(child, skip)

    missing = []
    for name in names(ET.fromstring(rest)):
        root = ET.fromstring(rest)
        for parent in root.iter():
            for child in list(parent):
                if child.get("id") == name:
                    parent.remove(child)
        if np.array_equal(np.asarray(render(ET.tostring(root, encoding="unicode"), recipe["size"])),
                          np.asarray(picture)):
            missing.append(name)
    if missing:
        return False, "part not visible at rest: " + ", ".join(missing)
    return True, "file matches the recipe at every moment, all parts present"


def check(path, recipe=None, drawing=None):
    """Return ({mark: (status, detail)}, warnings); status is PASS, FAIL or NOT CHECKED."""
    f = marks.read(path)

    def word(result):
        return ("PASS" if result[0] else "FAIL", result[1])

    ok, detail = marks.a1(f)
    if recipe and f["size"] != (recipe["size"], recipe["size"]):
        ok, detail = False, f"{detail}; recipe asks {recipe['size']} px"
    out = {"A1": word((ok, detail)), "A2": word(marks.a2(f)), "A3": word(marks.a3(f))}
    share = marks.a6_share(f)
    missing = ("NOT CHECKED", "needs the recipe")
    if recipe:
        sized = f["frames"][0].shape[:2] == (recipe["size"], recipe["size"])
        posed = [pose(drawing, recipe, n) for n in range(recipe["frames"] + 1)]
        out["A4"] = word(a4(f, recipe, posed) if sized else (False, "wrong size"))
        far = marks.a6_travel(travel_at_46(posed[0], posed))
        out["A5"] = word(marks.a5(f))
        out["A6"] = word((share[0] and far[0], f"{share[1]}; {far[1]}"))
        out["A7"] = word(marks.a7(f))
        out["A8"] = word(marks.a8(posed[0], posed))
        lead = max(0, f["durations"][0] - recipe["rest_ms"]) // recipe["frame_ms"]
        whole = marks.a9(f, recipe["holds"], recipe["frame_ms"], lead)
        part = a9_main(recipe, drawing, posed)
        out["A9"] = word((whole[0] and part[0], "; ".join(x[1] for x in (whole, part) if not x[0]) or whole[1]))
    else:
        out["A4"] = missing
        out["A5"] = word(marks.a5(f))
        out["A6"] = ("NOT CHECKED" if share[0] else "FAIL", f"{share[1]}; distance moved needs the recipe")
        out["A7"] = word(marks.a7(f))
        out["A8"] = missing
        out["A9"] = missing
    return out, marks.warnings(f)
