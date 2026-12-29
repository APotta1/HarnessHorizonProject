"""Write the HTML report: every frozen function and expected output, plus the history."""

from importlib.resources import files
from pathlib import Path

from jinja2 import Environment

from . import store
from .check import ICONS, CheckReport, check_all

REPORT_FILE = "report.html"


def report_path(root: Path) -> Path:
    return root / store.HARNESS_DIR / REPORT_FILE


def _diff_lines(diff: str) -> list[tuple[str, str]]:
    """Split a diff into (css class, line) pairs so added and removed lines can be colored."""
    lines = []
    for line in diff.splitlines():
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("@@"):
            kind = "hunk"
        elif line.startswith("+"):
            kind = "add"
        elif line.startswith("-"):
            kind = "del"
        else:
            kind = "ctx"
        lines.append((kind, line))
    return lines


def _when(timestamp: str) -> str:
    """`2026-12-29T20:13:24+00:00` -> `2026-12-29 20:13:24`"""
    return timestamp.replace("T", " ").removesuffix("+00:00")


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def build(root: Path, report: CheckReport | None = None) -> Path:
    """Run the check (unless a result is given) and write .harness/report.html."""
    report = report or check_all(root)
    data = store.load(root)

    by_file: dict[str, list] = {}
    for result in report.functions:
        by_file.setdefault(result.file, []).append(result)

    env = Environment(autoescape=True)
    env.filters["when"] = _when
    env.globals["plural"] = _plural
    template = files(__package__).joinpath("templates/report.html").read_text()
    html = env.from_string(template).render(
        project=root.name,
        root=str(root),
        frozen_at=_when(data.get("frozen_at", "")),
        generated_at=_when(store.now()),
        report=report,
        by_file=by_file,
        icons=ICONS,
        diff_lines=_diff_lines,
        requests=list(reversed(data.get("requests", []))),
        history=list(reversed(data.get("history", [])))[:100],
    )
    path = report_path(root)
    path.parent.mkdir(exist_ok=True)
    path.write_text(html)
    return path
