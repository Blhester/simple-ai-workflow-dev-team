import importlib.util
from contextlib import closing
import io
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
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
        environment = patch.dict(os.environ, {"CODEX_HOME": str(self.project / "codex-home"), "DEV_TEAM_PRICING_OFFLINE": "1"})
        environment.start()
        self.addCleanup(environment.stop)
        self.run = workplace.start_run(self.project, "Real reporting test", "test-run")["run_id"]

    def report(self, kind="start", **changes):
        values = dict(project=self.project, run_id=self.run, worker_id="worker-1", assignment_id="assignment-1",
                      kind=kind, role="dev-team-qa" if kind == "start" else None,
                      message="Checking the requested behavior" if kind != "idle" else "", now=1000)
        values.update(changes)
        return workplace.report(**values)

    def worker(self, worker_id="worker-1", now=1001):
        return next(worker for worker in workplace.snapshot(self.project, self.run, now)["workers"] if worker["worker_id"] == worker_id)

    def test_empty_office_has_all_roles_sleeping_and_no_invented_timestamps(self):
        state = workplace.snapshot(self.project, self.run, now=1000)
        expected_roles = {path.stem for path in (ROOT / ".codex/agents").glob("dev-team-*.toml")}
        self.assertEqual(set(workplace.ROLES), expected_roles)
        self.assertEqual({worker["role"] for worker in state["workers"]}, expected_roles)
        self.assertEqual(len(state["workers"]), len(expected_roles))
        for worker in state["workers"]:
            self.assertEqual(worker["state"], "idle")
            self.assertIsNone(worker["activity"])
            self.assertIsNone(worker["updated_at"])
            self.assertEqual(worker["idle_reason"], "never_started")

    def test_documentation_specialist_reports_work_and_returns_to_sleep(self):
        self.report(role="dev-team-documentation-specialist", message="Reviewing changelog and README changes")
        active = self.worker()
        self.assertEqual(active["role"], "dev-team-documentation-specialist")
        self.assertEqual(active["state"], "working")
        self.assertEqual(active["activity"], "Reviewing changelog and README changes")
        self.report("idle", now=1010)
        inactive = self.worker(now=1011)
        self.assertEqual(inactive["state"], "idle")
        self.assertIsNone(inactive["activity"])
        self.assertEqual(inactive["idle_reason"], "finished")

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
        self.assertEqual(len(state["workers"]), len(workplace.ROLES) + 1)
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

    def running_viewer(self):
        address, server = workplace.acquire_viewer(self.project)
        self.assertIsNotNone(server)
        thread = server.serve_thread
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        return address, server

    def test_viewer_reuses_verified_project_server(self):
        address, server = self.running_viewer()
        reused, candidate = workplace.acquire_viewer(self.project)
        self.assertEqual(reused, address)
        self.assertIsNone(candidate)
        with urlopen(address + "api/health") as response:
            health = json.load(response)
        self.assertEqual(health["instance_id"], server.instance_id)
        self.assertEqual(health["backend_revision"], workplace.BACKEND_REVISION)
        self.assertTrue(workplace.viewer_is_healthy({"url": address, "instance_id": server.instance_id}, self.project))

    def legacy_viewer(self, revision=None):
        health = {"service": "dev-team-workplace", "instance_id": "legacy-instance",
                  "project_id": hashlib.sha256(str(self.project).encode()).hexdigest()[:16]}
        if revision is not None:
            health["backend_revision"] = revision

        class Handler(workplace.BaseHTTPRequestHandler):
            def do_GET(self):
                content = json.dumps(health if self.path == "/api/health" else
                                     {"run": {"id": "legacy-run"}, "workers": []}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *_args):
                pass

        server = workplace.WorkplaceServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}/"
        with closing(workplace.open_store(self.project)) as database, database:
            database.execute("INSERT OR REPLACE INTO viewer VALUES (1,?,?)", (address, health["instance_id"]))
        return address, server

    def test_legacy_health_without_revision_is_replaced_and_completed_timing_survives(self):
        at = time.time()
        self.report(now=at)
        self.report("idle", now=at + 45)
        with patch.object(workplace.time, "time", return_value=at + 60):
            workplace.finish_run(self.project, self.run)
        expected = workplace.snapshot(self.project, self.run)["run"]
        old_address, _old_server = self.legacy_viewer()
        with urlopen(old_address + "api/state") as response:
            self.assertNotIn("elapsed_seconds", json.load(response)["run"])
        address, _server = self.running_viewer()
        self.assertNotEqual(address, old_address)
        with urlopen(address + "api/state?run=" + self.run) as response:
            state = json.load(response)
        self.assertEqual(state["run"], expected)
        self.assertEqual(state["run"]["agent_work_seconds"], 45)
        self.assertEqual(next(worker for worker in state["workers"] if worker["worker_id"] == "worker-1")["work_seconds"], 45)
        self.assertTrue(all(worker["state"] == "idle" and worker["activity"] is None for worker in state["workers"]))
        with urlopen(old_address + "api/health") as response:
            self.assertNotIn("backend_revision", json.load(response))

    def test_different_backend_revision_is_replaced_and_old_owner_cannot_remove_replacement(self):
        old_address, _old_server = self.legacy_viewer("older-backend")
        address, server = self.running_viewer()
        self.assertNotEqual(address, old_address)
        workplace.release_viewer(self.project, "legacy-instance")
        reused, candidate = workplace.acquire_viewer(self.project)
        self.assertEqual(reused, address)
        self.assertIsNone(candidate)
        with urlopen(old_address + "api/health") as response:
            self.assertEqual(json.load(response)["backend_revision"], "older-backend")
        with urlopen(address + "api/health") as response:
            self.assertEqual(json.load(response)["instance_id"], server.instance_id)

    def test_health_revision_is_captured_per_server_not_read_from_changed_module_value(self):
        address, server = self.running_viewer()
        loaded_revision = workplace.BACKEND_REVISION
        with patch.object(workplace, "BACKEND_REVISION", "newly-loaded-backend"):
            with urlopen(address + "api/health") as response:
                self.assertEqual(json.load(response)["backend_revision"], loaded_revision)
            self.assertFalse(workplace.viewer_is_healthy({"url": address, "instance_id": server.instance_id}, self.project))

    def test_concurrent_upgrade_launchers_converge_on_one_compatible_replacement(self):
        old_address, _old_server = self.legacy_viewer()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _index: workplace.acquire_viewer(self.project), range(4)))
        owners = [server for _address, server in results if server is not None]
        for server in owners:
            self.addCleanup(server.server_close)
            self.addCleanup(server.serve_thread.join, 3)
            self.addCleanup(server.shutdown)
        self.assertEqual(len(owners), 1)
        self.assertEqual(len({address for address, _server in results}), 1)
        self.assertNotEqual(results[0][0], old_address)

    def test_upgrade_with_occupied_explicit_port_preserves_previous_registration(self):
        old_address, old_server = self.legacy_viewer()
        with self.assertRaises(OSError):
            workplace.acquire_viewer(self.project, old_server.server_port)
        with closing(workplace.open_store(self.project)) as database:
            record = dict(database.execute("SELECT * FROM viewer").fetchone())
        self.assertEqual(record["url"], old_address)
        self.assertEqual(record["instance_id"], "legacy-instance")

    def test_disk_update_keeps_old_process_revision_and_fresh_launcher_uses_new_code(self):
        copied_script = self.project / "copied skill/scripts/workplace.py"
        copied_script.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT, copied_script)
        shutil.copyfile(SCRIPT.with_name("token_usage.py"), copied_script.with_name("token_usage.py"))
        shutil.copyfile(SCRIPT.with_name("model_pricing.py"), copied_script.with_name("model_pricing.py"))
        copied_rates = copied_script.parent.parent / "assets/model-pricing.json"
        copied_rates.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT.parent.parent / "assets/model-pricing.json", copied_rates)
        copied_credit_script = copied_script.with_name("model_credits.py")
        copied_credit_rates = copied_rates.with_name("model-credits.json")
        shutil.copyfile(SCRIPT.with_name("model_credits.py"), copied_credit_script)
        shutil.copyfile(SCRIPT.parent.parent / "assets/model-credits.json", copied_credit_rates)

        def revision():
            return hashlib.sha256(b"\0".join(path.read_bytes() for path in
                (copied_script, copied_script.with_name("token_usage.py"), copied_script.with_name("model_pricing.py"), copied_rates,
                 copied_credit_script, copied_credit_rates))).hexdigest()

        def launch():
            process = subprocess.Popen(
                [sys.executable, str(copied_script), "--project", str(self.project), "serve", "--run", self.run],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            self.addCleanup(stop, process)
            address = process.stdout.readline().strip()
            self.assertTrue(address.startswith("http://127.0.0.1:"), address)
            return address.split("?", 1)[0], process

        def stop(process):
            if process.poll() is None:
                process.terminate()
            process.communicate(timeout=5)

        old_address, old_process = launch()
        with urlopen(old_address + "api/health") as response:
            old_health = json.load(response)
        self.assertEqual(old_health["backend_revision"], workplace.BACKEND_REVISION)
        copied_script.write_bytes(copied_script.read_bytes() + b"\n# Simulated backend upgrade\n")
        new_revision = revision()
        with urlopen(old_address + "api/health") as response:
            self.assertEqual(json.load(response)["backend_revision"], old_health["backend_revision"])
        new_address, new_process = launch()
        self.assertNotEqual(new_address, old_address)
        self.assertIsNone(old_process.poll())
        self.assertIsNone(new_process.poll())
        with urlopen(new_address + "api/health") as response:
            new_health = json.load(response)
        self.assertEqual(new_health["backend_revision"], new_revision)
        with urlopen(new_address + "api/state?run=" + self.run) as response:
            state = json.load(response)
        self.assertIn("elapsed_seconds", state["run"])
        self.assertIn("agent_work_seconds", state["run"])
        self.assertTrue(all("work_seconds" in worker for worker in state["workers"]))

        copied_tokens = copied_script.with_name("token_usage.py")
        copied_tokens.write_bytes(copied_tokens.read_bytes() + b"\n# Simulated token adapter upgrade\n")
        adapter_revision = revision()
        adapter_address, adapter_process = launch()
        self.assertNotEqual(adapter_address, new_address)
        self.assertIsNone(new_process.poll())
        self.assertIsNone(adapter_process.poll())
        with urlopen(adapter_address + "api/health") as response:
            self.assertEqual(json.load(response)["backend_revision"], adapter_revision)

        copied_rates.write_bytes(copied_rates.read_bytes() + b"\n")
        price_address, price_process = launch()
        self.assertNotEqual(price_address, adapter_address)
        self.assertIsNone(adapter_process.poll())
        self.assertIsNone(price_process.poll())
        with urlopen(price_address + "api/health") as response:
            self.assertEqual(json.load(response)["backend_revision"], revision())

    def test_stale_viewer_registration_recovers_and_old_owner_cannot_remove_new_one(self):
        with closing(workplace.open_store(self.project)) as database, database:
            database.execute("INSERT INTO viewer VALUES (1,?,?)", ("http://127.0.0.1:1/", "old-instance"))
        address, server = self.running_viewer()
        workplace.release_viewer(self.project, "old-instance")
        reused, candidate = workplace.acquire_viewer(self.project)
        self.assertEqual(reused, address)
        self.assertIsNone(candidate)
        workplace.release_viewer(self.project, server.instance_id)
        with closing(workplace.open_store(self.project)) as database:
            self.assertIsNone(database.execute("SELECT * FROM viewer").fetchone())

    def test_different_project_registration_does_not_reuse_other_projects_viewer(self):
        address, server = self.running_viewer()
        other = self.project / "other-project"
        other.mkdir()
        with closing(workplace.open_store(other)) as database, database:
            database.execute("INSERT INTO viewer VALUES (1,?,?)", (address, server.instance_id))
        other_address, other_server = workplace.acquire_viewer(other)
        self.addCleanup(other_server.server_close)
        self.addCleanup(other_server.serve_thread.join, 3)
        self.addCleanup(other_server.shutdown)
        self.assertNotEqual(address, other_address)

    def test_terminal_reuse_opens_correct_run_and_app_mode_avoids_os_opener(self):
        address, _server = self.running_viewer()
        workplace.start_run(self.project, "New task", "new task & details")
        output = io.StringIO()
        with patch.object(workplace.webbrowser, "open", return_value=True) as opener, patch("sys.stdout", output):
            result = workplace.serve_workplace(self.project, open_requested=True, run_id="new task & details")
        self.assertEqual(result, 0)
        expected = address + "?run=new+task+%26+details"
        opener.assert_called_once_with(expected, new=0)
        self.assertEqual(output.getvalue().strip(), expected)
        with patch.object(workplace.webbrowser, "open") as opener, patch("sys.stdout", io.StringIO()):
            workplace.serve_workplace(self.project, run_id=self.run)
        opener.assert_not_called()

    def test_missing_run_does_not_launch_or_open(self):
        with patch.object(workplace, "acquire_viewer") as acquire, patch.object(workplace.webbrowser, "open") as opener:
            with self.assertRaisesRegex(ValueError, "Unknown run ID"):
                workplace.serve_workplace(self.project, open_requested=True, run_id="missing")
        acquire.assert_not_called()
        opener.assert_not_called()

    def test_browser_open_failure_provides_url_fallback(self):
        address, _server = self.running_viewer()
        errors = io.StringIO()
        with patch.object(workplace.webbrowser, "open", return_value=False), patch("sys.stderr", errors), patch("sys.stdout", io.StringIO()):
            self.assertEqual(workplace.serve_workplace(self.project, open_requested=True, run_id=self.run), 0)
        self.assertIn(address + "?run=" + self.run, errors.getvalue())

    def test_concurrent_launchers_reuse_one_live_server(self):
        address, _server = self.running_viewer()
        def launch(_index):
            return workplace.acquire_viewer(self.project)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(launch, range(4)))
        self.assertTrue(all(url == address and server is None for url, server in results))

    def test_registration_is_already_serving_when_acquisition_returns(self):
        address, server = self.running_viewer()
        self.assertTrue(server.serve_thread.is_alive())
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda _index: workplace.acquire_viewer(self.project), range(3)))
        self.assertTrue(all(url == address and candidate is None for url, candidate in results))

    def test_occupied_explicit_port_cannot_create_another_listener(self):
        _address, server = self.running_viewer()
        with self.assertRaises(OSError):
            workplace.make_server(self.project, server.server_port)

    def test_first_terminal_launch_is_serving_before_browser_open(self):
        original_acquire = workplace.acquire_viewer
        server_holder = []
        def capture_server(project, port):
            result = original_acquire(project, port)
            server_holder.append(result[1])
            return result
        def open_and_check(address, new):
            self.assertEqual(new, 0)
            base = address.split("?", 1)[0]
            with urlopen(base + "api/health", timeout=3) as response:
                self.assertEqual(json.load(response)["service"], "dev-team-workplace")
            server_holder[0].shutdown()
            return True
        with patch.object(workplace, "acquire_viewer", side_effect=capture_server), patch.object(workplace.webbrowser, "open", side_effect=open_and_check) as opener, patch("sys.stdout", io.StringIO()):
            self.assertEqual(workplace.serve_workplace(self.project, open_requested=True, run_id=self.run), 0)
        self.assertEqual(opener.call_count, 1)
        with closing(workplace.open_store(self.project)) as database:
            self.assertIsNone(database.execute("SELECT * FROM viewer").fetchone())


class WorkplaceTimingTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="dev-team-timing-test-")
        self.addCleanup(self.scratch.cleanup)
        self.project = Path(self.scratch.name)
        self.epoch = 1000
        with patch.object(workplace.time, "time", return_value=self.epoch):
            self.run = workplace.start_run(self.project, "Timing test", "timing-run")["run_id"]

    def event(self, second, kind="start", worker="agent-a", assignment="first", **changes):
        values = dict(project=self.project, run_id=self.run, worker_id=worker, assignment_id=assignment,
                      kind=kind, role="dev-team-qa" if kind == "start" else None,
                      message="Observed work" if kind != "idle" else "", now=self.epoch + second)
        values.update(changes)
        return workplace.report(**values)

    def state(self, second, run=None):
        return workplace.snapshot(self.project, run or self.run, now=self.epoch + second)

    def finish(self, second, run=None):
        with patch.object(workplace.time, "time", return_value=self.epoch + second):
            workplace.finish_run(self.project, run or self.run)

    def times(self, state):
        return {row["worker_id"]: row["work_seconds"] for row in state["workers"] if row["started_at"] is not None}

    def test_elapsed_includes_waiting_and_empty_finished_run_is_fixed(self):
        active = self.state(45)
        self.assertEqual(active["run"]["created_at"], workplace.iso(self.epoch))
        self.assertIsNone(active["run"]["finished_at"])
        self.assertEqual(active["run"]["elapsed_seconds"], 45)
        self.assertEqual(active["run"]["agent_work_seconds"], 0)
        self.assertTrue(all(row["work_seconds"] == 0 for row in active["workers"]))
        self.finish(100)
        completed = self.state(200)
        self.finish(900)
        self.assertEqual(self.state(5000)["run"], completed["run"])
        self.assertEqual(completed["run"]["elapsed_seconds"], 100)
        self.assertEqual(completed["run"]["finished_at"], workplace.iso(self.epoch + 100))
        self.assertEqual(completed["run"]["agent_work_seconds"], 0)
        self.assertEqual(completed["runs"], [{"id": self.run, "title": "Timing test", "status": "finished"}])
        self.assertEqual(active["runs"], [{"id": self.run, "title": "Timing test", "status": "working"}])

    def test_parallel_same_role_workers_sum_their_distinct_active_intervals(self):
        self.event(0)
        self.event(30, worker="agent-b")
        self.event(90, "progress")
        self.event(120, "progress", worker="agent-b")
        self.event(180, "idle")
        self.event(240, "idle", worker="agent-b")
        self.finish(300)
        state = self.state(1000)
        self.assertEqual(self.times(state), {"agent-a": 180, "agent-b": 210})
        self.assertEqual(state["run"]["elapsed_seconds"], 300)
        self.assertEqual(state["run"]["agent_work_seconds"], 390)
        self.assertEqual(state["run"]["agent_work_seconds"], sum(self.times(state).values()))

    def test_expiry_and_late_progress_do_not_fill_the_unreported_gap(self):
        self.event(0)
        self.assertEqual(self.times(self.state(119.5))["agent-a"], 119.5)
        self.assertEqual(self.times(self.state(120))["agent-a"], 120)
        self.assertEqual(self.times(self.state(170))["agent-a"], 120)
        self.event(180, "progress")
        self.event(240, "idle", idle_reason="waiting")
        state = self.state(360)
        self.assertEqual(self.times(state)["agent-a"], 180)
        self.assertEqual(state["run"]["agent_work_seconds"], 180)
        self.assertEqual(state["run"]["elapsed_seconds"], 360)

    def test_waiting_failed_and_finished_assignments_accumulate_without_idle_time(self):
        self.event(0)
        self.event(30, "idle", idle_reason="waiting")
        self.event(90, assignment="second")
        self.event(150, "progress", assignment="second")
        self.event(180, "idle", assignment="second", idle_reason="failed")
        self.event(200, assignment="third")
        self.event(210, "idle", assignment="third")
        self.finish(300)
        self.assertEqual(self.times(self.state(1000)), {"agent-a": 130})

    def test_superseding_assignment_caps_previous_work_and_keeps_one_worker_total(self):
        self.event(0)
        self.event(60, assignment="second", role="dev-team-architect")
        self.assertEqual(self.event(70, "progress")["reason"], "superseded")
        self.assertEqual(self.event(80, "idle")["reason"], "superseded")
        self.event(90, "idle", assignment="second")
        state = self.state(200)
        self.assertEqual(self.times(state), {"agent-a": 90})
        self.assertEqual(state["run"]["agent_work_seconds"], 90)
        worker = next(row for row in state["workers"] if row["worker_id"] == "agent-a")
        self.assertEqual(worker["role"], "dev-team-architect")

    def test_duplicates_repeated_start_and_repeated_completion_cannot_increase_time(self):
        self.event(0, event_id="original-start")
        self.assertEqual(self.event(100, event_id="original-start")["reason"], "duplicate")
        self.assertEqual(self.event(110)["reason"], "already_started")
        self.event(180, "progress", event_id="renewal")
        self.assertEqual(self.event(250, "progress", event_id="renewal")["reason"], "duplicate")
        self.finish(400)
        completed = self.state(500)
        self.finish(1000)
        self.assertEqual(self.event(1500, event_id="original-start")["reason"], "duplicate")
        self.assertEqual(self.state(2000)["run"], completed["run"])
        self.assertEqual(completed["run"]["agent_work_seconds"], 240)
        self.assertEqual(completed["run"]["elapsed_seconds"], 400)
        with self.assertRaisesRegex(ValueError, "Run is finished"):
            self.event(2000, "progress")

    def test_run_closure_caps_still_active_workers_before_lease_expiry(self):
        self.event(0)
        self.event(25, worker="agent-b")
        self.finish(50)
        state = self.state(5000)
        self.assertEqual(self.times(state), {"agent-a": 50, "agent-b": 25})
        self.assertEqual(state["run"]["agent_work_seconds"], 75)
        self.assertTrue(all(row["state"] == "idle" and row["activity"] is None for row in state["workers"]))

    def test_completed_timings_survive_cli_restart_and_remain_run_specific(self):
        self.event(0)
        self.event(60, "idle")
        self.finish(180)
        with patch.object(workplace.time, "time", return_value=self.epoch + 200):
            other = workplace.start_run(self.project, "Another run", "other-run")["run_id"]
        self.event(210, run_id=other)
        self.event(240, "idle", run_id=other)
        self.finish(300, run=other)
        self.assertEqual(self.state(1000)["run"]["agent_work_seconds"], 60)
        self.assertEqual(self.state(1000, other)["run"]["agent_work_seconds"], 30)
        self.assertEqual(self.state(1000, other)["run"]["elapsed_seconds"], 100)
        result = subprocess.run([sys.executable, str(SCRIPT), "--project", str(self.project), "state", "--run", self.run],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        persisted = json.loads(result.stdout)
        self.assertEqual(persisted["run"], self.state(1000)["run"])
        self.assertEqual(self.times(persisted), {"agent-a": 60})

    def test_missing_historical_start_reports_unknown_instead_of_zero(self):
        self.event(0)
        self.event(10, worker="agent-b")
        self.event(20, "idle")
        self.event(30, "idle", worker="agent-b")
        with closing(workplace.open_store(self.project)) as database, database:
            database.execute("DELETE FROM events WHERE worker_id='agent-a' AND kind='start'")
        state = self.state(100)
        self.assertEqual(self.times(state), {"agent-a": None, "agent-b": 20})
        self.assertIsNone(state["run"]["agent_work_seconds"])
        self.assertEqual(state["run"]["elapsed_seconds"], 100)

    def test_missing_final_idle_or_latest_progress_reports_unknown(self):
        self.event(0)
        self.event(10, worker="agent-b")
        self.event(20, "idle")
        self.event(30, "progress", worker="agent-b")
        with closing(workplace.open_store(self.project)) as database, database:
            database.execute("DELETE FROM events WHERE kind='idle' OR (worker_id='agent-b' AND kind='progress')")
        state = self.state(100)
        self.assertEqual(self.times(state), {"agent-a": None, "agent-b": None})
        self.assertIsNone(state["run"]["agent_work_seconds"])


if __name__ == "__main__":
    unittest.main()
