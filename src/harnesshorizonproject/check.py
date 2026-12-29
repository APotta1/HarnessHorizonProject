"""Compare the code now against the frozen version."""

import difflib
from dataclasses import dataclass, field
from pathlib import Path

from . import approvals, outcomes, store
from .freeze import find_functions
from .outcomes import OutputResult

UNCHANGED = "unchanged"
CHANGED = "changed"
REMOVED = "removed"
UNREADABLE = "unreadable"  # the file is missing or no longer parses

ICONS = {
    UNCHANGED: "✅", CHANGED: "❌", REMOVED: "❌", UNREADABLE: "⚠️",
    outcomes.SAME: "✅", outcomes.DIFFERENT: "❌", outcomes.FAILED: "⚠️",
}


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


@dataclass(frozen=True)
class CheckReport:
    functions: list[FunctionResult]
    outputs: list[OutputResult]
    unfrozen: list[str]  # "file::function" names that were unfrozen and aren't checked
    pending: list[dict]  # unfreeze requests waiting for the user
    failing_tests: list[str] = field(default_factory=list)  # passed when frozen, don't pass now
    tests_total: int = 0  # how many tests passed when frozen

    @property
    def changed(self) -> list[FunctionResult]:
        return [r for r in self.functions if r.status != UNCHANGED]

    @property
    def different(self) -> list[OutputResult]:
        return [r for r in self.outputs if r.status != outcomes.SAME]

    @property
    def clean(self) -> bool:
        return not self.changed and not self.different and not self.failing_tests


def check_all(root: Path) -> CheckReport:
    """Check the frozen functions and rerun the expected outputs. Raises if nothing has been frozen."""
    functions = check(root)
    data = store.load(root)
    unfrozen = [f"{rel}::{name}" for rel, names in data.get("unfrozen", {}).items() for name in names]
    tests = data.get("tests")
    return CheckReport(
        functions=functions,
        outputs=outcomes.compare(root, data.get("outputs", [])),
        unfrozen=unfrozen,
        pending=approvals.pending(data),
        failing_tests=outcomes.compare_tests(root, tests),
        tests_total=len(tests["passed"]) if tests else 0,
    )


def _indented(text: str) -> str:
    return "\n".join("        " + line for line in text.splitlines()) or "        (nothing printed)"


def _pending_lines(pending: list[dict]) -> list[str]:
    lines = ["", "Waiting for your approval"]
    for request in pending:
        lines.append(f"  {request['id']}  {request['function']}: {request['reason']}")
        lines.append(f"      harness approve {request['id']}   or   harness reject {request['id']}")
    return lines


def as_text(report: CheckReport, show_diff: bool = False) -> str:
    """The check result as plain text, for the terminal and for the AI agent."""
    lines: list[str] = []
    current_file = None
    for result in report.functions:
        if result.file != current_file:
            current_file = result.file
            lines.append(current_file)
        lines.append(f"  {ICONS[result.status]} {result.name:<24} {result.status}")
        if show_diff and result.diff:
            lines.extend("      " + line for line in result.diff.splitlines())

    if report.outputs:
        lines += ["", "Expected outputs"]
        for result in report.outputs:
            lines.append(f"  {ICONS[result.status]} {result.command:<40} {result.status}")
            if result.status != outcomes.SAME:
                lines += ["      expected:", _indented(result.expected), "      got:", _indented(result.actual)]

    if report.tests_total:
        lines += ["", f"Tests ({report.tests_total} passed when frozen)"]
        if report.failing_tests:
            lines.extend(f"  ❌ {test}   no longer passes" for test in report.failing_tests)
        else:
            lines.append("  ✅ all still pass")

    if report.unfrozen:
        lines += ["", "Unfrozen (not checked): " + ", ".join(report.unfrozen)]
    if report.pending:
        lines += _pending_lines(report.pending)

    lines += ["", f"{len(report.changed)} of {len(report.functions)} frozen functions changed."]
    if report.outputs:
        lines.append(f"{len(report.different)} of {len(report.outputs)} expected outputs different.")
    if report.tests_total:
        lines.append(f"{len(report.failing_tests)} of {report.tests_total} frozen tests no longer pass.")
    if not report.clean:
        lines += [
            "",
            "To fix: undo the change, or, if you want to keep it, run `harness freeze` on the file to approve it"
            " (this also accepts the new outputs and test results).",
        ]
    return "\n".join(lines)


def status_text(data: dict) -> str:
    """What's frozen, without running anything: for `harness status` and the agent's `list_frozen`."""
    lines = ["Frozen functions (leave these unchanged)"]
    for rel, functions in data["files"].items():
        if functions:
            lines.append(f"  {rel}: " + ", ".join(functions))
    if not any(data["files"].values()):
        lines.append("  (none)")

    outputs = data.get("outputs", [])
    if outputs:
        lines += ["", "Expected outputs (these commands must keep printing the same thing)"]
        lines.extend(f"  {run['command']}" for run in outputs)

    tests = data.get("tests")
    if tests:
        lines += ["", f"Tests that must keep passing: {len(tests['passed'])} (run with `{tests['command']}`)"]

    unfrozen = [f"{rel}::{name}" for rel, names in data.get("unfrozen", {}).items() for name in names]
    if unfrozen:
        lines += ["", "Unfrozen (approved to change): " + ", ".join(unfrozen)]
    pending = approvals.pending(data)
    if pending:
        lines += _pending_lines(pending)
    return "\n".join(lines)
