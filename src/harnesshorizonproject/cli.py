"""Command line: freeze, check, report, and approve or reject unfreeze requests."""

import argparse
import sys
import webbrowser
from pathlib import Path

from . import approvals, hook, report, store
from .check import as_text, check_all, status_text
from .freeze import freeze


def _root(args: argparse.Namespace) -> Path:
    return Path(args.root).resolve()


def _require_frozen(root: Path) -> dict:
    data = store.load(root)
    if data is None:
        raise FileNotFoundError("Nothing is frozen yet. Run `harness freeze` first.")
    return data


def cmd_freeze(args: argparse.Namespace) -> int:
    data = freeze(_root(args), [Path(p) for p in args.paths], args.run, args.tests)
    total = sum(len(functions) for functions in data["files"].values())
    print(f"Frozen {total} functions in {len(data['files'])} file(s).")
    if data["outputs"]:
        print(f"Saved the expected output of {len(data['outputs'])} command(s).")
    if data.get("tests"):
        print(f"Saved {len(data['tests']['passed'])} passing test(s) that must keep passing.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    root = _root(args)
    _require_frozen(root)
    result = check_all(root)
    print(as_text(result, show_diff=args.diff))
    if args.report:
        print(f"\nReport: {report.build(root, result)}")
    return 0 if result.clean else 1


def cmd_report(args: argparse.Namespace) -> int:
    root = _root(args)
    _require_frozen(root)
    path = report.build(root)
    print(f"Report: {path}")
    if args.open:
        webbrowser.open(path.as_uri())
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    print(status_text(_require_frozen(_root(args))))
    return 0


def cmd_unfreeze(args: argparse.Namespace) -> int:
    root = _root(args)
    if args.all:
        count = approvals.unfreeze_all(root)
        print(f"Unfroze all {count} functions and dropped the expected outputs. Nothing is protected now.")
        print("Run `harness freeze` (with --run for outputs) to lock things again.")
    elif args.function:
        print(f"Unfroze {approvals.unfreeze(root, args.function)}. Run `harness freeze` on its file to lock it again.")
    else:
        print("Name a function (e.g. todo.py::save_tasks) or use --all.", file=sys.stderr)
        return 2
    return 0


def cmd_requests(args: argparse.Namespace) -> int:
    requests = _require_frozen(_root(args)).get("requests", [])
    if not requests:
        print("No unfreeze requests.")
    for request in requests:
        print(f"{request['id']:<4} {request['status']:<9} {request['function']}: {request['reason']}")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    request = approvals.approve(_root(args), args.request_id)
    print(f"Approved {request['id']}: {request['function']} is unfrozen and can be changed.")
    print("When the change is done and you're happy with it, run `harness freeze` on its file to lock it again.")
    return 0


def cmd_reject(args: argparse.Namespace) -> int:
    request = approvals.reject(_root(args), args.request_id)
    print(f"Rejected {request['id']}: {request['function']} stays frozen.")
    return 0


def cmd_install_hook(args: argparse.Namespace) -> int:
    root = _root(args)
    if args.remove:
        print("Removed the pre-commit hook." if hook.remove(root) else "No harness pre-commit hook to remove.")
    else:
        print(f"Installed the pre-commit hook: {hook.install(root)}")
        print("Commits are now blocked when frozen code changes.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness", description="Freeze working code and check it for changes.")
    parser.add_argument("--root", default=".", help="project folder (default: current folder)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("freeze", help="freeze every function in the given files or folders")
    p.add_argument("paths", nargs="+")
    p.add_argument(
        "--run", action="append", metavar="COMMAND",
        help="a command whose output to save, e.g. --run \"python todo.py list\" (repeat for more)",
    )
    p.add_argument(
        "--tests", metavar="COMMAND",
        help="a pytest command, e.g. --tests \"python -m pytest\"; the tests passing now must keep passing",
    )
    p.set_defaults(func=cmd_freeze)

    p = sub.add_parser("check", help="report which frozen functions and expected outputs changed")
    p.add_argument("--diff", action="store_true", help="show what changed in each function")
    p.add_argument("--report", action="store_true", help="also write the HTML report")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("report", help="write the HTML report to .harness/report.html")
    p.add_argument("--open", action="store_true", help="open the report in your browser")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("status", help="list what's frozen and any requests waiting for you")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("unfreeze", help="unfreeze a function (e.g. todo.py::save_tasks) or --all")
    p.add_argument("function", nargs="?")
    p.add_argument("--all", action="store_true", help="unfreeze every function")
    p.set_defaults(func=cmd_unfreeze)

    p = sub.add_parser("requests", help="list the agent's unfreeze requests")
    p.set_defaults(func=cmd_requests)

    p = sub.add_parser("approve", help="approve an unfreeze request, e.g. harness approve r1")
    p.add_argument("request_id")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("reject", help="reject an unfreeze request, e.g. harness reject r1")
    p.add_argument("request_id")
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("install-hook", help="block git commits when frozen code changed")
    p.add_argument("--remove", action="store_true", help="remove the hook instead")
    p.set_defaults(func=cmd_install_hook)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, FileExistsError, KeyError, ValueError, RuntimeError) as err:
        print(err.args[0] if err.args else err, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
