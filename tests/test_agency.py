"""Archon agency: only the assigned skills, nothing outside --out, and regions that follow use."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHONS = ["venti", "zhongli", "raiden", "nahida", "furina", "mavuika", "tsaritsa"]


def run(*args):
    return subprocess.run([sys.executable, "-B", "-m", "inkhop", "agency", *map(str, args)], cwd=ROOT,
                          capture_output=True, text=True, timeout=120)


def snapshot(folder):
    return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


class Agency(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.top = Path(self.temp.name)
        self.out = self.top / "agents"

    def create(self, archon, name, *extra, requirements="Keep the list.", out=None):
        return run("create", archon, "--name", name, "--requirements", requirements,
                   "--out", out or self.out, *extra)

    def manifest(self, name):
        return json.loads((self.out / name / "agent.json").read_text(encoding="utf-8"))

    def active(self):
        done = run("list", "--out", self.out)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual([line.split()[0] for line in lines], ARCHONS)
        return [line.split()[0] for line in lines if line.split()[-1] == "active"]

    def test_each_agent_holds_only_the_skills_passed(self):
        self.assertEqual(self.create("zhongli", "One", "--skill", "sql", "--skill", "excel").returncode, 0)
        self.assertEqual(self.create("zhongli", "Two", "--skill", "ffmpeg").returncode, 0)
        self.assertEqual(self.create("zhongli", "Three").returncode, 0)
        self.assertEqual(self.manifest("One")["skills"], ["sql", "excel"])
        self.assertEqual(self.manifest("Two")["skills"], ["ffmpeg"])
        self.assertEqual(self.manifest("Three")["skills"], [])
        self.assertNotIn("ffmpeg", (self.out / "One" / "AGENTS.md").read_text())
        self.assertIn("No technical skills are assigned.", (self.out / "Three" / "AGENTS.md").read_text())

    def test_manifest_and_instructions(self):
        done = self.create("nahida", "Study Buddy", requirements="Explain things.\n## Not a heading")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.manifest("Study Buddy"), {
            "name": "Study Buddy", "archon": "nahida", "region": "Sumeru",
            "requirements": "Explain things.\n## Not a heading", "skills": []})
        text = (self.out / "Study Buddy" / "AGENTS.md").read_text()
        self.assertIn("> ## Not a heading", text)
        self.assertEqual(sorted(p.name for p in (self.out / "Study Buddy").iterdir()), ["AGENTS.md", "agent.json"])

    def test_invalid_input_exits_1_and_writes_nothing(self):
        cases = [("paimon", "A"), ("venti", "../A"), ("venti", "a/b"), ("venti", ".."), ("venti", ""),
                 ("venti", "A\n"), ("venti", str(self.top / "A"))]
        for archon, name in cases:
            with self.subTest(name=name):
                self.assertEqual(self.create(archon, name).returncode, 1)
        self.assertEqual(self.create("venti", "A", requirements="  ").returncode, 1)
        self.assertEqual(self.create("venti", "A", "--skill", "").returncode, 1)
        self.assertEqual(self.create("venti", "A", "--skill", "x\n## Skills").returncode, 1)
        self.assertEqual(run("create", "venti", "--name", "A", "--requirements", "x", "--out", "").returncode, 1)
        self.assertFalse((ROOT / "A").exists())
        self.assertEqual(list(self.top.iterdir()), [])

    def test_existing_folder_link_or_file_is_left_alone(self):
        self.assertEqual(self.create("venti", "A").returncode, 0)
        elsewhere = self.top / "elsewhere"
        elsewhere.mkdir()
        (self.out / "Linked").symlink_to(elsewhere)
        (self.out / "Dangling").symlink_to(self.top / "missing")
        (self.out / "Plain").write_text("mine")
        before = snapshot(self.top)
        for name in ("A", "Linked", "Dangling", "Plain"):
            with self.subTest(name=name):
                done = self.create("furina", name)
                self.assertEqual(done.returncode, 1)
                self.assertIn("already exists", done.stderr)
        self.assertEqual(self.create("venti", "B", out=self.out / "Plain").returncode, 1)
        self.assertEqual(snapshot(self.top), before)

    def test_region_is_active_only_when_used(self):
        self.assertEqual(self.active(), [])
        self.out.mkdir()
        self.assertEqual(self.active(), [])
        self.assertEqual(self.create("nahida", "N").returncode, 0)
        for name, content in (("broken", "{"), ("other", "[1]"), ("odd", '{"archon": ["venti"]}')):
            (self.out / name).mkdir()
            (self.out / name / "agent.json").write_text(content)
        outside = self.top / "outside"
        outside.mkdir()
        (outside / "agent.json").write_text('{"archon": "furina"}')
        (self.out / "link").symlink_to(outside)
        self.assertEqual(self.active(), ["nahida"])

    def test_creator_instructions(self):
        done = run("creator")
        self.assertEqual(done.returncode, 0, done.stderr)
        for rule in ("Choose by temperament", "Do not infer, suggest or copy any other skill.",
                     "explicit approval", "what to name it", "## Archon profiles"):
            self.assertIn(rule, done.stdout)
        for ident in ARCHONS:
            self.assertIn(f"(`{ident}`", done.stdout)

    def test_unicode_joiners_and_tilde_out(self):
        # F3: non-breaking spaces and joiners (emoji/Indic) are allowed; control chars and line separators are refused.
        done = self.create("mavuika", "Team Lead", requirements="Review\u00a0drafts \U0001f469\u200d\U0001f4bb")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.create("mavuika", "BadCtrl", requirements="ok\x07no").returncode, 1)
        self.assertEqual(self.create("mavuika", "BadSep", requirements="ok\u2028no").returncode, 1)
        # F4: leading ~ in --out expands via HOME instead of creating a literal "~" folder.
        env = dict(os.environ, HOME=str(self.top))
        res = subprocess.run([sys.executable, "-B", "-m", "inkhop", "agency", "create", "venti",
                              "--name", "HomeBot", "--requirements", "Help.", "--out=~/agents-home"],
                             cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((self.top / "agents-home" / "HomeBot" / "AGENTS.md").is_file())
        self.assertFalse((ROOT / "~").exists())


if __name__ == "__main__":
    unittest.main()
