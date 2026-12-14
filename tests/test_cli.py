import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import tracemalloc
import unittest

from breadcrumb.project import scan


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name).resolve() / "project"
        self.repo.mkdir()
        self.store = self.repo.parent / "state"
        self.git("init", "-q")
        (self.repo / "distance.py").write_text("value = 1\n")
        self.git("add", "distance.py")
        (self.repo / "distance.py").write_text("value = 2\n")
        (self.repo / "README.md").write_text("# Example\nA vector search project.\n")

    def git(self, *args):
        return subprocess.check_output(["git", "--no-optional-locks", "-C", str(self.repo), *args])

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", "-m", "breadcrumb", args[0], str(self.repo), *args[1:]],
                                env=dict(os.environ, BREADCRUMB_HOME=str(self.store)),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def snapshot(self):
        return {p.relative_to(self.repo): hashlib.sha256(p.read_bytes()).digest()
                for p in self.repo.rglob("*") if p.is_file()}

    def test_dirty_cold_start_is_read_only(self):
        before = self.snapshot()
        report = json.loads(self.cli("scan", "--json"))
        self.assertEqual(report["changes"]["distance.py"], "AM")
        self.assertEqual(report["changes"]["README.md"], "??")
        brief = json.loads(self.cli("resume", "--json"))
        self.assertEqual(brief["goal_source"], "README.md")
        self.assertEqual(brief["verification"], [])
        self.assertFalse(self.store.exists())
        self.assertEqual(self.snapshot(), before)

    def test_handoff_and_verification(self):
        self.cli("init", "--goal", "distance")
        self.cli("checkpoint", "--next", "Check zero vectors", "--note", "Agreed on Euclidean distance")
        self.cli("verify", "--input", "distance.py", "--", sys.executable, "-c", "assert open('distance.py').read().strip() == 'value = 2'")
        (self.repo / "README.md").write_text("Documentation change")
        status = json.loads(self.cli("status", "--json"))
        self.assertEqual(status["verification"][0]["applicability"], "declared inputs unchanged")
        self.assertIn("zero vectors", status["next_action"])
        (self.repo / "distance.py").write_text("value = 3")
        brief = json.loads(self.cli("resume", "--goal", "new priority", "--json"))
        self.assertEqual(brief["verification"][0]["changed_inputs"], ["distance.py"])
        self.assertNotIn("zero vectors", brief["next_action"])
        self.cli("verify", "--input", "distance.py", "--", sys.executable, "-c", "raise SystemExit(1)", code=1)
        self.assertEqual(json.loads(self.cli("status", "--json"))["verification"][-1]["exit_code"], 1)

    def test_resume_points_to_strongest_goal_line(self):
        (self.repo / "distance.py").write_text("# search\n# distance search\n# search distance\n")
        goal = "distance search"
        expected = "distance.py:2 against your goal: # distance search"
        self.assertIn(expected, self.cli("resume", "--goal", goal))
        self.cli("init", "--goal", goal)
        self.assertIn(expected, json.loads(self.cli("status", "--json"))["next_action"])

    def test_resume_suggests_stale_check_until_verified_again(self):
        verify = ("verify", "--input", "distance.py", "--", sys.executable, "-c", "pass")
        self.cli(*verify)
        (self.repo / "distance.py").write_text("value = 4")
        def next_action(goal):
            return json.loads(self.cli("resume", "--goal", goal, "--json"))["next_action"]

        self.assertIn("Changed inputs: distance.py", next_action("distance"))
        self.assertNotIn("Rerun the recorded check", next_action("logging"))
        self.cli(*verify)
        self.assertNotIn("Rerun the recorded check", next_action("distance"))

    def test_resume_finds_assertion_by_enclosing_test_name(self):
        (self.repo / "checks.py").write_text(
            "def test_empty_queue():\n    result = []\n    assert len(result) == 0\n"
        )
        brief = self.cli("resume", "--goal", "empty queue")
        self.assertIn("NEXT ACTION", brief)
        self.assertIn("checks.py:3 against your goal: assert len(result) == 0", brief)

    def test_resume_tracks_a_failed_check_through_recovery(self):
        path = self.repo / "distance.py"
        verify = ("verify", "--input", "distance.py", "--", sys.executable, "distance.py")
        def action(goal="distance"):
            return json.loads(self.cli("resume", "--goal", goal, "--json"))["next_action"]

        path.write_text("raise SystemExit(3)")
        self.cli(*verify, code=3)
        self.assertIn("Investigate the failed check", action())
        self.assertIn("(exit 3)", action())
        self.assertNotIn("failed check", action("logging"))
        self.cli("checkpoint", "--goal", "distance", "--next", "Inspect the fixture")
        self.assertIn("Inspect the fixture", action())
        path.write_text("pass")
        self.assertIn("Changed inputs: distance.py", action("distance tests"))
        self.cli(*verify)
        self.assertNotIn("failed check", action("distance tests"))

    def test_handoff_recovers_checkpoint_and_latest_check(self):
        self.cli("checkpoint", "--goal", "distance", "--note", "Baseline chosen", "--next", "Check rounding")
        verify = ("verify", "--input", "distance.py", "--", sys.executable, "distance.py")
        self.cli(*verify)
        self.cli(*verify)
        (self.repo / "distance.py").write_text("value = 5")
        handoff = self.cli("handoff")
        for expected in ("Goal (checkpoint): distance", "Baseline chosen", "Check rounding", "Changed: distance.py"):
            self.assertIn(expected, handoff)
        self.assertEqual(handoff.count("(exit 0, rerun)"), 1)
        self.assertEqual(json.loads(self.cli("handoff", "--json")), json.loads(self.cli("resume", "--json")))

    def test_checkpoint_revision_survives_first_commit_and_refresh(self):
        def changed():
            return json.loads(self.cli("resume", "--json"))["checkpoint_revision_changed"]

        self.assertIsNone(changed())
        self.cli("checkpoint", "--goal", "distance", "--next", "Inspect distance.py")
        self.assertFalse(changed())
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "initial")
        self.assertTrue(changed())
        self.assertEqual(json.loads(self.cli("resume", "--json"))["checkpoint_changed_paths"], ["distance.py"])
        self.assertIn("Revision changed since checkpoint: before the first commit ->", self.cli("handoff"))
        self.cli("checkpoint", "--note", "Reviewed new revision")
        self.assertFalse(changed())
        self.assertIn("Inspect distance.py", self.cli("handoff"))

        self.git("add", "README.md")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "add readme")
        report = json.loads(self.cli("handoff", "--json"))
        self.assertEqual(report["checkpoint_changed_paths"], ["README.md"])
        self.assertIn("distance.py", report["changes"])

    def test_checkpoint_files(self):
        self.cli("checkpoint", "--goal", "distance", "--file", "distance.py", "--file", "README.md")
        self.cli("checkpoint", "--note", "Reviewed baseline")
        self.cli("checkpoint", "--file", "../missing", code=2)
        self.assertIn("Checkpoint files: distance.py, README.md", self.cli("handoff"))
        self.cli("checkpoint", "--file", "README.md")
        saved = json.loads(self.cli("resume", "--json"))["checkpoint"]
        self.assertEqual(saved["files"], ["README.md"])
        self.cli("checkpoint", "--clear-files")
        self.assertNotIn("Checkpoint files:", self.cli("status"))
        self.cli("checkpoint", "--file", "README.md")
        self.cli("checkpoint", "--goal", "logging")
        self.assertNotIn("Checkpoint files:", self.cli("resume"))

    def test_new_goal_starts_a_fresh_checkpoint(self):
        self.cli("checkpoint", "--goal", "distance", "--note", "Baseline chosen", "--next", "Test rounding")
        self.cli("checkpoint", "--goal", "logging")
        current = json.loads(self.cli("handoff", "--json"))["checkpoint"]
        self.assertNotIn("note", current)
        self.assertNotIn("next", current)
        self.assertIn("Baseline chosen", self.cli("history"))

    def test_verify_discards_result_if_input_changes(self):
        script = "from pathlib import Path; Path('distance.py').write_text('changed')"
        self.cli("verify", "--input", "distance.py", "--", sys.executable, "-c", script, code=2)
        self.assertEqual(json.loads(self.cli("status", "--json"))["verification"], [])

    def test_checkpoint_history(self):
        self.assertIn("No checkpoints recorded.", self.cli("history"))
        self.assertFalse(self.store.exists())
        self.cli("init", "--goal", "distance")
        self.cli("checkpoint", "--note", "Reviewed baseline", "--file", "distance.py")
        self.cli("verify", "--input", "distance.py", "--", sys.executable, "-c", "pass")
        entries = json.loads(self.cli("history", "--json"))["checkpoints"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["note"], "Reviewed baseline")
        self.assertNotIn("note", entries[1])
        latest = json.loads(self.cli("history", "--limit", "1", "--json"))["checkpoints"]
        self.assertEqual(latest, entries[:1])
        self.assertIn("Files: distance.py", self.cli("history"))
        self.cli("history", "--limit", "0", code=2)

    def test_checkpoint_history_search(self):
        self.cli("checkpoint", "--goal", "Search relevance", "--note", "Baseline 100%",
                 "--next", "Measure recall", "--file", "distance.py")
        self.cli("checkpoint", "--goal", "Documentation", "--note", "Draft")
        for term in ("RELEVANCE", "100%", "measure recall", "distance.py"):
            with self.subTest(term=term):
                rows = json.loads(self.cli("history", "--search", term, "--limit", "1", "--json"))["checkpoints"]
                self.assertEqual([row["goal"] for row in rows], ["Search relevance"])
        self.assertIn("No matching checkpoints.", self.cli("history", "--search", "unknown"))

    def test_checkpoint_id_lookup(self):
        self.cli("checkpoint", "--note", "First decision")
        self.cli("verify", "--input", "distance.py", "--", sys.executable, "-c", "pass")
        self.cli("checkpoint", "--note", "Later decision")
        entries = json.loads(self.cli("history", "--json"))["checkpoints"]
        latest, first = entries
        self.assertGreater(latest["id"], first["id"])
        selected = json.loads(self.cli("history", "--id", str(first["id"]), "--json"))
        self.assertEqual(selected["checkpoints"], [first])
        self.assertIn(f"#{first['id']} ", self.cli("history", "--search", "First"))
        self.cli("history", "--id", str(first["id"] + 1), code=2)
        self.assertIn("Later decision", self.cli("resume"))

    def test_handoff_from_older_checkpoint(self):
        self.cli("checkpoint", "--goal", "distance", "--next", "Review rounding", "--file", "distance.py")
        first = json.loads(self.cli("history", "--json"))["checkpoints"][0]
        self.cli("checkpoint", "--goal", "documentation", "--next", "Review README")
        self.cli("verify", "--input", "distance.py", "--", sys.executable, "-c", "pass")
        (self.repo / "distance.py").write_text("value = 7")
        command = ("handoff", "--id", str(first["id"]))
        brief = json.loads(self.cli(*command, "--json"))
        self.assertEqual(brief["checkpoint"], first)
        self.assertEqual(brief["goal"], "distance")
        self.assertIn("Review rounding", brief["next_action"])
        self.assertEqual(brief["verification"][0]["changed_inputs"], ["distance.py"])
        self.assertIn(f"Selected checkpoint: #{first['id']}", self.cli(*command))
        self.cli("handoff", "--id", "9999", code=2)
        self.assertIn("Review README", self.cli("handoff"))

    def test_handoff_lists_pending_paths(self):
        output = self.cli("handoff")
        self.assertIn("AM  distance.py", output)
        self.assertIn("??  README.md", output)

    def test_large_inventory(self):
        for name in ("huge.txt", "huge.bin"):
            with (self.repo / name).open("wb") as f:
                f.write((b"x" if name.endswith("txt") else b"\0") * 32769)
                f.truncate(128 * 1024 * 1024)
        for i in range(1000):
            (self.repo / f"part{i}.py").write_text("pass")
        tracemalloc.start()
        try:
            start = time.perf_counter()
            report = scan(self.repo)
            elapsed = time.perf_counter() - start
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        coverage = {f["path"]: f["coverage"] for f in report["files"]}
        self.assertEqual(len(coverage), 1004)
        self.assertEqual(coverage["huge.txt"], "text prefix")
        self.assertEqual(coverage["huge.bin"], "binary sample")
        self.assertLess(peak, 32 * 1024 * 1024)
        print(f"1004 paths: {elapsed:.2f}s, {peak / 1024**2:.2f} MiB peak traced Python allocations")
