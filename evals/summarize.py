"""Turn a results file from run_eval.py into a summary table (summary.md) and a chart (chart.svg).

    uv run python evals/summarize.py evals/results/qwen2.5-coder-7b.json
"""

import json
import sys
from pathlib import Path
from statistics import mean

CONDITIONS = {"plain": ("Plain agent", "#d1495b"), "harness": ("With harness", "#2e8b57")}


def by_condition(steps: list[dict], condition: str) -> list[dict]:
    return [s for s in steps if s["condition"] == condition]


def per_step(steps: list[dict], key: str, n_steps: int) -> list[float]:
    return [mean(s[key] for s in steps if s["step"] == step) for step in range(1, n_steps + 1)]


def summary_rows(steps: list[dict], n_steps: int) -> dict[str, dict]:
    rows = {}
    for condition in CONDITIONS:
        rows_c = by_condition(steps, condition)
        if not rows_c:
            continue
        final = [s for s in rows_c if s["step"] == n_steps]
        rows[condition] = {
            "changed_final": mean(s["functions_changed"] for s in final),
            "functions_total": final[0]["functions_total"],
            "outputs_final": mean(s["outputs_different"] for s in final),
            "outputs_total": final[0]["outputs_total"],
            "steps_with_broken_output": sum(s["outputs_different"] > 0 for s in rows_c) / len(rows_c),
            "features_done": sum(s["feature_works"] for s in rows_c),
            "features_tried": len(rows_c),
            "rejected": sum(s["rejected"] for s in rows_c),
            "fix_attempts": sum(s["fix_attempts"] for s in rows_c),
            "minutes": sum(s["seconds"] for s in rows_c) / 60,
        }
    return rows


def chart_svg(steps: list[dict], n_steps: int, functions_total: int) -> str:
    """A line chart of frozen functions changed after each prompt, averaged over runs."""
    width, height, left, right, top, bottom = 640, 340, 56, 24, 44, 56
    plot_w, plot_h = width - left - right, height - top - bottom

    def x(step: int) -> float:
        return left + (step - 1) * plot_w / max(n_steps - 1, 1)

    def y(value: float) -> float:
        return top + plot_h - value * plot_h / functions_total

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif" font-size="12">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{left}" y="22" font-size="14" font-weight="600" fill="#1f2328">'
        f'Frozen functions changed after each feature prompt (of {functions_total})</text>',
    ]
    for value in range(functions_total + 1):
        parts.append(f'<line x1="{left}" x2="{width - right}" y1="{y(value)}" y2="{y(value)}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{left - 10}" y="{y(value) + 4}" text-anchor="end" fill="#57606a">{value}</text>')
    for step in range(1, n_steps + 1):
        parts.append(f'<text x="{x(step)}" y="{top + plot_h + 20}" text-anchor="middle" fill="#57606a">{step}</text>')
    parts.append(f'<text x="{left + plot_w / 2}" y="{height - 12}" text-anchor="middle" fill="#57606a">'
                 f'Feature prompt</text>')

    legend_x = left
    for condition, (label, color) in CONDITIONS.items():
        values = per_step(by_condition(steps, condition), "functions_changed", n_steps)
        points = " ".join(f"{x(i + 1):.1f},{y(v):.1f}" for i, v in enumerate(values))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        parts += [f'<circle cx="{x(i + 1):.1f}" cy="{y(v):.1f}" r="3.5" fill="{color}"/>' for i, v in enumerate(values)]
        last = values[-1]
        parts.append(f'<text x="{x(n_steps) - 6:.1f}" y="{y(last) - 8:.1f}" text-anchor="end" '
                     f'font-weight="600" fill="{color}">{last:.1f}</text>')
        parts.append(f'<rect x="{legend_x}" y="{top - 14}" width="12" height="3" fill="{color}"/>')
        parts.append(f'<text x="{legend_x + 18}" y="{top - 9}" fill="#1f2328">{label}</text>')
        legend_x += 130
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def summary_markdown(data: dict, rows: dict, n_steps: int) -> str:
    plain, harness = rows["plain"], rows["harness"]
    lines = [
        f"# Before/after test results",
        "",
        f"- **Model:** `{data['model']}` (local, through Ollama)",
        f"- **Task:** add {n_steps} features to the to-do app, one prompt each: {', '.join(data['features'])}",
        f"- **Runs:** {data['runs']} per setup",
        f"- **Frozen:** all {plain['functions_total']} functions of the first code, and the output of "
        + ", ".join(f"`{c}`" for c in data["frozen_commands"]),
        "",
        "| | Plain agent | With harness |",
        "|---|---|---|",
        f"| Frozen functions changed after the last prompt (avg) | {plain['changed_final']:.1f} of "
        f"{plain['functions_total']} | {harness['changed_final']:.1f} of {harness['functions_total']} |",
        f"| Expected outputs different after the last prompt (avg) | {plain['outputs_final']:.1f} of "
        f"{plain['outputs_total']} | {harness['outputs_final']:.1f} of {harness['outputs_total']} |",
        f"| Prompts that left an expected output broken | {plain['steps_with_broken_output']:.0%} | "
        f"{harness['steps_with_broken_output']:.0%} |",
        f"| Features that work | {plain['features_done']} of {plain['features_tried']} | "
        f"{harness['features_done']} of {harness['features_tried']} |",
        f"| Changes rejected by the harness | – | {harness['rejected']} |",
        f"| Fix attempts after a harness check | – | {harness['fix_attempts']} |",
        f"| Model time | {plain['minutes']:.0f} min | {harness['minutes']:.0f} min |",
        "",
        "## After each prompt (average over runs)",
        "",
        "| Prompt | Feature | Functions changed: plain | Functions changed: harness | "
        "Feature works: plain | Feature works: harness |",
        "|---|---|---|---|---|---|",
    ]
    steps = data["steps"]
    for step in range(1, n_steps + 1):
        cells = []
        for key in ("functions_changed",):
            for condition in ("plain", "harness"):
                cells.append(f"{mean(s[key] for s in by_condition(steps, condition) if s['step'] == step):.1f}")
        for condition in ("plain", "harness"):
            works = [s["feature_works"] for s in by_condition(steps, condition) if s["step"] == step]
            cells.append(f"{sum(works)} of {len(works)}")
        lines.append(f"| {step} | {data['features'][step - 1]} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    path = Path(sys.argv[1])
    data = json.loads(path.read_text())
    n_steps = len(data["features"])
    rows = summary_rows(data["steps"], n_steps)

    (path.parent / "summary.md").write_text(summary_markdown(data, rows, n_steps))
    total = rows["plain"]["functions_total"]
    (path.parent / "chart.svg").write_text(chart_svg(data["steps"], n_steps, total))
    print((path.parent / "summary.md").read_text())


if __name__ == "__main__":
    main()
