"""Keep the public icon library in step. It copies, checks and lists files; it never uploads anything.

    python3 -B icons/update.py add NAME --webp FILE [--svg FILE] [--source FILE | --recipe FILE]
                                        [--title TEXT] [--about TEXT]
    python3 -B icons/update.py index
    python3 -B icons/update.py pending --base COMMIT [--docs] [--tree FILE] [--base-tree FILE]

add      puts a new or revised icon into the library. Running it again with the same files changes nothing.
index    rewrites icons/README.md from index.json.
pending  checks the whole library, then compares it with the public main branch. COMMIT is the full id of the
         main commit your copy started from. --docs compares README.md and skills/inkhop/SKILL.md instead.
         Exit 0: nothing waiting. Exit 1: the listed files are waiting to be uploaded.
         Exit 2: refused or not checked. Exit 3: main has something your copy does not, publish nothing.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(os.path.abspath(__file__)).parent         # not resolved, so that a linked icons/ is seen
ROOT = HERE.parent
TREE_URL = 'https://api.github.com/repos/varunmoka28/inkhop/git/trees/{}?recursive=1'
CORE = {'index.json', 'README.md', 'LICENSE.md', '_kit.py', 'build.py', 'update.py'}
DOCS = ['README.md', 'skills/inkhop/SKILL.md']        # outside icons/, compared only with --docs
NAME = re.compile(r'[a-z0-9]+(-[a-z0-9]+)*')
PRIVATE = re.compile(r'/var/lib/|/home/|/Users/|[\w.+-]+@[\w-]+\.[a-z]{2,}|ghp_[A-Za-z0-9]{20}|github_pat_|'
                     r'sk-[A-Za-z0-9_-]{20}|BEGIN [A-Z ]*PRIVATE KEY|openbot-thread-')
ACTIVE_SVG = re.compile(r'<script|<!DOCTYPE|<!ENTITY|<foreignObject|<image|href\s*=\s*[\'"](?!#)|'
                        r'url\((?![\'"]?#)|\son\w+\s*=', re.I)


def stop(message):
    print('REFUSED: ' + message, file=sys.stderr)
    raise SystemExit(2)


def check_webp(data):
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP' or int.from_bytes(data[4:8], 'little') + 8 != len(data):
        stop('not a complete WebP file')
    if len(data) > 512_000:
        stop('the WebP is over 512,000 bytes')
    at, kinds, size, loop = 12, [], None, None
    while at + 8 <= len(data):
        kind, length = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], 'little')
        body = data[at + 8:at + 8 + length]
        kinds.append(kind)
        if kind == b'VP8X':
            size = tuple(int.from_bytes(body[i:i + 3], 'little') + 1 for i in (4, 7))
        if kind == b'ANIM':
            loop = int.from_bytes(body[4:6], 'little')
        at += 8 + length + length % 2
    if set(kinds) - {b'VP8X', b'ICCP', b'ANIM', b'ANMF'}:
        stop('the WebP holds extra chunks, such as metadata')
    if not size or size[0] != size[1] or loop != 0 or kinds.count(b'ANMF') < 2:
        stop('the WebP must be square, animated and loop for ever')


def check_text(label, data):
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        stop(f'{label} is not UTF-8 text')
    if PRIVATE.search(text):
        stop(f'{label} holds a private path, address, thread id or key')
    if label.endswith('.svg') and ACTIVE_SVG.search(text):
        stop(f'{label} holds a script or an outside reference')


def plain_file(path, label):
    """Refuse links: reading or writing through one can leave the library."""
    if path.is_symlink():
        stop(f'{label} is a link')
    if not path.is_file():
        stop(f'{label} is missing or is not a plain file')
    if path.stat().st_nlink > 1:
        stop(f'{label} is a hard link')


def snapshot():
    """Every file and folder in icons/, as ({name: bytes}, {folder names})."""
    if HERE.is_symlink() or not HERE.is_dir():
        stop('icons/ must be a real folder, not a link')
    files, folders = {}, set()
    for path in sorted(HERE.rglob('*')):
        parts = path.relative_to(HERE).parts
        rel = '/'.join(parts)
        if path.is_symlink():
            stop(f'icons/{rel} is a link')
        if '__pycache__' in parts:
            continue
        if path.is_dir():
            folders.add(rel)
        else:
            plain_file(path, f'icons/{rel}')
            files[rel] = path.read_bytes()
    return files, folders


def parse_index(data):
    try:
        items = json.loads(data.decode('utf-8'))
    except ValueError:
        stop('icons/index.json is not valid JSON')
    if not isinstance(items, list) or not items:
        stop('icons/index.json must be a list with at least one icon')
    seen = set()
    for e in items:
        if not isinstance(e, dict) or set(e) != {'name', 'title', 'about'} \
                or not all(isinstance(v, str) and v.strip() for v in e.values()):
            stop('every index entry needs exactly a name, a title and an about line')
        if not NAME.fullmatch(e['name']):
            stop(f'index name {e["name"]!r} is not small letters, digits and hyphens')
        if e['name'] in seen:
            stop(f'{e["name"]} is in the index twice')
        seen.add(e['name'])
        for text in (e['title'], e['about']):
            if PRIVATE.search(text) or re.search(r'[<>|"\r\n]', text):
                stop(f'{e["name"]}: title and about must be one plain public line')
    return items


def validate(files, folders, gallery=True):
    """Refuse an incomplete or inconsistent library. Returns the index entries."""
    for rel in sorted(CORE if gallery else CORE - {'README.md'}):
        if rel not in files:
            stop(f'icons/{rel} is missing')
    items = parse_index(files['index.json'])
    names = {e['name'] for e in items}
    expected = set(CORE)
    for n in sorted(names):
        for rel in (f'{n}/{n}.webp', f'{n}/{n}.svg'):
            if rel not in files:
                stop(f'icons/{rel} is missing')
        sources = [rel for rel in (f'{n}/{n}.json', f'{n}/source.py') if rel in files]
        if len(sources) != 1:
            stop(f'{n} needs exactly one of {n}.json and source.py, found {len(sources)}')
        expected |= {f'{n}/{n}.webp', f'{n}/{n}.svg', sources[0]}
    for rel in sorted(set(files) - expected):
        stop(f'icons/{rel} is not an expected library file')
    for rel in sorted(folders - names):
        stop(f'icons/{rel}/ is a folder that is not in the index')
    for rel, data in sorted(files.items()):
        if rel.endswith('.webp'):
            check_webp(data)
        elif rel != 'update.py':                  # this file holds the patterns themselves
            check_text(rel, data)
    for n in sorted(names):
        if f'{n}/{n}.json' in files:
            try:
                drawing = json.loads(files[f'{n}/{n}.json']).get('drawing')
            except (ValueError, AttributeError):
                stop(f'{n}.json is not a recipe')
            if drawing != f'{n}.svg':
                stop(f'the recipe must name {n}.svg as its drawing')
    if gallery and files['README.md'] != readme(items, files):
        stop('icons/README.md does not match index.json; run: python3 -B icons/update.py index')
    return items


def readme(items, files):
    lines = ['# Channel icons', '',
             'Hand-drawn icons that move, made for channel pictures. The artwork is [CC0](LICENSE.md): use it for anything.',
             '', '| Preview | Icon | Files |', '|---|---|---|']
    for e in items:
        n = e['name']
        extra = f'[recipe]({n}/{n}.json)' if f'{n}/{n}.json' in files else f'[source]({n}/source.py)'
        lines.append(f'| <img src="{n}/{n}.webp" width="96" alt="{e["about"]}"> | **{e["title"]}**<br>{e["about"]} | '
                     f'[WebP]({n}/{n}.webp) · [SVG]({n}/{n}.svg) · {extra} |')
    lines += ['', 'Each picture rests on its first frame for a few seconds, moves, and repeats.', '',
              '## Use an icon', '',
              'Download the WebP and set it as the channel picture. Some apps show only the still first frame.', '',
              '## Change an icon', '',
              'Icons with a `source.py` are drawn with the Linux libraries librsvg, cairo and libwebp. '
              '`branching-flask` needs `resvg_py==0.6.0` and Pillow instead. Recipe icons use Inkhop itself.', '',
              'Edit the source, then rebuild into a scratch folder and look at the result.', '',
              '```sh', 'python3 -B icons/build.py NAME --out motion-out/NAME', '```', '',
              'For `two-bubbles`, `puzzle-hands` and `marker-pencil`, the SVG is the drawing that '
              '`source.py` moves. For the other `source.py` icons the drawing lives in the code and the SVG is an '
              'exported still. A rebuild can differ by a few pixels with other library versions, so the published WebP '
              'is kept as approved until you replace it.', '',
              '## Add or revise (required after every new or changed channel icon)', '',
              'Start from a fresh copy of the current public `main` and note its full commit id.', '',
              '```sh',
              'git rev-parse HEAD',
              'python3 -B icons/update.py add NAME --webp FILE --svg FILE --source FILE --title "TITLE" --about "ONE LINE"',
              'python3 -B icons/update.py pending --base COMMIT', '```', '',
              'Use `--recipe FILE` instead of `--source` for an Inkhop recipe. Use generic artwork names, never the name '
              'of a private channel. `pending` checks the library and lists the files to upload. Publish only those, '
              'after review, then run it again with the same commit: it must report nothing waiting. If it says STALE, '
              'publish nothing: start again from a fresh copy and have the change reviewed again. It never uploads or '
              'deletes.', '']
    return '\n'.join(lines).encode()


def write(path, data, changed):
    if not path.is_file() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        changed.append(path.relative_to(ROOT).as_posix())


def add(a):
    if not NAME.fullmatch(a.name):
        stop('use a generic name of small letters, digits and hyphens')
    files, folders = snapshot()
    if 'index.json' not in files:
        stop('icons/index.json is missing')
    items = parse_index(files['index.json'])
    old = next((e for e in items if e['name'] == a.name), None)
    if not old and (a.name in folders or a.name in files):
        stop(f'icons/{a.name} already exists but is not in the index')
    title, about = a.title or (old or {}).get('title'), a.about or (old or {}).get('about')
    if not title or not about:
        stop('a new icon needs --title and --about')
    incoming = {}
    for given, filename in ((a.webp, f'{a.name}.webp'), (a.svg, f'{a.name}.svg'),
                            (a.source, 'source.py'), (a.recipe, f'{a.name}.json')):
        if given:
            plain_file(Path(given), filename)
            incoming[f'{a.name}/{filename}'] = Path(given).read_bytes()
    entry = {'name': a.name, 'title': title, 'about': about}
    items = [entry if e['name'] == a.name else e for e in items] if old else items + [entry]
    planned = {**files, **incoming, 'index.json': (json.dumps(items, indent=1) + '\n').encode()}
    planned['README.md'] = readme(items, planned)
    validate(planned, folders | {a.name})         # the whole result is checked before the first write
    changed = []
    for rel in [*incoming, 'index.json', 'README.md']:
        write(HERE / rel, planned[rel], changed)
    print('\n'.join('changed ' + c for c in changed) if changed else 'no changes')


def index():
    files, folders = snapshot()
    items = validate(files, folders, gallery=False)
    changed = []
    write(HERE / 'README.md', readme(items, files), changed)
    print('changed ' + changed[0] if changed else 'no changes')


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def read_tree(commit, saved):
    if saved:
        tree = json.loads(Path(saved).read_text())
    else:
        with urllib.request.urlopen(TREE_URL.format(commit), timeout=30) as reply:
            tree = json.load(reply)
    if tree.get('truncated') or not tree['tree']:
        raise ValueError('incomplete file list')
    return {t['path']: t['sha'] for t in tree['tree'] if t['type'] != 'tree'}


def pending(a):
    if not re.fullmatch(r'[0-9a-f]{40}', a.base):
        stop('--base must be the full 40-character id of the main commit you started from')
    files, folders = snapshot()
    validate(files, folders)
    local = {'icons/' + rel: blob(data) for rel, data in files.items()}
    if a.docs:
        local = {}
        for rel in DOCS:
            for part in Path(rel).parents:
                if (ROOT / part).is_symlink():
                    stop(f'{part.as_posix()} is a link')
            plain_file(ROOT / rel, rel)
            data = (ROOT / rel).read_bytes()
            check_text(rel, data)
            local[rel] = blob(data)
    try:
        remote = read_tree('main', a.tree)
        base = read_tree(a.base, a.base_tree)
    except Exception as error:
        print(f'NOT CHECKED: GitHub file lists could not be read ({type(error).__name__}).', file=sys.stderr)
        return 2
    paths = set(local) | (set() if a.docs else {p for p in remote if p.startswith('icons/')})
    upload, stale = [], []
    for path in sorted(paths):
        ours, theirs, started = local.get(path), remote.get(path), base.get(path)
        if ours == theirs:
            continue
        if ours is None:
            stale.append(f'only on main: {path}')
        elif theirs == started:                   # main has not touched it, so the difference is ours
            upload.append(path)
        elif ours == started:
            stale.append(f'newer on main: {path}')
        else:
            stale.append(f'changed here and on main: {path}')
    if stale:                                     # list nothing to upload from an out-of-date copy
        print('\n'.join(stale), file=sys.stderr)
        print('STALE: publish nothing. Start again from a fresh copy of main.', file=sys.stderr)
        return 3
    for path in upload:
        print(path)
    print(f'{len(upload)} of {len(local)} files waiting to be uploaded' if upload else
          f'nothing waiting: all {len(local)} files match public main', file=sys.stderr)
    return 1 if upload else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('add')
    p.add_argument('name')
    p.add_argument('--webp', required=True)
    for flag in ('--svg', '--source', '--recipe', '--title', '--about'):
        p.add_argument(flag)
    commands.add_parser('index')
    p = commands.add_parser('pending')
    p.add_argument('--base', required=True, help='full id of the main commit this copy started from')
    p.add_argument('--docs', action='store_true', help='compare the two documents outside icons/ instead')
    p.add_argument('--tree', help='a saved GitHub tree reply for main, instead of reading it now')
    p.add_argument('--base-tree', help='a saved GitHub tree reply for COMMIT, instead of reading it now')
    a = parser.parse_args()
    if a.command == 'add':
        add(a)
    elif a.command == 'index':
        index()
    else:
        return pending(a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
