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

| Task | Command |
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
