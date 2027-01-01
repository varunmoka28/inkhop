"""One readable prop and a short gesture per notification. Time runs from 0 to 1."""
from math import cos, pi, sin

from draw import (ACTIONS, BLUE, CAST, CREAM, GOLD, INK, MINT, PINK, RED,
                  at, ball, box, gleam, head, oval, p)


def ease(t):
    x = max(0, min(1, t))
    return x * x * (3 - 2 * x)


def beat(t):
    """Raise, hold for a glance, return."""
    return ease((t - .12) / .31) * ease((.94 - t) / .28)


def prop(action, t):
    u = beat(t)
    arc = sin(pi*u)
    wave = sin(6*pi*t)*sin(pi*t)**2
    page = box(-18,-21,36,43,CREAM) + p('M-10 -10H8M-10 0H4M-10 10H9','none',3.5)
    if action == 'approval':
        stamp = p('M-14 3Q-14 -1 -6 -2L-9 -12Q-10 -21 0 -21Q10 -21 9 -12L6 -2Q14 -1 14 3V7H-14Z', RED)
        return (box(-21,16,42,8,CREAM,3,4)
                + at(stamp,0,-8 + 7*u,-12*(1-u))
                + at(p('M-6 2H6','none',3,CREAM),0,-7 + 7*u))
    if action == 'question':
        mark = (p('M-14 -8Q-12 -24 3 -22Q22 -20 14 -5Q12 -1 5 2L5 6H-5V1Q-5 -3 2 -7Q9 -13 1 -13Q-3 -14 -5 -7Z',GOLD,4)
                + ball(0,16,5.5,GOLD,4))
        return at(mark, -4+9*u, 1-12*arc-5*u, -12+24*u,1.08)
    if action == 'review':
        glass = (p('M9 10L20 21','none',9)+ball(0,0,14,'#a1ebff',5)
                 + p('M-7 -2Q-6 -7 -1 -7','none',4,CREAM))
        return at(page,-5,0,-8) + at(glass,-10+18*u,1-12*arc,6-15*u)
    if action == 'thinking':
        bulb = (p('M-7 12C-7 4 -17 3 -17 -7A17 17 0 1 1 17 -7C17 3 7 4 7 12Z',GOLD)
                + box(-8,10,16,10,CREAM,3)+p('M-5 -5L0 0L5 -5M0 0V7','none',3))
        return (at(bulb,0,-7*u,9-17*u) +
                at(p('M-25 -5L-31 -5M25 -5L31 -5M-19 -22L-23 -27M18 -22L23 -27'),0,-5,0,u))
    if action == 'working':
        screen = box(-21,-17,42,31,BLUE)+p('M-12 -7L-5 -1L-12 5M1 5H10','none',4,CREAM)
        return at(screen,0,-3*u,-4*wave) + box(-25,11,50,9,CREAM,4) + ball(-11,10-8*max(0,wave),7,GOLD,4)+ball(11,10+8*min(0,wave),7,GOLD,4)
    if action == 'searching':
        lens = p('M-12 4L-8 -14Q0 -20 8 -14L12 4Z',GOLD)+ball(0,6,12,BLUE,4)+ball(-3,3,4,CREAM)
        return at(box(-15,-8,30,14,INK)+at(lens,-13)+at(lens,13),-6+12*u,-8*arc,-12+24*u)
    if action == 'waiting':
        return (box(-9,-25,18,50,RED,4)+ball(0,0,18,CREAM,5)
                + p('M0 0L-8 -4','none',4)+at(p('M0 0V-12','none',4),0,0,180*ease(t)*2))
    if action == 'blocked':
        barrier = (box(-17,0,7,21,CREAM,2,4)+box(10,0,7,21,CREAM,2,4)
                   + box(-24,-15,48,20,RED,3)+p('M-16 0L-10 -10M-3 0L3 -10M10 0L16 -10','none',5,CREAM))
        return at(barrier,-5+8*u,0,8*wave)
    if action == 'error':
        return at(p('M-5 -19Q0 -28 5 -19L23 10Q27 18 17 18H-17Q-27 18 -23 10Z',RED)
                  +p('M0 -9V2','none',5,CREAM)+ball(0,10,3,CREAM),0,-7*u,15*wave,1+.12*u)
    if action == 'retrying':
        arrow = p('M-17 5A18 18 0 1 1 -4 17','none',10)+p('M-17 5A18 18 0 1 1 -4 17','none',4,MINT)
        return at(arrow+p('M-26 -1L-10 -7L-12 9Z',MINT,4),0,0,360*ease((t-.05)/.86))
    if action == 'progress':
        return box(-26,-11,52,22,CREAM,8)+box(-21,-6,11+23*u,12,MINT,4,0)+ball(-11+23*u,0,6,MINT,3)
    if action == 'completed':
        tick = ball(0,0,21,MINT,5)+p('M-11 0L-3 8L12 -8','none',6)
        return at(tick,0,-9*arc-5*u,-10+18*u,1+.12*u)+at(gleam(0,0,9),-24,-20-10*u,15,u)
    if action == 'reading':
        book = p('M0 -12Q-9 -19 -23 -15V16Q-11 11 0 18Q10 11 23 16V-15Q10 -19 0 -12Z',CREAM)
        leaf = p('M0 -12L20 -21V10L0 18Z',GOLD,3.5)
        return book+p('M0 -12V16M-17 -5H-8M8 -5H17','none',3.5)+at(leaf,0,-4*arc,0,1-2*u,1)
    if action == 'writing':
        pencil = p('M-6 -30H6V-1L0 9L-6 -1Z',GOLD,4)+p('M-6 -22H6M-6 -1H6','none',3)
        return (at(page,-4,1,-6)+at(p('M0 0Q5 -7 10 0T20 0','none',4,RED),-14,10,0,u,1)
                +at(pencil,-9+20*u,2+3*wave,32-9*wave))
    if action == 'planning':
        return (at(box(-16,-18,32,36,BLUE),-6,-3,-12)+at(box(-16,-18,32,36,GOLD),1,0,8)
                +at(box(-15,-16,30,32,CREAM)+p('M-8 -6H7M-8 3H3','none',4),7-12*u,4-15*arc,14-27*u))
    if action == 'testing':
        flask = (p('M-7 -19H7V-6L21 13Q23 19 15 19H-15Q-23 19 -21 13L-7 -6Z',CREAM)
                 +p('M-8 2H8L16 14H-16Z',MINT,0)+p('M-10 -19H10'))
        return at(flask,0,1,15*wave)+ball(1+7*wave,-5-26*u,3+3*u,MINT,3)
    if action == 'debugging':
        bug = (p('M-5 -4L-12 -10M5 -4L12 -10M-6 3L-13 8M6 3L13 8','none',3.5)
               +ball(0,-6,6)+oval(0,3,9,10,RED,3)+p('M0 -3V11','none',3))
        return (at(bug,-13+13*u,8-3*arc,-15*wave)
                +at(p('M-19 18L-14 -14H14L19 18M-23 18H23','none',4),3,-16*(1-u),8*(1-u)))
    if action == 'building':
        return (box(-20,1,19,19,BLUE,3)+box(1,1,19,19,MINT,3)
                + at(box(-10,-10,20,20,GOLD,3),-10+10*u,-22+12*u-6*arc,22*(1-u)))
    if action == 'connecting':
        plug = box(-15,-10,15,20,BLUE,4)+p('M-15 0H-21M0 -5H8M0 5H8')
        socket = box(0,-12,16,24,GOLD,4)+p('M16 0H23')
        return at(plug,-10+10*u,0)+at(socket,4-4*u,0)+at(gleam(0,0,10),0,-21,12,u)
    if action == 'paused':
        return at(ball(0,0,21,GOLD,5)+box(-10,-10,7,20,INK,2,0)+box(3,-10,7,20,INK,2,0),0,7*u,-6*(1-u),1-.09*u)
    if action in ('uploading','downloading'):
        sign = 1 if action == 'uploading' else -1
        arrow = p('M-6 13V0H-15L0 -16L15 0H6V13Z',MINT if sign==1 else BLUE,4)
        return p('M-21 11V20H21V11','none',6)+at(arrow,0,-7+8*sign*(1-2*u),0,1,sign)
    if action == 'listening':
        ear = p('M-19 0C-27 -25 6 -28 5 -9Q6 -1 -2 5Q-4 18 -12 17Q-18 17 -18 11',GOLD)
        return (ear+p('M-13 -6Q-4 -13 -3 -5L-10 3','none',3.5)
                +at(p('M11 -10Q20 -1 11 9M18 -17Q33 -1 18 16','none',4),3*wave,0,0,.8+.22*u))
    if action == 'handoff':
        folder = p('M-20 14V-14H-5L0 -8H20V14Z',GOLD)+p('M-20 14L-15 -4H24L19 14Z',CREAM,4)
        return at(folder,-14+24*u,-11*arc,-8+16*u)+ball(-18,17+6*u,6,GOLD,3)+ball(17,23-6*u,6,GOLD,3)
    raise ValueError(action)

def expression(who, action, t):
    look = beat(t + .09)
    blink = ease(abs(t-.23)/.055)
    happy = action == 'completed' and .32 < t < .74
    worried = action in ('blocked', 'error', 'waiting')
    eyes = ''
    for side in (-1, 1):
        gap = 15 if who in ('copilot', 'perplexity') else 13
        x = side*gap + 1.5 + 2.8*look
        y = (5 if who == 'glm' else 0) + (2 if who == 'codex' else 0)
        if happy or blink < .4:
            eyes += at(p('M-5 1Q0 -6 5 1' if happy else 'M-5 0H5','none',3.6),x,y)
        else:
            eyes += at(oval(0,0,4.6,6.7,INK)+ball(-1,-2,1.5,CREAM),x,y+1.6*look,0,1,blink)
    if who in ('perplexity','qwen'):
        return eyes
    if who == 'claude':
        eyes += oval(0,10,5,3.8,INK)
    if action in ('question', 'listening', 'error') and look > .35:
        return eyes + oval(1,17,3.3,4,INK)
    mouth = 'M-5 2Q0 -4 5 2' if worried else 'M-5 -1Q0 6 6 -1'
    return eyes + at(p(mouth,'none',3.3),0,16 if who in ('claude','llama','glm') else 13)


def scene(who, action, t):
    if who not in CAST or action not in ACTIONS or not 0 <= t <= 1:
        raise ValueError((who,action,t))
    if t == 1:
        t = 0
    _, _, coat, paper = CAST[who]
    # Let each silhouette trail the eyes by a slightly different interval.
    phase = (list(CAST).index(who) % 5 - 2)*.012
    u = beat(t-phase)
    sway = sin(2*pi*t)
    wind = sin(pi*min(t/.26,1))**2
    lift = 4*wind - 8*u
    lean = 6*u - 2*wind
    angle = -8*u + 3*wind
    if action in ('thinking','question','listening','waiting'):
        angle, lean = -15*u, -5*u
    elif action in ('review','reading','searching','writing','working','debugging'):
        angle, lift = 9*u, 2*u - 3*wind
    elif action in ('blocked','error'):
        lean = -2*u if who == 'deepseek' else -6*u
        angle = -13*u
    elif action in ('completed','building'):
        lift = 6*wind - 10*u + 3*sin(6*pi*t)*u
    elif action == 'paused':
        lift, lean = 10*u, 0
    scale = 1.12 + .07*wind - .04*sin(pi*u)
    face = head(who,coat,sway) + expression(who,action,t)
    body = at(face,-11+lean,-5+lift,angle,scale,1.24/scale)
    shadow = oval(-6,45,34+lift*.5,5,'#352340')
    feet = at(oval(-24,30,11,8,coat,4)+oval(3,30,11,8,coat,4),lean*.5,lift*.65,-3*u)
    badge = at(prop(action,t),32,29-2*u,0,.98)
    paw = at(oval(0,0,9,7,coat,4),9+2*u,32+2*sway,-22+10*u)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="-86 -86 172 172" '
            f'stroke-linejoin="round" stroke-linecap="round">'
            f'<rect x="-86" y="-86" width="172" height="172" fill="{paper}"/>'
            f'<g opacity=".13">{shadow}</g>{feet}{body}{badge}{paw}</svg>')
