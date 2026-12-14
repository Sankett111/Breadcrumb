from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from .project import regular


def database(root):
    parent = Path(os.environ.get("BREADCRUMB_HOME", Path.home() / ".breadcrumb")).expanduser().resolve()
    if parent.is_relative_to(root):
        raise ValueError("Choose a BREADCRUMB_HOME outside the inspected repository")
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(root)))).hexdigest()
    return parent / (key + ".sqlite3")


@contextmanager
def connection(root, write=False):
    path = database(root)
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path)
    else:
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        yield db
    finally:
        db.close()


CREATE_EVENTS = "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, kind TEXT, payload TEXT)"


def insert_event(db, kind, data):
    payload = dict(data, time=datetime.now(timezone.utc).isoformat())
    db.execute("INSERT INTO events(kind,payload) VALUES (?,?)", (kind, json.dumps(payload)))


def save_check(root, inputs, command, exit_code):
    with connection(root, True) as db, db:
        db.execute(CREATE_EVENTS)
        insert_event(db, "check", {"inputs": inputs, "command": command, "exit_code": exit_code})


def recent_checkpoints(root, limit, search="", checkpoint_id=None):
    if not database(root).exists():
        return []
    with connection(root) as db:
        query = "SELECT id, payload FROM events WHERE kind='checkpoint'"
        params = ()
        if checkpoint_id is not None:
            query += " AND id=?"
            params = (checkpoint_id,)
        needle = search.casefold()
        matches = []
        for event_id, payload in db.execute(query + " ORDER BY id DESC", params):
            checkpoint = dict(json.loads(payload), id=event_id)
            if needle:
                fields = [checkpoint.get(key, "") for key in ("goal", "note", "next")]
                fields.extend(checkpoint.get("files", []))
                if not any(needle in value.casefold() for value in fields):
                    continue
            matches.append(checkpoint)
            if len(matches) == limit:
                break
        return matches


def latest_checks(checks):
    """Keep the last result for each command and set of inputs, newest first."""
    seen = set()
    for check in reversed(checks):
        key = (tuple(check["command"]), tuple(sorted(check["inputs"])))
        if key not in seen:
            seen.add(key)
            yield check


def read_checks(root):
    if not database(root).exists():
        return []
    with connection(root) as db:
        rows = db.execute("SELECT payload FROM events WHERE kind='check' ORDER BY id")
        return [json.loads(payload) for payload, in rows]


def save_checkpoint(root, head, updates, initialize=False):
    """Read and update the last checkpoint in one SQLite write transaction."""
    with connection(root, True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(CREATE_EVENTS)
        row = db.execute(
            "SELECT payload FROM events WHERE kind='checkpoint' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if initialize and row:
            raise ValueError("Project already initialized. Use checkpoint to update it.")
        previous = json.loads(row[0]) if row else {}
        if "goal" in updates and updates["goal"] != previous.get("goal"):
            previous = {}
        checkpoint = {**previous, **updates, "head": head}
        if not checkpoint.get("files"):
            checkpoint.pop("files", None)
        insert_event(db, "checkpoint", checkpoint)


def digest(root, name):
    path = regular(root, name)
    if not path.is_relative_to(root):
        raise ValueError("Verification inputs must be inside the repository")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def reconcile(root, checks):
    cache = {}
    for check in checks:
        for name in check["inputs"]:
            if name not in cache:
                try:
                    cache[name] = digest(root, name)
                except (ValueError, OSError, RuntimeError):
                    cache[name] = None
        changed = [name for name, previous in check["inputs"].items() if cache[name] != previous]
        yield dict(check, changed_inputs=changed, applicability="rerun" if changed else "declared inputs unchanged")
