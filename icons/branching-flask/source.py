"""A research flask tips and grows a branching discovery. Needs resvg_py and Pillow."""
import io
import math

import resvg_py
from PIL import Image

INK = "#27222C"

def dense(pts, closed, step=1.2):
    out = []
    seq = pts + [pts[0]] if closed else pts
    for (x0,y0),(x1,y1) in zip(seq, seq[1:]):
        n = max(1, int(math.hypot(x1-x0,y1-y0)/step))
        out += [(x0+(x1-x0)*i/n, y0+(y1-y0)*i/n) for i in range(n)]
    out.append(seq[-1])
    return out

def wobble(pts, seed, amp=.45):
    d = 0; out = []
    for (x,y) in pts:
        out.append((x+amp*math.sin(d*.23+seed)+amp*.4*math.sin(d*.61+seed*2),
                    y+amp*math.sin(d*.19+seed*3)+amp*.4*math.sin(d*.53+seed)))
        d += 1.2
    return out

def poly(pts): return "M"+" L".join(f"{x:.2f} {y:.2f}" for x,y in pts)

def shape(pts, fill="none", w=4.2, seed=1, closed=True, ink=INK):
    """hand-inked shape: wobbling outline with a slowly changing pen width"""
    p = wobble(dense(pts, closed), seed)
    if closed: p[-1] = p[0]
    s = ""
    if fill != "none": s += f'<path d="{poly(p)}Z" fill="{fill}"/>'
    if w:
        for i in range(0, len(p)-1, 3):
            k = w*(1+.2*math.sin(i*.11+seed*1.7))
            s += f'<path d="{poly(p[i:i+5])}" fill="none" stroke="{ink}" stroke-width="{k:.2f}" stroke-linecap="round" stroke-linejoin="round"/>'
    return s

def flat(pts, fill, seed=1): return shape(pts, fill, 0, seed)

def ell(cx,cy,rx,ry,n=28): return [(cx+rx*math.cos(2*math.pi*i/n), cy+ry*math.sin(2*math.pi*i/n)) for i in range(n)]

def star(cx,cy,r,fill="#FFFFFF",w=2.2):
    if r < 2.4: return ""
    q = r*.24
    return shape([(cx,cy-r),(cx+q,cy-q),(cx+r,cy),(cx+q,cy+q),(cx,cy+r),(cx-q,cy+q),(cx-r,cy),(cx-q,cy-q)], fill, min(w,r*.3), 5)

def smooth(t): t=max(0,min(1,t)); return t*t*(3-2*t)
def bump(t,a,b): return math.sin(math.pi*smooth((t-a)/(b-a))) if a<t<b else 0

def svg(bg, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="{bg}"/>{body}</svg>'

# ---------- research flask ----------
def flask(t):
    tilt = 7*math.sin(2*math.pi*smooth(t/.8))*(1-smooth((t-.55)/.4)) if 0<t<1 else 0
    slosh = 4*math.sin(3*math.pi*smooth(t/.9))*(1-t) if 0<t<1 else 0
    grow = bump(t,.18,.85)
    glass = [(41,24),(41,41),(22,73),(21,80),(27,85),(50,86),(73,85),(79,80),(78,73),(59,41),(59,24)]
    s = shape(glass,"#FFFCF4",0,3)
    liquid = [(32.5,57-slosh),(41,54.5-slosh*.3),(50,57),(59,59.5+slosh*.3),(67.8,57+slosh),(76.5,73),(77,79.5),(72,83),(50,84),(28,83),(23,79.5),(23.5,73)]
    s += flat(liquid,"#2FB7A6",4)
    s += flat([(66,62),(74,74),(73.5,80),(66,81),(69,75)],"#1F8F86",5)
    s += shape(liquid[:5],w=2.4,seed=6,closed=False)
    s += shape(glass,w=4.6,seed=3,closed=False)
    s += shape([(36.5,23),(50,21.5),(63.5,23)],w=6,seed=8,closed=False)
    s += shape([(28.5,72),(34,63)],w=2.8,seed=2,closed=False,ink="#FFFFFF")
    # the branching discovery
    k = 1+.2*grow
    br = ""
    for pts,sd in (([(52,81),(50,74),(49,68),(48,61)],1),([(50,74),(44,71),(36,68)],2),([(49.5,70),(57,69),(65,63)],3),([(58,68.6),(64,73)],4)):
        br += shape(pts,w=3.1,seed=sd,closed=False)
    for (x,y,r,d) in ((35.5,67.5,3.8,.25),(65.5,62.5,4.4,.4),(48,60,3.1,.32),(65,74,2.4,.48)):
        p = 1+.3*bump(t,d,d+.3)
        br += shape(ell(x,y,r*p,r*p,16),"#FFAD33",2.2,x)
    br += shape(ell(52,81,2.2,2.2,10),INK,1.5,4)
    s += f'<g transform="translate(50 81) scale({k:.3f}) translate(-50 -81)">{br}</g>'
    s = f'<g transform="rotate({tilt:.2f} 50 85)">{s}</g>'
    # one bubble: waits above the neck, pops away, a new one rises from the liquid
    pts = [(0,54,15,4.8),(.16,57,11,6.6),(.2,58,10,0),(.27,52,54,0),(.34,52,51,3.6),(.55,48,37,4.2),(.76,51,23,4.6),(.9,54,14,5.6),(1,54,15,4.8)]
    for a,b in zip(pts,pts[1:]):
        if a[0]<=t<=b[0]:
            u = smooth((t-a[0])/(b[0]-a[0])) if b[0]-a[0]>.001 else 0
            x,y,r = (a[i]+(b[i]-a[i])*u for i in (1,2,3))
    if r>3:
        s += shape(ell(x,y,r,r,18),"#FFD27A" ,2.7,13) + flat(ell(x-r*.33,y-r*.33,r*.25,r*.25,8),"#FFFFFF")
    pop = bump(t,.14,.34)
    if pop>.15:
        for ang in (-150,-90,-30,30):
            c,sn = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            s += shape([(58+c*7,11+sn*5),(58+c*(7+5*pop),11+sn*(5+4*pop))],w=2.2,seed=ang,closed=False,ink="#E4632A")
    return svg("#FFE7BE", s)

def render(code, size):
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=code, width=size*2, height=size*2)))).convert("RGB").resize((size,size), Image.LANCZOS)

def build(target):
    frames = [render(flask(0), 384)] + [render(flask(i / 32), 384) for i in range(1, 32)]
    frames[0].save(target, "WEBP", save_all=True, append_images=frames[1:], duration=[2400] + [40] * 31,
                   loop=0, lossless=False, quality=92, method=6)
