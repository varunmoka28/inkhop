"""Four puzzle friends click together."""
from math import *

from _kit import save

ink='#28222b'; ivory='#fffaf0';red='#ff624a';gold='#ffc044';blue='#639aff';mint='#45d5ad';pink='#ff86a7'
def path(d,f='none',w=4,s=ink,extra=''):
 return f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="{w}" {extra}/>'
def dot(x,y,r,f=ink,w=0):return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" stroke="{ink}" stroke-width="{w}"/>'
def g(a,t):return f'<g transform="{t}">{a}</g>'
def shine(x,y,r):return g(path('M0 -9Q1 -1 8 0Q1 1 0 9Q-1 1 -8 0Q-1 -1 0 -9',gold,2.4),f'translate({x} {y}) scale({r})') if r>.04 else ''
def line(d,w=4,c=ink):return path(d,'none',w,c)
def smooth(t):
 t=min(1,max(0,t));return t*t*(3-2*t)
def act(i,a=2,b=11,c=17,d=26):return smooth((i-a)/(b-a))*smooth((d-i)/(d-c))
def frame(i):
 a=''
 for k,col in enumerate([red,blue,mint,gold]):
  q=act(i,k*2,7+k*2,17,26);o=5*(1-q)
  tile=path('M23 50V30Q23 23 30 23H50V32C39 27 39 46 50 41V50H41C46 61 27 61 32 50Z',col,3.4)
  face=dot(31,32,2)+dot(38,32,2)+line('M32 37Q34.5 41 37 37',2.4)
  a+=g(tile+g(face,f'rotate({-90*k} 34.5 34.5)'),f'rotate({90*k} 50 50) translate({-o} {-o})')
 return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" stroke-linecap="round" stroke-linejoin="round"><rect width="100" height="100" fill="#ffebc1"/>{a}</svg>'.encode()


def build(target):
    save(target, [(frame(i), 40 if i < 26 else 8100) for i in range(27)])
