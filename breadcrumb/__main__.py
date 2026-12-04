import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from .terminal import accent, powershell_completion, welcome

from .project import checkpoint_paths, git, goal_terms, repository, scan
from .state import digest, history, recent_checkpoints, reconcile, save


def verification_action(checks, words):
    seen = set()
    for check in reversed(checks):
        inputs = tuple(sorted(check["inputs"]))
        key = (tuple(check["command"]), inputs)
        if key in seen:
            continue
        seen.add(key)
        if not any(words.intersection(re.findall(r"[a-z0-9]+", path.lower())) for path in inputs):
            continue
        command = json.dumps(check["command"])
        if check["changed_inputs"]:
            paths = ", ".join(check["changed_inputs"])
            return f"Rerun the recorded check {command}. Changed inputs: {paths}."
        if check["exit_code"] != 0:
            return f"Investigate the failed check {command} (exit {check['exit_code']})."
    return None


def briefing(report, checkpoint, checks, preference):
    files = report["files"]
    readme = next((f for f in files if f.get("description") and "/" not in f["path"]), {})
    recorded = preference or checkpoint.get("goal")
    goal = recorded or readme.get("description") or "Project goal unknown"
    words = goal_terms(goal)
    candidates = []
    for f in files:
        hint = f.get("task_hint", {})
        tokens = set(re.findall(r"[a-z0-9]+", (f["path"] + " " + hint.get("text", "")).lower()))
        match = f.get("goal_match", {})
        matches = sorted((words & tokens) | set(match.get("terms", [])))
        if matches and f["coverage"] in {"full text", "text prefix"}:
            candidates.append((len(matches), f["path"], matches, f.get("goal_match")))
    candidates.sort(key=lambda item: (-item[0], not (item[3] or {}).get("assertion"), item[1]))
    if checkpoint.get("next") and (not preference or preference == checkpoint.get("goal")):
        action = "Review the recorded next task against the working tree: " + checkpoint["next"]
    elif check_action := verification_action(checks, words):
        action = check_action
    elif candidates:
        _, path, terms, match = candidates[0]
        if match:
            action = f"Review {path}:{match['line']} against your goal: {match['text']}"
        else:
            action = f"Inspect {path} for the goal terms {', '.join(terms)}."
    elif report["changes"]:
        action = "Inspect the pending change in " + next(iter(report["changes"])) + " and confirm how it relates to your goal."
    else:
        action = "Confirm the intended outcome and choose a component to inspect."
    return {
        "schema_version": 1, "head": report["head"], "goal": goal,
        "goal_source": "user" if preference else "checkpoint" if recorded else readme.get("path", "unknown"),
        "checkpoint": checkpoint, "changes": report["changes"], "recent_commits": report["recent_commits"],
        "checkpoint_revision_changed": checkpoint["head"] != report["head"] if "head" in checkpoint else None,
        "coverage": dict(Counter(f["coverage"] for f in files)),
        "verification": checks, "next_action": action,
        "matching_paths": [item[1] for item in candidates[:5]],
        "unknowns": ["Feature completeness has not been established."] +
                    ([] if checks else ["No verification results recorded."]),
    }


def print_checkpoint_revision(data):
    if data["checkpoint_revision_changed"]:
        saved = data["checkpoint"]["head"] or "before the first commit"
        current = data["head"] or "unborn HEAD"
        print(f"Revision changed since checkpoint: {saved} -> {current}")
        paths = data["checkpoint_changed_paths"]
        if paths is None:
            print("Committed file comparison unavailable.")
        else:
            print(f"Committed paths changed: {len(paths)}")
            for path in paths[:10]:
                print("  ", path)
            if len(paths) > 10:
                print("Showing 10 paths. See --json for all.")


def print_checkpoint_files(data):
    files = data["checkpoint"].get("files", [])
    if files:
        print("Checkpoint files:", ", ".join(files))


def heading(title):
    rule = " " + "-" * max(3, 40 - len(title))
    return accent(title, "36") + rule


def render(data):
    if "files" in data:
        print(heading("BREADCRUMB  /  FILE INVENTORY"))
        print(f"{'Git':4}{'Coverage':18}Path")
        for row in data["files"]:
            print(f"{data['changes'].get(row['path'], '  ')}  {row['coverage']:16}  {row['path']}")
        return
    print(heading("BREADCRUMB  /  PROJECT BRIEF"))
    print(f"Goal ({data['goal_source']}): {data['goal']}")
    print("\n" + heading("NEXT ACTION"))
    print(data["next_action"])
    print("\n" + heading("PROJECT FILES"))
    print("Coverage:", ", ".join(f"{n} {kind}" for kind, n in data["coverage"].items()) or "0 files")
    print(f"Changed paths: {len(data['changes'])}")
    for commit in data["recent_commits"]:
        print("Recent commit:", commit)
    for path, status in list(data["changes"].items())[:20]:
        print(f"  {status}  {path}")
    if len(data["changes"]) > 20:
        print(f"Showing 20 of {len(data['changes'])} changes. See --json for all.")
    cp = data["checkpoint"]
    if cp:
        print("Last checkpoint:", cp["time"], "at", cp.get("head") or "unborn HEAD")
        print_checkpoint_revision(data)
        print_checkpoint_files(data)
        if cp.get("note"):
            print("Recorded progress:", cp["note"])
    print("\n" + heading("TEST RESULTS"))
    for check in data["verification"]:
        label = "PASS" if check["exit_code"] == 0 else "FAIL"
        if check["changed_inputs"]:
            label = f"STALE / last {label}"
        print(f"[{label}] {subprocess.list2cmdline(check['command'])} (exit {check['exit_code']})")
        print("      ", check["applicability"], *check["changed_inputs"])
    print(*data["unknowns"], sep="\n")


def render_handoff(data, root):
    print(f"# {root.name} handoff")
    if "id" in data["checkpoint"]:
        print(f"Selected checkpoint: #{data['checkpoint']['id']} saved {data['checkpoint']['time']}")
    print(f"Revision: {data['head'] or 'unborn HEAD'} | Changed paths: {len(data['changes'])}")
    print_checkpoint_revision(data)
    print(f"Goal ({data['goal_source']}): {data['goal']}")
    if data["checkpoint"].get("note"):
        print("Recorded note:", data["checkpoint"]["note"])
    print("Next:", data["next_action"])
    print_checkpoint_files(data)
    if data["matching_paths"]:
        print("Suggested files:", ", ".join(data["matching_paths"]))
    changes = data["changes"]
    if changes:
        print("\n## Pending worktree paths\n")
        for path, status in list(changes.items())[:10]:
            print(f"    {status}  {path}")
        if len(changes) > 10:
            print(f"\nShowing 10 of {len(changes)} changes. See `--json` for all.")
    latest = {}
    for check in data["verification"]:
        latest[tuple(check["command"]), tuple(sorted(check["inputs"]))] = check
    print("\n## Verification")
    for check in latest.values():
        command = json.dumps(check["command"])
        print(f"- {command} (exit {check['exit_code']}, {check['applicability']})")
        print("  Inputs:", ", ".join(check["inputs"]))
        if check["changed_inputs"]:
            print("  Changed:", ", ".join(check["changed_inputs"]))
    print(*data["unknowns"], sep="\n")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="breadcrumb", description="Pick up where you left off in a Git project.",
                                     epilog="Start here: breadcrumb resume .   |   More help: breadcrumb checkpoint --help")
    subs = parser.add_subparsers(dest="action", required=True, title="commands", metavar="COMMAND")
    commands = {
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
    examples = {
        "save": 'save "Test empty input"',
        "completion": "completion",
        "resume": 'resume . --goal "Finish the search tests"',
        "handoff": "handoff .", "scan": "scan .", "status": "status .",
        "init": 'init . --goal "Build a quiz game"',
        "checkpoint": 'checkpoint . --note "Added questions" --next "Test the score"',
        "history": 'history . --search "score"',
        "verify": "verify . --input tests/test_cli.py -- python -m unittest discover -s tests",
    }
    parsers = {}
    for name, description in commands.items():
        p = subs.add_parser(name, help=description, description=description,
                            epilog=f"Try: breadcrumb {examples[name]}")
        parsers[name] = p
        if name == "save":
            p.add_argument("task", help="Next task, in quotes.")
            continue
        if name == "completion":
            continue
        p.add_argument("repo", nargs="?", default=".", help="Git project folder (default: this folder).")
        if name == "handoff":
            p.add_argument("--id", type=int, help="Use the note with this ID and check the files as they are now.")
        if name == "history":
            lookup = p.add_mutually_exclusive_group()
            lookup.add_argument("--search", default="", help="Find text in goals, notes, next tasks or pinned paths.")
            lookup.add_argument("--id", type=int, help="Open a saved checkpoint by its local ID.")
            p.add_argument("--limit", type=int, default=10, help="Maximum checkpoints to show (default: 10).")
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
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        welcome(commands)
        return 0
    command = []
    if argv[:1] == ["verify"] and "--" in argv:
        split = argv.index("--")
        command, argv = argv[split + 1:], argv[:split]
    args = parser.parse_args(argv)
    if args.action == "completion":
        powershell_completion(parsers)
        return 0
    if args.action == "save":
        if not args.task.strip():
            parser.error("Enter a task to save.")
        args = parser.parse_args(["checkpoint", "--next=" + args.task])
    try:
        root = repository(args.repo)
        selected = None
        checkpoint_id = getattr(args, "id", None)
        if checkpoint_id is not None:
            if not 1 <= checkpoint_id <= sys.maxsize:
                parser.error("--id must be a positive integer within the system range")
            entries = recent_checkpoints(root, 1, checkpoint_id=checkpoint_id)
            if not entries:
                raise ValueError(f"No checkpoint with ID {checkpoint_id} in this worktree")
            selected = entries[0]
        if args.action == "history":
            if not 1 <= args.limit <= sys.maxsize:
                parser.error("--limit must be a positive integer within the system range")
            checkpoints = [selected] if selected else recent_checkpoints(root, args.limit, args.search)
            if args.json:
                print(json.dumps({"schema_version": 1, "checkpoints": checkpoints}))
            else:
                print(heading("BREADCRUMB  /  CHECKPOINT HISTORY"))
                if not checkpoints:
                    print("No matching checkpoints." if args.search else "No checkpoints recorded.")
                for cp in checkpoints:
                    print(f"\n#{cp['id']}  {cp['time']}  {cp.get('head') or 'unborn HEAD'}")
                    for field in ("goal", "note", "next"):
                        if cp.get(field):
                            print(f"  {field.capitalize()}: {cp[field]}")
                    if cp.get("files"):
                        print("  Files:", ", ".join(cp["files"]))
            return 0
        if args.action == "verify":
            if not command:
                parser.error("verify requires -- COMMAND [ARG ...]")
            inputs = {}
            for name in args.input:
                if Path(name).is_absolute() or ".." in Path(name).parts:
                    raise ValueError("Use repository-relative input paths")
                inputs[name] = digest(root, name)
            result = subprocess.run(command, cwd=root)
            if any(digest(root, name) != before for name, before in inputs.items()):
                raise ValueError("Inputs changed during verification. Result discarded.")
            save(root, "check", {"inputs": inputs, "command": command, "exit_code": result.returncode})
            return result.returncode
        if args.action in ("init", "checkpoint"):
            previous, _ = history(root)
            if args.action == "init" and previous:
                raise ValueError("Project already initialized. Use checkpoint to update it.")
            head = git(root, "rev-parse", "--verify", "HEAD", check=False)
            cp = {**previous, "head": head.stdout.decode().strip() or None}
            if args.goal and args.goal != previous.get("goal"):
                cp.pop("next", None)
                cp.pop("files", None)
            if args.action == "checkpoint":
                if args.clear_files:
                    cp.pop("files", None)
                if args.file:
                    files = []
                    for name in args.file:
                        path = Path(name)
                        target = root / path
                        if path.anchor or ".." in path.parts or not target.resolve().is_relative_to(root) or not target.is_file():
                            raise ValueError(f"Expected an existing repository-relative file: {name}")
                        files.append(path.as_posix())
                    cp["files"] = list(dict.fromkeys(files))
            for field in ("goal", "next", "note"):
                if getattr(args, field, None) is not None:
                    cp[field] = getattr(args, field)
            save(root, "checkpoint", cp)
            print("Checkpoint saved.")
            return 0
        if args.action == "scan":
            data = scan(root)
        else:
            cp, checks = history(root)
            if selected is not None:
                cp = selected
            preference = getattr(args, "goal", None)
            data = briefing(scan(root, preference or cp.get("goal")), cp, list(reconcile(root, checks)), preference)
            data["checkpoint_changed_paths"] = checkpoint_paths(root, cp["head"], data["head"]) if "head" in cp else None
        if args.json:
            json.dump(data, sys.stdout)
            print()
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
