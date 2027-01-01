"""Original InkHop characters. Coordinates are relative to the centre of the face."""
INK, CREAM, GOLD, PINK, MINT, BLUE, RED = (
    '#292335', '#fff9e8', '#ffca43', '#ff929b', '#44d6ae', '#629bff', '#ff6354')
# Display name, character, coat, paper
CAST = {
    'claude': ('Claude', 'Cider', '#ff8951', '#ffead6'),
    'codex': ('Codex', 'Byte', '#639eff', '#dcefff'),
    'dot': ('Dot', 'Plum', '#ad87ff', '#ebe3ff'),
    'gemini': ('Gemini', 'Twirl', '#ffcc51', '#e3edff'),
    'grok': ('Grok', 'Bandit', '#928ba5', '#e8e4f0'),
    'deepseek': ('DeepSeek', 'Skiff', '#619fff', '#d1f6fb'),
    'qwen': ('Qwen', 'Quill', '#ba94ff', '#f3e3ff'),
    'local': ('Local', 'Sprig', '#96d975', '#e7f5cf'),
    'gpt': ('GPT', 'Pip', '#55dabc', '#d2f6e8'),
    'mistral': ('Mistral', 'Gust', '#fff9ea', '#ffe6d6'),
    'llama': ('Llama', 'Tuft', '#f9dbac', '#ffe6ed'),
    'kimi': ('Kimi', 'Luna', '#65649c', '#e6e5ff'),
    'copilot': ('Copilot', 'Scout', '#8dd974', '#e1f4ee'),
    'perplexity': ('Perplexity', 'Ponder', '#69cacc', '#d5f1fc'),
    'glm': ('GLM', 'Poppy', '#fa9050', '#ffebcd'),
    'gemma': ('Gemma', 'Facet', '#66d5ed', '#e0edff'),
}
ACTIONS = ('approval', 'question', 'review', 'thinking', 'working', 'searching',
           'waiting', 'blocked', 'error', 'retrying', 'progress', 'completed',
           'reading', 'writing', 'planning', 'testing', 'debugging', 'building',
           'connecting', 'paused', 'uploading', 'downloading', 'listening', 'handoff')


def p(d, fill='none', w=4.5, stroke=INK):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>'


def oval(x, y, rx, ry, fill, w=0):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{INK}" stroke-width="{w}"/>'


def ball(x, y, r, fill=INK, w=0):
    return oval(x, y, r, r, fill, w)


def box(x, y, width, height, fill, r=5, w=4.5):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{r}" fill="{fill}" stroke="{INK}" stroke-width="{w}"/>'


def at(art, x=0, y=0, angle=0, sx=1, sy=None):
    if sy is None:
        sy = sx
    return (f'<g transform="translate({x:.2f} {y:.2f}) rotate({angle:.2f}) '
            f'scale({sx:.3f} {sy:.3f})">{art}</g>')


def gleam(x, y, r, color=GOLD):
    return at(p('M0 -10 Q2 -2 9 0 Q2 2 0 10 Q-2 2 -9 0 Q-2 -2 0 -10Z', color, 3.7), x, y, 0, r/10)


def head(who, c, sway):
    if who == 'claude':
        return (p('M-34 -8 L-36 -39 Q-34 -45 -14 -25 Q0 -29 14 -25 Q36 -45 36 -37 L34 -8 '
                  'Q39 0 42 5 Q28 31 0 33 Q-28 31 -42 5Z', c)
                + p('M-32 6 Q-21 1 -12 12 Q0 4 12 12 Q21 1 32 6 Q18 28 0 28 Q-18 28 -32 6', CREAM, 0)
                + p('M-28 -29L-20 -21L-28 -17Z M28 -29L20 -21L28 -17Z', '#ae452b', 0))
    if who == 'codex':
        return (at(p('M0 0V-14')+ball(0,-16,6,GOLD,4), 0,-25,sway*16)
                + box(-43,-9,86,24,GOLD,8) + box(-36,-27,72,57,c,16)
                + box(-28,-15,56,36,CREAM,12,4) + p('M-20 -21H-10',CREAM,3,CREAM))
    if who == 'dot':
        return (ball(0,0,36,c,5) + p('M-24 -17Q-17 -27 -5 -27', 'none',6,CREAM)
                + p('M-34 0C-42 -52 42 -52 34 0','none',6)
                + box(-41,-6,12,24,GOLD,6)+box(29,-6,12,24,GOLD,6))
    if who == 'gemini':
        return (p('M-2 -41 Q4 -45 11 -19 Q15 -14 37 -13 Q46 -10 26 6 Q21 11 27 30 '
                  'Q27 40 4 26 Q0 24 -5 26 Q-30 41 -27 29 Q-22 8 -28 5 Q-48 -12 -36 -13 '
                  'Q-11 -14 -10 -21Z', c) + at(gleam(0,0,11,BLUE),29,-29+sway*4,sway*12))
    if who == 'grok':
        return (ball(-26,-22,14,c,4)+ball(26,-22,14,c,4)+ball(-26,-22,7)+ball(26,-22,7)
                + p('M-39 6 Q-36 -30 0 -30 Q36 -30 39 6 L43 10 Q22 32 0 31 Q-24 32 -43 10Z',c)
                + p('M-35 -1Q-22 -13 0 -9Q22 -13 35 -1Q27 25 0 11Q-27 25 -35 -1',INK,0)
                + oval(-14,1,10,9,CREAM)+oval(14,1,10,9,CREAM)+oval(0,16,14,10,CREAM))
    if who == 'deepseek':
        return (at(p('M0 0Q-16 -2 -16 -18Q-5 -19 0 -11Q8 -22 18 -16Q15 -1 0 0Z',c),-31,-13,-30+sway*17)
                + p('M-41 -11 Q-27 -6 -21 -20 C-1 -45 41 -27 39 4 Q37 31 5 31 Q-40 29 -41 -11Z',c)
                + p('M-29 12Q0 24 33 8Q28 27 5 27Q-17 26 -29 12Z',CREAM,0)
                + p('M6 -37Q9 -44 16 -42M-2 -37Q-4 -42 -8 -41','none',4,BLUE))
    if who == 'qwen':
        return (at(p('M0 0L-25 -14L-10 5L-22 9L0 15Z',c),-18,-20,12*sway)
                + p('M-31 -6L-12 -34L23 -26L37 5L23 29L-17 29L-38 12Z',c)
                + p('M-28 4L-15 -12L16 -12L30 5L17 24L-16 24Z',CREAM,0)
                + p('M-12 -34L-6 -15L23 -26', 'none',3)
                + p('M-6 7L6 7L0 12Z',GOLD,2))
    if who == 'local':
        return (at(p('M0 0Q-24 3 -24 -15Q-8 -20 0 -5Q8 -21 25 -17Q20 4 0 0Z',MINT,4),
                   0,-25,12*sway) + p('M-33 10 Q-40 -26 0 -26 Q37 -26 33 10 Q29 33 0 33 Q-28 33 -33 10Z',c)
                + p('M-20 -13Q-16 -17 -10 -17','none',4,CREAM))
    if who == 'gpt':
        return (p('M-34 7C-42 -47 41 -47 34 8Q34 16 42 18Q44 34 24 27Q17 40 3 30'
                  'Q-13 40 -21 28Q-43 37 -42 18Q-34 15 -34 7Z',c)
                + ball(-16,-17,4,CREAM)+ball(-6,-21,3,CREAM)+ball(4,-17,2,CREAM))
    if who == 'mistral':
        return (p('M-31 21 C-52 17 -46 -10 -32 -12C-31 -27 -18 -31 -12 -26'
                  'C-1 -47 27 -34 27 -14C49 -14 49 18 31 20Q23 33 1 27Q-19 34 -31 21Z',c)
                + at(p('M-14 3H9Q19 3 16 -6Q13 -12 7 -8','none',5,RED),-4,-20,sway*6))
    if who == 'llama':
        return (at(oval(0,-11,7,17,c,4),-21,-16,-20+sway*9)+at(oval(0,-11,7,17,c,4),21,-16,20-sway*9)
                + p('M-29 7Q-35 -14 -26 -19Q-20 -31 -12 -25Q-4 -39 7 -29Q24 -35 29 -16'
                  'Q36 1 26 19Q20 33 0 33Q-28 33 -29 7Z',c)+oval(0,15,16,12,CREAM)+oval(0,9,5,3,INK))
    if who == 'kimi':
        return (p('M-35 -3L-32 -36Q-31 -41 -13 -24Q0 -27 13 -24Q32 -42 32 -34L35 -2'
                  'Q41 29 0 32Q-41 29 -35 -3Z',c)+oval(0,7,28,19,'#dedaff')
                + p('M-4 -23Q-6 -13 8 -16C-1 -5 -14 -15 -4 -23Z',GOLD,0)
                + p('M-29 8L-43 5M-29 13L-42 17M29 8L42 5M29 13L42 17','none',3))
    if who == 'copilot':
        return (p('M-34 0 Q-39 -33 -14 -25 Q0 -20 14 -25Q39 -33 34 0Q48 30 0 31Q-48 30 -34 0Z',c)
                + p('M-33 -9Q-19 -15 -2 -9Q19 -15 33 -9','none',7)
                + ball(-15,0,13,CREAM,4)+ball(15,0,13,CREAM,4)
                + p('M-27 -15L-17 -19M27 -15L17 -19','none',4,CREAM))
    if who == 'perplexity':
        return (p('M-36 -8L-35 -35L-17 -25Q0 -30 17 -25L35 -35L36 -7Q39 34 0 34Q-39 34 -36 -8Z',c)
                + ball(-15,-1,15,CREAM,4)+ball(15,-1,15,CREAM,4)
                + p('M-6 9L6 9L0 17Z',GOLD,3))
    if who == 'glm':
        return (at(p('M-15 -11Q-20 -30 -13 -38M16 -11Q21 -30 15 -38','none',4)
                   +ball(-13,-38,5)+ball(15,-38,5),0,0,sway*7)
                + oval(0,1,38,33,c,5)+oval(0,-22,11,8,GOLD,3)
                + ball(-20,-19,5)+ball(18,-20,5)+oval(0,8,31,20,CREAM,4))
    if who == 'gemma':
        return (p('M-40 -9L-22 -31L20 -31L40 -9L11 33H-11Z',c)
                + p('M-40 -9H40M-22 -31L-14 -9L0 -31L15 -9L20 -31','none',3.3)
                + p('M-22 -27L-34 -12L-20 -13Z M3 -27L14 -13L17 -27Z',CREAM,0)
                + at(gleam(0,0,9),32,-29+sway*4,12*sway))
    raise ValueError(who)
