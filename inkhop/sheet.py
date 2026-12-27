"""Every stored picture at 46 px in a circle, with its start time."""
from PIL import Image, ImageDraw

from . import marks


def sheet(f, path):
    frames, per_row = f["frames"], 10
    out = Image.new("RGB", (per_row * 70, ((len(frames) - 1) // per_row + 1) * 76), "white")
    draw = ImageDraw.Draw(out)
    mask = Image.new("L", (46, 46))
    ImageDraw.Draw(mask).ellipse((0, 0, 45, 45), fill=255)
    at = 0
    for n, frame in enumerate(frames):
        x, y = n % per_row * 70, n // per_row * 76
        out.paste(Image.fromarray(marks.small(frame)).convert("RGB"), (x + 12, y + 6), mask)
        draw.text((x + 6, y + 56), f"{at} ms", fill="black")
        at += f["durations"][n]
    out.save(path)
