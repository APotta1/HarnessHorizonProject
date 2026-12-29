"""Command line: `harness freeze` and `harness check`."""

import argparse
import sys
from pathlib import Path

from . import outcomes, store
from .check import UNCHANGED, check
from .freeze import freeze

ICONS = {
    "unchanged": "✅", "changed": "❌", "removed": "❌", "unreadable": "⚠️",
    "same": "✅", "different": "❌", "failed": "⚠️",
}


def _indented(text: str) -> str:
    return "\n".join("        " + line for line in text.splitlines()) or "        (nothing printed)"


def cmd_freeze(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    try:
        data = freeze(root, [Path(p) for p in args.paths], args.run)
    except (FileNotFoundError, RuntimeError) as err:
        print(err, file=sys.stderr)
        return 2
    total = sum(len(functions) for functions in data["files"].values())
    print(f"Frozen {total} functions in {len(data['files'])} file(s).")
    if data["outputs"]:
        print(f"Saved the expected output of {len(data['outputs'])} command(s).")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    try:
        results = check(root)
    except FileNotFoundError as err:
        print(err, file=sys.stderr)
        return 2

    current_file = None
    for result in results:
        if result.file != current_file:
            current_file = result.file
            print(current_file)
        print(f"  {ICONS[result.status]} {result.name:<24} {result.status}")
        if args.diff and result.diff:
            print("\n".join("      " + line for line in result.diff.splitlines()))

    output_results = outcomes.compare(root, store.load(root).get("outputs", []))
    if output_results:
        print("\nExpected outputs")
        for result in output_results:
            print(f"  {ICONS[result.status]} {result.command:<40} {result.status}")
            if result.status != outcomes.SAME:
                print(f"      expected:\n{_indented(result.expected)}")
                print(f"      got:\n{_indented(result.actual)}")

    changed = [r for r in results if r.status != UNCHANGED]
    different = [r for r in output_results if r.status != outcomes.SAME]
    print(f"\n{len(changed)} of {len(results)} frozen functions changed.")
    if output_results:
        print(f"{len(different)} of {len(output_results)} expected outputs different.")
    return 1 if changed or different else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness", description="Freeze working code and check it for changes.")
    parser.add_argument("--root", default=".", help="project folder (default: current folder)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_freeze = sub.add_parser("freeze", help="freeze every function in the given files or folders")
    p_freeze.add_argument("paths", nargs="+")
    p_freeze.add_argument(
        "--run", action="append", metavar="COMMAND",
        help="a command whose output to save, e.g. --run \"python todo.py list\" (repeat for more)",
    )
    p_freeze.set_defaults(func=cmd_freeze)

    p_check = sub.add_parser("check", help="report which frozen functions changed")
    p_check.add_argument("--diff", action="store_true", help="show what changed in each function")
    p_check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
