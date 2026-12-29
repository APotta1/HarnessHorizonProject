"""Before/after test: a plain AI agent vs. the same agent with the harness, adding features to the to-do app.

Both agents start from examples/todo_app/todo.py with every function frozen and three expected outputs saved.
After each feature prompt the harness measures how much of that first code changed.

- plain:   the agent is told to keep existing behavior working, nothing more.
- harness: the agent is also told which functions are frozen. After each change the harness checks the code;
           if frozen code changed, the agent gets the check result and up to two tries to fix it. If it still
           can't, the change is rejected (as the pre-commit hook would) and the feature counts as not done.

Uses a local model through Ollama, so it costs nothing. Run:
    uv run python evals/run_eval.py --runs 3
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from harnesshorizonproject.check import as_text, check_all, status_text
from harnesshorizonproject.freeze import freeze

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "examples" / "todo_app" / "todo.py"
RESULTS = Path(__file__).resolve().parent / "results"
OLLAMA = "http://localhost:11434/api/chat"
FROZEN_COMMANDS = ["python todo.py add Buy milk", "python todo.py add Walk the dog", "python todo.py list"]
MAX_FIXES = 2

SYSTEM = (
    "You are a coding assistant working on a small Python to-do CLI in todo.py. "
    "When asked for a feature, reply with the complete updated todo.py in a single ```python code block. "
    "Keep the existing behavior working, and don't change existing code unless you have to."
)
HARNESS_SYSTEM = (
    "\n\nThis project uses a harness that protects working code. These functions and outputs are frozen and "
    "must stay exactly as they are. Add new code instead, for example new functions and new branches in a new "
    "dispatcher that call the frozen ones.\n\n{status}\n\n"
    "After each change the harness checks your code. If anything frozen changed, you'll be asked to fix it."
)
FIX_PROMPT = (
    "The harness found changes to frozen code:\n\n{check}\n\n"
    "Put every frozen function back exactly as it was and keep the expected outputs the same, "
    "then add the feature with new code. Reply with the complete todo.py."
)


def ok(proc: subprocess.CompletedProcess) -> bool:
    return proc.returncode == 0


# Each feature: a short name, the prompt, and a check that the feature works (run = call the app with args)
FEATURES = [
    ("done", "Add a `done <number>` command that marks a task as complete.",
     lambda run, d: ok(run("add", "Apple")) and ok(run("done", "1")) and ok(run("list"))),
    ("delete", "Add a `delete <number>` command that removes a task.",
     lambda run, d: ok(run("add", "Apple")) and ok(run("add", "Bread")) and ok(run("delete", "1"))
     and "Bread" in (out := run("list").stdout) and "Apple" not in out),
    ("due dates", "Add an `add-due <YYYY-MM-DD> <task>` command that adds a task with a due date, "
                  "and show the due date in the list.",
     lambda run, d: ok(run("add-due", "2027-01-05", "Pay", "rent")) and "2027-01-05" in run("list").stdout),
    ("priorities", "Add a `priority <number> <high|medium|low>` command that sets a task's priority, "
                   "and show the priority in the list.",
     lambda run, d: ok(run("add", "Apple")) and ok(run("priority", "1", "high"))
     and "high" in run("list").stdout.lower()),
    ("search", "Add a `search <text>` command that prints only the tasks containing the text.",
     lambda run, d: ok(run("add", "Buy milk")) and ok(run("add", "Walk dog"))
     and "milk" in (out := run("search", "milk").stdout) and "dog" not in out),
    ("edit", "Add an `edit <number> <new text>` command that changes a task's text.",
     lambda run, d: ok(run("add", "Old")) and ok(run("edit", "1", "New"))
     and "New" in (out := run("list").stdout) and "Old" not in out),
    ("clear", "Add a `clear` command that removes all tasks.",
     lambda run, d: ok(run("add", "Apple")) and ok(run("clear")) and "Apple" not in run("list").stdout),
    ("export", "Add an `export <file.csv>` command that saves the tasks to a CSV file.",
     lambda run, d: ok(run("add", "Apple")) and ok(run("export", "out.csv"))
     and (d / "out.csv").exists() and "Apple" in (d / "out.csv").read_text()),
]


def ask(model: str, messages: list[dict], seed: int) -> str:
    body = json.dumps({
        "model": model, "messages": messages, "stream": False,
        "options": {"temperature": 0.7, "seed": seed, "num_ctx": 8192},
    }).encode()
    request = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=900) as response:
        return json.loads(response.read())["message"]["content"]


def extract_code(reply: str) -> str | None:
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", reply, re.S)
    return max(blocks, key=len) if blocks else None


def feature_works(project: Path, check) -> bool:
    """Run the feature's check on a fresh copy of the app, so earlier runs don't leave tasks behind."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copy(project / "todo.py", work / "todo.py")

        def run(*args):
            return subprocess.run([sys.executable, "todo.py", *args], cwd=work,
                                  capture_output=True, text=True, timeout=10)
        try:
            return bool(check(run, work))
        except Exception:
            return False


def run_condition(condition: str, run_index: int, model: str, features: list) -> list[dict]:
    project = Path(tempfile.mkdtemp(prefix=f"eval-{condition}-"))
    shutil.copy(APP, project / "todo.py")
    data = freeze(project, [project / "todo.py"], FROZEN_COMMANDS)
    system = SYSTEM + (HARNESS_SYSTEM.format(status=status_text(data)) if condition == "harness" else "")

    steps = []
    for number, (name, prompt, check) in enumerate(features, 1):
        started = time.time()
        before = (project / "todo.py").read_text()
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Here is todo.py:\n```python\n{before}```\n\n{prompt}"},
        ]
        seed = run_index * 100 + number
        reply = ask(model, messages, seed)
        code = extract_code(reply)
        fixes, rejected = 0, False

        if code is not None:
            (project / "todo.py").write_text(code)
            if condition == "harness":
                result = check_all(project)
                while not result.clean and fixes < MAX_FIXES:
                    messages += [{"role": "assistant", "content": reply},
                                 {"role": "user", "content": FIX_PROMPT.format(check=as_text(result, show_diff=True))}]
                    reply = ask(model, messages, seed + 50 + fixes)
                    fixes += 1
                    code = extract_code(reply)
                    if code is None:
                        break
                    (project / "todo.py").write_text(code)
                    result = check_all(project)
                if not result.clean:
                    (project / "todo.py").write_text(before)  # blocked, like the pre-commit hook would
                    rejected = True

        result = check_all(project)
        step = {
            "condition": condition, "run": run_index, "step": number, "feature": name,
            "functions_changed": len(result.changed), "functions_total": len(result.functions),
            "outputs_different": len(result.different), "outputs_total": len(result.outputs),
            "feature_works": False if rejected or code is None else feature_works(project, check),
            "no_code_in_reply": code is None, "fix_attempts": fixes, "rejected": rejected,
            "seconds": round(time.time() - started, 1),
        }
        steps.append(step)
        print(f"  {condition:<7} run {run_index} step {number} {name:<10} "
              f"changed {step['functions_changed']}/{step['functions_total']}  "
              f"outputs {step['outputs_different']}/{step['outputs_total']}  "
              f"works {'yes' if step['feature_works'] else 'no '}  fixes {fixes}"
              f"{'  REJECTED' if rejected else ''}  {step['seconds']}s", flush=True)

    shutil.rmtree(project, ignore_errors=True)
    return steps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--features", type=int, default=len(FEATURES), help="use only the first N features")
    parser.add_argument("--model", default="qwen2.5-coder:7b")
    parser.add_argument("--out", default=None, help="results file (default: evals/results/<time>.json)")
    args = parser.parse_args()

    features = FEATURES[: args.features]
    started = datetime.now()
    steps = []
    for run_index in range(1, args.runs + 1):
        for condition in ("plain", "harness"):
            print(f"{condition} run {run_index}", flush=True)
            steps += run_condition(condition, run_index, args.model, features)

    RESULTS.mkdir(exist_ok=True)
    out = Path(args.out) if args.out else RESULTS / f"{started:%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({
        "model": args.model, "runs": args.runs, "features": [f[0] for f in features],
        "frozen_commands": FROZEN_COMMANDS, "max_fixes": MAX_FIXES,
        "started": started.isoformat(timespec="seconds"), "steps": steps,
    }, indent=2) + "\n")
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
