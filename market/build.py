"""The icon market: one small file per icon in market/entries/, so two people's additions never clash.

    python3 -B market/build.py --check   check every entry (contributors run this)
    python3 -B market/build.py --showcase   write the hosted page with GitHub file links to stdout
    python3 -B market/build.py           write catalogue.json (the database) and index.html (the page)
"""
import html
import io
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'icons'))
from update import check_text, check_webp                      # noqa: E402  same safety rules as the library
try:
    from PIL import Image
except ImportError:                                            # never skip the picture check
    raise SystemExit('this check needs Pillow: pip install "Pillow>=11"')

WORD = re.compile(r'[a-z0-9]+(-[a-z0-9]+)*')
FIELDS = {'title', 'about', 'words', 'author', 'license', 'file'}
MAX_ENTRY, MAX_PICTURE = 4_096, 512_000                        # bytes, checked before a file is read
MAX_SIDE, MAX_FRAMES = 512, 120


def chunks(data):
    """The (kind, body) pieces of a WebP. Refuses a piece that is cut short or has bytes left over."""
    at = 0
    while at < len(data):
        length = int.from_bytes(data[at + 4:at + 8], 'little')
        if at + 8 + length > len(data):
            raise ValueError('a piece of the WebP is cut short')
        yield data[at:at + 4], data[at + 8:at + 8 + length]
        at += 8 + length + length % 2


def once(pairs):
    """A repeated field would hide its first value from the page but keep it in the file."""
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError('a field is repeated')
    return dict(pairs)


def check_picture(file):
    """A small, square, endless animation whose every frame holds a picture and nothing else."""
    if file.stat().st_size > MAX_PICTURE:
        raise ValueError(f'the WebP is over {MAX_PICTURE:,} bytes')
    data = file.read_bytes()
    check_webp(data)
    parts = list(chunks(data[12:]))
    layout = [(kind, len(body)) for kind, body in parts[:2]]
    frames = [body for kind, body in parts[2:] if kind == b'ANMF']
    if layout != [(b'VP8X', 10), (b'ANIM', 6)] or len(frames) != len(parts) - 2:
        raise ValueError('only the two animation headers and the frames are allowed, no colour profile or extras')
    side = int.from_bytes(parts[0][1][4:7], 'little') + 1
    if not 0 < side <= MAX_SIDE or len(frames) > MAX_FRAMES:
        raise ValueError(f'at most {MAX_SIDE} px and {MAX_FRAMES} frames')
    for body in frames:                                        # 16 bytes of header, then the picture
        if [kind for kind, _ in chunks(body[16:])] not in ([b'VP8 '], [b'VP8L'], [b'ALPH', b'VP8 ']):
            raise ValueError('a frame is empty or holds something besides its picture')
    try:
        with Image.open(io.BytesIO(data)) as image:
            for n in range(len(frames)):
                image.seek(n)
                image.load()
    except (OSError, EOFError, SyntaxError) as error:
        raise ValueError(f'a frame cannot be opened: {error}')


def load(folder=HERE / 'entries'):
    """Every entry in one folder, checked. Stops with all problems at once."""
    out, problems = [], []
    for extra in sorted(p.name for p in folder.iterdir() if p.suffix not in ('.json', '.webp')):
        problems.append(f'{extra}: only .json and .webp files belong here')
    for path in sorted(folder.glob('*.json')):
        name = path.stem
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_ENTRY:
                problems.append(f'{name}: the entry must be a plain file of at most {MAX_ENTRY:,} bytes')
                continue
            data = path.read_bytes()
            check_text(path.name, data)
            e = json.loads(data, object_pairs_hook=once)
            check_text(path.name, json.dumps(e, ensure_ascii=False).encode())   # again, with \u escapes undone
            if not WORD.fullmatch(name):
                problems.append(f'{name}: use small letters, digits and hyphens')
            if not isinstance(e, dict) or set(e) != FIELDS:
                problems.append(f'{name}: needs exactly these fields: {", ".join(sorted(FIELDS))}')
                continue
            if not all(isinstance(e[k], str) and e[k] for k in FIELDS - {'words'}):
                problems.append(f'{name}: every field but words must be text')
                continue
            if not (isinstance(e['words'], list) and e['words'] and
                    all(isinstance(w, str) and WORD.fullmatch(w) for w in e['words'])):
                problems.append(f'{name}: words must be a list of small-letter keywords')
                continue
            if e['license'] != 'CC0-1.0':
                problems.append(f'{name}: license must be CC0-1.0')
            own = e['file'] == f'{name}.webp'
            file = folder / e['file'] if own else ROOT / e['file']
            if not own and not re.fullmatch(rf'(icons/{name}|samples/{name}/out)/{name}\.webp', e['file']):
                problems.append(f'{name}: file must be {name}.webp next to the entry')
            elif file.is_symlink() or not file.is_file():
                problems.append(f'{name}: missing {e["file"]}')
            else:
                check_picture(file)
                out.append(dict(name=name, **e, path=file.relative_to(ROOT).as_posix() if file.is_relative_to(ROOT) else str(file)))
        except (ValueError, RecursionError, SystemExit) as error:               # bad JSON, or a refusal from the library rules
            problems.append(f'{name}: not accepted ({error})')
    used = {e['file'] for e in out}
    problems += [f'{p.name}: picture without an entry' for p in sorted(folder.glob('*.webp')) if p.name not in used]
    if problems:
        raise SystemExit('\n'.join(problems))
    return out


INDUSTRIES = {
    'Care and education': 'hospital dental veterinary pharmacy mental-health accessibility fitness education childcare library community',
    'Digital and business': 'developer ai devops security finance legal hr marketing design production support',
    'Field operations': 'climate farming manufacturing construction logistics aerospace maritime property hospitality kitchen infrastructure',
}
MASCOTS = '16-mascots.txt'
LATEST = {'17-software.txt', '18-cloud-data-security.txt', MASCOTS}
TOPICS = ('design', 'nature', 'food', 'travel', 'ai', 'developer', 'music', 'sports', 'home', 'tools', 'fashion',
          'games', 'art', 'science',
          'cloud', 'data', 'security', 'marketing', 'sales', 'finance', 'healthcare')


def topics(entries):
    """The chosen TOPICS first, then words that at least two icons share, most used first; words picking the
    same icons give one button. Limit to the size of TOPICS."""
    found = {}
    for x in entries:
        for w in x['words']:
            found.setdefault(w, set()).add(x['name'])
    out, seen = [], []
    for word, names in sorted(found.items(), key=lambda item: (item[0] not in TOPICS, TOPICS.index(item[0])
                                                               if item[0] in TOPICS else -len(item[1]), item[0])):
        if len(names) > 1 and names not in seen:
            out.append(word)
            seen.append(names)
    return out[:len(TOPICS)]


def paper(path):
    """The corner colour of a picture, so the card around it can be filled with the same."""
    try:
        with Image.open(ROOT / path) as image:
            r, g, b, a = image.convert('RGBA').getpixel((2, 2))
    except (OSError, IndexError):
        return '#fffdf7'
    return f'#{r:02x}{g:02x}{b:02x}' if a == 255 else '#fffdf7'


def stills(entries):
    """Export the first frame as a PNG avatar and a compact WebP preview."""
    avatars = HERE / 'avatars'
    avatars.mkdir(exist_ok=True)
    folder = HERE / 'stills'
    folder.mkdir(exist_ok=True)
    for x in entries:
        with Image.open(ROOT / x['path']) as image:
            first = image.convert('RGBA')
        first.save(avatars / f'{x["name"]}.png')
        first.thumbnail((384, 384))
        first.save(folder / f'{x["name"]}.webp', quality=90, method=6)
    current = {x['name'] for x in entries}
    for old in [*folder.glob('*.webp'), *avatars.glob('*.png')]:
        if old.stem not in current:
            old.unlink()


def sources():
    """Set icons are one line each in market/source/sets: name -> that file."""
    return {line.split('|')[0]: f.relative_to(ROOT).as_posix()
            for f in sorted((HERE / 'source' / 'sets').glob('*.txt'))
            for line in f.read_text().splitlines() if '|' in line and not line.startswith(('@', '#'))}


def source(x, drawn):
    """Where the code that draws and moves one icon is kept, as a path in the repository ('' if unknown)."""
    name = x['name']
    if x['path'].startswith(('icons/', 'samples/')):
        return '/'.join(x['path'].split('/')[:2])
    if name in drawn:
        return drawn[name]
    if name == 'server-care':
        return 'market/source/server_care.py'
    if name.startswith(('letter-', 'letters-')):
        return 'market/source/letters.py'
    return ''


def page(entries, *, showcase=False):
    e = html.escape
    cards = []
    drawn = sources()
    sectors = json.loads((HERE / 'industries.json').read_text(), object_pairs_hook=once)
    groups = {key: 0 for group in INDUSTRIES.values() for key in group.split()}
    latest = {x['name'] for x in entries if Path(drawn.get(x['name'], '')).name in LATEST}
    mascots = {n for n in latest if Path(drawn[n]).name == MASCOTS}
    featured = ('claude-fox', 'codex-terminal', 'chatgpt-sprout', 'gemini-twins', 'dot-beats', 'grok-racer',
                'bell-hop', 'pet-playtime', 'orbital-satellite', 'savings-goal', 'pollinator', 'math-tutor',
                'brush-stroke', 'solar-yield', 'meditation-timer', 'vocal-recording', 'parcel-van', 'tooth-crown',
                'prompt-coach', 'pizza-delivery', 'key-vault', 'kitten', 'contract-redline', 'release-rocket')
    priority = {name: i for i, name in enumerate(featured)}
    prefix = 'https://github.com/varunmoka28/inkhop/blob/main/' if showcase else '../'
    action = 'Open WebP on GitHub' if showcase else 'Download WebP'
    attrs = 'target="_blank" rel="noopener"' if showcase else 'download'
    copy = 'Copy link' if showcase else 'Copy agent prompt'
    for x in sorted(entries, key=lambda x: priority.get(x['name'], len(featured))):
        src = e(prefix + x['path'])
        tags = ' '.join(x['words']) + (' @latest' if x['name'] in latest else '')
        if x['name'] in mascots:
            tags += ' @mascots'
        keys = sectors.get(x['name'], [])
        for key in keys:
            if key not in groups or keys.count(key) != 1:
                raise ValueError(f"{x['name']}: unknown or repeated industry {key}")
            groups[key] += 1
        industry = ' '.join(keys)
        text = e(' '.join([x['name'], x['title'], x['author'], *x['words']]).lower())
        cards.append(f'<article data-n="{e(x["name"])}" data-t="{text}" data-w="{e(tags)}" '
                     f'data-i="{e(industry)}" data-f="{e(x["path"])}" data-s="{e(source(x, drawn))}">'
                     f'<button type="button" class="art" style="background:{paper(x["path"])}" disabled '
                     f'aria-label="Play motion: {e(x["title"])}" aria-describedby="d-{e(x["name"])}" aria-pressed="false">'
                     f'<img id="d-{e(x["name"])}" src="../market/stills/{e(x["name"])}.webp" alt="{e(x["about"])}" '
                     f'width="192" height="192" loading="lazy"></button>'
                     f'<h3>{e(x["title"])}</h3>'
                     f'<a class="button" href="{src}" {attrs} title="{action}" aria-label="{action}: {e(x["title"])}">{action}</a>'
                     f'<button type="button" class="button agent needs-js" title="{copy}" aria-label="{copy}: {e(x["title"])}">'
                     f'{copy}</button></article>')
    buttons = ''.join(f'<button type="button" data-w="{e(w)}" aria-pressed="false">{e("AI" if w == "ai" else w.capitalize())}</button>'
                      for w in topics(entries))
    if latest:
        buttons = '<button type="button" data-w="@latest" aria-pressed="false">Latest</button>' + buttons
    if mascots:
        buttons = '<button type="button" data-w="@mascots" aria-pressed="false">AI mascots</button>' + buttons
    labels = {'ai': 'AI', 'hr': 'HR', 'devops': 'DevOps', 'production': 'Media production',
              'kitchen': 'Restaurants', 'support': 'Customer support', 'property': 'Real estate'}
    options = []
    for group, keys in INDUSTRIES.items():
        words = [key for key in keys.split() if groups[key]]
        if not words:
            continue
        options.append(f'<optgroup label="{e(group)}">')
        for word in sorted(words, key=lambda w: labels.get(w, w).lower()):
            label = labels.get(word, word.replace('-', ' ').capitalize())
            options.append(f'<option value="{e(word)}">{e(label)} ({groups[word]})</option>')
        options.append('</optgroup>')
    count = f'{len(entries):,} icon' + ('' if len(entries) == 1 else 's')
    return ((HERE / 'template.html').read_text().replace('<!--TOPICS-->', buttons)
            .replace('<!--INDUSTRIES-->', ''.join(options))
            .replace('<!--MODE-->', 'showcase' if showcase else 'local')
            .replace('<!--MASCOT_COUNT-->', str(len(mascots)))
            .replace('<!--TOTAL-->', f'{len(entries):,}').replace('<!--COUNT-->', count).replace('<!--CARDS-->', '\n'.join(cards)))


if __name__ == '__main__':
    entries = load()
    if '--showcase' in sys.argv:
        print(page(entries, showcase=True), end='')
        sys.exit()
    if '--check' not in sys.argv:
        (HERE / 'catalogue.json').write_text(json.dumps(entries, indent=1) + '\n')
        stills(entries)
        (HERE / 'index.html').write_text(page(entries))
    print(f'ok, {len(entries)} icons')
