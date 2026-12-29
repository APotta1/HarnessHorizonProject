import asyncio
import shlex
import sys

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from harnesshorizonproject import server, store

SOURCE = '''
def list_tasks():
    print("1. Buy milk")


list_tasks()
'''
PY = shlex.quote(sys.executable)


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "todo.py").write_text(SOURCE)
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return tmp_path


def test_agent_tools_have_no_way_to_approve():
    names = {tool.name for tool in asyncio.run(server.mcp.list_tools())}
    assert names == {"list_frozen", "check", "report", "freeze", "request_unfreeze"}


def test_tools_before_anything_is_frozen(project):
    with pytest.raises(ToolError, match="Nothing is frozen yet"):
        server.check()


def test_agent_can_freeze_and_check(project):
    text = server.freeze(["todo.py"], [f"{PY} todo.py"])
    assert "todo.py: list_tasks" in text
    assert "0 of 1 frozen functions changed." in server.check()
    assert "Leave these unchanged".lower() in server.list_frozen().lower()


def test_agent_cannot_approve_its_own_change_by_refreezing(project):
    server.freeze(["todo.py"], [f"{PY} todo.py"])
    (project / "todo.py").write_text(SOURCE.replace("1. Buy milk", "[1] Buy milk"))

    assert "❌ list_tasks" in server.check()
    with pytest.raises(ToolError, match="Only the user can approve"):
        server.freeze(["todo.py"])


def test_agent_commands_are_added_not_replaced(project):
    server.freeze(["todo.py"], [f"{PY} todo.py"])
    (project / "new.py").write_text("def helper():\n    return 1\n")
    server.freeze(["new.py"], [f"{PY} -c 'print(2)'"])

    commands = [run["command"] for run in store.load(project)["outputs"]]
    assert commands == [f"{PY} todo.py", f"{PY} -c 'print(2)'"]


def test_request_unfreeze_tells_the_agent_to_ask_the_user(project):
    server.freeze(["todo.py"])
    text = server.request_unfreeze("list_tasks", "the list needs due dates")
    assert "harness approve r1" in text
    assert "Waiting for your approval" in server.list_frozen()


def test_report_tool(project):
    server.freeze(["todo.py"])
    assert ".harness/report.html" in server.report()


def test_paths_outside_the_project_are_refused(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "x.py"
    outside.write_text("def f():\n    pass\n")
    with pytest.raises(ToolError, match="inside the project"):
        server.freeze([str(outside)])


def test_call_tool_through_mcp(project):
    server.freeze(["todo.py"])
    result = asyncio.run(server.mcp.call_tool("check", {}))
    assert "0 of 1 frozen functions changed." in result.content[0].text
