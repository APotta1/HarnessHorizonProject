"""Compare the code now against the frozen version."""

import difflib
from dataclasses import dataclass
from pathlib import Path

from . import store
from .freeze import find_functions

UNCHANGED = "unchanged"
CHANGED = "changed"
REMOVED = "removed"
UNREADABLE = "unreadable"  # the file is missing or no longer parses


@dataclass(frozen=True)
class FunctionResult:
    file: str
    name: str
    status: str
    diff: str = ""


def _diff(old: str, new: str, name: str) -> str:
    # Function sources don't end in a newline, which would glue the last - and + lines together
    lines = difflib.unified_diff(
        (old + "\n").splitlines(keepends=True),
        (new + "\n").splitlines(keepends=True),
        fromfile=f"{name} (frozen)",
        tofile=f"{name} (now)",
    )
    return "".join(lines)


def check(root: Path) -> list[FunctionResult]:
    """Return one result per frozen function. Raises if nothing has been frozen."""
    data = store.load(root)
    if data is None:
        raise FileNotFoundError("Nothing is frozen yet. Run `harness freeze` first.")

    results: list[FunctionResult] = []
    for rel, frozen in data["files"].items():
        path = root / rel
        try:
            current = find_functions(path.read_text())
        except (OSError, SyntaxError) as err:
            reason = f"{type(err).__name__}: {err}"
            results.extend(FunctionResult(rel, name, UNREADABLE, reason) for name in frozen)
            continue

        for name, record in frozen.items():
            now = current.get(name)
            if now is None:
                results.append(FunctionResult(rel, name, REMOVED))
            elif now.hash == record["hash"]:
                results.append(FunctionResult(rel, name, UNCHANGED))
            else:
                results.append(FunctionResult(rel, name, CHANGED, _diff(record["source"], now.source, name)))
    return results
