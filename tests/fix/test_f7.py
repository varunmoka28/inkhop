"""Fault 7. Pass mark: tests/test_make_check.py fails on a copy where the A6 share check always passes."""
import shutil
import subprocess
import sys

from common import *  # noqa: F403

t = tmp("f7") / "repo"
for part in ("inkhop", "tests", "samples"):
    shutil.copytree(ROOT / part, t / part, ignore=shutil.ignore_patterns("__pycache__"))
(t / ".tmp").mkdir()
code_file = t / "inkhop" / "marks.py"
source = code_file.read_text()
needle = 'return peak >= LIMITS["a6_share"]'
expect("the share check is where expected", source.count(needle) == 1)
code_file.write_text(source.replace(needle, "return True"))
p = subprocess.run([sys.executable, "-B", "tests/test_make_check.py"], cwd=t, capture_output=True, text=True)
bad = [x for x in p.stdout.splitlines() if x.startswith(("ok   A6", "FAIL ", "RESULT"))]
expect("the 1.3 tests notice the broken share check", p.returncode == 1,
       f"1.3 tests exit {p.returncode}: " + " | ".join(x[:70] for x in bad))
done()
