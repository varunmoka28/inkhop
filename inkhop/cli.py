"""inkhop make recipe.json [--out DIR]    |    inkhop check file.webp [--recipe r.json]    |    inkhop check file.gif
inkhop agency create ARCHON --name N --requirements TEXT [--skill S]... --out DIR | list [--out DIR] | creator

Exit codes: 0 all marks pass, 1 a mark fails or the input is refused, 3 not fully checked.
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image

from . import agency, marks
from .check import check
from .extras import check_gif, write_gif, write_still
from .pose import pose
from .recipe import load
from .render import render
from .safety import Refused
from .sheet import sheet


def make(recipe, drawing, target):
    pictures = [render(pose(drawing, recipe, n), recipe["size"]) for n in range(recipe["frames"] + 1)]
    if any(p.getchannel("A").getextrema()[0] < 255 for p in pictures):
        raise Refused("drawing needs a full flat background; see-through pictures are not supported")
    target.parent.mkdir(parents=True, exist_ok=True)
    pictures[0].save(target, "WEBP", save_all=True, append_images=pictures[1:], loop=0, lossless=True,
                     duration=[recipe["rest_ms"]] + [recipe["frame_ms"]] * recipe["frames"])


def show(results, warnings):
    for mark, (status, detail) in results.items():
        print(f"{mark} {status}  {detail}")
    for w in warnings:
        print("WARNING " + w)
    failed = [m for m, (s, _) in results.items() if s == "FAIL"]
    skipped = [m for m, (s, _) in results.items() if s == "NOT CHECKED"]
    if failed:
        print("RESULT: FAILED (" + ", ".join(failed) + ")")
        return 1
    if skipped:
        print("RESULT: NOT FULLY CHECKED, not checked: " + ", ".join(skipped))
        return 3
    print("RESULT: PASSED the automatic marks; J1 to J4 wait for a reviewer")
    return 0


def show_gif(path):
    faults = check_gif(path)
    print("GIF " + ("FAIL  " + "; ".join(faults) if faults else "PASS  size, picture count, loop and ending"))
    return 1 if faults else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="inkhop")
    commands = parser.add_subparsers(dest="command", required=True)
    m = commands.add_parser("make", help="drawing and recipe in; WebP, GIF, still PNG, 46 px sheet and report out")
    m.add_argument("recipe")
    m.add_argument("--out", help="folder for the results")
    c = commands.add_parser("check", help="check a finished file")
    c.add_argument("file")
    c.add_argument("--recipe")
    a = commands.add_parser("agency", help="agent definitions with an Archon personality")
    actions = a.add_subparsers(dest="action", required=True)
    new = actions.add_parser("create", help="write AGENTS.md and agent.json for a new agent")
    new.add_argument("archon")
    new.add_argument("--name", required=True)
    new.add_argument("--requirements", required=True)
    new.add_argument("--skill", action="append", default=[], help="repeat for each skill; none by default")
    new.add_argument("--out", required=True, help="folder that receives the agent's folder")
    listed = actions.add_parser("list", help="the Archons and the regions in use")
    listed.add_argument("--out", help="folder that holds your agents")
    actions.add_parser("creator", help="print the instructions for a creator bot")
    args = parser.parse_args(argv)
    try:
        if args.command == "agency":
            if args.action == "create":
                print(f"created {agency.create(args.archon, args.name, args.requirements, args.skill, args.out)}")
            elif args.action == "list":
                print("\n".join(agency.listing(args.out)))
            else:
                print(agency.creator(), end="")
            return 0
        recipe, drawing = load(args.recipe) if args.recipe else (None, None)
        if args.command == "check":
            try:
                if Path(args.file).suffix.lower() == ".gif":
                    return show_gif(Path(args.file))
                results, warnings = check(Path(args.file), recipe, drawing)
            except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
                raise Refused(f"file cannot be read as a picture: {type(error).__name__}")
            return show(results, warnings)
        out = Path(args.out or Path("motion-out") / recipe["name"])
        target = out / f"{recipe['name']}.webp"
        make(recipe, drawing, target)
        results, warnings = check(target, recipe, drawing)
        sheet(marks.read(target), out / f"{recipe['name']}-46.png")
        report = {"name": recipe["name"], "gesture": recipe["gesture"], "warnings": warnings,
                  "marks": {k: {"status": s, "detail": d} for k, (s, d) in results.items()}}
        (out / f"{recipe['name']}-report.json").write_text(json.dumps(report, indent=1))
        gif = out / f"{recipe['name']}.gif"
        write_gif(recipe, drawing, gif)
        write_still(recipe, drawing, out / f"{recipe['name']}.png")
        code, bad = show(results, warnings), show_gif(gif)
        if bad:
            print("RESULT: FAILED (GIF)")
        return code or bad
    except Refused as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException as error:      # a renderer panic is not an Exception; never show crash text
        print(f"REFUSED: the drawing or recipe cannot be processed ({type(error).__name__})", file=sys.stderr)
        return 1
