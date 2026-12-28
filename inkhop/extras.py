"""The same icon as a GIF (for apps that take no WebP) and as one still PNG."""
import numpy as np
from PIL import Image

from . import marks
from .pose import pose
from .render import render

GIF_SIDE, GIF_BYTES, GIF_PICTURES, STILL_SIDE = 128, 128_000, 50, 512


def write_gif(recipe, drawing, target):
    raw = [render(pose(drawing, recipe, n), GIF_SIDE).convert("RGB") for n in range(recipe["frames"] + 1)]
    times = [recipe["rest_ms"]] + [recipe["frame_ms"]] * recipe["frames"]
    pictures, durations = [raw[0]], [times[0]]
    for picture, ms in zip(raw[1:], times[1:]):     # equal neighbours become one longer picture
        if picture.tobytes() == pictures[-1].tobytes():
            durations[-1] += ms
        else:
            pictures.append(picture)
            durations.append(ms)
    if pictures[-1].tobytes() != pictures[0].tobytes():
        pictures.append(pictures[0])
        durations.append(recipe["frame_ms"])
        durations[0] = max(100, durations[0] - recipe["frame_ms"])
    strip = Image.new("RGB", (GIF_SIDE, GIF_SIDE * len(pictures)))
    for n, p in enumerate(pictures):
        strip.paste(p, (0, n * GIF_SIDE))
    colours = strip.quantize(255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    flat = [p.quantize(palette=colours, dither=Image.Dither.NONE) for p in pictures]
    flat[0].save(target, "GIF", save_all=True, append_images=flat[1:], duration=durations, loop=0, disposal=1)


def write_still(recipe, drawing, target):
    render(pose(drawing, recipe, 0), STILL_SIDE).save(target)


def check_gif(path):
    """Return a list of faults; empty means the GIF is fine."""
    f = marks.read(path)
    faults = []
    if f["format"] != "GIF" or f["size"] != (GIF_SIDE, GIF_SIDE):
        faults.append(f"not a GIF of {GIF_SIDE} by {GIF_SIDE} px")
    if not 2 <= len(f["frames"]) <= GIF_PICTURES:
        faults.append(f"{len(f['frames'])} pictures, allowed 2 to {GIF_PICTURES}")
    if f["loop"] != 0:
        faults.append("does not loop for ever")
    if f["bytes"] > GIF_BYTES:
        faults.append(f"{f['bytes']} bytes, allowed {GIF_BYTES}")
    if not np.array_equal(f["frames"][0], f["frames"][-1]):
        faults.append("first and last picture differ")
    return faults
