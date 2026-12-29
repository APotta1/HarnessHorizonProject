"""Install a git pre-commit hook that runs `harness check` before every commit."""

import shlex
import stat
import subprocess
import sys
from pathlib import Path

MARKER = "# installed by harness"


def hook_path(root: Path) -> Path:
    """Find the repository's pre-commit hook file, even when the project is a subfolder of the repo."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--git-path", "hooks/pre-commit"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        raise FileNotFoundError(f"{root} is not inside a git repository.") from None
    return (root / out).resolve()


def install(root: Path) -> Path:
    path = hook_path(root)
    if path.exists() and MARKER not in path.read_text():
        raise FileExistsError(f"{path} already exists and wasn't made by harness, so it was left alone.")

    # The hook calls this exact Python, so it works even when `harness` isn't on the PATH inside git
    command = f"{shlex.quote(sys.executable)} -m harnesshorizonproject.cli --root {shlex.quote(str(root))} check"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"""#!/bin/sh
{MARKER}
# Stops the commit when frozen code changed or an expected output is different.
{command}
status=$?
if [ $status -eq 1 ]; then
  echo ""
  echo "harness: commit blocked because frozen code changed (see above)."
  echo "  Undo the change, or ask for the function to be unfrozen,"
  echo "  or run 'harness freeze' to approve the change."
  echo "  To commit anyway: git commit --no-verify"
  exit 1
fi
if [ $status -ne 0 ] && [ $status -ne 2 ]; then
  echo "harness: the check couldn't run (exit code $status), so the commit wasn't checked."
fi
exit 0
""")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def remove(root: Path) -> bool:
    """Remove the hook if harness installed it. Returns False if there was nothing to remove."""
    path = hook_path(root)
    if path.exists() and MARKER in path.read_text():
        path.unlink()
        return True
    return False
