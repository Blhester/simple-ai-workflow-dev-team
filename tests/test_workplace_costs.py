"""Attributed usage -> immutable quote -> CLI/API dollar estimates."""
from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_workplace_usage as integration

workplace = integration.workplace


class WorkplaceCostIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dev-team-cost-integration-")
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        environment = patch.dict(os.environ, {"CODEX_HOME": str(self.project / "profile"), "DEV_TEAM_PRICING_OFFLINE": "1"})
        environment.start()
        self.addCleanup(environment.stop)
        self.run = "cost-fixture"
        workplace.start_run(self.project, "Cost acceptance fixture (simulated)", self.run)
        prices = workplace.pricing_module()
        document = (integration.ROOT / "tests/fixtures/model-pricing/standard.md").read_text(encoding="utf-8")
        self.catalog = prices.parse_standard(document, "2026-12-08T18:00:00Z")
        self.catalog["models"]["tiny-fixture"] = {"all": {"input": "1", "output": "5", "cached_input": "0.01",
                                                          "write_30m": "1.25", "write_12h": "2.5"}}
        self.quote = {"catalog": self.catalog, "source_url": prices.SOURCE_URL,
                      "fetched_at": self.catalog["fetched_at"], "source_sha256": self.catalog["source_sha256"], "stale": False}
        with patch.object(workplace, "current_price_quote", return_value=self.quote):
            workplace.pin_cost_quotes(self.project, self.run)
        self.add_source("coordinator", inputs=0, cached=0, outputs=0)

    def add_source(self, worker, model="gpt-6.2-sol", inputs=1000, cached=600, outputs=200, writes=0, ttls=None):
        source = self.project / (worker + ".jsonl")
        usage = {"input_tokens": inputs, "cached_input_tokens": cached, "output_tokens": outputs,
                 "cache_write_input_tokens": writes, "total_tokens": inputs + outputs}
        if ttls is not None:
            usage["input_tokens_details"] = {"cached_tokens": cached, "cache_write_tokens": writes,
                "cache_write_tokens_details": {"ttl_30m_tokens": ttls[0], "ttl_12h_tokens": ttls[1]}}
        response = {"type": "token_usage_record", "payload": {"thread_id": worker, "turn_id": worker + "-turn",
                    "response_id": worker + "-response", "model": model, "usage": usage}}
        completion = {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": worker + "-turn"}}
        source.write_text(json.dumps(response) + "\n" + json.dumps(completion) + "\n", encoding="utf-8")
        workplace.token_module().bind(self.project, self.run, worker, worker, worker + "-turn", source)
        if worker != "coordinator":
            workplace.report(self.project, self.run, worker, "first", "start", "Checking fixture", "dev-team-qa")
            workplace.report(self.project, self.run, worker, "first", "idle")
        workplace.token_module().collect(self.project)
        return source

    def state(self):
        return workplace.snapshot(self.project, self.run)

    def test_mixed_models_and_same_role_workers_match_frozen_decimal_oracle(self):
        self.add_source("sol")
        self.add_source("astra", model="gpt-6.2-astra")
        cost = self.state()["cost_usage"]
        self.assertEqual(cost["status"], "complete")
        self.assertEqual(Decimal(cost["priced_subtotal_usd"]), Decimal("0.01430"))
        workers = {item["worker_id"]: item for item in cost["workers"]}
        self.assertEqual(Decimal(workers["sol"]["priced_subtotal_usd"]), Decimal("0.00286"))
        self.assertEqual(Decimal(workers["astra"]["priced_subtotal_usd"]), Decimal("0.01144"))
        self.assertNotIn("catalog", cost["quote"])

    def test_unknown_model_keeps_known_subtotal_and_unknown_worker(self):
        self.add_source("sol")
        self.add_source("unknown", model="not-a-published-model")
        cost = self.state()["cost_usage"]
        self.assertEqual(cost["status"], "partial")
        self.assertEqual(Decimal(cost["priced_subtotal_usd"]), Decimal("0.00286"))
        self.assertIsNone(next(w for w in cost["workers"] if w["worker_id"] == "unknown")["priced_subtotal_usd"])

    def test_writes_and_missing_ttl_follow_category_coverage(self):
        self.add_source("writes", inputs=12000, cached=4000, outputs=100, writes=7000, ttls=(3000, 4000))
        self.assertEqual(Decimal(self.state()["cost_usage"]["priced_subtotal_usd"]), Decimal("0.03090"))
        self.add_source("missing-ttl", inputs=12000, cached=4000, outputs=100, writes=7000)
        cost = self.state()["cost_usage"]
        self.assertEqual(cost["status"], "partial")
        self.assertEqual(Decimal(cost["priced_subtotal_usd"]), Decimal("0.03430"))

    def test_pinned_quote_persists_and_cannot_be_silently_repriced(self):
        self.add_source("sol")
        original = self.state()["cost_usage"]
        changed = deepcopy(self.quote)
        changed["catalog"]["models"]["gpt-6.2-sol"]["short"]["input"] = "200"
        with patch.object(workplace, "current_price_quote", return_value=changed):
            workplace.pin_cost_quotes(self.project, self.run)
        self.assertEqual(self.state()["cost_usage"], original)
        result = subprocess.run([sys.executable, str(integration.SCRIPT), "--project", str(self.project),
                                 "usage", "--run", self.run, "--review-packet"],
                                env=dict(os.environ), capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        exported = json.loads(result.stdout)["cost_usage"]
        evidence = exported.pop("rate_evidence")
        self.assertEqual(exported, original)
        worker = next(group for group in evidence["groups"] if group["worker_id"] == "sol")
        self.assertEqual(worker["model"], "gpt-6.2-sol")
        self.assertEqual(worker["context"], "short")
        self.assertEqual(worker["rates_per_million"]["input"], "2")
        self.assertEqual(worker["categories"]["input"]["known_tokens"], 400)
        self.assertEqual(worker["categories"]["cached_input"]["known_tokens"], 600)
        self.assertEqual(Decimal(worker["priced_subtotal_usd"]), Decimal("0.00286"))

    def test_state_cost_read_never_collects_or_refreshes_and_tiny_amount_is_plain_decimal(self):
        self.add_source("tiny", model="tiny-fixture", inputs=1, cached=1, outputs=0)
        with patch.object(workplace.token_module(), "collect", side_effect=AssertionError("Read-only")), \
             patch.object(workplace, "current_price_quote", side_effect=AssertionError("No network on read")):
            cost = self.state()["cost_usage"]
        self.assertEqual(cost["priced_subtotal_usd"], "0.00000001")

    def test_unquoted_run_has_unavailable_cost_without_disturbing_tokens(self):
        workplace.start_run(self.project, "No quote", "unquoted")
        state = workplace.snapshot(self.project, "unquoted")
        self.assertEqual(state["cost_usage"]["status"], "unavailable")
        self.assertIsNone(state["cost_usage"]["priced_subtotal_usd"])
        self.assertIsNone(state["cost_usage"]["quote"])


if __name__ == "__main__":
    unittest.main()
