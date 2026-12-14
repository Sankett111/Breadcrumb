import codecs
import os
from pathlib import Path
import re
import stat
import subprocess


def git(root, *args, check=True):
    result = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), *args],
        capture_output=True,
    )
    if check and result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip())
    return result


def records(data):
    return [os.fsdecode(item) for item in data.split(b"\0") if item]


def checkpoint_paths(root, saved, current):
    """Compare committed trees, including checkpoints made before the first commit."""
    if saved == current:
        return []
    if saved and current:
        args = ("diff", "--no-renames", "--name-only", "-z", saved, current, "--")
    else:
        args = ("ls-tree", "-r", "--name-only", "-z", saved or current, "--")
    result = git(root, *args, check=False)
    return records(result.stdout) if result.returncode == 0 else None


def repository(path):
    return Path(os.fsdecode(git(path, "rev-parse", "--show-toplevel").stdout.rstrip(b"\r\n"))).resolve()


def regular(root, name):
    path = root / name
    if path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("linked or non-regular file")
    return path


def goal_terms(goal):
    return set(re.findall(r"[a-z0-9]{3,}", goal.lower())) - {"the", "and", "for", "with", "this"}


def current_head(root):
    result = git(root, "rev-parse", "--verify", "HEAD", check=False)
    return result.stdout.decode().strip() if result.returncode == 0 else None


def best_line(lines, terms, python_file):
    """Prefer assertions on ties, using the enclosing Python test name as context."""
    best = None
    best_score = (0, False)
    test_terms = set()
    test_indent = -1
    for number, line in enumerate(lines, 1):
        excerpt = line.strip()[:180]
        indent = len(line) - len(line.lstrip())
        if excerpt and indent <= test_indent:
            test_terms.clear()
            test_indent = -1
        tokens = set(re.findall(r"[a-z0-9]+", excerpt.lower()))
        if python_file and re.match(r"(?:async )?def test_\w+\(", excerpt):
            test_terms = set(tokens)
            test_indent = indent
        assertion = bool(test_terms and re.match(r"(?:assert\s|self\.assert\w*\()", excerpt))
        matches = terms & (tokens | test_terms if assertion else tokens)
        score = (len(matches), assertion)
        if matches and score > best_score:
            best_score = score
            best = {"line": number, "text": excerpt, "terms": sorted(matches), "assertion": assertion}
    return best


def inspect_file(root, name, limit, terms=None):
    row = {"path": name}
    try:
        path = regular(root, name)
        with path.open("rb") as stream:
            sample = stream.read(limit + 1)
        size = path.stat().st_size
        row["bytes"] = size
        if b"\0" in sample:
            return dict(row, coverage="binary sample")
        try:
            # A truncated sample can end in the middle of a UTF-8 character.
            content = codecs.getincrementaldecoder("utf-8-sig")().decode(sample[:limit], final=len(sample) <= limit)
        except UnicodeDecodeError:
            return dict(row, coverage="non-UTF-8 sample")
        row["coverage"] = "text prefix" if len(sample) > limit else "full text"
        lines = content.splitlines()
        if path.name.lower().startswith("readme"):
            for line in lines:
                if line.strip() and not line.startswith(("#", "!", "[", "<", "```")):
                    row["description"] = line.strip()[:240]
                    break
        for number, line in enumerate(lines, 1):
            if re.search(r"\b(?:TODO|FIXME)\b", line):
                row["task_hint"] = {"line": number, "text": line.strip()[:180]}
                break
        if terms:
            match = best_line(lines, terms, path.suffix == ".py")
            if match:
                row["goal_match"] = match
    except (OSError, ValueError, RuntimeError) as exc:
        row.update(coverage="skipped", reason=str(exc))
    return row


def scan(root, goal=None):
    terms = goal_terms(goal) if goal else None
    names = records(git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").stdout)
    status = records(git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all").stdout)
    head = current_head(root)
    recent = git(root, "log", "-3", "--format=%h %s", check=False) if head else None
    return {
        "schema_version": 1,
        "root": str(root),
        "head": head,
        "recent_commits": recent.stdout.decode(errors="replace").splitlines() if recent else [],
        "changes": {entry[3:]: entry[:2] for entry in status},
        "files": [inspect_file(root, name, 32768, terms) for name in sorted(set(names))],
    }
