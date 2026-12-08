"""CLI-to-ledger integration with isolated Codex usage fixtures."""
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/skills/dev-team/scripts/workplace.py"
SPEC = importlib.util.spec_from_file_location("workplace_usage_integration", SCRIPT)
workplace = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workplace)


class WorkplaceUsageIntegrationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="dev-team-usage-integration-")
        self.addCleanup(scratch.cleanup)
        self.project = Path(scratch.name)
        self.home = self.project / "profile"
        self.root_thread = "11111111-1111-4111-8111-111111111111"
        self.child_thread = "22222222-2222-4222-8222-222222222222"
        environment = patch.dict(os.environ, {"CODEX_HOME": str(self.home), "CODEX_THREAD_ID": self.root_thread,
                                             "DEV_TEAM_PRICING_OFFLINE": "1"})
        environment.start()
        self.addCleanup(environment.stop)
        self.session(self.root_thread, "root-turn", 10, 2)
        self.cli("run-start", "--run", "fixture", "--title", "Usage integration fixture")

    def path(self, thread):
        return self.home / "sessions/2026/12/08" / ("rollout-" + thread + ".jsonl")

    def append(self, thread, *records):
        path = self.path(thread)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            for record in records:
                stream.write(json.dumps(record) + "\n")

    def record(self, thread, turn, response, inputs, outputs):
        return {"type": "token_usage_record", "payload": {"thread_id": thread, "turn_id": turn,
                "response_id": response, "model": "fixture-model", "usage": {"input_tokens": inputs,
                "output_tokens": outputs, "cached_input_tokens": inputs // 2, "total_tokens": inputs + outputs}}}

    def session(self, thread, turn, inputs, outputs):
        self.append(thread, {"type": "turn_context", "payload": {"turn_id": turn}},
                    self.record(thread, turn, "first-" + thread, inputs, outputs))

    def complete(self, thread, turn):
        self.append(thread, {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": turn}})

    def cli(self, *args, thread=None):
        env = dict(os.environ)
        if thread:
            env["CODEX_THREAD_ID"] = thread
        result = subprocess.run([sys.executable, str(SCRIPT), "--project", str(self.project), *args],
                                cwd=self.project, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_run_start_binds_actual_coordinator_and_snapshot_does_not_collect(self):
        module = workplace.token_module()
        with patch.object(module, "collect", side_effect=AssertionError("Read must not collect")):
            state = workplace.snapshot(self.project, "fixture")
        self.assertIsNone(state["token_usage"]["totals"])
        self.complete(self.root_thread, "root-turn")
        usage = self.cli("usage-sync", "--run", "fixture")
        self.assertEqual(usage["status"], "complete")
        self.assertEqual(usage["totals"]["total_tokens"], 12)
        self.assertEqual(usage["totals"]["cached_input_tokens"], 5)

    def test_worker_binding_ignores_inheritance_and_settles_after_run_end(self):
        self.append(self.child_thread, {"type": "session_meta", "payload": {"id": self.root_thread}},
                    self.record(self.root_thread, "root-turn", "inherited", 1000, 100))
        self.session(self.child_thread, "child-turn", 7, 3)
        self.cli("start", "--run", "fixture", "--worker", "worker", "--assignment", "first",
                 "--role", "dev-team-qa", "--message", "Checking usage", thread=self.child_thread)
        self.cli("idle", "--run", "fixture", "--worker", "worker", "--assignment", "first", thread=self.child_thread)
        self.complete(self.root_thread, "root-turn")
        self.cli("run-end", "--run", "fixture")
        late = self.record(self.child_thread, "child-turn", "late", 5, 1)
        self.append(self.child_thread, late, late)
        self.complete(self.child_thread, "child-turn")
        self.append(self.child_thread, self.record(self.child_thread, "unbound-next-turn", "other", 999, 99))
        result = self.cli("usage-sync", "--run", "fixture")
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["totals"]["total_tokens"], 28)
        contribution = next(c for c in result["contributors"] if c["worker_id"] == "worker")
        self.assertEqual(contribution["totals"]["total_tokens"], 16)
        self.assertEqual(self.cli("usage", "--run", "fixture")["totals"], result["totals"])
        self.assertEqual(self.cli("state", "--run", "fixture")["run"]["status"], "finished")

    def test_conflicting_turn_is_unavailable_without_breaking_task_reporting(self):
        self.cli("run-start", "--run", "other", "--title", "Another task")
        state = self.cli("state", "--run", "other")
        self.assertEqual(state["token_usage"]["status"], "unavailable")
        self.assertIsNone(state["token_usage"]["totals"])
        self.assertEqual(self.cli("usage-sync", "--run", "fixture")["totals"]["total_tokens"], 12)

    def test_foreign_caller_progress_and_idle_do_not_claim_caller_usage(self):
        self.session(self.child_thread, "child-turn", 20, 5)
        foreign = "33333333-3333-4333-8333-333333333333"
        self.session(foreign, "mixed-turn", 999, 1)
        self.cli("start", "--run", "fixture", "--worker", "worker", "--assignment", "first",
                 "--role", "dev-team-qa", "--message", "Actual worker starts", thread=self.child_thread)
        duplicate = self.cli("start", "--run", "fixture", "--worker", "worker", "--assignment", "first",
                             "--role", "dev-team-qa", "--message", "Actual worker starts", thread=foreign)
        self.assertFalse(duplicate["applied"])
        self.cli("progress", "--run", "fixture", "--worker", "worker", "--assignment", "first",
                 "--message", "Coordinator relays observed progress", thread=foreign)
        self.cli("idle", "--run", "fixture", "--worker", "worker", "--assignment", "first", thread=foreign)
        usage = self.cli("usage-sync", "--run", "fixture")
        self.assertEqual(usage["totals"]["total_tokens"], 37)
        worker = [c for c in usage["contributors"] if c["worker_id"] == "worker"]
        self.assertEqual(len(worker), 1)
        self.assertEqual(worker[0]["thread_id"], self.child_thread)
        self.assertEqual(worker[0]["totals"]["total_tokens"], 25)
        self.assertFalse(any(c["thread_id"] == foreign for c in usage["contributors"]))
        packet = self.cli("usage", "--run", "fixture", "--review-packet")
        self.assertEqual(packet["usage"]["totals"], usage["totals"])

    def test_opted_out_starts_preserve_known_sources_and_explicit_unknown_coverage(self):
        self.session(self.child_thread, "child-turn", 20, 5)
        self.cli("start", "--run", "fixture", "--worker", "worker", "--assignment", "first",
                 "--role", "dev-team-qa", "--message", "Actual worker starts", thread=self.child_thread)
        self.cli("start", "--run", "fixture", "--worker", "worker", "--assignment", "relayed",
                 "--role", "dev-team-qa", "--message", "Relayed start", "--no-usage-bind")
        self.cli("run-start", "--run", "fixture", "--title", "Usage integration fixture", "--no-usage-bind")
        usage = self.cli("usage-sync", "--run", "fixture")
        self.assertEqual(usage["status"], "partial")
        self.assertEqual(usage["totals"]["total_tokens"], 37)
        for worker_id, expected in [("coordinator", 12), ("worker", 25)]:
            entries = [c for c in usage["contributors"] if c["worker_id"] == worker_id]
            self.assertTrue(any(c["totals"] is None and c["status"] == "unavailable" for c in entries))
            self.assertEqual(sum(c["totals"]["total_tokens"] for c in entries if c["totals"]), expected)
        self.cli("run-start", "--run", "mixed", "--title", "Mixed task", "--no-usage-bind")
        self.assertIsNone(self.cli("usage", "--run", "mixed")["totals"])

    def test_review_packet_requires_documented_no_progress_and_positive_delta(self):
        self.cli("usage-sync", "--run", "fixture")
        first = self.cli("usage-checkpoint", "--run", "fixture", "--outcome", "progress",
                         "--evidence", "Initial fixture checks verified", "--handbacks", "0")
        self.assertEqual(first["signal"], "none")
        self.append(self.root_thread, self.record(self.root_thread, "root-turn", "correction", 20, 4))
        second = self.cli("usage-checkpoint", "--run", "fixture", "--outcome", "no-progress",
                          "--evidence", "Same acceptance check still fails", "--handbacks", "1")
        self.assertEqual(second["signal"], "review-needed")
        packet = self.cli("usage", "--run", "fixture", "--review-packet")
        self.assertEqual(packet["usage"]["review"]["observed_tokens_triggering_review"], 24)
        self.assertEqual(packet["checkpoints"][-1]["handbacks"], 1)
        self.assertEqual(packet["checkpoints"][-1]["evidence"], "Same acceptance check still fails")

    def test_background_collector_updates_api_summary_without_state_write(self):
        address, server = workplace.acquire_viewer(self.project)
        self.addCleanup(server.server_close)
        self.addCleanup(server.serve_thread.join, 5)
        self.addCleanup(server.shutdown)
        import time
        from urllib.request import urlopen
        self.complete(self.root_thread, "root-turn")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with urlopen(address + "api/state?run=fixture", timeout=2) as response:
                state = json.load(response)
            if state["token_usage"]["status"] == "complete":
                break
            time.sleep(0.05)
        self.assertEqual(state["token_usage"]["totals"]["total_tokens"], 12)
        self.assertEqual(state["token_usage"]["status"], "complete")

    def test_superseded_viewer_stops_collecting_but_keeps_serving(self):
        from urllib.request import urlopen
        address, old = workplace.acquire_viewer(self.project)
        for server in [old]:
            self.addCleanup(server.server_close)
            self.addCleanup(server.serve_thread.join, 5)
            self.addCleanup(server.shutdown)
        with patch.object(workplace, "BACKEND_REVISION", "next-test-runtime"):
            replacement, new = workplace.acquire_viewer(self.project)
        self.addCleanup(new.server_close)
        self.addCleanup(new.serve_thread.join, 5)
        self.addCleanup(new.shutdown)
        old.usage_thread.join(timeout=4)
        self.assertFalse(old.usage_thread.is_alive())
        self.assertTrue(new.usage_thread.is_alive())
        self.assertNotEqual(address, replacement)
        with urlopen(address + "api/health", timeout=2) as response:
            self.assertEqual(response.status, 200)


if __name__ == "__main__":
    unittest.main()
