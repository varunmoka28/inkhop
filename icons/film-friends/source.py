"""Three friendly faces take turns above a film strip."""
import math

from _kit import save

ink='#28222b'
milk='#fffaf0'
def p(d,f,w=4):return f'<path d="{d}" fill="{f}" stroke="{ink}" stroke-width="{w}"/>'
def face(x,y,c,dy=0):
 return f'<g transform="translate({x} {y+dy})">'+p('M-14 1 C-15 -18 13 -20 14 -1 C16 18 -13 21 -14 1Z',c)+''.join(f'<circle cx="{j}" cy="-1" r="2.45" fill="{ink}"/>' for j in ([-4.4,4.4] if x==50 else [-5.2,5.2]))+'</g>'
def pulse(i,a,b,c):
 if i<=a or i>=c:return 0
 u=(i-a)/(b-a) if i<b else (c-i)/(c-b)
 return .5-.5*math.cos(u*math.pi)
def frame(i):
 a='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" stroke-linecap="round" stroke-linejoin="round"><rect width="100" height="100" fill="#e4f69a"/>'
 a+=face(50,34,'#ffb332',-5*pulse(i,4,13,22))
 a+=face(29,42,'#54b1ff',-12*pulse(i,0,7,15))
 a+=face(71,42,'#ff7aa1',-12*pulse(i,12,20,29))
 a+='<g>'+p('M16 51 Q48 50 84 51 L84 85 Q46 84 16 85Z',ink,2)
 a+=p('M31 54 Q51 53.5 69 54 L69 81 Q50 80 31 81Z',milk,0)
 a+=''.join(f'<rect x="{x}" y="{y}" width="8" height="8" rx="1" fill="{milk}"/>' for x in (19,73) for y in (56,71))
 a+='<clipPath id="window"><rect x="31" y="54" width="38" height="26"/></clipPath><g clip-path="url(#window)">'
 t=max(0,min(1,(i-5)/16))
 shift=34*(.5-.5*math.cos(math.pi*t))
 for y in [shift-34,shift]:
  a+=f'<g transform="translate(0 {y})">'+p('M43 58 Q42 56 46 58 L60 66 Q62 67 60 69 L45 77 Q42 78 43 75Z',ink,1)+'</g>'
 a+='</g></g></svg>'
 return a.encode()


def build(target):
    save(target, [(frame(i), 40 if i else 10700) for i in range(31)])
