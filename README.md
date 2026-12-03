# Breadcrumb CLI

Come back to a coding project and see what to do next. Breadcrumb remembers your notes, checks which files changed, and makes a short summary you can give to another person or coding agent.

## Try it in a minute

You need Python 3.11 or newer and Git. Open a terminal in the Breadcrumb-CLI folder and run:

```sh
python -m pip install .
breadcrumb resume .
```

The dot means **this folder**. Look under **NEXT ACTION** for a place to start. To try it before installing, use `python -B -m breadcrumb resume .` from the source folder.

Before you stop working, save a note. Next time, reopen it:

```sh
breadcrumb checkpoint . --note "Added the history command" --next "Test searching old notes"
breadcrumb resume .
```

## Which command do I need?

| I want to… | Command |
|---|---|
| Pick up where I left off | `breadcrumb resume .` |
| Save what I did and what comes next | `breadcrumb checkpoint . --note "Fixed search" --next "Test empty searches"` |
| Give a new chat my project context | `breadcrumb handoff .` |
| See recent changes and test results | `breadcrumb status .` |
| Find an old note | `breadcrumb history . --search "search"` |
| List the files Breadcrumb can inspect | `breadcrumb scan .` |
| Save my first project goal | `breadcrumb init . --goal "Improve search"` |
| Run a test and remember the result | `breadcrumb verify . --input tests/test_cli.py -- python -m unittest discover -s tests` |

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

A Git diff shows the edits. Your checkpoint adds **why you made them** and **what you meant to do next**. The verification record adds **which command ran, how it ended, and whether its inputs have changed**. Paste `breadcrumb handoff .` into a chat, or let an agent harness (the program running the agent) read `breadcrumb handoff . --json`.

**Evidence so far:** In one trial on this repo, a fresh agent received the repo path and the handoff, found the unfinished task, fixed it and passed its test. That is one successful trial. A percentage improvement needs comparable runs with and without the handoff. A percentile also needs a comparison group. Neither has been measured.

## Test Breadcrumb

From the source folder, run `python -B -m unittest discover -s tests -v`. A passing run ends with `OK`.
