"""A6, second half: how far the moving part travels, in pixels at 46 px.

Taken from the drawing and the posed drawings (drawing plus recipe), not from the file.
Moves, turns and size changes: the farthest point of a shape. Shape changes: how far
the new outline is from the old one (Hausdorff distance). Fading and appearing is not movement.

Only movement that can be seen counts. For each moved shape the finished picture is compared
with the same picture where that shape, and all that moved the same way, are back at their rest place. If the two visible areas
are less than the A6 mark apart, that smaller visible distance is the result.
A turn is the exception: it keeps its farthest-point distance when the turned shapes look
different from the same shapes only shifted, under the same cover (a cog does, a plain disc does not).
"""
import copy
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from .marks import LIMITS
from .render import render
from .svg import alone, leaves, matrix

GEOMETRY = ("d", "points", "x", "y", "cx", "cy", "r", "rx", "ry", "width", "height", "x1", "y1", "x2", "y2")
DASH = ("stroke-dasharray", "stroke-opacity", "pathLength")
SIDE = 460   # ten picture pixels for each pixel at 46


def edge(mask):
    inner = mask & np.roll(mask, 1, 0) & np.roll(mask, -1, 0) & np.roll(mask, 1, 1) & np.roll(mask, -1, 1)
    y, x = np.nonzero(mask & ~inner)
    return np.c_[x + 0.5, y + 0.5]


def apart(a, b):
    """Hausdorff distance of two point sets."""
    a, b = a[:: max(1, len(a) // 1500)], b[:: max(1, len(b) // 1500)]
    d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
    return float(max(d.min(axis=1).max(), d.min(axis=0).max()))


def shown(with_shape, without):
    """Where one shape changes the finished picture."""
    r, g, b, a = ImageChops.difference(with_shape, without).split()
    most = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(b, a))
    return np.asarray(most.filter(ImageFilter.BoxBlur(5))) > LIMITS["a6_diff"]


def at(root, path):
    """(element, its parent, the parent's cumulative transform) for a position in the tree."""
    parent, el, m = None, root, np.eye(3)
    for n in path:
        if parent is not None:
            m = m @ matrix(el.get("transform"))
        parent, el = el, el[n]
    return el, parent, m


def together(rest, posed, key):
    """The shape and every shape that moved in exactly the same way (two halves, two identical layers)."""
    def moved(k):
        (_, m, attrs), (_, m2, attrs2) = rest[k], posed[k]
        return not np.allclose(m, m2) or any(attrs.get(x) != attrs2.get(x) for x in GEOMETRY + DASH)

    def way(k):
        return posed[k][1] @ np.linalg.pinv(rest[k][1])

    return [k for k in rest if k == key or (k in posed and moved(k) and np.allclose(way(k), way(key), atol=1e-6))]


def place_at(el, m):
    el.set("transform", "matrix(%.10g %.10g %.10g %.10g %.10g %.10g)"
           % (m[0, 0], m[1, 0], m[0, 1], m[1, 1], m[0, 2], m[1, 2]))


def seen_apart(svg, key, rest, centre=None):
    """(apart, turned): how far apart, in pixels at 46, the moved shapes are seen now and seen at
    their rest places. For a turn (centre is given), turned is how far the picture now is from one
    where the shapes are shifted and resized the same way but not turned; else 0."""
    root = ET.fromstring(svg)
    group = together(rest, leaves(root), key)

    def picture(tree):
        return render(ET.tostring(tree, encoding="unicode"), SIDE)

    moved = picture(root)
    only = None
    if centre:
        c = centre(group)
        move = leaves(root)[key][1] @ np.linalg.pinv(rest[key][1])
        _, stretch, axes = np.linalg.svd(move[:2, :2])
        shift = np.eye(3)
        shift[:2, :2] = axes.T @ np.diag(stretch) @ axes     # the move without its rotation
        shift[:2, 2] = move[:2, :2] @ c + move[:2, 2] - shift[:2, :2] @ c
        only = copy.deepcopy(root)
        for k in group:
            el, _, m = at(only, k)
            if abs(np.linalg.det(m[:2, :2])) >= 1e-9:
                place_at(el, np.linalg.inv(m) @ shift @ rest[k][1])
    gone = copy.deepcopy(root)
    for k in group:
        el, _, _ = at(gone, k)
        el.set("display", "none")
        el.attrib.pop("style", None)
    without = picture(gone)
    for k in group:
        el, _, m = at(root, k)
        rest_el, rest_m, _ = rest[k]
        if abs(np.linalg.det(m[:2, :2])) < 1e-9:
            return 0.0, 0.0
        for name in GEOMETRY + DASH:
            el.attrib.pop(name, None)
            if rest_el.get(name) is not None:
                el.set(name, rest_el.get(name))
        place_at(el, np.linalg.inv(m) @ rest_m)
    a = edge(shown(picture(root), without))
    b = edge(shown(moved, without))
    if not len(a) or not len(b):
        return 0.0, 0.0
    turned = 0.0
    if only is not None:
        c = edge(shown(picture(only), without))
        turned = apart(c, b) * 46 / SIDE if len(c) else 0.0
    return apart(a, b) * 46 / SIDE, turned


def travel_at_46(rest_svg, posed_svgs):
    root = ET.fromstring(rest_svg)
    rest = leaves(root)
    cache = {}

    def outline(el, attrs):
        text = alone(root, el, attrs)
        if text not in cache:
            points = edge(np.asarray(render(text, 900))[:, :, 3] > 127) / 3 - 100
            cache[text] = points[:: max(1, len(points) // 600)]
        return cache[text]

    def place(points, m):
        return points @ m[:2, :2].T + m[:2, 2]

    moves = []   # (distance by geometry, frame, shape, is a turn)
    for n, svg in enumerate(posed_svgs):
        posed = leaves(ET.fromstring(svg))
        for key, (el, m, attrs) in rest.items():
            if key not in posed:
                continue
            el2, m2, attrs2 = posed[key]
            if any(attrs.get(k) != attrs2.get(k) for k in DASH):    # drawn on: only what is seen counts
                moves.append((float("inf"), n, key, False))
                continue
            reshaped = any(attrs.get(k) != attrs2.get(k) for k in GEOMETRY)
            if not reshaped and np.allclose(m, m2):
                continue
            a = outline(el, attrs)
            b = outline(el2, attrs2) if reshaped else a
            if not len(a) or not len(b):
                continue
            if reshaped:
                d = np.linalg.norm(place(a, m)[:, None] - place(b, m2)[None], axis=2)
                far = max(d.min(axis=1).max(), d.min(axis=0).max())
            else:
                far = np.linalg.norm(place(a, m) - place(a, m2), axis=1).max()
            turn = False
            if not reshaped and abs(np.linalg.det(m[:2, :2])) > 1e-9:
                change = m2 @ np.linalg.inv(m)
                turn = abs(np.arctan2(change[1, 0] - change[0, 1], change[0, 0] + change[1, 1])) > 1e-6
            moves.append((float(far) * 46 / 100, n, key, turn))

    def centre(group):
        """Middle of the shapes themselves at rest, cover or no cover."""
        return np.concatenate([place(outline(rest[k][0], rest[k][2]), rest[k][1]) for k in group]).mean(axis=0)

    best = 0.0
    for far, n, key, turn in sorted(moves, key=lambda x: -x[0]):
        if far <= best:
            break
        seen, turned = seen_apart(posed_svgs[n], key, rest, centre if turn else None)
        whole = far != float("inf") and (seen >= LIMITS["a6_travel"] or turn and turned >= LIMITS["a6_turn"])
        best = max(best, far if whole else min(far, seen))
    return float(best)


def travel_of_pictures(frames):
    """Distance seen in finished pictures, for a file that has no drawing: ink now against ink at rest."""
    def ink(frame):
        return edge((np.abs(frame[:, :, :3].astype(int) - frames[0][0, 0, :3].astype(int)).max(axis=2))
                    > LIMITS["a5_ink"])

    rest = ink(frames[0])
    far = 0.0
    for frame in frames[1:]:
        now = ink(frame)
        if len(rest) and len(now) and not np.array_equal(frame, frames[0]):
            far = max(far, apart(rest, now))
    return far * 46 / frames[0].shape[1]
