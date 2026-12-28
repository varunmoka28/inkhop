"""Rebuild one icon from its source into a scratch folder. The published files are never touched.

    python3 -B icons/build.py NAME [--out DIR]
"""
import argparse
import importlib.util
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True                        # no __pycache__ inside the library
HERE = Path(os.path.abspath(__file__)).parent         # not resolved, so that a linked icons/ is seen
sys.path.insert(0, str(HERE))
from update import parse_index, snapshot              # noqa: E402


def build(name, out):
    files, _ = snapshot()                             # refuses any link in the library
    if 'index.json' not in files:
        raise SystemExit('icons/index.json is missing')
    if name not in {e['name'] for e in parse_index(files['index.json'])}:
        raise SystemExit(f'{name!r} is not an icon in icons/index.json')
    folder, out, library = HERE / name, Path(out).resolve(), HERE.resolve()
    if out == library or library in out.parents or out in library.parents:
        raise SystemExit('choose an output folder outside icons/ that does not contain it')
    sources = [folder / f for f in ('source.py', f'{name}.json') if f'{name}/{f}' in files]
    if len(sources) != 1:
        raise SystemExit(f'{name} needs exactly one of {name}.json and source.py, found {len(sources)}')
    if f'{name}/{name}.svg' not in files:
        raise SystemExit(f'icons/{name}/{name}.svg is missing')
    out.mkdir(parents=True, exist_ok=True)
    for path in out.rglob('*'):                       # a link here could make a write land in the library
        if path.is_symlink() or path.is_file() and path.stat().st_nlink > 1:
            raise SystemExit(f'the output folder holds a link: {path.name}')
    if sources[0].name == 'source.py':
        spec = importlib.util.spec_from_file_location('icon_source', sources[0])
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.build(out / f'{name}.webp')
    else:
        sys.path.insert(0, str(HERE.parent))
        from inkhop.cli import main
        code = main(['make', str(sources[0]), '--out', str(out)])
        if code:
            raise SystemExit(code)
    print(out / f'{name}.webp')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--out')
    args = parser.parse_args()
    build(args.name, args.out or HERE.parent / 'motion-out' / args.name)
