"""The 19 letter icons: drawing and motion. python3 -B letters.py [DIR] (Linux librsvg, cairo, libwebp)."""
import sys, zlib, struct
from math import sin, pi
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'icons'))
from _kit import save, render

HERE = Path(__file__).resolve().parent
ink='#28222b'; ivory='#fffaf0'; red='#ff624a'; gold='#ffc044'; blue='#639aff'; mint='#45d5ad'; pink='#ff86a7'; violet='#a58bff'; cream='#ffebc1'

# glyph: (width, path). Baseline y=40, capitals start at 0, small letters at 13.
G = {
 'A':(28,'M0 40L14 0L28 40M6 27H22'),
 'B':(24,'M0 40V0H12Q23 0 23 10Q23 19 12 19H0M12 19Q25 19 25 29.5Q25 40 12 40H0'),
 'C':(26,'M26 7Q21 0 14 0Q0 0 0 20Q0 40 14 40Q21 40 26 33'),
 'D':(27,'M0 0V40H9Q27 40 27 20Q27 0 9 0Z'),
 'F':(22,'M22 0H0V40M0 19H17'),
 'I':(16,'M0 0H16M8 0V40M0 40H16'),
 'J':(22,'M5 0H22M16 0V29Q16 40 8 40Q1 40 0 32'),
 'L':(21,'M0 0V40H21'),
 'M':(34,'M0 40V0L17 23L34 0V40'),
 'N':(28,'M0 40V0L28 40V0'),
 'P':(24,'M0 40V0H12Q24 0 24 11.5Q24 23 12 23H0'),
 'S':(24,'M22 6Q18 0 12 0Q1 0 1 10Q1 18 12 20Q24 22 24 30Q24 40 12 40Q5 40 0 34'),
 'W':(40,'M0 0L9 40L20 12L31 40L40 0'),
 'a':(20,'M2 17Q5 13 11 13Q20 13 20 23V40M20 27H9Q0 27 0 33.5Q0 40 9 40Q20 40 20 31'),
 'i':(6,'M3 16V40M3 3V3.5'),
 'm':(32,'M0 40V13M0 21Q2 13 9 13Q16 13 16 22V40M16 22Q17 13 24 13Q32 13 32 22V40'),
 'n':(21,'M0 40V13M0 22Q2 13 11 13Q21 13 21 23V40'),
 'u':(21,'M0 13V30Q0 40 10 40Q19 40 21 31M21 13V40'),
 'o':(22,'M11 13Q0 13 0 26.5Q0 40 11 40Q22 40 22 26.5Q22 13 11 13Z'),
}

def p(d,f='none',w=3,s=ink):
    return f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="{w}"/>'
def c(x,y,r,f,w=3):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" stroke="{ink}" stroke-width="{w}"/>'

# Small stickers, drawn around (0,0), about 24 units wide.
PROPS = {
 'crown':  p('M-12 8V-8L-5 0L0 -11L5 0L12 -8V8Z',gold),
 'lens':   p('M4 4L11 11',w=6)+c(-2,-2,8,'#bfe6ff'),
 'flag':   p('M-8 12V-12')+p('M-8 -11Q0 -15 4 -10Q8 -6 12 -9V3Q8 6 4 2Q0 -2 -8 1Z',red),
 'heart':  p('M0 11C-18 -1 -9 -15 0 -5C9 -15 18 -1 0 11Z',pink),
 'ruler':  p('M-11 11V-11L11 11Z',blue)+p('M-5 5V0L0 5Z',ivory,2),
 'tick':   c(0,0,11,mint)+p('M-5 0L-1 5L6 -4',w=3.4),
 'code':   c(0,0,12,ivory)+p('M-3 -5L-8 0L-3 5M3 -5L8 0L3 5',w=2.8),
 'shield': p('M0 -12L11 -8Q11 7 0 13Q-11 7 -11 -8Z',blue)+p('M-4 0L-1 4L5 -4',w=2.8,s=ivory),
 'spark':  p('M0 -13Q2 -2 12 0Q2 2 0 13Q-2 2 -12 0Q-2 -2 0 -13Z',gold),
 'coin':   c(0,0,11,gold)+p('M0 -6V6',w=3.4),
 'hammer': p('M0 -2L7 12',w=5)+p('M-11 -6L5 -13L9 -4L-7 3Z','#b9b4c2'),
 'page':   p('M-9 -12H4L10 -6V12H-9Z',ivory)+p('M-4 -3H5M-4 3H5',w=2.4),
 'rocket': p('M-7 5L-11 11L-4 9M7 5L11 11L4 9',red)+p('M0 -13Q9 -4 5 9H-5Q-9 -4 0 -13Z',ivory)+c(0,-2,3,blue,2),
 'pad':    p('M-8 -7H8Q14 -7 13 5Q12 12 6 6H-6Q-12 12 -13 5Q-14 -7 -8 -7Z',violet)+p('M-7 -3V3M-10 0H-4',w=2.2)+c(6,0,2,gold,1.6),
 'cloud':  p('M-9 8Q-16 6 -12 0Q-12 -6 -5 -4Q-2 -13 6 -8Q10 -6 9 -2Q16 0 12 6Q11 8 8 8Z',ivory),
 'die':    p('M-9 -9H9V9H-9Z',ivory)+''.join(c(x,y,1.6,ink,0) for x,y in((-4,-4),(0,0),(4,4))),
 'bubble': p('M-12 -9H12V5H0L-7 12V5H-12Z',ivory)+''.join(c(x,-2,1.6,ink,0) for x in(-5,0,5)),
 'cube':   p('M0 -12L11 -6L0 0L-11 -6Z',ivory)+p('M-11 -6V6L0 12V0Z',gold)+p('M11 -6V6L0 12V0Z',red),
 'clapper':p('M-11 -2H11V11H-11Z',ivory)+p('M-12 -9L10 -12L11 -6L-11 -3Z',ink)+p('M-5 -9L-2 -5M3 -10L6 -6',w=2.4,s=ivory),
 'play':   c(0,0,11,gold)+p('M-3 -6L6 0L-3 6Z',ivory,2.4),
}

# entry name, mark, background, letter colour, sticker, motion
ICONS = [
 ('letters-bm','BM',violet,gold,'crown','hop'),
 ('letters-ma','Ma',mint,ivory,'lens','wobble'),
 ('letter-j','J',blue,ivory,'flag','hop'),
 ('letters-sa','Sa',cream,pink,'heart','wave'),
 ('letter-w','W',blue,gold,'ruler','stretch'),
 ('letters-so','So',cream,mint,'tick','wave'),
 ('letters-am','Am','#465aa8',mint,'code','hop'),
 ('letters-mu','Mu',mint,gold,'shield','stretch'),
 ('letter-c','C',pink,ivory,'spark','spin'),
 ('letter-n','N',cream,blue,'coin','spin'),
 ('letters-sm','Sm',red,ivory,'hammer','stomp'),
 ('letter-p','P',gold,ivory,'page','wobble'),
 ('letter-i','I',violet,ivory,'rocket','stretch'),
 ('letters-lf','LF',mint,red,'pad','wave'),
 ('letters-cd','CD',blue,ivory,'cloud','wave'),
 ('letters-mi','Mi',gold,blue,'bubble','hop'),
 ('letters-bd','BD',cream,violet,'cube','spin'),
 ('letters-mn','Mn','#2f8f83',gold,'clapper','stomp'),
 ('letters-an','An',pink,gold,'play','wobble'),
]

def smooth(t):
    t=min(1,max(0,t)); return t*t*(3-2*t)

def move(kind,i,k):
    """Transform of letter k at frame i, around its foot. Frames 0 and 26 are at rest."""
    t = min(1,max(0,(i-2-k*3)/17))
    s = sin(pi*t)
    if kind=='hop':     return 0,-4*s,1+.06*sin(2*pi*t),1-.06*sin(2*pi*t),0
    if kind=='wave':    return 0,-5*s,1,1,(-6 if k==0 else 6)*s
    if kind=='wobble':  return 0,-1*s,1,1,8*sin(3*pi*t)*(1-t)
    if kind=='stretch': return 0,0,1-.08*sin(2*pi*t),1+.09*sin(2*pi*t),0
    if kind=='stomp':   return 0,-7*sin(pi*min(1,t*1.5)) if t<.67 else 0,1+(.14*sin(pi*(t-.67)/.33) if t>.67 else 0),1-(.14*sin(pi*(t-.67)/.33) if t>.67 else 0),0
    if kind=='spin':    return 0,-6*s,1-.4*s,1,0
    raise ValueError(kind)

def body(icon,i):
    name,mark,bg,col,prop,kind = icon
    gap = 11
    width = sum(G[l][0] for l in mark)+gap*(len(mark)-1)
    scale = min(1.05, 52/width) if len(mark)>1 else 1.1
    scale *= {"LF": .92, "Mi": .94}.get(mark, 1)
    x0 = 47 - width*scale/2
    base = 43 + 20*scale          # baseline, above centre to leave room for the sticker
    letters=''; x=x0
    for k,l in enumerate(mark):
        w,d = G[l]
        dx,dy,sx,sy,rot = [round(v,3)+0.0 for v in move(kind,i,k)]
        cx = x + w*scale/2
        letters += (f'<g transform="translate({cx+dx:.2f} {base+dy:.2f}) rotate({rot:.2f}) scale({scale*sx:.3f} {scale*sy:.3f}) translate({-w/2} -40)">'
                    + p(d,w=12.5) + p(d,w=6.5,s=col) + '</g>')
        x += (w+gap)*scale
    pop = 1 + .28*sin(pi*smooth((i-9)/13))
    turn = round(16*sin(2*pi*smooth((i-9)/15)),2)+0.0
    sticker = f'<g transform="translate(66 75) rotate({turn:.2f}) scale({.72*pop:.3f})">{PROPS[prop]}</g>'
    q = smooth((i-6)/6)*smooth((22-i)/6)
    sparks = ''.join(f'<g opacity="{q:.2f}">{p(d,w=3,s=ink)}</g>' for d in ('M20 27L16 23','M25 21L23 16','M77 24L81 20'))
    return f'<rect width="100" height="100" fill="{bg}"/>{sparks}{letters}{sticker}'

def svg(inner,view='0 0 100 100'):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" stroke-linecap="round" stroke-linejoin="round">{inner}</svg>'.encode()

def png(path,data,n):
    px = render(data,n)          # premultiplied BGRA, opaque here
    rows = b''.join(b'\0'+b''.join(bytes((px[o+2],px[o+1],px[o],px[o+3])) for o in range(y*n*4,(y+1)*n*4,4)) for y in range(n))
    ch = lambda k,b: struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',n,n,8,6,0,0,0))+ch(b'IDAT',zlib.compress(rows,9))+ch(b'IEND',b''))

def slug(n): return n.lower().replace(' ','-')

def svg(inner,view='0 0 100 100'):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" stroke-linecap="round" stroke-linejoin="round">{inner}</svg>'.encode()

TIMES = [(i, 40 if i<26 else 8100) for i in range(27)]
if __name__=='__main__':
    out = Path(sys.argv[1]) if len(sys.argv)>1 else HERE.parent/'entries'
    out.mkdir(parents=True, exist_ok=True)
    for icon in ICONS:
        assert svg(body(icon,0))==svg(body(icon,26)), icon[0]+' does not return to rest'
        save(out/f'{icon[0]}.webp', [(svg(body(icon,i)),ms) for i,ms in TIMES])
    print('built', len(ICONS))
