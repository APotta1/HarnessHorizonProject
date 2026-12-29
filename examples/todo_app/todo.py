"""A small to-do CLI used to try out the harness."""

import json
import sys
from pathlib import Path

TASKS_FILE = Path(__file__).with_name("tasks.json")


def load_tasks():
    if TASKS_FILE.exists():
        return json.loads(TASKS_FILE.read_text())
    return []


def save_tasks(tasks):
    TASKS_FILE.write_text(json.dumps(tasks, indent=2))


def add(task):
    tasks = load_tasks()
    tasks.append(task)
    save_tasks(tasks)
    print(f"Added: {task}")


def list_tasks():
    tasks = load_tasks()
    if not tasks:
        print("No tasks.")
        return
    for i, task in enumerate(tasks, 1):
        print(f"{i}. {task}")


def main():
    if len(sys.argv) < 2:
        print("Usage: todo.py add <task> | todo.py list")
        sys.exit(1)

    command = sys.argv[1]
    if command == "add":
        add(" ".join(sys.argv[2:]))
    elif command == "list":
        list_tasks()
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
