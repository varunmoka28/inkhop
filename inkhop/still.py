"""A9, second half: the main moving part must not stand still, whatever else flickers.

What is main is judged from the drawn pictures, never from labels. A moving part is main when it is
seen at a tenth or more of the size of the largest mover, and it either travels the A6 distance or
changes at least half as many pixels as the part that changes most. A part that only shakes back and
forth counts only if nothing changes more than it does. Each part is measured by its own
tracks only (a part riding in a group does not borrow the group's movement), and only at moments
where it can be seen. Fading and blinking are not movement.
"""
import xml.etree.ElementTree as ET
import zlib

import numpy as np

from .marks import LIMITS, diff
from .pose import pose
from .render import render
from .travel import apart, edge


def without(svg, drop, keep=()):
    """The picture without the parts in drop (a part that holds a kept part stays)."""
    root = ET.fromstring(svg)
    for parent in list(root.iter()):
        for child in list(parent):
            if child.get("id") in drop and not any(e.get("id") in keep for e in child.iter()):
                parent.remove(child)
    return np.asarray(render(ET.tostring(root, encoding="unicode"), 192))


def moved(a, b):
    return bool((diff(a, b) > 8).any())     # low, so that the slow turn of a pale part counts


def gesture(posed):
    """(first, last) frame of the recipe's timeline whose picture differs from rest, or (1, 0) if none.

    Frames at rest before the first one are a delayed start, not a freeze.
    """
    rest = without(posed[0], set())
    seen = [n for n in range(1, len(posed)) if not np.array_equal(without(posed[n], set()), rest)]
    return (seen[0], seen[-1]) if seen else (1, 0)


def shaky(masks, live):
    """True when the drawn part keeps turning back: its middle reverses direction again and again."""
    middles = [np.argwhere(masks[n]).mean(axis=0) for n in live]
    steps = [s for s in np.diff(middles, axis=0) * 46 / masks[0].shape[0] if np.hypot(*s) >= 0.3]
    return sum(float(a @ b) < 0 for a, b in zip(steps, steps[1:])) >= LIMITS["a9_reversals"]


def a9_main(recipe, drawing, real):
    """(ok, detail) by the recipe's frame numbers, the same hold rule as marks.a9.

    real is every frame as the recipe draws it; it says where the gesture starts and ends.
    """
    frames = range(recipe["frames"] + 1)
    root = ET.fromstring(drawing)
    by_id = {e.get("id"): e for e in root.iter() if e.get("id")}
    tracked = {p for t in recipe["tracks"] for p in t["parts"]}
    inside = {p: {e.get("id") for e in by_id[p].iter()} & tracked for p in tracked}
    measured = {}
    for part in sorted(tracked):
        holders = {p for p in tracked if part in inside[p]}
        drop = tracked - holders - inside[part]     # everything that is not this part's family
        firm = {**recipe, "tracks": [{k: v for k, v in t.items() if k not in ("opacity", "show")}
                                     for t in recipe["tracks"] if part in t["parts"]]}
        posed = [pose(drawing, firm, n) for n in frames]
        alone = [without(svg, drop, {part}) for svg in posed]
        back = without(posed[0], drop | {part})
        ink = LIMITS["a9_seen"]     # lower than a5_ink, so that a pale part is still a part
        masks = [diff(x, back) > ink for x in alone]
        if any("opacity" in t or "show" in t for t in recipe["tracks"] if holders & set(t["parts"])):
            seen = [bool((diff(without(svg, drop, {part}), without(svg, drop | {part}))
                          > ink).any()) for svg in real]
        else:
            seen = [bool(m.any()) for m in masks]
        live = [n for n in frames if seen[n] and masks[n].any()]
        if not any(moved(alone[n], alone[0]) for n in live):
            continue
        rest = edge(masks[0])
        travel = max((apart(rest, edge(masks[n])) * 46 / masks[n].shape[0] for n in live if len(rest)), default=0.0)
        change = max(int((diff(alone[n], alone[0]) > ink).sum()) for n in live)
        area = max(int(masks[n].sum()) for n in live)
        packed = [zlib.compress(x.tobytes(), 1) for x in alone]     # all frames of all parts are too big
        measured[part] = (area, travel, change, shaky(masks, live), (packed, alone[0].shape), seen)
    if not measured:
        return True, ""
    largest = max(m[0] for m in measured.values())
    most = max(m[2] for m in measured.values())
    main = [(frames_of, seen) for area, travel, change, shakes, frames_of, seen in measured.values()
            if area >= 0.1 * largest
            and (change >= most
                 or not shakes and (travel >= LIMITS["a6_travel"] or change >= LIMITS["a9_main"] * most))]
    if not main:
        main = [(m[4], m[5]) for m in measured.values()]

    def picture(frames_of, n):
        packed, shape = frames_of
        return np.frombuffer(zlib.decompress(packed[n]), np.uint8).reshape(shape)
    first, last = gesture(real)
    end = min(last + 1, recipe["frames"] + 1)
    stalls = []
    for n in range(first + 1, end + 1):
        if n < end and not any(seen[n] and moved(picture(p, n), picture(p, first)) for p, seen in main):
            continue
        stop = n - 1
        d = (stop - first + 1) * recipe["frame_ms"]
        if d > LIMITS["a9_hold"] and not any(a <= first and stop <= b for a, b in recipe["holds"]):
            stalls.append(f"main part stands still in frames {first}-{stop} ({d} ms)")
        first = n
    return not stalls, "; ".join(stalls)
