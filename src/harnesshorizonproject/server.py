"""MCP server: lets an AI agent see what's frozen, check its work, and ask before changing frozen code.

The agent gets no tool to approve or unfreeze. Only the user can, from their terminal.
"""

import argparse
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import approvals, store
from . import report as html_report
from .check import as_text, check_all, status_text
from .freeze import freeze as freeze_files

INSTRUCTIONS = """\
This project uses a harness that protects working code. Some functions are frozen: the user approved them,
and they must keep working exactly as they do now.

- Before editing, call `list_frozen` and leave those functions unchanged. Add new code instead,
  for example new functions that call the frozen ones.
- If a change truly needs a frozen function to change, call `request_unfreeze` and wait for the user.
  Don't edit the function until it shows as unfrozen.
- After every change, call `check` and tell the user plainly whether any frozen code or expected output changed.
"""

mcp = MCPServer(name="harness", instructions=INSTRUCTIONS)
ROOT = Path.cwd()


def _require_frozen() -> dict:
    data = store.load(ROOT)
    if data is None:
        raise ToolError("Nothing is frozen yet. Ask the user to run `harness freeze`, or call `freeze`.")
    return data


@mcp.tool()
def list_frozen() -> str:
    """List the frozen functions and expected outputs. Call this before editing and leave them unchanged."""
    return status_text(_require_frozen())


@mcp.tool()
def check() -> str:
    """Check whether any frozen function changed or any expected output is different.

    Call this after every change, and tell the user the result plainly.
    """
    _require_frozen()
    return as_text(check_all(ROOT), show_diff=True)


@mcp.tool()
def report() -> str:
    """Run the check and write the HTML report. Returns where the report was saved, for the user to open."""
    _require_frozen()
    result = check_all(ROOT)
    path = html_report.build(ROOT, result)
    verdict = "Nothing frozen has changed." if result.clean else "Some frozen code or outputs changed."
    return f"{verdict}\nReport saved to {path}\nThe user can open it in a browser."


@mcp.tool()
def freeze(paths: list[str], commands: list[str] | None = None) -> str:
    """Freeze the functions in these files or folders, and optionally save the output of example commands.

    Use this to protect new code the user is happy with. It refuses while any frozen code or expected output
    has changed: only the user can approve changes, by running `harness freeze` in their terminal.
    New commands are added to the saved ones, never replace them.
    """
    data = store.load(ROOT)
    if data is not None:
        result = check_all(ROOT)
        if not result.clean:
            raise ToolError(
                "Frozen code or an expected output has changed, so freezing now would approve that change. "
                "Only the user can approve it, by running `harness freeze` in their terminal. "
                "Call `check` to see what changed."
            )
        saved = [run["command"] for run in data.get("outputs", [])]
        commands = saved + [c for c in commands or [] if c not in saved]

    try:
        data = freeze_files(ROOT, [Path(p) for p in paths], commands)
    except (FileNotFoundError, RuntimeError) as err:
        raise ToolError(str(err)) from None
    except ValueError:
        raise ToolError(f"Paths must be inside the project folder: {ROOT}") from None
    return "Frozen.\n\n" + status_text(data)


@mcp.tool()
def request_unfreeze(function: str, reason: str) -> str:
    """Ask the user to unfreeze a frozen function you need to change, e.g. "todo.py::save_tasks".

    You can't unfreeze it yourself. Explain the reason in one sentence. Don't edit the function until
    `list_frozen` shows it as unfrozen.
    """
    _require_frozen()
    try:
        request = approvals.request_unfreeze(ROOT, function, reason)
    except KeyError as err:
        raise ToolError(err.args[0]) from None
    return (
        f"Request {request['id']} is waiting for the user.\n"
        f"Tell the user: \"I need to change the frozen function {request['function']} because {reason}. "
        f"To allow it, run `harness approve {request['id']}`; to say no, run `harness reject {request['id']}`.\"\n"
        "Don't change the function until it's approved."
    )


def main() -> None:
    global ROOT
    parser = argparse.ArgumentParser(prog="harness-mcp", description="Run the harness MCP server over stdio.")
    parser.add_argument("--root", default=".", help="project folder to protect (default: current folder)")
    ROOT = Path(parser.parse_args().root).resolve()
    mcp.run()


if __name__ == "__main__":
    main()
