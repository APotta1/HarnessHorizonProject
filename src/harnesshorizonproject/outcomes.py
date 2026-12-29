"""Run example commands and compare what they print to what they printed at freeze time."""

import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .store import SKIP_DIRS

TIMEOUT_SECONDS = 10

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


def record(root: Path, commands: list[str]) -> list[dict]:
    """Run the commands in order on a temporary copy of the project, so the real files are never touched.

    The commands share one copy, so a command can depend on an earlier one (add a task, then list it).
    """
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "project"
        shutil.copytree(root, work, ignore=shutil.ignore_patterns(*SKIP_DIRS))
        return [_run(command, work) for command in commands]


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
