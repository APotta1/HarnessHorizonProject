"""Find the functions in Python files, fingerprint them, and save them as frozen."""

import ast
import hashlib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import store

SKIP_DIRS = {".git", ".harness", ".venv", "venv", "__pycache__", "node_modules"}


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


def freeze(root: Path, paths: list[Path]) -> dict:
    """Freeze every function in the given files. Files frozen earlier are kept."""
    data = store.load(root) or {"version": 1, "files": {}}
    for file in python_files(root, paths):
        functions = find_functions(file.read_text())
        rel = file.relative_to(root).as_posix()
        data["files"][rel] = {name: asdict(record) for name, record in functions.items()}
    data["frozen_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    store.save(root, data)
    return data
