"""A pencil leaves a short thick mark. Edit marker-pencil.svg for the drawing and frame() for the movement."""
import math
import xml.etree.ElementTree as E
from pathlib import Path

from _kit import save

E.register_namespace('', 'http://www.w3.org/2000/svg')
ART = Path(__file__).with_name('marker-pencil.svg')

def frame(i):
 root=E.parse(ART).getroot()
 g=root[0][1]
 parts=list(g)
 parts[0].set('class','line');parts[-1].set('class','star')
 a=E.Element('g',{'class':'draw'})
 for item in parts[1:9]:
  g.remove(item);a.append(item)
 g.insert(1,a)
 line,hand,star=g
 t=max(0,min(1,(i-5)/12))
 t=t*t*(3-2*t)
 lift=max(0,(i-17)/8)
 lift=lift*lift*(3-2*lift)
 press=min(1,i/5)
 x=22+(-2*press+31*t)*(1-lift)
 y=70+(7*press+3*t)*(1-lift)-3*math.sin(math.pi*lift)
 a=t*(1-lift)
 hand.set('transform',f'translate({x} {y}) rotate({-24*a}) scale({1-.31*a} {1-.23*a}) translate(-22 -70)')
 line.set('stroke-width','8')
 line.set('stroke','#c71a64')
 line.set('d',f'M20 77Q{20+15.5*t} {77+4*t} {20+31*t} {77+8*t-5*t*t}' if i>=5 else 'M20 77Q35.5 81 51 80')
 if i<5:line.set('opacity',str(1-i/5))
 return E.tostring(root)


def build(target):
    save(target, [(frame(i), 40 if i else 11500) for i in range(25)])
