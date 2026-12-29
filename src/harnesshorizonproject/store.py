"""Read and write the frozen state in the project's .harness/ folder."""

import json
from datetime import datetime, timezone
from pathlib import Path

HARNESS_DIR = ".harness"
FROZEN_FILE = "frozen.json"

# Folders that are never frozen or copied when running example commands
SKIP_DIRS = {".git", HARNESS_DIR, ".venv", "venv", "__pycache__", "node_modules"}


def frozen_path(root: Path) -> Path:
    return root / HARNESS_DIR / FROZEN_FILE


def load(root: Path) -> dict | None:
    """Return the frozen state, or None if nothing has been frozen yet."""
    path = frozen_path(root)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save(root: Path, data: dict) -> None:
    path = frozen_path(root)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log_event(data: dict, event: str, detail: str) -> None:
    """Add an entry to the history shown in the report: freezes, requests, approvals, unfreezes."""
    data.setdefault("history", []).append({"time": now(), "event": event, "detail": detail})
