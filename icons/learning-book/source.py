"""A graduation cap hops above an open book."""
from _kit import save

ink = '#28222b'; ivory = '#fffaf0'; red = '#ff624a'; gold = '#ffc044'; blue = '#639aff'; mint = '#45d5ad'

def path(d, f='none', w=4, s=ink, extra=''):
    return f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="{w}" {extra}/>'
def dot(x, y, r, f=ink, w=0): return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" stroke="{ink}" stroke-width="{w}"/>'
def g(a, t): return f'<g transform="{t}">{a}</g>'
def shine(x, y, r): return g(path('M0 -9Q1 -1 8 0Q1 1 0 9Q-1 1 -8 0Q-1 -1 0 -9', gold, 2.4), f'translate({x} {y}) scale({r})') if r > .04 else ''
def line(d, w=4, c=ink): return path(d, 'none', w, c)
def smooth(t):
    t = min(1, max(0, t)); return t * t * (3 - 2 * t)
def act(i, a=2, b=11, c=17, d=26): return smooth((i - a) / (b - a)) * smooth((d - i) / (d - c))
def box(x, y, w, h, r, f, s=3.6):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" stroke="{ink}" stroke-width="{s}"/>'


def draw(i):
    """The cap hops and settles on its own beat, the tassel swings after it, the book gives a little."""
    squash = act(i, 13, 15, 15, 19)
    book = path('M13 55Q32 48 50 57Q68 48 87 55V76Q68 72 50 82Q32 72 13 76Z', blue, 4.2)
    book += path('M19 51Q36 45 50 55Q64 45 81 51V70Q64 67 50 75Q36 67 19 70Z', ivory, 3.6)
    book += line('M50 55V60', 3) + dot(37, 59, 2.7) + dot(63, 59, 2.7) + line('M43 63Q50 71 57 63', 3)
    a = g(book, f'translate(0 {2 * squash:.3f})')
    crouch = act(i, 0, 3, 3, 6)
    up = act(i, 3, 9, 9, 14)
    again = act(i, 15, 18, 18, 22)
    lift = 2 * crouch - 5 * up - 2.6 * again + 1.2 * squash
    cap = path('M35 27V39Q50 47 65 39V27Z', red) + path('M50 11L82 23L50 35L18 23Z', red, 4.2)
    swing = -13 * act(i, 5, 10, 10, 15) + 22 * act(i, 12, 16, 16, 20) - 11 * act(i, 18, 21, 21, 25)
    tassel = line('M73 25V37', 3.4) + path('M69 36H77L80 46H66Z', gold, 3.2)
    cap += line('M50 22Q64 21 73 25', 3.4) + g(tassel, f'rotate({swing:.3f} 73 25)') + dot(50, 22, 3.6, gold, 2.6)
    return a + g(cap, f'translate(0 {lift:.3f}) rotate({-6 * up + 3 * again:.3f} 50 30)')


def frame(i):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" stroke-linecap="round" '
            f'stroke-linejoin="round"><rect width="100" height="100" fill="#c6f1dc"/>{draw(i)}</svg>').encode()


def build(target):
    save(target, [(frame(i), 40 if i < 26 else 8500) for i in range(27)])
