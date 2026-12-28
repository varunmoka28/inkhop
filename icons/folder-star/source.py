"""A star pops out of a folder."""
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
    """A friendly star pops up out of a folder, lands, and leaves one glint."""
    dip = act(i, 0, 3, 3, 6)
    up = act(i, 3, 9, 13, 19)
    settle = act(i, 18, 20, 20, 24)
    a = path('M15 70V29Q15 24 21 24H36L44 35H79Q85 35 85 41V70Z', red, 4.2)
    star = path('M50 12L57.6 27.5L74.7 30L62.4 42L65.3 59L50 51L34.7 59L37.6 42L25.3 30L42.4 27.5Z', gold, 4.2)
    star += dot(44, 36, 2.7) + dot(56, 36, 2.7) + line('M44 42Q50 48 56 42', 3)
    lift = 3 * dip - 8 * up + 2 * settle
    a += g(star, f'translate(0 {lift:.3f}) rotate({9 * act(i, 5, 9, 9, 13) - 6 * act(i, 12, 16, 16, 20):.3f} 50 36) '
                 f'translate(50 36) scale({1 + .05 * up:.3f}) translate(-50 -36)')
    front = path('M13 50H87L85.5 74Q85 81 78 81H22Q15 81 14.5 74Z', red, 4.2)
    a += g(front, f'translate(0 {1.5 * dip + 1.2 * settle:.3f})')
    return a + shine(79, 22, .9 * act(i, 8, 12, 15, 20))


def frame(i):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" stroke-linecap="round" '
            f'stroke-linejoin="round"><rect width="100" height="100" fill="#ded3ff"/>{draw(i)}</svg>').encode()


def build(target):
    save(target, [(frame(i), 40 if i < 26 else 8900) for i in range(27)])
