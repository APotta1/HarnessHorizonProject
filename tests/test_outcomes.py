import shlex
import sys

import pytest

from harnesshorizonproject import outcomes, store
from harnesshorizonproject.cli import main
from harnesshorizonproject.freeze import freeze

APP = '''
import json, sys
from pathlib import Path

TASKS = Path("tasks.json")


def load():
    return json.loads(TASKS.read_text()) if TASKS.exists() else []


def show(tasks):
    for i, task in enumerate(tasks, 1):
        print(f"{i}. {task}")


tasks = load()
if sys.argv[1] == "add":
    tasks.append(sys.argv[2])
    TASKS.write_text(json.dumps(tasks))
else:
    show(tasks)
'''

PY = shlex.quote(sys.executable)
COMMANDS = [f"{PY} app.py add milk", f"{PY} app.py add eggs", f"{PY} app.py list"]


@pytest.fixture
def project(tmp_path):
    (tmp_path / "app.py").write_text(APP)
    freeze(tmp_path, [tmp_path / "app.py"], COMMANDS)
    return tmp_path


def test_freeze_saves_outputs_without_touching_real_files(project):
    outputs = store.load(project)["outputs"]
    assert outputs[-1]["stdout"] == "1. milk\n2. eggs\n"
    assert not (project / "tasks.json").exists()


def test_same_output(project):
    results = outcomes.compare(project, store.load(project)["outputs"])
    assert {r.status for r in results} == {outcomes.SAME}


def test_different_output(project):
    (project / "app.py").write_text(APP.replace('f"{i}. {task}"', 'f"[{i}] {task}"'))
    results = outcomes.compare(project, store.load(project)["outputs"])
    assert results[-1].status == outcomes.DIFFERENT
    assert results[-1].expected == "1. milk\n2. eggs\n"
    assert results[-1].actual == "[1] milk\n[2] eggs\n"


def test_freezing_again_approves_the_new_output(project):
    (project / "app.py").write_text(APP.replace('f"{i}. {task}"', 'f"[{i}] {task}"'))
    freeze(project, [project / "app.py"])
    results = outcomes.compare(project, store.load(project)["outputs"])
    assert {r.status for r in results} == {outcomes.SAME}


def test_command_that_cannot_start_fails_the_freeze(tmp_path):
    (tmp_path / "app.py").write_text(APP)
    with pytest.raises(RuntimeError):
        freeze(tmp_path, [tmp_path / "app.py"], ["no-such-program-xyz"])


def test_slow_command_times_out(tmp_path, monkeypatch):
    monkeypatch.setattr(outcomes, "TIMEOUT_SECONDS", 0.5)
    run = outcomes.record(tmp_path, [f'{PY} -c "import time; time.sleep(5)"'])[0]
    assert "timed out" in run["error"]


def test_cli_reports_different_output(project, capsys):
    assert main(["--root", str(project), "check"]) == 0

    (project / "app.py").write_text(APP.replace('f"{i}. {task}"', 'f"[{i}] {task}"'))
    assert main(["--root", str(project), "check"]) == 1
    out = capsys.readouterr().out
    assert "1 of 3 expected outputs different." in out
    assert "[1] milk" in out
