"""Run example commands and compare what they print to what they printed at freeze time."""

import re
import shlex
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .store import SKIP_DIRS

TIMEOUT_SECONDS = 10
TEST_TIMEOUT_SECONDS = 300

SAME = "same"
DIFFERENT = "different"
FAILED = "failed"  # the command timed out or couldn't start


@dataclass(frozen=True)
class OutputResult:
    command: str
    status: str
    expected: str
    actual: str


def _run(command: str, cwd: Path) -> dict:
    try:
        proc = subprocess.run(
            shlex.split(command), cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        return {"command": command, "stdout": "", "exit_code": None, "error": f"timed out after {TIMEOUT_SECONDS}s"}
    except OSError as err:
        return {"command": command, "stdout": "", "exit_code": None, "error": str(err)}
    return {"command": command, "stdout": proc.stdout, "exit_code": proc.returncode, "error": None}


@contextmanager
def _project_copy(root: Path) -> Iterator[Path]:
    """A temporary copy of the project, so running commands never touches the real files."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "project"
        shutil.copytree(root, work, ignore=shutil.ignore_patterns(*SKIP_DIRS))
        yield work


def record(root: Path, commands: list[str]) -> list[dict]:
    """Run the commands in order on a temporary copy of the project, so the real files are never touched.

    The commands share one copy, so a command can depend on an earlier one (add a task, then list it).
    """
    with _project_copy(root) as work:
        return [_run(command, work) for command in commands]


def _passing_tests(command: str, cwd: Path) -> list[str]:
    """Run a pytest command and return the ids of the tests that passed.

    Only pass/fail is kept, not pytest's printed output, which includes timings that change every run.
    """
    args = shlex.split(command) + ["-rA", "-q", "-p", "no:cacheprovider"]
    try:
        proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=TEST_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"`{command}` timed out after {TEST_TIMEOUT_SECONDS}s") from None
    except OSError as err:
        raise RuntimeError(f"Couldn't run `{command}`: {err}") from None
    return sorted(set(re.findall(r"^PASSED (\S+)", proc.stdout, re.M)))


def record_tests(root: Path, command: str) -> dict:
    """Save which tests pass now. Raises if none do, since there would be nothing to protect."""
    with _project_copy(root) as work:
        passed = _passing_tests(command, work)
    if not passed:
        raise RuntimeError(f"No passing tests found with `{command}`. Is it a pytest command?")
    return {"command": command, "passed": passed}


def compare_tests(root: Path, saved: dict | None) -> list[str]:
    """Return the tests that passed when frozen but don't pass now (failing, erroring or deleted)."""
    if not saved:
        return []
    with _project_copy(root) as work:
        try:
            now = set(_passing_tests(saved["command"], work))
        except RuntimeError:
            now = set()
    return [test for test in saved["passed"] if test not in now]


def compare(root: Path, expected: list[dict]) -> list[OutputResult]:
    """Rerun the frozen commands and compare their output and exit code to what was saved."""
    actual = record(root, [run["command"] for run in expected])
    results: list[OutputResult] = []
    for want, got in zip(expected, actual):
        if got["error"]:
            status, shown = FAILED, got["error"]
        elif got["stdout"] == want["stdout"] and got["exit_code"] == want["exit_code"]:
            status, shown = SAME, got["stdout"]
        else:
            status, shown = DIFFERENT, got["stdout"]
        results.append(OutputResult(want["command"], status, want["stdout"], shown))
    return results
