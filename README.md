# Breadcrumb CLI

**Pick up any coding project where you left off ~ solo or with an AI agent.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](#how-it-works)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

You close a project for a week, or you open a fresh chat with your coding agent. Now you're re-reading files, re-running tests, and re-explaining what you were doing. Breadcrumb is a small command-line tool that remembers for you.

It saves checkpoints locally, detects which files changed since, remembers your test results (and marks them **STALE** when the code they depend on changes), and generates a handoff you can paste into your next session or give to an AI coding agent.

<!-- Optional: record a 20-30 second terminal demo (e.g. with https://github.com/charmbracelet/vhs or asciinema + agg),
save it as docs/demo.gif, and show it here:
![Breadcrumb demo](docs/demo.gif)
-->

## See it work

A real session against a small Python project (`recipe-box`), trimmed only where marked.

### 1. Save a checkpoint and verify the tests

```console
$ breadcrumb init --goal "Add ingredient search with partial matches"
Checkpoint saved.

$ breadcrumb checkpoint --note "Basic name search works; empty query returns all recipes" \
    --next "Make search match partial ingredient names" \
    --file src/search.py --file tests/test_search.py
Checkpoint saved.

$ breadcrumb verify --input src/search.py --input tests/test_search.py -- python -m unittest discover -s tests
... (unittest output trimmed) ...
Ran 3 tests in 0.000s
OK
```

### 2. Come back later: `breadcrumb resume`

```text
BREADCRUMB  /  PROJECT BRIEF ------------
Goal (checkpoint): Add ingredient search with partial matches

NEXT ACTION -----------------------------
Review the recorded next task against the working tree: Make search match partial ingredient names

PROJECT FILES ---------------------------
Coverage: 4 full text
Changed paths: 0
Recent commit: d0c9760 Initial recipe search
Last checkpoint: 2027-01-01T21:12:11.636451+00:00 at d0c97603e87e809f4667736ab6f9c23514fbcc60
Checkpoint files: src/search.py, tests/test_search.py
Recorded progress: Basic name search works; empty query returns all recipes

TEST RESULTS ----------------------------
[PASS] python -m unittest discover -s tests (exit 0)
       declared inputs unchanged
Feature completeness has not been established.
```

### 3. Edit a tracked file: the test result goes stale

```console
$ echo "# partial matching requested" >> src/search.py
$ breadcrumb resume
```

Only the changed lines are shown here; everything else matched step 2.

```text
...
Changed paths: 1
Recent commit: d0c9760 Initial recipe search
   M  src/search.py
...
TEST RESULTS ----------------------------
[STALE / last PASS] python -m unittest discover -s tests (exit 0)
       rerun src/search.py
Feature completeness has not been established.
```

### 4. Hand off to your next session or coding agent: `breadcrumb handoff`

```text
# recipe-box handoff
Revision: d0c97603e87e809f4667736ab6f9c23514fbcc60 | Changed paths: 1
Goal (checkpoint): Add ingredient search with partial matches
Recorded note: Basic name search works; empty query returns all recipes
Next: Review the recorded next task against the working tree: Make search match partial ingredient names
Checkpoint files: src/search.py, tests/test_search.py
Suggested files: NOTES.md, src/search.py, tests/test_search.py, README.md

## Pending worktree paths

     M  src/search.py

## Verification
- ["python", "-m", "unittest", "discover", "-s", "tests"] (exit 0, rerun)
  Inputs: src/search.py, tests/test_search.py
  Changed: src/search.py
Feature completeness has not been established.
```

## Try it in a minute

Requires **Python 3.11+** and **Git**. Breadcrumb has no runtime dependencies - it uses only the Python standard library. (Not on PyPI yet, so install from source.)

```sh
git clone https://github.com/Sankett111/Breadcrumb.git
cd Breadcrumb
python -m pip install -e .
```

Then open any Git project and run:

```sh
cd ../my-app
breadcrumb init --goal "Improve search"
breadcrumb save "Test empty input"
breadcrumb resume
```

- Run `breadcrumb` with no arguments for the welcome menu.
- Don't want to install yet? From the Breadcrumb source folder, run `python -B -m breadcrumb resume ../my-app` (on Windows: `..\my-app`).
- Commands use the current folder by default. Every command except `save` and `completion` also accepts a Git folder path, e.g. `breadcrumb resume ../my-app`.

## Core workflow

### 1. Set a goal (once per project)

```sh
breadcrumb init --goal "Improve search"
```

`init` saves your first goal. It only works once per project - after that, use `checkpoint` to update your notes (passing a new `--goal` starts a fresh checkpoint state).

### 2. Save where you stopped

```sh
breadcrumb checkpoint --note "Fixed search" --next "Test empty searches" \
    --file src/search.py --file tests/test_search.py
```

- `--note` - what you did or decided.
- `--next` - the next task; it becomes the first line under **NEXT ACTION** when you resume.
- `--file` - pin repository-relative files to revisit (repeatable; `--clear-files` removes all pins).
- Each checkpoint builds on the previous one, so you only need to pass what changed.
- In a hurry: `breadcrumb save "Test empty input"` records just the next task for the current folder.

### 3. Run tests and remember the result

```sh
breadcrumb verify --input tests/test_cli.py -- python -m unittest discover -s tests
```

Put the command you want to run after `--`, and list the files the result depends on with `--input` (repeat `--input` for each source, test, or config file).

- Breadcrumb hashes every input before and after the run. If an input changes while the test is running, the result is discarded.
- If a tracked input changes later, the saved result is shown as **STALE** until you run `verify` again.
- `verify` exits with the test command's exit code, so it is safe to use in scripts.

### 4. Pick up where you left off

```sh
breadcrumb resume                      # project brief, next action, test status
breadcrumb status                      # same brief without the --goal override
breadcrumb handoff                     # Markdown summary to paste into a chat
breadcrumb handoff --json              # same data for tools and agents
breadcrumb history --search "search"   # find an old note
```

- `resume --goal "..."` and `handoff --goal "..."` try a goal for that run without saving it.
- `history` lists checkpoint IDs; `history --id 3` or `handoff --id 3` reopens that specific checkpoint (`handoff --id` re-checks files as they are now).
- The next action is chosen in this order: your recorded next task → a stale or failing check that touches your goal → the file and line that best match your goal → the first pending change → a generic prompt.

## Using it with AI coding agents

Coding agents start every session without your context. Breadcrumb gives them a short, current one.

**Any chat (Claude, ChatGPT, Gemini, ...):** run `breadcrumb handoff` in your repo and paste the output into the chat.

**Agents that can run shell commands (Claude Code, Codex CLI, Cursor, ...):** tell the agent to run:

```sh
breadcrumb handoff --json
```

in the repository checkout. The agent still needs access to the project files to edit code or run tests; the handoff only carries context.

What `--json` returns (abridged from the run above - the real output is one line; checkpoint timestamps, per-file SHA-256 hashes, and empty fields are omitted here):

```json
{
  "schema_version": 1,
  "head": "d0c97603e87e809f4667736ab6f9c23514fbcc60",
  "goal": "Add ingredient search with partial matches",
  "goal_source": "checkpoint",
  "checkpoint": {
    "goal": "Add ingredient search with partial matches",
    "next": "Make search match partial ingredient names",
    "note": "Basic name search works; empty query returns all recipes",
    "files": ["src/search.py", "tests/test_search.py"]
  },
  "changes": { "src/search.py": " M" },
  "recent_commits": ["d0c9760 Initial recipe search"],
  "checkpoint_revision_changed": false,
  "coverage": { "full text": 4 },
  "verification": [
    {
      "command": ["python", "-m", "unittest", "discover", "-s", "tests"],
      "exit_code": 0,
      "changed_inputs": ["src/search.py"],
      "applicability": "rerun"
    }
  ],
  "next_action": "Review the recorded next task against the working tree: Make search match partial ingredient names",
  "matching_paths": ["NOTES.md", "src/search.py", "tests/test_search.py", "README.md"],
  "unknowns": ["Feature completeness has not been established."]
}
```

Breadcrumb itself makes no network requests and has no telemetry or accounts. The agent only sees the context you paste or ask it to read.

## Why not just...?

| Approach | Where it falls short | What Breadcrumb adds |
| --- | --- | --- |
| `NOTES.md` / `TODO.txt` | You have to remember to update it, and it can't tell you when it's out of date | Checkpoints tied to the current commit, pinned files, searchable history |
| `git log` / `git status` | Shows what changed, not what you meant to do next or whether tests still pass | Your saved intent next to Git's facts; test results marked **STALE** when inputs change |
| `CLAUDE.md` / `AGENTS.md` | Instructions written once, not a snapshot of this session | A handoff generated fresh from the current worktree, checkpoints, and checks |
| Editor or hosted agent memory | Often tied to one tool, account, or cloud | A local, tool-agnostic CLI: Markdown for humans, `--json` for any harness |

## How it works

- **Git-aware** - finds the repo root with Git and looks at tracked plus untracked (non-ignored) files via `git ls-files`. Changed files and commits since a checkpoint come from Git.
- **Language-agnostic scanning** - reads up to 32 KiB of each text file; binary and non-UTF-8 files are reported as such and skipped. It picks up the first descriptive line of a README, the first `TODO`/`FIXME`, and lines matching words from your goal (preferring Python `assert` lines inside matching tests on ties).
- **Local storage** - checkpoints and check results are append-only events in a SQLite database at `~/.breadcrumb/<sha256-of-repo-path>.sqlite3`. Override the folder with `BREADCRUMB_HOME` (it must be outside the inspected repository). Nothing is written into your Git history.
- **Honest by design** - the brief always states what it does *not* know, e.g. `Feature completeness has not been established.`
- **Zero dependencies, tested** - pure Python standard library, 17 unit tests: `python -m unittest discover -s tests`.

## Command reference

| Task | Command |
| --- | --- |
| Save my first project goal | `breadcrumb init --goal "Improve search"` |
| Save one next task | `breadcrumb save "Test empty input"` |
| Save what I did and what comes next | `breadcrumb checkpoint --note "Fixed search" --next "Test empty searches"` |
| Pin files to revisit | `breadcrumb checkpoint --file src/search.py --file tests/test_search.py` |
| Pick up where I left off | `breadcrumb resume` |
| See recent changes and test results | `breadcrumb status` |
| Give a new chat my project context | `breadcrumb handoff` |
| Machine-readable handoff | `breadcrumb handoff --json` |
| Run a test and remember the result | `breadcrumb verify --input tests/test_cli.py -- python -m unittest discover -s tests` |
| Find an old note | `breadcrumb history --search "search"` |
| List the files Breadcrumb can inspect | `breadcrumb scan` |
| Print PowerShell tab completion | `breadcrumb completion` |

- `--json` works on `scan`, `resume`, `status`, `handoff`, and `history`.
- `history --limit N` controls how many checkpoints are listed (default 10).
- `breadcrumb <command> --help` shows the flags for any command, and `breadcrumb` alone opens the welcome menu.

## Status and limitations

Breadcrumb is early-stage software (v0.1.0) maintained by one person - commands and the JSON schema may still change.

- **`verify` only tracks files you declare** with `--input`. It does not trace imports, so an undeclared file changing will not mark a result stale.
- **Scanning is heuristic** - keyword matching over the first 32 KiB of each text file, not a language parser. Goal matching compares the goal's words (3+ characters) against file paths, contents, and hints.
- **Tab completion is PowerShell-only** for now.
- **Not on PyPI yet** - install from source until a release is published.

## Contributing

Issues and pull requests are welcome. Run the tests before sending a change:

```sh
python -m unittest discover -s tests
```

If Breadcrumb saves you time, a star helps other developers find it.

## License

MIT © 2027 Sanket Nandurkar ~ see [LICENSE](LICENSE).

<details>
<summary>PowerShell tab completion</summary>

Run this once per PowerShell session after installing Breadcrumb:

```powershell
breadcrumb completion | Out-String | Invoke-Expression
```

Type `breadcrumb ch` and press Tab for `checkpoint`. Try `breadcrumb checkpoint --n` and press Tab to cycle through `--next` and `--note`. To load completion in every new session, add the same line to your PowerShell profile.

</details>
