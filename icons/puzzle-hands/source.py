"""Two hands fit a puzzle piece. Edit puzzle-hands.svg for the drawing and gesture() for the movement."""
import math
import xml.etree.ElementTree as E
from pathlib import Path

from _kit import save

E.register_namespace('', 'http://www.w3.org/2000/svg')
ART = Path(__file__).with_name('puzzle-hands.svg')

def gesture(i):
 root=E.parse(ART).getroot()
 g=root[0][1]
 g=g[0]
 parts=list(g)
 def wrap(start,end,key):
  a=E.Element('g',{'class':key})
  for item in parts[start:end]:
   g.remove(item);a.append(item)
  g.insert(start,a)
 wrap(0,1,'piece')
 def key(*pts):
  for (a,x),(b,y) in zip(pts,pts[1:]):
   if a<=i<=b:return x+(y-x)*(.5-.5*math.cos(math.pi*(i-a)/(b-a)))
  return pts[-1][1]
 def move(e,t):e.set('transform',t+' '+e.get('transform',''))
 def pivot(x,y,dx,dy,r,s=1):return f'translate({x+dx} {y+dy}) rotate({r}) scale({s}) translate({-x} {-y})'
 h=g
 lift=key((0,0),(6,1),(10,0))
 down=key((0,0),(6,0),(11,1),(14,.76),(17,.88),(24,0))
 move(h[0],pivot(50,34,-4*lift,5*down-3*lift,23*lift-14*down,1-.16*lift+.06*down))
 for j in range(1,5):
  side=1 if j<4 else -1
  move(h[j],pivot(50-14*side,72,-side*.8*down,-3*lift,side*(2*down-5*lift)))
 return E.tostring(root)


def build(target):
    save(target, [(ART.read_bytes(), 12700)] + [(gesture(i), 40) for i in range(1, 25)])
