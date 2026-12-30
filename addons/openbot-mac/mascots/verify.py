"""Check a full export, including every stored frame of both animated formats."""
import json
import sys
from pathlib import Path

from PIL import Image

from draw import ACTIONS, CAST
from motion import scene
from inkhop import marks
from inkhop.extras import check_gif, STILL_SIDE


def inspect(base):
    faults = check_gif(base.with_suffix('.gif'))
    webp = marks.read(base.with_suffix('.webp'))
    for check in (marks.a1, marks.a2, marks.a3, marks.a5, marks.a7):
        passed, reason = check(webp)
        if not passed:
            faults.append(reason)
    gif = marks.read(base.with_suffix('.gif'))
    for animation in (webp, gif):
        if not marks.a6_share(animation)[0]:
            faults.append(f"{animation['format']} has no clear gesture")
        if sum(animation['durations']) != 10500 or min(animation['durations']) < 20:
            faults.append(f"Unexpected {animation['format']} playback timing")
    with Image.open(base.with_suffix('.png')) as still:
        still.load()
        if still.format != 'PNG' or still.size != (STILL_SIDE, STILL_SIDE) or still.n_frames != 1:
            faults.append('Wrong still format or size')
    return faults


def verify(root):
    data = json.loads((root / 'manifest.json').read_text())
    if (data['version'] != 1 or data['duration_ms'] != 10500 or data['still'] != 'png'
            or data['pixels'] != dict(webp=192, gif=128, png=512)):
        raise ValueError('Manifest does not describe the card formats')
    expected = {(name, action) for name in CAST for action in ACTIONS}
    if len(expected) != 384 or len(data['items']) != len(expected):
        raise ValueError('Expected 16 characters, 24 actions and 384 entries')
    errors = []
    for row in data['items']:
        who, action = row['sender'], row['action']
        if (who, action) not in expected:
            raise ValueError(f'Unknown or duplicate pair: {who}/{action}')
        if row['character'] != CAST[who][1]:
            raise ValueError(f'Wrong character for {who}')
        expected.remove((who, action))
        if any(row[ext] != f'{who}/{action}.{ext}' for ext in ('webp', 'gif', 'png')):
            raise ValueError(f'Unexpected filename for {who}/{action}')
        if scene(who, action, 0) != scene(who, action, 1):
            errors.append(f'{who}/{action}: loop is open')
        for fault in inspect(root / who / action):
            errors.append(f'{who}/{action}: {fault}')
    if errors:
        raise ValueError('\n'.join(errors))
    print('PASS: 384 unique pairs, 384 animated WebPs, 384 GIFs, 384 PNG stills.')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
