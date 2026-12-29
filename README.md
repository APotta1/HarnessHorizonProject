# HarnessHorizon

**Freeze code that works, keep prompting your AI agent, and find out the moment it changes anything you froze.**

When you ask an AI coding agent to add a feature, it often rewrites code that already worked, even though nobody asked it to. `list` used to print `1. Buy milk`; after "add due dates" it prints `[1] Buy milk (no date)`. HarnessHorizon catches that.

![The HarnessHorizon report: one frozen function changed, with the changed lines and the expected vs. actual output](docs/images/report.png)

## How it works

1. **Freeze** the code you're happy with. The harness fingerprints every function (formatting and comments don't count), saves what your example commands print, and records which of your tests pass.
2. **Keep prompting** your AI agent as usual.
3. **Check** after each change. Every frozen function shows ✅ unchanged or ❌ changed (with the exact lines), every saved output shows same or different (expected vs. got), and any test that stopped passing is named.
4. **Ask first.** If a feature really needs frozen code to change, the agent asks, and you approve or reject. The agent can't approve its own changes.
5. **Block bad commits** (optional). A git pre-commit hook stops commits while frozen code is changed.

Everything runs on your own computer. The harness doesn't use an LLM or an API key, so it's free.

## Install

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), and git.

```bash
git clone https://github.com/APotta1/HarnessHorizonProject.git
cd HarnessHorizonProject
uv sync
```

Then run commands with `uv run harness ...` from that folder. To get a `harness` command that works anywhere, also run `uv tool install .`

## Use it

`--root` is the folder of the project you're protecting (the current folder if you leave it out). The examples use the to-do app in [examples/todo_app](examples/todo_app).

**1. Freeze working code**, and save what some example commands print:
```bash
uv run harness --root examples/todo_app freeze todo.py --run "python todo.py add Buy milk" --run "python todo.py list"
```
Add `--tests "python -m pytest"` to also require that today's passing tests keep passing. Freeze a folder (`freeze src`) or the whole project (`freeze .`) to protect more files.

**2. Check for changes** after the AI edits something (`--diff` shows the changed lines):
```bash
uv run harness --root examples/todo_app check --diff
```

**3. See the report** in your browser:
```bash
uv run harness --root examples/todo_app report --open
```

| Command | What it does |
|---|---|
| `harness status` | List what's frozen and any requests waiting for you |
| `harness requests` | List the agent's unfreeze requests |
| `harness approve r1` / `harness reject r1` | Allow or refuse a request |
| `harness unfreeze todo.py::save_tasks` | Unfreeze one function yourself (`--all` unfreezes everything) |
| `harness freeze todo.py` | Freeze again: approves the current code, outputs, and test results |
| `harness install-hook` | Block git commits while frozen code is changed (`--remove` to undo) |

`harness check` exits with code 0 when nothing frozen changed and 1 when something did, so it also works in scripts and CI.

## Connect it to an AI agent (MCP)

The harness includes an MCP server, so any MCP-capable agent can use it. The agent gets five tools:

| Tool | What the agent uses it for |
|---|---|
| `list_frozen` | See what to leave alone before editing |
| `check` | Check its work after every change, and tell you the result |
| `request_unfreeze` | Ask you to unfreeze a function it needs to change |
| `report` | Write the HTML report for you |
| `freeze` | Protect new code you're happy with. Refuses while frozen code is changed, so the agent can't approve its own edits |

There's no approve or unfreeze tool. Only you can do that, from your terminal.

- **Claude Code:**
  ```bash
  claude mcp add harness -- uv --directory "<path to HarnessHorizonProject>" run harness-mcp --root "<path to your project>"
  ```
- **Cline, Continue, and other MCP tools** (these work with free local models through Ollama): add this to the tool's MCP settings:
  ```json
  {
    "mcpServers": {
      "harness": {
        "command": "uv",
        "args": ["--directory", "<path to HarnessHorizonProject>", "run", "harness-mcp", "--root", "<path to your project>"]
      }
    }
  }
  ```

## Results

The before/after test compares a plain AI agent with the same agent using the harness, adding 8 features to the to-do app with a free local model (`qwen2.5-coder:7b` through Ollama). Results will be added here when the run finishes. To run it yourself: `uv run python evals/run_eval.py --runs 3`

## How it's tested

- 55 automated tests (`uv run pytest`), passing on Python 3.11, 3.12 and 3.13
- End to end from the built package: freeze, check, report, approvals, the pre-commit hook blocking a commit, and every MCP tool called over a real stdio connection
- The before/after test above, with a real AI agent: [evals/run_eval.py](evals/run_eval.py)

## Limitations

- **Python only**, and only functions and methods are fingerprinted. A change outside a function (a constant, an import, a config file) is only caught if it changes an expected output or a test.
- **It detects; it doesn't stop the edit itself.** The agent can still edit frozen code. The harness reports it right away, and the pre-commit hook stops it from being committed.
- **Approvals rely on your agent asking before running terminal commands.** An agent that can run any shell command could run `harness approve` itself. Most agents ask you first; keep that setting on.
- **Expected outputs are only as good as the commands you choose.** Behavior that no command or test exercises isn't protected.

## Project layout

```
src/harnesshorizonproject/
├── cli.py           the `harness` commands
├── server.py        the MCP server (`harness-mcp`)
├── freeze.py        finds functions with ast, fingerprints them, saves the snapshot
├── check.py         compares the code now to the frozen version
├── outcomes.py      runs example commands and tests on a temporary copy, and compares results
├── approvals.py     unfreeze requests, approvals, and unfreezing
├── hook.py          the git pre-commit hook
├── report.py        builds the HTML report (templates/report.html)
└── store.py         reads and writes .harness/frozen.json
tests/               tests for the harness itself
evals/               the before/after test and its results
examples/todo_app/   the to-do app used for trying it out and for the test
docs/planning.md     the design notes written before building it
```

## License

MIT. See [LICENSE](LICENSE).
