"""A tick bubble and a cross bubble bump and spring apart. Edit two-bubbles.svg for the drawing and gesture() for the movement."""
import math
import xml.etree.ElementTree as E
from pathlib import Path

from _kit import save

E.register_namespace('', 'http://www.w3.org/2000/svg')
ART = Path(__file__).with_name('two-bubbles.svg')

def gesture(i):
 root=E.parse(ART).getroot()
 g=root[0][1]
 parts=list(g)
 def wrap(start,end,key):
  a=E.Element('g',{'class':key})
  for item in parts[start:end]:
   g.remove(item);a.append(item)
  g.insert(start,a)
 wrap(2,5,'reply');wrap(0,2,'ask')
 def key(*pts):
  for (a,x),(b,y) in zip(pts,pts[1:]):
   if a<=i<=b:return x+(y-x)*(.5-.5*math.cos(math.pi*(i-a)/(b-a)))
  return pts[-1][1]
 def move(e,t):e.set('transform',t+' '+e.get('transform',''))
 def pivot(x,y,dx,dy,r,s=1):return f'translate({x+dx} {y+dy}) rotate({r}) scale({s}) translate({-x} {-y})'
 hit=key((0,0),(4,-.23),(7,1),(10,0))
 splitup=key((0,0),(7,0),(11,1),(14,.93),(20,0),(23,0))
 for j,(x,y) in enumerate([(39,39),(62,61)]):
  sign=1-2*j
  move(g[j],pivot(x,y,sign*(6*hit-7*splitup),sign*(6*hit-7*splitup),sign*(7*hit-12*splitup),1-.29*splitup))
 g[2].set('opacity',str(max(0,1-2*splitup)))
 if 8<=i<=17:E.SubElement(g,'path',{'d':'M58 39L46 50L55 50L43 62','fill':'none','stroke':'#aa4313','stroke-width':'4','opacity':str(splitup)})
 return E.tostring(root)


def build(target):
    save(target, [(ART.read_bytes(), 9400)] + [(gesture(i), 40) for i in range(1, 24)])
