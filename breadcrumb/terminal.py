import json
import subprocess
import os
import sys

from .state import latest_checks

BANNER = r'''
______                    _ _____                      _
| ___ \                  | /  __ \                    | |
| |_/ /_ __ ___  __ _  __| | /  \/_ __ _   _ _ __ ___ | |__
| ___ \ '__/ _ \/ _` |/ _` | |   | '__| | | | '_ ` _ \| '_ \
| |_/ / | |  __/ (_| | (_| | \__/\ |  | |_| | | | | | | |_) |
\____/|_|  \___|\__,_|\__,_|\____/_|   \__,_|_| |_| |_|_.__/

 '''


def supports_color():
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return False
    if os.name != "nt":
        return True
    import ctypes
    import msvcrt

    # A Windows console can be interactive while still printing ANSI codes literally.
    try:
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdout.fileno()))
        mode = ctypes.c_ulong()
        if ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return bool(mode.value & 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except (OSError, ValueError):
        pass
    return False


def accent(text, code):
    if supports_color():
        return f"\033[{code}m{text}\033[0m"
    return text


def welcome(commands):
    print(accent(BANNER, '36'))
    groups = (
        ("Daily use", ("save", "resume", "handoff")),
        ("Project", ("scan", "status", "verify")),
        ("Setup & notes", ("init", "checkpoint", "history", "completion")),
    )
    width = max(map(len, commands))
    for title, names in groups:
        print(f"\n  {title}")
        for name in names:
            print("    " + accent(name.ljust(width), "36") + "    " + commands[name])
    print("\n  > " + accent('breadcrumb save "Test empty input"', "36"))
    print("  > " + accent("breadcrumb resume", "36"))


def powershell_completion(parsers):
    print("Register-ArgumentCompleter -Native -CommandName breadcrumb -ScriptBlock {")
    print("    param($wordToComplete, $commandAst, $cursorPosition)")
    print("    $options = @{")
    for name, parser in parsers.items():
        flags = [flag for action in parser._actions for flag in action.option_strings]
        print(f"        '{name}' = @(" + ", ".join(f"'{flag}'" for flag in flags) + ")")
    print("""    }
    $parts = @($commandAst.CommandElements | Where-Object { $_.Extent.StartOffset -lt $cursorPosition })
    $choices = $options.Keys
    if ($parts.Count -ge 2 -and $parts[1].Extent.EndOffset -lt $cursorPosition) {
        if ($parts.Extent.Text -contains '--') { return }
        $choices = $options[$parts[1].Extent.Text]
    }
    $choices | Where-Object { $_ -and $_.StartsWith($wordToComplete, 'OrdinalIgnoreCase') } |
        Sort-Object | ForEach-Object { [System.Management.Automation.CompletionResult]::new($_) }
}""")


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
    print("\n## Verification")
    for check in latest_checks(data["verification"]):
        command = json.dumps(check["command"])
        print(f"- {command} (exit {check['exit_code']}, {check['applicability']})")
        print("  Inputs:", ", ".join(check["inputs"]))
        if check["changed_inputs"]:
            print("  Changed:", ", ".join(check["changed_inputs"]))
    print(*data["unknowns"], sep="\n")


def render_history(checkpoints, search):
    print(heading("BREADCRUMB  /  CHECKPOINT HISTORY"))
    if not checkpoints:
        print("No matching checkpoints." if search else "No checkpoints recorded.")
    for cp in checkpoints:
        print(f"\n#{cp['id']}  {cp['time']}  {cp.get('head') or 'unborn HEAD'}")
        for field in ("goal", "note", "next"):
            if cp.get(field):
                print(f"  {field.capitalize()}: {cp[field]}")
        if cp.get("files"):
            print("  Files:", ", ".join(cp["files"]))
