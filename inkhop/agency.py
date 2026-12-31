"""Archon agency: one personality profile plus the user's requirements and skills make an agent definition.

Writes only <out>/<name>/. Never reads or calls a running OpenBot.
"""
import json
import re
import unicodedata
from pathlib import Path

from .safety import Refused

DATA = Path(__file__).resolve().parent / "agency_data"            # where the wheel puts the profiles
if not DATA.is_dir():
    DATA = DATA.parents[1] / "genshin-agents" / "agency"          # a repository checkout

NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9 _-]{0,62}[A-Za-z0-9_-])?")
MANIFEST_LIMIT = 1_000_000


def roster():
    return {a["id"]: a for a in json.loads((DATA / "roster.json").read_text(encoding="utf-8"))}


def _text(value, what, lines=False):
    allowed = "\n\r\t" if lines else ""
    if not value.strip() or any(c not in allowed and unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in value):
        raise Refused(f"{what} is empty or holds characters that cannot be written")
    return value


def _out_path(out):
    raw = str(out)
    _text(raw, "--out")                           # an empty path would mean the current folder
    try:
        path = Path(raw).expanduser()
    except RuntimeError:
        raise Refused("cannot expand ~ in --out")
    if str(path).startswith("~"):
        raise Refused("cannot expand ~ in --out")
    return path


def create(archon, name, requirements, skills, out):
    agent = roster().get(archon)
    if agent is None:
        raise Refused("unknown Archon; run: inkhop agency list")
    if not NAME.fullmatch(name):
        raise Refused("name must be 1 to 64 letters, digits, spaces, _ or -, "
                      "starting with a letter or digit and not ending with a space")
    _text(requirements, "requirements", lines=True)
    for skill in skills:
        _text(skill, "a skill")
    base = _out_path(out)
    manifest = {"name": name, "archon": archon, "region": agent["region"],
                "requirements": requirements, "skills": list(skills)}
    assigned = "\n".join(f"- {s}" for s in skills) if skills else "No technical skills are assigned."
    quoted = "\n".join(f"> {line}" for line in requirements.splitlines())
    profile = (DATA / f"{archon}.md").read_text(encoding="utf-8").strip()
    instructions = (f"# {name}\n\nPersonality: {agent['name']} ({agent['region']}).\n\n{profile}\n\n"
                    f"## What you are for\n{quoted}\n\n"
                    f"## Assigned technical skills\n{assigned}\n\n"
                    "Claim no other technical skill. The personality above grants none.\n")
    folder = base / name
    written = []
    try:
        base.mkdir(parents=True, exist_ok=True)
        folder.mkdir()                                 # fails on anything already there, links included
        written.append(folder)
        for file, content in (("AGENTS.md", instructions), ("agent.json", json.dumps(manifest, indent=2) + "\n")):
            with open(folder / file, "x", encoding="utf-8") as handle:
                written.append(folder / file)
                handle.write(content)
    except (OSError, ValueError) as error:
        for path in reversed(written):                 # only what this call made
            path.rmdir() if path == folder else path.unlink()
        if isinstance(error, FileExistsError) and not written:
            raise Refused(f"{folder} already exists, or --out is a file; nothing was changed")
        raise Refused(f"cannot write {folder}: {type(error).__name__}")
    return folder


def used(out):
    """Ids of the Archons that have an agent in the folder. Links are not followed."""
    found, known = set(), roster()
    base = _out_path(out)
    try:
        folders = list(base.iterdir())
    except FileNotFoundError:
        return found
    except (OSError, ValueError) as error:
        raise Refused(f"cannot read {out}: {type(error).__name__}")
    for folder in folders:
        manifest = folder / "agent.json"
        try:
            if folder.is_symlink() or manifest.is_symlink() or not manifest.is_file() \
                    or manifest.stat().st_size > MANIFEST_LIMIT:
                continue
            archon = json.loads(manifest.read_text(encoding="utf-8"))["archon"]
            if archon in known:
                found.add(archon)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            continue                                   # not one of ours
    return found


def listing(out=None):
    active = used(out) if out else set()
    return [f"{a['id']:<9} {a['name']:<14} {a['region']:<10} {'active' if i in active else 'inactive'}"
            for i, a in roster().items()]


def creator():
    parts = [(DATA / "creator.md").read_text(encoding="utf-8").rstrip(), "## Archon profiles"]
    for ident, agent in roster().items():
        profile = (DATA / f"{ident}.md").read_text(encoding="utf-8").strip()
        parts.append(f"### {agent['name']} (`{ident}`, {agent['region']})\n\n{profile}")
    return "\n\n".join(parts) + "\n"
