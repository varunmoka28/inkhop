"""Round 2, safety. Pass mark: a small drawing with a deep or many-fold clip path chain ends within
20 seconds with exit code 1 and one REFUSED line; a drawing with a few clip paths is still accepted."""
import subprocess
import sys
import time

from common import BIG, HEAD, ROOT, SLIDE, done, expect, make, status, tmp

folder = tmp("r2c")


def chain(levels, each, how='clip-path="url(#c{})"'):
    out = '<defs><clipPath id="c0"><rect width="100" height="100"/></clipPath>'
    for n in range(1, levels):
        ref = how.format(n - 1)
        out += f'<clipPath id="c{n}">' + f'<rect width="100" height="100" {ref}/>' * each + "</clipPath>"
    return HEAD + out + f'</defs><g {how.format(levels - 1)}>' + BIG + "</g></svg>"


def run(name, text):
    d = folder / name
    d.mkdir()
    (d / "d.svg").write_text(text)
    (d / "r.json").write_text('{"version":1,"name":"x","drawing":"d.svg","frames":25,"rest_ms":9900,'
                              '"tracks":[{"parts":["big"],"y":[[0,0],[12,10],[25,0]]}]}')
    start = time.time()
    try:
        p = subprocess.run([sys.executable, "-B", "-m", "inkhop", "make", str(d / "r.json"), "--out",
                            str(d / "out")], cwd=ROOT, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return None, "no answer in 20 s", 20
    return p.returncode, (p.stdout + p.stderr).strip(), time.time() - start


for name, text in (("chain", chain(11, 8)), ("style", chain(11, 8, 'style="clip-path : url(#c{})"')),
                   ("quoted", chain(9, 8, "clip-path=\"url('#c{}')\"")), ("long", chain(30, 2))):
    code, out, spent = run(name, text)
    expect(f"clip chain '{name}' ({len(text)} bytes): one REFUSED line in time",
           code == 1 and out.startswith("REFUSED:") and "\n" not in out, f"{spent:.1f} s {out[:90]}")
loop = HEAD + '<defs><clipPath id="a" clip-path="url(#a)"><rect width="9" height="9"/></clipPath></defs>' \
    '<g clip-path="url(#a)">' + BIG + "</g></svg>"
code, out, spent = run("loop", loop)
expect("clip path that refers to itself: refused", code == 1 and out.startswith("REFUSED:"), out[:90])
code, out, _ = make(folder, "few", chain(3, 1), SLIDE)
expect("three clip paths: still made and passing", code == 0 and status(out, "A8") == "PASS", out.strip()[-120:])
done()
