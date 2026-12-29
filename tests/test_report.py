import shlex
import sys

from harnesshorizonproject import approvals, report
from harnesshorizonproject.cli import main
from harnesshorizonproject.freeze import freeze

SOURCE = '''
def is_small(x):
    return x < 10


def show():
    print("1. Buy milk")
'''
PY = shlex.quote(sys.executable)


def make_project(tmp_path):
    (tmp_path / "app.py").write_text(SOURCE + "\nshow()\n")
    freeze(tmp_path, [tmp_path / "app.py"], [f"{PY} app.py"])
    return tmp_path


def test_clean_report(tmp_path):
    root = make_project(tmp_path)
    html = report.build(root).read_text()
    assert "Nothing frozen has changed." in html
    assert "is_small" in html and "show" in html
    assert "2 / 2" in html  # functions unchanged


def test_report_shows_changes_and_escapes_code(tmp_path):
    root = make_project(tmp_path)
    (root / "app.py").write_text(
        SOURCE.replace("x < 10", "x <= 10").replace("1. Buy milk", "[1] Buy milk") + "\nshow()\n"
    )
    html = report.build(root).read_text()
    assert "2 frozen function(s) changed and 1 expected output(s) different." in html
    assert '<span class="add">+    return x &lt;= 10</span>' in html  # code is escaped, not run as HTML
    assert "[1] Buy milk" in html


def test_report_lists_requests_and_history(tmp_path):
    root = make_project(tmp_path)
    approvals.request_unfreeze(root, "show", "the list needs dates")
    html = report.build(root).read_text()
    assert "harness approve r1" in html
    assert "the list needs dates" in html
    assert "freeze" in html  # history


def test_cli_report(tmp_path, capsys):
    root = make_project(tmp_path)
    assert main(["--root", str(root), "report"]) == 0
    assert ".harness/report.html" in capsys.readouterr().out
    assert (root / ".harness" / "report.html").exists()
