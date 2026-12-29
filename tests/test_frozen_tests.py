import shlex
import sys

import pytest

from harnesshorizonproject import report, store
from harnesshorizonproject.check import as_text, check_all
from harnesshorizonproject.cli import main
from harnesshorizonproject.freeze import freeze

APP = '''
def add(a, b):
    return a + b


def greet(name):
    return f"Hello, {name}"
'''

TESTS = '''
from app import add, greet


def test_add():
    assert add(2, 3) == 5


def test_greet():
    assert greet("Ann") == "Hello, Ann"


def test_already_failing():
    assert add(1, 1) == 3
'''
PYTEST = f"{shlex.quote(sys.executable)} -m pytest"


@pytest.fixture
def project(tmp_path):
    (tmp_path / "app.py").write_text(APP)
    (tmp_path / "test_app.py").write_text(TESTS)
    freeze(tmp_path, [tmp_path / "app.py"], tests_command=PYTEST)
    return tmp_path


def test_freeze_saves_only_the_passing_tests(project):
    assert store.load(project)["tests"]["passed"] == ["test_app.py::test_add", "test_app.py::test_greet"]


def test_still_passing(project):
    result = check_all(project)
    assert result.clean and result.tests_total == 2
    assert "✅ all still pass" in as_text(result)


def test_a_test_that_stops_passing_is_reported(project):
    (project / "app.py").write_text(APP.replace('f"Hello, {name}"', 'f"Hi, {name}"'))
    result = check_all(project)
    assert result.failing_tests == ["test_app.py::test_greet"]
    assert not result.clean
    assert "1 of 2 frozen tests no longer pass." in as_text(result)
    assert "test_app.py::test_greet" in report.build(project, result).read_text()


def test_deleting_a_test_is_reported(project):
    (project / "test_app.py").write_text(TESTS.split("def test_greet")[0])
    assert check_all(project).failing_tests == ["test_app.py::test_greet"]


def test_freeze_needs_at_least_one_passing_test(tmp_path):
    (tmp_path / "app.py").write_text(APP)
    with pytest.raises(RuntimeError, match="No passing tests"):
        freeze(tmp_path, [tmp_path / "app.py"], tests_command=PYTEST)


def test_freezing_again_keeps_the_tests_command(project):
    freeze(project, [project / "app.py"])
    assert store.load(project)["tests"]["command"] == PYTEST


def test_cli_tests_flag(tmp_path, capsys):
    (tmp_path / "app.py").write_text(APP)
    (tmp_path / "test_app.py").write_text(TESTS)
    assert main(["--root", str(tmp_path), "freeze", "app.py", "--tests", PYTEST]) == 0
    assert "Saved 2 passing test(s)" in capsys.readouterr().out
