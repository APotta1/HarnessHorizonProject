import pytest

from harnesshorizonproject import approvals, store
from harnesshorizonproject.check import check_all
from harnesshorizonproject.cli import main
from harnesshorizonproject.freeze import freeze

SOURCE = '''
def save_tasks(tasks):
    return tasks


def list_tasks(tasks):
    return [f"{i}. {t}" for i, t in enumerate(tasks, 1)]
'''


@pytest.fixture
def project(tmp_path):
    (tmp_path / "todo.py").write_text(SOURCE)
    freeze(tmp_path, [tmp_path / "todo.py"])
    return tmp_path


def edit_save_tasks(root):
    (root / "todo.py").write_text(SOURCE.replace("return tasks", "return list(tasks)"))


def test_request_waits_for_the_user(project):
    request = approvals.request_unfreeze(project, "save_tasks", "due dates need a new field")
    assert request["id"] == "r1"
    assert request["function"] == "todo.py::save_tasks"
    assert check_all(project).pending == [request]

    edit_save_tasks(project)
    assert not check_all(project).clean  # still frozen until approved


def test_approved_function_can_change(project):
    approvals.request_unfreeze(project, "save_tasks", "due dates need a new field")
    approvals.approve(project, "r1")

    edit_save_tasks(project)
    result = check_all(project)
    assert result.clean
    assert result.unfrozen == ["todo.py::save_tasks"]
    assert [r.name for r in result.functions] == ["list_tasks"]


def test_rejected_function_stays_frozen(project):
    approvals.request_unfreeze(project, "save_tasks", "reason")
    approvals.reject(project, "r1")
    edit_save_tasks(project)
    assert not check_all(project).clean


def test_a_request_can_only_be_decided_once(project):
    approvals.request_unfreeze(project, "save_tasks", "reason")
    approvals.approve(project, "r1")
    with pytest.raises(ValueError):
        approvals.reject(project, "r1")


def test_asking_twice_reuses_the_request(project):
    first = approvals.request_unfreeze(project, "save_tasks", "reason")
    second = approvals.request_unfreeze(project, "todo.py::save_tasks", "reason again")
    assert first["id"] == second["id"]


def test_unknown_and_ambiguous_names(project):
    (project / "other.py").write_text(SOURCE)
    freeze(project, [project / "other.py"])
    with pytest.raises(KeyError, match="more than one file"):
        approvals.request_unfreeze(project, "save_tasks", "reason")
    with pytest.raises(KeyError, match="not frozen"):
        approvals.request_unfreeze(project, "delete_task", "reason")


def test_freezing_again_locks_unfrozen_functions(project):
    approvals.unfreeze(project, "save_tasks")
    edit_save_tasks(project)
    freeze(project, [project / "todo.py"])

    result = check_all(project)
    assert result.unfrozen == []
    assert {r.name for r in result.functions} == {"save_tasks", "list_tasks"}


def test_unfreeze_all(tmp_path):
    (tmp_path / "todo.py").write_text(SOURCE)
    freeze(tmp_path, [tmp_path / "todo.py"], ["echo hi"])
    assert approvals.unfreeze_all(tmp_path) == 2

    result = check_all(tmp_path)
    assert result.functions == [] and result.outputs == []  # nothing is protected


def test_everything_is_recorded_in_the_history(project):
    approvals.request_unfreeze(project, "save_tasks", "reason")
    approvals.approve(project, "r1")
    events = [entry["event"] for entry in store.load(project)["history"]]
    assert events == ["freeze", "request", "approve"]


def test_cli_approve_flow(project, capsys):
    approvals.request_unfreeze(project, "save_tasks", "due dates need a new field")
    assert main(["--root", str(project), "requests"]) == 0
    assert main(["--root", str(project), "approve", "r1"]) == 0
    assert main(["--root", str(project), "approve", "r9"]) == 2
    out = capsys.readouterr()
    assert "r1   pending   todo.py::save_tasks" in out.out
    assert "todo.py::save_tasks is unfrozen" in out.out
    assert "No request `r9`" in out.err
