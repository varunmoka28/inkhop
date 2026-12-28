"""The server care icon: server-care.svg and its motion. python3 -B server_care.py [DIR] (Linux librsvg, cairo, libwebp)."""
import math, sys, xml.etree.ElementTree as E
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'icons'))
from _kit import save

E.register_namespace('', 'http://www.w3.org/2000/svg')


def frame(i):
    root = E.parse(HERE / 'server-care.svg').getroot()
    if i == 0:
        return E.tostring(root)
    g = root[0][1]

    def key(*pts):                       # smooth steps through (frame, value) pairs
        for (a, x), (b, y) in zip(pts, pts[1:]):
            if a <= i <= b:
                return x + (y - x) * (.5 - .5 * math.cos(math.pi * (i - a) / (b - a)))
        return pts[-1][1]

    def move(e, t):
        e.set('transform', t + ' ' + e.get('transform', ''))

    def pivot(x, y, dx, dy, r, s=1):
        return f'translate({x+dx} {y+dy}) rotate({r}) scale({s}) translate({-x} {-y})'

    tilt = key((0, 0), (4, -.14), (10, 1), (15, 1), (21, -.055), (24, 0))
    for e in list(g)[:10]:
        move(e, pivot(50, 46, 3 * tilt, 3 * tilt, 19 * tilt, 1 - .065 * tilt))
    ear = key((0, 0), (5, 0), (12, 1), (16, 1), (24, 0))
    for e in list(g)[11:14]:
        move(e, pivot(71, 61, 6 * ear, -15 * ear, 0, 1 + .1 * ear))
    g[10].set('d', f'M15 43Q11 67 26 72Q33 74 39 71Q44 87 62 80Q{71+10*ear} 77 {71+6*ear} {66-15*ear}')
    return E.tostring(root)


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / 'entries'
    out.mkdir(parents=True, exist_ok=True)
    save(out / 'server-care.webp', [(frame(i), 40 if i else 14300) for i in range(25)])
    print('built 1')
