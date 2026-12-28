"""Layout panels lift out of a window and snap back."""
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
    """Three layout panels lift out of a little window, then snap back one after another."""
    a = box(16, 21, 68, 60, 10, ivory, 4.2)
    a += path('M16 37V31Q16 21 26 21H74Q84 21 84 31V37Z', blue, 4.2) + dot(26, 29, 2.9, red, 2) + dot(36, 29, 2.9, gold, 2)
    panels = [
        (box(22, 43, 32, 32, 6, mint) + dot(32, 55, 2.6) + dot(44, 55, 2.6) + line('M32 63Q38 70 44 63', 2.8), -8, 2, -9, 38, 59),
        (box(59, 43, 19, 14, 4.5, red), 7, -9, 12, 68.5, 50),
        (box(59, 61, 19, 14, 4.5, gold), 7, 6, -10, 68.5, 68),
    ]
    for k, (art, dx, dy, turn, cx, cy) in enumerate(panels):
        out = smooth((i - 1 - 2 * k) / 6) * (1 - smooth((i - 11 - 2 * k) / 4))
        snap = act(i, 14 + 2 * k, 16 + 2 * k, 16 + 2 * k, 19 + 2 * k)
        a += g(art, f'translate({dx * out - .14 * dx * snap:.3f} {dy * out - .14 * dy * snap:.3f}) rotate({turn * out:.3f} {cx} {cy})')
    return a


def frame(i):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" stroke-linecap="round" '
            f'stroke-linejoin="round"><rect width="100" height="100" fill="#cfe4ff"/>{draw(i)}</svg>').encode()


def build(target):
    save(target, [(frame(i), 40 if i < 26 else 8100) for i in range(27)])
