"""Workplace integration checks for observed execution and Standard credits."""

from contextlib import closing
from decimal import Decimal
import hashlib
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


class WorkplaceCreditIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dev-team-credit-integration-")
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        self.profile = self.project / "profile"
        self.environment = patch.dict(os.environ, {"CODEX_HOME": str(self.profile), "DEV_TEAM_PRICING_OFFLINE": "1"})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.run = "credit-fixture"
        workplace.start_run(self.project, "Credit acceptance fixture (simulated)", self.run)

        prices = workplace.pricing_module()
        self.price_catalog = prices._read_catalog(workplace.PRICING_DATA)
        self.price_quote = {"catalog": self.price_catalog, "source_url": prices.SOURCE_URL,
                            "fetched_at": self.price_catalog["fetched_at"],
                            "source_sha256": self.price_catalog["source_sha256"], "stale": False}
        self.credit_quote = workplace.current_credit_quote()
        with patch.object(workplace, "current_price_quote", return_value=self.price_quote), \
             patch.object(workplace, "current_credit_quote", return_value=self.credit_quote):
            workplace.pin_cost_quotes(self.project, self.run)
            workplace.pin_credit_quotes(self.project, self.run)

    def add_source(self, worker, model, inputs, cached, outputs, effort=None, context_model=None, role=None):
        turn = worker + "-turn"
        source = self.profile / "sessions/2026" / ("rollout-" + worker + ".jsonl")
        source.parent.mkdir(parents=True, exist_ok=True)
        records = []
        if effort is not None or context_model is not None:
            records.append({"type": "turn_context", "payload": {
                "turn_id": turn, "model": context_model or model, "effort": effort}})
        records.extend([
            {"type": "token_usage_record", "payload": {"thread_id": worker, "turn_id": turn,
                "response_id": worker + "-response", "model": model, "usage": {
                    "input_tokens": inputs, "cached_input_tokens": cached, "output_tokens": outputs,
                    "cache_write_input_tokens": 0, "total_tokens": inputs + outputs}}},
            {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": turn}},
        ])
        source.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
        workplace.token_module().bind(self.project, self.run, worker, worker, turn, source)
        if role:
            workplace.report(self.project, self.run, worker, "assignment-1", "start", "Running credit fixture", role)
            workplace.report(self.project, self.run, worker, "assignment-1", "idle")
        workplace.token_module().collect(self.project)
        return source

    def state(self):
        return workplace.snapshot(self.project, self.run)

    def test_observed_response_model_and_turn_effort_override_configured_values(self):
        agent_dir = self.project / ".codex/agents"
        agent_dir.mkdir(parents=True)
        (agent_dir / "dev-team-qa.toml").write_text(
            'model = "gpt-6.2-astra"\nmodel_reasoning_effort = "high"\n', encoding="utf-8")
        self.add_source("coordinator", "gpt-6-luna", 1, 1, 0, effort="medium")
        self.add_source("worker", "gpt-6-luna", 1000, 400, 200,
                        effort="medium", context_model="gpt-6.1-terra", role="dev-team-qa")

        state = self.state()
        worker = next(item for item in state["workers"] if item["worker_id"] == "worker")
        execution = worker["execution"]
        self.assertEqual(execution["models"], ["gpt-6-luna", "gpt-6.1-terra"])
        self.assertEqual(execution["reasoning_efforts"], ["medium"])
        self.assertEqual(execution["model_source"], "observed")
        self.assertEqual(execution["reasoning_source"], "observed")
        self.assertEqual(execution["configured_model"], "gpt-6.2-astra")
        self.assertEqual(execution["configured_reasoning_effort"], "high")
        contributor = next(item for item in state["token_usage"]["contributors"] if item["worker_id"] == "worker")
        self.assertEqual(contributor["models"], ["gpt-6-luna"])
        self.assertEqual(contributor["execution_contexts"][0]["model"], "gpt-6.1-terra")

    def test_actual_response_model_prices_luna_and_terra_and_rounding_reconciles_all_ledger_rows(self):
        self.add_source("coordinator", "gpt-6-luna", 100000, 40000, 20000)
        self.add_source("terra", "gpt-6.1-terra", 50000, 20000, 10000, role="dev-team-qa")
        self.add_source("ledger-only", "gpt-6-luna", 1, 1, 0)
        self.add_source("unpriced", "not-a-standard-model", 1000, 500, 100)

        state = self.state()
        credits, costs = state["credit_usage"], state["cost_usage"]
        self.assertEqual(credits["status"], "partial")
        self.assertEqual(Decimal(next(row for row in credits["workers"] if row["worker_id"] == "coordinator")
                                 ["priced_subtotal_credits"]), Decimal("0.41"))
        self.assertEqual(Decimal(next(row for row in credits["workers"] if row["worker_id"] == "terra")
                                 ["priced_subtotal_credits"]), Decimal("2.025"))
        self.assertEqual(costs["status"], "partial")
        self.assertEqual(Decimal(costs["priced_subtotal_usd"]), Decimal("0.09740001"))

        reconciliation = credits["reconciliation"]
        rows = {row["worker_id"]: row for row in reconciliation["rows"]}
        self.assertTrue({"coordinator", "terra", "ledger-only", "unpriced"}.issubset(rows))
        self.assertEqual(rows["coordinator"]["kind"], "coordinator")
        self.assertEqual(rows["ledger-only"]["kind"], "other")
        self.assertEqual(rows["ledger-only"]["displayed_credits"], "0.00000025")
        self.assertEqual(rows["ledger-only"]["displayed_usd"], "0.00000001")
        self.assertIsNone(rows["unpriced"]["displayed_credits"])
        self.assertEqual(reconciliation["unknown_credit_contributors"], 1)
        for unit in ("credits", "usd"):
            displayed = [Decimal(row["displayed_" + unit]) for row in rows.values()
                         if row["displayed_" + unit] is not None]
            total = Decimal(reconciliation["displayed_total_" + unit])
            rounding = Decimal(reconciliation["displayed_rounding_" + unit])
            self.assertEqual(sum(displayed, Decimal(0)) + rounding, total)

    def test_credit_quote_is_pinned_review_packet_has_evidence_and_reads_do_not_collect_or_refresh(self):
        self.add_source("worker", "gpt-6-luna", 100000, 40000, 20000)
        before = self.state()["credit_usage"]
        changed = json.loads(json.dumps(self.credit_quote))
        changed["catalog"]["models"]["gpt-6-luna"]["input"] = "999"
        with patch.object(workplace, "current_credit_quote", return_value=changed):
            workplace.pin_credit_quotes(self.project, self.run)
        self.assertEqual(self.state()["credit_usage"], before)

        with patch.object(workplace.token_module(), "collect", side_effect=AssertionError("Read must not collect")), \
             patch.object(workplace, "current_credit_quote", side_effect=AssertionError("Read must not refresh")):
            read = self.state()["credit_usage"]
        self.assertEqual(read, before)

        result = subprocess.run([sys.executable, str(integration.SCRIPT), "--project", str(self.project),
                                 "usage", "--run", self.run, "--review-packet"],
                                env=dict(os.environ), capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        packet = json.loads(result.stdout)["credit_usage"]
        self.assertEqual(packet["priced_subtotal_credits"], "0.41")
        self.assertEqual(packet["rate_evidence"]["unit_tokens"], 1000000)
        group = next(item for item in packet["rate_evidence"]["groups"] if item["worker_id"] == "worker")
        self.assertEqual(group["model"], "gpt-6-luna")
        self.assertEqual(group["response_count"], 1)
        self.assertEqual(group["rates_per_million"]["output"], "12.5")
        self.assertEqual(group["categories"]["output"]["known_tokens"], 20000)

    def test_backend_revision_fingerprints_credit_code_and_catalog(self):
        paths = (integration.SCRIPT, integration.SCRIPT.with_name("token_usage.py"),
                 integration.SCRIPT.with_name("model_pricing.py"), integration.SCRIPT.parent.parent / "assets/model-pricing.json",
                 integration.SCRIPT.with_name("model_credits.py"), integration.SCRIPT.parent.parent / "assets/model-credits.json")
        expected = hashlib.sha256(b"\0".join(path.read_bytes() for path in paths if path.exists())).hexdigest()
        self.assertEqual(workplace.BACKEND_REVISION, expected)


if __name__ == "__main__":
    unittest.main()
