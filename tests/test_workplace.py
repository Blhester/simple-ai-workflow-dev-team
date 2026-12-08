import importlib.util
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/skills/dev-team/scripts/workplace.py"
SPEC = importlib.util.spec_from_file_location("workplace", SCRIPT)
workplace = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workplace)


class WorkplaceTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="dev-team-live-test-")
        self.addCleanup(self.scratch.cleanup)
        self.project = Path(self.scratch.name)
        self.run = workplace.start_run(self.project, "Real reporting test", "test-run")["run_id"]

    def report(self, kind="start", **changes):
        values = dict(project=self.project, run_id=self.run, worker_id="worker-1", assignment_id="assignment-1",
                      kind=kind, role="dev-team-qa" if kind == "start" else None,
                      message="Checking the requested behavior" if kind != "idle" else "", now=1000)
        values.update(changes)
        return workplace.report(**values)

    def worker(self, worker_id="worker-1", now=1001):
        return next(worker for worker in workplace.snapshot(self.project, self.run, now)["workers"] if worker["worker_id"] == worker_id)

    def test_empty_office_has_seven_sleeping_roles_and_no_invented_timestamps(self):
        state = workplace.snapshot(self.project, self.run, now=1000)
        self.assertEqual(len(state["workers"]), 7)
        for worker in state["workers"]:
            self.assertEqual(worker["state"], "idle")
            self.assertIsNone(worker["activity"])
            self.assertIsNone(worker["updated_at"])
            self.assertEqual(worker["idle_reason"], "never_started")

    def test_start_progress_idle_and_terminal_progress_guard(self):
        self.report()
        self.assertEqual(self.worker()["state"], "working")
        self.report("progress", message="Checking saved state", now=1040)
        self.assertEqual(self.worker(now=1041)["activity"], "Checking saved state")
        self.report("idle", now=1050)
        worker = self.worker(now=1051)
        self.assertEqual(worker["state"], "idle")
        self.assertIsNone(worker["activity"])
        self.assertEqual(worker["lease_remaining_ms"], 0)
        with self.assertRaisesRegex(ValueError, "Assignment is idle"):
            self.report("progress", now=1052)

    def test_waiting_failed_and_run_closure_clear_activity(self):
        for index, reason in enumerate(("waiting", "failed")):
            worker = f"worker-{index}"
            self.report(worker_id=worker)
            self.report("idle", worker_id=worker, idle_reason=reason)
            self.assertEqual(self.worker(worker)["idle_reason"], reason)
            self.assertIsNone(self.worker(worker)["activity"])
        self.report(worker_id="last-worker")
        workplace.finish_run(self.project, self.run)
        self.assertEqual(self.worker("last-worker")["idle_reason"], "run_closed")
        with self.assertRaisesRegex(ValueError, "Run is finished"):
            self.report(worker_id="new-worker")

    def test_expiry_boundary_and_reads_do_not_renew_activity(self):
        self.report()
        self.assertEqual(self.worker(now=1119.9)["state"], "working")
        expired = self.worker(now=1120)
        self.assertEqual(expired["state"], "idle")
        self.assertEqual(expired["idle_reason"], "expired")
        self.assertIsNone(expired["activity"])
        self.assertEqual(self.worker(now=1300)["updated_at"], expired["updated_at"])
        with closing(sqlite3.connect(self.project / ".dev-team/workplace.sqlite3")) as database:
            self.assertEqual(database.execute("SELECT COUNT(*) FROM events").fetchone()[0], 1)
        self.report("progress", now=1301, message="Observed the still-running command")
        self.assertEqual(self.worker(now=1302)["state"], "working")

    def test_duplicate_event_does_not_extend_lease_and_conflicts_reject(self):
        self.report(event_id="fixed-event")
        response = self.report(event_id="fixed-event", now=1100)
        self.assertFalse(response["applied"])
        self.assertEqual(self.worker(now=1120)["state"], "idle")
        with self.assertRaisesRegex(ValueError, "reused with different content"):
            self.report(event_id="fixed-event", message="Different work")
        response = self.report(now=1300)
        self.assertEqual(response["reason"], "already_started")
        self.assertEqual(self.worker(now=1301)["state"], "idle")

    def test_older_assignment_cannot_change_new_assignment(self):
        self.report()
        self.report(assignment_id="assignment-2", now=1010, message="Working on the next assignment")
        for kind in ("progress", "idle"):
            result = self.report(kind, now=1020)
            self.assertEqual(result["reason"], "superseded")
        self.assertEqual(self.worker(now=1030)["activity"], "Working on the next assignment")

    def test_multiple_workers_in_the_same_role_keep_separate_desks(self):
        self.report(worker_id="qa-one")
        self.report(worker_id="qa-two")
        state = workplace.snapshot(self.project, self.run, now=1001)
        self.assertEqual(len(state["workers"]), 8)
        instances = [worker for worker in state["workers"] if worker["role"] == "dev-team-qa"]
        self.assertEqual({worker["worker_id"] for worker in instances}, {"qa-one", "qa-two"})

    def test_placeholder_ids_cannot_collide_with_accepted_worker_ids(self):
        for worker_id in ("unassigned:dev-team-qa", "unassigned:unassigned:dev-team-qa",
                          "unassigned:dev-team-customer-rep"):
            self.report(worker_id=worker_id, role="dev-team-implementer")
        state = workplace.snapshot(self.project, self.run, now=1001)
        identifiers = [worker["worker_id"] for worker in state["workers"]]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        for worker_id in ("unassigned:dev-team-qa", "unassigned:unassigned:dev-team-qa",
                          "unassigned:dev-team-customer-rep"):
            self.assertEqual(self.worker(worker_id)["state"], "working")
        self.assertEqual(sum(worker["role"] == "dev-team-qa" for worker in state["workers"]), 1)

    def test_projects_runs_and_retry_ids_are_isolated(self):
        self.report(event_id="retry")
        other_run = workplace.start_run(self.project, "Other task", "other-run")["run_id"]
        self.report(run_id=other_run, event_id="retry")
        self.report("idle", run_id=other_run)
        self.assertEqual(self.worker()["state"], "working")
        separate_project = self.project / "another project"
        separate_project.mkdir()
        state = workplace.snapshot(separate_project)
        self.assertIsNone(state["run"])
        self.assertTrue(all(worker["state"] == "idle" for worker in state["workers"]))
        with self.assertRaisesRegex(ValueError, "Unknown run ID"):
            workplace.snapshot(self.project, "nonexistent")

    def test_concurrent_process_reporting_preserves_all_workers(self):
        def report_worker(index):
            command = [sys.executable, str(SCRIPT), "--project", str(self.project), "start", "--run", self.run,
                       "--worker", f"concurrent-{index}", "--assignment", "one", "--role", "dev-team-implementer",
                       "--message", f"Checking case {index}"]
            return subprocess.run(command, capture_output=True, text=True)
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(report_worker, range(12)))
        self.assertTrue(all(result.returncode == 0 for result in results), [result.stderr for result in results])
        state = workplace.snapshot(self.project, self.run)
        self.assertEqual(sum(worker["state"] == "working" for worker in state["workers"]), 12)

    def test_invalid_activity_is_rejected_without_creating_work(self):
        for changes in ({"message": "   "}, {"role": "unknown-role"}, {"run_id": "unknown-run"}):
            with self.assertRaises(ValueError):
                self.report(**changes)
        self.assertTrue(all(worker["state"] == "idle" for worker in workplace.snapshot(self.project, self.run)["workers"]))

    def test_http_serves_bundled_assets_and_read_only_state(self):
        self.report(now=time.time(), message='<img src=x onerror="alert(1)">')
        server = workplace.make_server(self.project)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        for path in ("/", "/workplace.css", "/workplace.js"):
            with urlopen(base + path) as response:
                self.assertEqual(response.status, 200)
                self.assertIn("'self'", response.headers["Content-Security-Policy"])
        with urlopen(base + "/api/state?run=" + self.run) as response:
            state = json.load(response)
        self.assertEqual(state["run"]["id"], self.run)
        self.assertEqual(next(worker for worker in state["workers"] if worker["worker_id"] == "worker-1")["activity"], '<img src=x onerror="alert(1)">')
        for path in ("/install.py", "/../install.py", "/api/state?run=unknown"):
            with self.assertRaises(HTTPError) as result:
                urlopen(base + path)
            self.assertEqual(result.exception.code, 404)
            result.exception.close()


if __name__ == "__main__":
    unittest.main()
