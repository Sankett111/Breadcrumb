# Breadcrumb CLI

Come back to a coding project and see what to do next. Breadcrumb remembers your notes, checks which files changed, and makes a short summary you can give to another person or coding agent.

## Try it in a minute

You need Python 3.11 or newer and Git. If this is your first download, run these two commands. If you already have the source, open a terminal in that folder and skip to the install command.

```sh
git clone https://github.com/Sankett111/Breadcrumb.git
cd Breadcrumb
```

Install once in your Python environment:

```sh
python -m pip install -e .
breadcrumb
```

Type `breadcrumb` for the welcome menu. Commands use the current folder by default. Look under **NEXT ACTION** for a place to start. To try it before installing, use `python -B -m breadcrumb resume` from the source folder.

To use another project, open its local Git folder and run `breadcrumb resume`, or pass its path, such as `breadcrumb resume ../xeni`. The scanner works across programming languages. To verify a project, supply its own test command and install the tools that command needs.

**Using a coding agent?** Paste the output of `breadcrumb handoff` into its chat. A harness that can run shell commands and read JSON can call `breadcrumb handoff --json` directly in the checkout. To edit files or run tests, the agent also needs access to the project. Detailed context and verification history stay local to the worktree.

Before you stop working, save a note. Next time, reopen it:

```sh
breadcrumb save "Test searching old notes"
breadcrumb resume
```

### Turn on PowerShell Tab completion

Run this once per PowerShell session after installing Breadcrumb:

```powershell
breadcrumb completion | Out-String | Invoke-Expression
```

Type `breadcrumb ch` and press Tab for `checkpoint`. Try `breadcrumb checkpoint --n` and press Tab to cycle through `--next` and `--note`. To load completion in every new session, put that same setup line in your PowerShell profile.

## Which command do I need?

| I want to… | Command |
|---|---|
| Save one next task | `breadcrumb save "Test empty input"` |
| Pick up where I left off | `breadcrumb resume` |
| Save what I did and what comes next | `breadcrumb checkpoint --note "Fixed search" --next "Test empty searches"` |
| Give a new chat my project context | `breadcrumb handoff` |
| See recent changes and test results | `breadcrumb status` |
| Find an old note | `breadcrumb history --search "search"` |
| List the files Breadcrumb can inspect | `breadcrumb scan` |
| Save my first project goal | `breadcrumb init --goal "Improve search"` |
| Run a test and remember the result | `breadcrumb verify --input tests/test_cli.py -- python -m unittest discover -s tests` |

For `verify`, put the command you want to run after `--`. Repeat `--input` for each source, test or config file the result depends on. The example tracks only the test file. If a tracked input changes, Breadcrumb marks that result **STALE** so you know to test again.

Type `breadcrumb` for the menu or `breadcrumb checkpoint --help` for one command. Pin a file with `checkpoint --file`. Use `history` to find a checkpoint ID, then `handoff . --id 3` to revisit it. Replace 3 with your ID.

## How the engine works

Breadcrumb runs locally with Python, Git and SQLite. It needs no model or API key.

| Part | Job |
|---|---|
| Git scanner · `project.py` | Asks Git for commits and changed paths. Reads up to 32 KiB of content per file to find clues such as goal words and test assertions. |
| Memory · `state.py` | Saves notes and check results in SQLite under `~/.breadcrumb`. A file fingerprint (SHA-256) lets it detect changes to a test's declared inputs. Each checkout has its own history. |
| CLI · `__main__.py` | Combines saved notes with today's scan. A saved next task for the same goal takes priority. It can also suggest revisiting a failed check, rerunning a stale one, or opening a matching line. |

## Why give an agent a handoff?

The design brings together three familiar ideas. Git status shows what changed. A developer's end-of-day note explains what to do next. A test runner tells you whether a check passed. Breadcrumb puts all three in one handoff and adds a way to tell when a test result needs another look.

A Git diff shows the edits. Your checkpoint adds **why you made them** and **what you meant to do next**. The verification record adds **which command ran, how it ended, and whether its inputs have changed**. Paste `breadcrumb handoff` into a chat, or let an agent harness (the program running the agent) read `breadcrumb handoff --json`.

**Evidence so far:** In one trial on this repo, a fresh agent received the repo path and the handoff, found the unfinished task, fixed it and passed its test. That is one successful trial. A percentage improvement needs comparable runs with and without the handoff. A percentile also needs a comparison group. Neither has been measured.

## Test Breadcrumb

**Speed.** In one local Windows benchmark, Breadcrumb scanned 1,004 paths in 1.06 seconds, including two 128 MiB files. The scanner samples the start of each file. Verification reads each declared input in full, so verifying large files can take longer. To time the same scan on your machine, run `python -m unittest discover -s tests -k large_inventory -v`.

**Reliability.** Tests cover preserving uncommitted work, recovering saved tasks, and flagging checks whose inputs changed. Compared with copying a test result into a chat, Breadcrumb can check those files again the next time you open the project. It only tracks the inputs you declare. We haven't run a head-to-head benchmark against other tools, so their relative speed and reliability are still open questions.

From the source folder, run `python -B -m unittest discover -s tests -v`. A passing run ends with `OK`.
