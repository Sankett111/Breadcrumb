"""Turn Git observations and saved evidence into one next action."""
from collections import Counter
import json
import re

from .project import checkpoint_paths, goal_terms, scan
from .state import latest_checks, read_checks, reconcile


def verification_action(checks, words):
    for check in latest_checks(checks):
        inputs = check["inputs"]
        if not any(words.intersection(re.findall(r"[a-z0-9]+", path.lower())) for path in inputs):
            continue
        command = json.dumps(check["command"])
        if check["changed_inputs"]:
            paths = ", ".join(check["changed_inputs"])
            return f"Rerun the recorded check {command}. Changed inputs: {paths}."
        if check["exit_code"] != 0:
            return f"Investigate the failed check {command} (exit {check['exit_code']})."
    return None


def ranked_files(files, words):
    candidates = []
    for file in files:
        if file["coverage"] not in {"full text", "text prefix"}:
            continue
        hint = file.get("task_hint", {}).get("text", "")
        tokens = re.findall(r"[a-z0-9]+", (file["path"] + " " + hint).lower())
        match = file.get("goal_match", {})
        terms = words.intersection(tokens).union(match.get("terms", []))
        if terms:
            candidates.append({"path": file["path"], "terms": sorted(terms), "match": match})

    def rank(item):
        assertion = item["match"].get("assertion", False)
        return (-len(item["terms"]), not assertion, item["path"])

    return sorted(candidates, key=rank)


def choose_goal(files, checkpoint, preference):
    if preference:
        return preference, "user"
    if checkpoint.get("goal"):
        return checkpoint["goal"], "checkpoint"
    for file in files:
        if file.get("description") and "/" not in file["path"]:
            return file["description"], file["path"]
    return "Project goal unknown", "unknown"


def next_action(checkpoint, preference, checks, words, candidates, changes):
    if checkpoint.get("next") and (not preference or preference == checkpoint.get("goal")):
        return "Review the recorded next task against the working tree: " + checkpoint["next"]
    action = verification_action(checks, words)
    if action:
        return action
    if candidates:
        first = candidates[0]
        path = first["path"]
        match = first["match"]
        if match:
            return f"Review {path}:{match['line']} against your goal: {match['text']}"
        return f"Inspect {path} for the goal terms {', '.join(first['terms'])}."
    if changes:
        path = next(iter(changes))
        return f"Inspect the pending change in {path} and confirm how it relates to your goal."
    return "Confirm the intended outcome and choose a component to inspect."


def briefing(root, checkpoint, preference):
    report = scan(root, preference or checkpoint.get("goal"))
    files = report["files"]
    goal, source = choose_goal(files, checkpoint, preference)
    words = goal_terms(goal)
    candidates = ranked_files(files, words)
    checks = list(reconcile(root, read_checks(root)))
    unknowns = ["Feature completeness has not been established."]
    if not checks:
        unknowns.append("No verification results recorded.")
    changed = paths = None
    if "head" in checkpoint:
        changed = checkpoint["head"] != report["head"]
        paths = checkpoint_paths(root, checkpoint["head"], report["head"])
    return {
        "schema_version": 1,
        "head": report["head"],
        "goal": goal,
        "goal_source": source,
        "checkpoint": checkpoint,
        "changes": report["changes"],
        "recent_commits": report["recent_commits"],
        "checkpoint_revision_changed": changed,
        "checkpoint_changed_paths": paths,
        "coverage": dict(Counter(f["coverage"] for f in files)),
        "verification": checks,
        "next_action": next_action(checkpoint, preference, checks, words, candidates, report["changes"]),
        "matching_paths": [item["path"] for item in candidates[:5]],
        "unknowns": unknowns,
    }
