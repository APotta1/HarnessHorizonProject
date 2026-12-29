"""Unfreezing frozen functions. The agent can only ask; the user approves or rejects."""

from pathlib import Path

from . import store

PENDING = "pending"
APPROVED = "approved"
REJECTED = "rejected"


def _load(root: Path) -> dict:
    data = store.load(root)
    if data is None:
        raise FileNotFoundError("Nothing is frozen yet. Run `harness freeze` first.")
    return data


def resolve(data: dict, ref: str) -> tuple[str, str]:
    """Turn `todo.py::save_tasks`, or just `save_tasks` if only one file has it, into (file, function)."""
    if "::" in ref:
        rel, name = ref.split("::", 1)
        if name in data["files"].get(rel, {}):
            return rel, name
        raise KeyError(f"`{ref}` is not frozen.")

    matches = [(rel, ref) for rel, functions in data["files"].items() if ref in functions]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise KeyError(f"`{ref}` is not frozen.")
    options = ", ".join(f"{rel}::{name}" for rel, name in matches)
    raise KeyError(f"`{ref}` is frozen in more than one file. Use one of: {options}")


def _unfreeze(data: dict, rel: str, name: str) -> None:
    record = data["files"][rel].pop(name)
    data.setdefault("unfrozen", {}).setdefault(rel, {})[name] = record


def unfreeze(root: Path, ref: str) -> str:
    """Unfreeze one function, so it's no longer checked. Only the user should do this."""
    data = _load(root)
    rel, name = resolve(data, ref)
    _unfreeze(data, rel, name)
    store.log_event(data, "unfreeze", f"{rel}::{name}")
    store.save(root, data)
    return f"{rel}::{name}"


def unfreeze_all(root: Path) -> int:
    """Unfreeze every function and drop the expected outputs, so nothing is protected any more."""
    data = _load(root)
    count = 0
    for rel in list(data["files"]):
        for name in list(data["files"][rel]):
            _unfreeze(data, rel, name)
            count += 1
    outputs = len(data.get("outputs", []))
    data["outputs"] = []
    data.pop("tests", None)
    store.log_event(data, "unfreeze", f"all {count} functions, {outputs} expected output(s) and saved tests")
    store.save(root, data)
    return count


def pending(data: dict) -> list[dict]:
    return [request for request in data.get("requests", []) if request["status"] == PENDING]


def request_unfreeze(root: Path, ref: str, reason: str) -> dict:
    """Record that the agent wants a function unfrozen. Asking again for the same function reuses the request."""
    data = _load(root)
    rel, name = resolve(data, ref)
    function = f"{rel}::{name}"
    for request in pending(data):
        if request["function"] == function:
            return request

    requests = data.setdefault("requests", [])
    request = {
        "id": f"r{len(requests) + 1}",
        "function": function,
        "reason": reason,
        "status": PENDING,
        "time": store.now(),
    }
    requests.append(request)
    store.log_event(data, "request", f"{request['id']}: unfreeze {function} ({reason})")
    store.save(root, data)
    return request


def _decide(root: Path, request_id: str, status: str) -> dict:
    data = _load(root)
    request = next((r for r in data.get("requests", []) if r["id"] == request_id), None)
    if request is None:
        raise KeyError(f"No request `{request_id}`. Run `harness requests` to see them.")
    if request["status"] != PENDING:
        raise ValueError(f"Request {request_id} was already {request['status']}.")

    request["status"] = status
    if status == APPROVED:
        rel, name = request["function"].split("::", 1)
        if name in data["files"].get(rel, {}):
            _unfreeze(data, rel, name)
    store.log_event(data, "approve" if status == APPROVED else "reject", f"{request_id}: {request['function']}")
    store.save(root, data)
    return request


def approve(root: Path, request_id: str) -> dict:
    return _decide(root, request_id, APPROVED)


def reject(root: Path, request_id: str) -> dict:
    return _decide(root, request_id, REJECTED)
