"""Make the always-moving gallery GIFs from the original sample GIFs.

Run from the repository root (needs Pillow and numpy, both inkhop dependencies):
    python samples/gallery/make_gallery.py

An original is: a long rest picture, the gesture, then the rest pose again.
The gallery copy keeps every picture in the same order, so it opens and closes
on the same pose. Each of those two endpoints lasts 20 ms (40 ms together across
the wrap) and every picture between them has one short delay, so nothing pauses.
"""
from pathlib import Path

import numpy as np
from PIL import Image

END_DELAY = 20      # milliseconds, for the first and for the last picture
# milliseconds for each picture in between, so that one loop lasts about a second
DELAYS = {"paper-plane": 30, "headset-cube": 30, "round-face": 30, "pencil": 30, "clapper": 40}


def make(name, delay, gallery):
    with Image.open(gallery.parent / name / "out" / f"{name}.gif") as source:
        pictures = []
        for number in range(source.n_frames):
            source.seek(number)
            pictures.append(np.array(source.convert("RGB")))
    if not np.array_equal(pictures[0], pictures[-1]):
        raise SystemExit(f"{name}: first and last picture differ")
    # one shared palette of the original colours, so no pixel changes
    colours, index = np.unique(np.concatenate(pictures).reshape(-1, 3), axis=0, return_inverse=True)
    if len(colours) > 256:
        raise SystemExit(f"{name}: more than 256 colours")
    frames = []
    for part in index.reshape(len(pictures), *pictures[0].shape[:2]):
        frame = Image.fromarray(part.astype(np.uint8))
        frame.putpalette(colours.tobytes())
        frames.append(frame)
    durations = [END_DELAY] + [delay] * (len(frames) - 2) + [END_DELAY]
    frames[0].save(gallery / f"{name}.gif", "GIF", save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, disposal=1)


if __name__ == "__main__":
    for name, delay in DELAYS.items():
        make(name, delay, Path(__file__).resolve().parent)
