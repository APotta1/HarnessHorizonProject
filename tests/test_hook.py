import subprocess

import pytest

from harnesshorizonproject import hook
from harnesshorizonproject.freeze import freeze

SOURCE = "def greet():\n    return 'hi'\n"


def git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
        cwd=root, capture_output=True, text=True,
    )


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "app.py").write_text(SOURCE)
    freeze(tmp_path, [tmp_path / "app.py"])
    hook.install(tmp_path)
    return tmp_path


def test_commit_allowed_when_nothing_changed(repo):
    git(repo, "add", "app.py")
    assert git(repo, "commit", "-qm", "first").returncode == 0


def test_commit_blocked_when_frozen_code_changed(repo):
    (repo / "app.py").write_text(SOURCE.replace("'hi'", "'hello'"))
    git(repo, "add", "app.py")
    result = git(repo, "commit", "-qm", "change")
    assert result.returncode != 0
    assert "commit blocked" in result.stdout + result.stderr  # git shows hook messages on stderr

    assert git(repo, "commit", "-qm", "change", "--no-verify").returncode == 0


def test_hook_in_a_project_subfolder(tmp_path):
    git(tmp_path, "init", "-q")
    project = tmp_path / "apps" / "todo"
    project.mkdir(parents=True)
    (project / "app.py").write_text(SOURCE)
    freeze(project, [project / "app.py"])
    assert hook.install(project) == (tmp_path / ".git" / "hooks" / "pre-commit").resolve()


def test_does_not_overwrite_someone_elses_hook(tmp_path):
    git(tmp_path, "init", "-q")
    other = tmp_path / ".git" / "hooks" / "pre-commit"
    other.write_text("#!/bin/sh\necho mine\n")
    with pytest.raises(FileExistsError):
        hook.install(tmp_path)
    assert hook.remove(tmp_path) is False
    assert other.read_text() == "#!/bin/sh\necho mine\n"


def test_remove(repo):
    assert hook.remove(repo) is True
    assert not (repo / ".git" / "hooks" / "pre-commit").exists()


def test_not_a_git_repo(tmp_path):
    with pytest.raises(FileNotFoundError):
        hook.install(tmp_path)
