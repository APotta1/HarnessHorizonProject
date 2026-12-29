"""Find the functions in Python files, fingerprint them, and save them as frozen."""

import ast
import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path

from . import outcomes, store
from .store import SKIP_DIRS


@dataclass(frozen=True)
class FunctionRecord:
    name: str  # qualified name, e.g. "list_tasks" or "TaskStore.save"
    hash: str
    source: str
    lineno: int


def fingerprint(node: ast.AST) -> str:
    """Hash a function's structure, so whitespace and comments don't count as changes."""
    dumped = ast.dump(node, include_attributes=False)
    return hashlib.sha256(dumped.encode()).hexdigest()


def find_functions(source: str) -> dict[str, FunctionRecord]:
    """Return every function and method in the source, keyed by qualified name."""
    tree = ast.parse(source)
    records: dict[str, FunctionRecord] = {}

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = f"{prefix}{node.name}"
                segment = ast.get_source_segment(source, node) or ""
                records[name] = FunctionRecord(name, fingerprint(node), segment, node.lineno)
            elif isinstance(node, ast.ClassDef):
                visit(node.body, f"{prefix}{node.name}.")

    visit(tree.body, "")
    return records


def python_files(root: Path, paths: list[Path]) -> list[Path]:
    """Expand files and folders into the Python files to freeze."""
    found: list[Path] = []
    for path in paths:
        path = path if path.is_absolute() else root / path
        if path.is_file() and path.suffix == ".py":
            found.append(path)
        elif path.is_dir():
            for file in sorted(path.rglob("*.py")):
                if not SKIP_DIRS & set(file.relative_to(root).parts):
                    found.append(file)
        else:
            raise FileNotFoundError(f"Not a Python file or folder: {path}")
    return found


def freeze(
    root: Path, paths: list[Path], commands: list[str] | None = None, tests_command: str | None = None
) -> dict:
    """Freeze every function in the given files, save what the example commands print, and which tests pass.

    Files frozen earlier are kept. Without new commands or a tests command, the ones saved earlier are
    rerun, so freezing again approves the current behavior. Freezing a file also locks any of its
    functions that were unfrozen.
    """
    data = store.load(root) or {"version": 1, "files": {}}
    frozen_count = 0
    files = python_files(root, paths)
    for file in files:
        functions = find_functions(file.read_text())
        rel = file.relative_to(root).as_posix()
        data["files"][rel] = {name: asdict(record) for name, record in functions.items()}
        data.setdefault("unfrozen", {}).pop(rel, None)
        frozen_count += len(functions)

    if commands is None:
        commands = [run["command"] for run in data.get("outputs", [])]
    runs = outcomes.record(root, commands)
    failed = [run for run in runs if run["error"]]
    if failed:
        raise RuntimeError(f"Couldn't save the output of `{failed[0]['command']}`: {failed[0]['error']}")
    data["outputs"] = runs

    if tests_command is None and data.get("tests"):
        tests_command = data["tests"]["command"]
    if tests_command:
        data["tests"] = outcomes.record_tests(root, tests_command)
    tests_note = f", {len(data['tests']['passed'])} passing test(s)" if data.get("tests") else ""

    data["frozen_at"] = store.now()
    store.log_event(
        data, "freeze",
        f"{frozen_count} functions in {len(files)} file(s), {len(runs)} expected output(s){tests_note}",
    )
    store.save(root, data)
    return data
