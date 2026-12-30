"""Build the standalone InkHop card pack. Run from the repository root."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

from draw import CAST, ACTIONS
from motion import scene
from inkhop.extras import GIF_SIDE, STILL_SIDE
from inkhop.render import render

STEPS = 24
TIMES = [50] * STEPS + [9300]
WEBP_SIDE = 192


def build(job):
    root, who, action = job
    base = root / who / action
    base.parent.mkdir(parents=True, exist_ok=True)
    svgs = [scene(who, action, i / STEPS) for i in range(STEPS + 1)]
    frames = [render(svg, WEBP_SIDE).convert('RGB') for svg in svgs]
    frames[0].save(base.with_suffix('.webp'), save_all=True, append_images=frames[1:],
                   lossless=True, method=2, duration=TIMES, loop=0)
    render(svgs[0], STILL_SIDE).save(base.with_suffix('.png'))
    # A single palette keeps the outlines stable between GIF frames.
    strip = Image.new('RGB', (GIF_SIDE, GIF_SIDE * len(frames)))
    for i, frame in enumerate(frames):
        strip.paste(frame.resize((GIF_SIDE, GIF_SIDE), Image.Resampling.LANCZOS), (0, i * GIF_SIDE))
    strip = strip.quantize(128, dither=Image.Dither.NONE)
    frames = [strip.crop((0, y, GIF_SIDE, y + GIF_SIDE)) for y in range(0, strip.height, GIF_SIDE)]
    frames[0].save(base.with_suffix('.gif'), save_all=True, append_images=frames[1:],
                   duration=TIMES, loop=0, disposal=1)
    return dict(sender=who, character=CAST[who][1], action=action,
                **{ext: f'{who}/{action}.{ext}' for ext in ('webp', 'gif', 'png')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--pilot', action='store_true', help='Only three senders and four actions')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    senders = ('claude', 'codex', 'dot') if args.pilot else CAST
    actions = ('approval', 'question', 'review', 'completed') if args.pilot else ACTIONS
    jobs = [(args.output, who, action) for who in senders for action in actions]
    with ProcessPoolExecutor(max_workers=2) as pool:
        items = list(pool.map(build, jobs))
    manifest = dict(version=1, duration_ms=sum(TIMES), still='png',
                    pixels=dict(webp=WEBP_SIDE, gif=GIF_SIDE, png=STILL_SIDE), items=items)
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'Built {len(items)} animations with GIF, WebP and PNG versions.')


if __name__ == '__main__':
    main()
