"""Command line: `harness freeze` and `harness check`."""

import argparse
import sys
from pathlib import Path

from .check import UNCHANGED, check
from .freeze import freeze

ICONS = {"unchanged": "✅", "changed": "❌", "removed": "❌", "unreadable": "⚠️"}


def cmd_freeze(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    data = freeze(root, [Path(p) for p in args.paths])
    total = sum(len(functions) for functions in data["files"].values())
    print(f"Frozen {total} functions in {len(data['files'])} file(s).")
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

    changed = [r for r in results if r.status != UNCHANGED]
    print(f"\n{len(changed)} of {len(results)} frozen functions changed.")
    return 1 if changed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness", description="Freeze working code and check it for changes.")
    parser.add_argument("--root", default=".", help="project folder (default: current folder)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_freeze = sub.add_parser("freeze", help="freeze every function in the given files or folders")
    p_freeze.add_argument("paths", nargs="+")
    p_freeze.set_defaults(func=cmd_freeze)

    p_check = sub.add_parser("check", help="report which frozen functions changed")
    p_check.add_argument("--diff", action="store_true", help="show what changed in each function")
    p_check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
