import pytest

from harnesshorizonproject.check import CHANGED, REMOVED, UNCHANGED, UNREADABLE, check
from harnesshorizonproject.cli import main
from harnesshorizonproject.freeze import freeze

SOURCE = '''
def load_tasks():
    return []


def list_tasks(tasks):
    for i, task in enumerate(tasks, 1):
        print(f"{i}. {task}")
'''


@pytest.fixture
def project(tmp_path):
    (tmp_path / "todo.py").write_text(SOURCE)
    freeze(tmp_path, [tmp_path / "todo.py"])
    return tmp_path


def statuses(root):
    return {r.name: r.status for r in check(root)}


def test_nothing_changed(project):
    assert statuses(project) == {"load_tasks": UNCHANGED, "list_tasks": UNCHANGED}


def test_changed_function_is_reported_with_a_diff(project):
    edited = SOURCE.replace('f"{i}. {task}"', 'f"[{i}] {task}"')
    (project / "todo.py").write_text(edited)

    results = {r.name: r for r in check(project)}
    assert results["list_tasks"].status == CHANGED
    diff_lines = results["list_tasks"].diff.splitlines()
    assert '-        print(f"{i}. {task}")' in diff_lines
    assert '+        print(f"[{i}] {task}")' in diff_lines
    assert results["load_tasks"].status == UNCHANGED


def test_adding_new_code_is_not_a_change(project):
    (project / "todo.py").write_text(SOURCE + "\n\ndef delete(i):\n    pass\n")
    assert statuses(project) == {"load_tasks": UNCHANGED, "list_tasks": UNCHANGED}


def test_removed_function(project):
    (project / "todo.py").write_text(SOURCE.split("def list_tasks")[0])
    assert statuses(project)["list_tasks"] == REMOVED


def test_file_that_no_longer_parses(project):
    (project / "todo.py").write_text("def broken(:\n")
    assert set(statuses(project).values()) == {UNREADABLE}


def test_check_before_freeze_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        check(tmp_path)


def test_cli_exit_codes(project, capsys):
    assert main(["--root", str(project), "check"]) == 0

    (project / "todo.py").write_text(SOURCE.replace("return []", "return None"))
    assert main(["--root", str(project), "check", "--diff"]) == 1
    out = capsys.readouterr().out
    assert "❌ load_tasks" in out
    assert "1 of 2 frozen functions changed." in out
