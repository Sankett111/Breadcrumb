"""Parse commands and route them to the scanner, checkpoint store or briefing."""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

from .briefing import briefing
from .project import current_head, repository, scan
from .state import digest, recent_checkpoints, save_check, save_checkpoint
from .terminal import powershell_completion, render, render_handoff, render_history, welcome


COMMANDS = {
    "save": "Remember one task for next time.",
    "resume": "See what to do next.",
    "handoff": "Make a summary to paste into a new chat.",
    "scan": "List the files Breadcrumb can read.",
    "status": "See recent changes and test results.",
    "init": "Save your first goal.",
    "checkpoint": "Save a note for your next session.",
    "history": "Find a note you saved earlier.",
    "verify": "Run a test and remember which files it checked.",
    "completion": "Print the PowerShell Tab completion setup.",
}
EXAMPLES = {
    "save": 'save "Test empty input"',
    "completion": "completion",
    "resume": 'resume --goal "Finish the search tests"',
    "handoff": "handoff", "scan": "scan", "status": "status",
    "init": 'init --goal "Build a quiz game"',
    "checkpoint": 'checkpoint --note "Added questions" --next "Test the score"',
    "history": 'history --search "score"',
    "verify": "verify --input tests/test_cli.py -- python -m unittest discover -s tests",
}


def positive_number(value):
    number = int(value)
    if not 1 <= number <= sys.maxsize:
        raise argparse.ArgumentTypeError("Enter a positive number within the system range.")
    return number


def build_parser():
    parser = argparse.ArgumentParser(prog="breadcrumb", description="Pick up where you left off in a Git project.",
                                     epilog="Start here: breadcrumb resume .   |   More help: breadcrumb checkpoint --help")
    subs = parser.add_subparsers(dest="action", required=True, title="commands", metavar="COMMAND")
    parsers = {}
    for name, description in COMMANDS.items():
        p = subs.add_parser(name, help=description, description=description,
                            epilog=f"Try: breadcrumb {EXAMPLES[name]}")
        parsers[name] = p
        if name == "save":
            p.set_defaults(repo=".")
            p.add_argument("task", help="Next task, in quotes.")
            continue
        if name == "completion":
            continue
        p.add_argument("repo", nargs="?", default=".", help="Git project folder (default: this folder).")
        if name == "handoff":
            p.add_argument("--id", type=positive_number, help="Use the note with this ID and check the files as they are now.")
        if name == "history":
            lookup = p.add_mutually_exclusive_group()
            lookup.add_argument("--search", default="", help="Find text in goals, notes, next tasks or pinned paths.")
            lookup.add_argument("--id", type=positive_number, help="Open a saved checkpoint by its local ID.")
            p.add_argument("--limit", type=positive_number, default=10, help="Maximum checkpoints to show (default: 10).")
        if name in ("scan", "resume", "status", "handoff", "history"):
            p.add_argument("--json", action="store_true", help="Print data for another tool to read.")
        if name in ("resume", "init", "checkpoint", "handoff"):
            p.add_argument("--goal", required=name == "init", help="What you want to finish.")
        if name == "checkpoint":
            p.add_argument("--next", help="Next task")
            p.add_argument("--note", help="Progress or decision")
            pins = p.add_mutually_exclusive_group()
            pins.add_argument("--file", action="append", help="Pin a repository-relative file (repeatable).")
            pins.add_argument("--clear-files", action="store_true", help="Remove all pinned files.")
        if name == "verify":
            p.add_argument("--input", action="append", required=True, help="File the test depends on. Repeat for each file. Put the test command after --.")
    return parser, parsers


def verify(root, names, command):
    if not command:
        raise ValueError("verify requires -- COMMAND [ARG ...]")
    inputs = {}
    for name in names:
        path = Path(name)
        if path.anchor or ".." in path.parts:
            raise ValueError("Use repository-relative input paths")
        inputs[name] = digest(root, name)

    result = subprocess.run(command, cwd=root)
    for name, before in inputs.items():
        if digest(root, name) != before:
            raise ValueError("Inputs changed during verification. Result discarded.")
    save_check(root, inputs, command, result.returncode)
    return result.returncode


def pinned_files(root, names):
    files = []
    for name in names:
        path = Path(name)
        target = root / path
        if path.anchor or ".." in path.parts or not target.resolve().is_relative_to(root) or not target.is_file():
            raise ValueError(f"Expected an existing repository-relative file: {name}")
        files.append(path.as_posix())
    return list(dict.fromkeys(files))


def checkpoint_updates(root, args):
    if args.action == "save":
        if not args.task.strip():
            raise ValueError("Enter a task to save.")
        return {"next": args.task}
    updates = {}
    for field in ("goal", "next", "note"):
        value = getattr(args, field, None)
        if value is not None:
            updates[field] = value
    if args.action == "checkpoint":
        if args.clear_files:
            updates["files"] = []
        elif args.file:
            updates["files"] = pinned_files(root, args.file)
    return updates


def load_report(root, args):
    if args.action == "scan":
        return scan(root)
    checkpoint_id = getattr(args, "id", None)
    limit = getattr(args, "limit", 1)
    search = getattr(args, "search", "")
    entries = recent_checkpoints(root, limit, search, checkpoint_id)
    if checkpoint_id is not None and not entries:
        raise ValueError(f"No checkpoint with ID {checkpoint_id} in this worktree")
    if args.action == "history":
        return {"schema_version": 1, "checkpoints": entries}
    checkpoint = entries[0] if entries else {}
    if checkpoint_id is None:
        checkpoint.pop("id", None)
    return briefing(root, checkpoint, getattr(args, "goal", None))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        welcome(COMMANDS)
        return 0
    parser, parsers = build_parser()
    command = []
    if argv[0] == "verify" and "--" in argv:
        split = argv.index("--")
        command, argv = argv[split + 1:], argv[:split]
    args = parser.parse_args(argv)
    if args.action == "completion":
        powershell_completion(parsers)
        return 0
    try:
        root = repository(args.repo)
        if args.action == "verify":
            return verify(root, args.input, command)
        if args.action in ("init", "checkpoint", "save"):
            updates = checkpoint_updates(root, args)
            save_checkpoint(root, current_head(root), updates, initialize=args.action == "init")
            print("Checkpoint saved.")
            return 0

        data = load_report(root, args)
        if args.json:
            print(json.dumps(data))
        elif args.action == "history":
            render_history(data["checkpoints"], args.search)
        elif args.action == "handoff":
            render_handoff(data, root)
        else:
            render(data)
        return 0
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        print(f"breadcrumb: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
