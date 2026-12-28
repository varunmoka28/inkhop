"""Two friends raise their open hands and high-five. The drawing and the movement are both in this file."""
import math
import xml.etree.ElementTree as E

from _kit import save

E.register_namespace('', 'http://www.w3.org/2000/svg')
SHELL = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><g stroke-linecap="round" stroke-linejoin="round"><rect width="100" height="100" fill="#d8e8ff" /><g /></g></svg>'
HEADS = ['<path d="M19 48 C10 39 17 25 29 27 C42 29 42 50 29 52Q23 53 19 48Z" fill="#fffaf0" stroke="#28222b" stroke-width="4" /><path d="M15 42Q10 35 16 30Q16 22 24 24Q31 19 36 27Q39 34 28 34Q25 43 15 42" fill="#28222b" stroke="#28222b" stroke-width="2" /><circle cx="33" cy="40" r="1.7" fill="#28222b" />',
         '<circle cx="80" cy="29" r="6.8" fill="#28222b" /><path d="M64 46 C59 35 67 24 78 28 C90 33 84 53 72 52 Q66 52 64 46Z" fill="#fffaf0" stroke="#28222b" stroke-width="4" /><path d="M64 32Q74 18 85 34L84 44Q74 44 72 33Z" fill="#28222b" stroke="#28222b" stroke-width="2" /><circle cx="68" cy="40" r="1.7" fill="#28222b" />']


def frame(i):
    def key(*pts):
        for (a, x), (b, y) in zip(pts, pts[1:]):
            if a <= i <= b:
                return x + (y - x) * (.5 - .5 * math.cos(math.pi * (i - a) / (b - a)))
        return pts[-1][1]

    pull = key((0, 0), (7, 1), (9, 1), (13, 0))
    hit = key((0, 0), (9, 0), (13, 1), (15, 1), (19, -.12), (23, 0))
    pop = key((0, 0), (12, 0), (13, 1), (15, 1), (19, 0))
    root = E.fromstring(SHELL)
    g = root[0][1]

    def path(group, d, fill='none', w=3.2, stroke='#28222b'):
        E.SubElement(group, 'path', {'d': d, 'fill': fill, 'stroke': stroke, 'stroke-width': str(w)})

    for side in range(2):
        b = E.SubElement(g, 'g', transform='translate(100 0) scale(-1 1)' if side else '')
        color = ['#508cfb', '#fffaf0'][side]
        path(b, 'M16 77Q13 53 24 52Q34 50 35 65L36 82Q25 84 16 77Z', color, 3.8)
        path(b, 'M20 68l2-5m-1 10 4-7', w=2.2, stroke=['#fffaf0', '#508cfb'][side])
        head = E.SubElement(g, 'g', transform=['translate(4 10) scale(.735 .86)', 'translate(22 10) scale(.735 .86)'][side])
        head.extend(E.fromstring(f'<g xmlns="http://www.w3.org/2000/svg">{HEADS[side]}</g>'))
        x = 42.5 - 2 * pull + 2.5 * hit
        y = 47 + 10 * pull - 7 * hit + side * 2 * pull
        path(b, f'M26 57 Q{x-5} {59+5*pull} {x-4} {y} L{x+4} {y+1} Q{x+4} {69+5*pull} 30 67', color, 3.5)
        palm = E.SubElement(b, 'g', transform=f'translate({x} {y})')
        path(palm, 'M-3.5 1Q-6 -3 -6 -7Q-6 -10 -3 -8L-3 -14Q-2 -17 0 -15L1 -17Q4 -19 4.5 -15L5 -6Q5 -1 3 2Z', '#fffaf0', 2.45)
        path(palm, 'M-3 -8q3 1 3 4M.6 -15v5', w=1.35)
    if pop:
        s = E.SubElement(g, 'g', opacity=str(pop))
        path(s, 'M39 21l-6-5M50 18v-3M61 21l6-5', w=3.8, stroke='#2766dc')
    return E.tostring(root)


def build(target):
    save(target, [(frame(i), 40 if i else 10600) for i in range(24)])
