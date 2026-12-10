import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/skills/dev-team/scripts/model_credits.py"
SPEC = importlib.util.spec_from_file_location("model_credits", SCRIPT)
credits = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(credits)


class ModelCreditsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = credits.read_catalog()

    def row(self, model="gpt-6-luna", input_tokens=100000, cached=0, output=20000,
            worker="w1", conflicts=None, conflict_fields=None):
        metadata = {"model": model, "input_tokens": input_tokens, "cached_input_tokens": cached}
        if conflicts:
            metadata["conflicts"] = conflicts
        if conflict_fields:
            metadata["conflict_fields"] = conflict_fields
        return {"worker_id": worker, "response_id": "r1", "pricing_metadata": metadata,
                "usage": {"input_tokens": input_tokens, "cached_input_tokens": cached,
                          "output_tokens": output}}

    def test_frozen_normal_examples(self):
        luna = credits.estimate_response(self.row("gpt-6-luna", 100000, 40000, 20000), self.catalog)
        terra = credits.estimate_response(self.row("gpt-6.1-terra", 50000, 20000, 10000), self.catalog)
        self.assertEqual(luna["priced_subtotal_credits"], "0.41")
        self.assertEqual(terra["priced_subtotal_credits"], "2.025")

    def test_small_frozen_examples_and_decimal_precision(self):
        luna = credits.estimate_response(self.row("gpt-6-luna", 2000, 1000, 1000), self.catalog)
        terra = credits.estimate_response(self.row("gpt-6.1-terra", 2000, 1000, 1000), self.catalog)
        self.assertEqual(luna["priced_subtotal_credits"], "0.01525")
        self.assertEqual(terra["priced_subtotal_credits"], "0.15125")
        tiny = credits.estimate_response(self.row("gpt-6-luna", 1, 0, 1), self.catalog)
        from decimal import Decimal
        self.assertEqual(Decimal(tiny["priced_subtotal_credits"]), Decimal("0.000015"))

    def test_unknown_model_and_conflicting_model_are_not_zero(self):
        unknown = credits.estimate_response(self.row("unlisted-model"), self.catalog)
        conflict = credits.estimate_response(self.row(conflicts=["model values disagree"], conflict_fields=["model"]), self.catalog)
        self.assertEqual(unknown["status"], "unavailable")
        self.assertIsNone(unknown["priced_subtotal_credits"])
        self.assertIsNone(conflict["categories"]["output"]["credits"])

    def test_unknown_cache_keeps_known_output_subtotal(self):
        row = self.row("gpt-6-luna", 100000, None, 20000)
        row["pricing_metadata"].pop("cached_input_tokens")
        row["usage"].pop("cached_input_tokens")
        got = credits.estimate_response(row, self.catalog)
        self.assertEqual(got["status"], "partial")
        self.assertEqual(got["categories"]["output"]["credits"], "0.25")
        self.assertEqual(got["priced_subtotal_credits"], "0.25")
        self.assertIsNone(got["categories"]["input"]["credits"])

    def test_category_conflict_does_not_erase_unconflicted_output(self):
        row = self.row("gpt-6-luna", 100000, 10000, 20000, conflicts=["cache count disagrees"],
                       conflict_fields=["cached_input_tokens"])
        got = credits.estimate_response(row, self.catalog)
        self.assertEqual(got["categories"]["output"]["credits"], "0.25")
        self.assertIsNone(got["categories"]["input"]["tokens"])

    def test_cache_write_and_context_metadata_are_ignored(self):
        row = self.row("gpt-6-luna", 100000, 40000, 20000)
        row["pricing_metadata"].update(cache_write_tokens=999999, ttl_30m_tokens=777,
                                       context_tokens=99999999, context_tier="long")
        row["usage"]["reasoning_tokens"] = 900000
        got = credits.estimate_response(row, self.catalog)
        self.assertEqual(got["priced_subtotal_credits"], "0.41")
        self.assertNotIn("context", got)

    def test_run_keeps_unknown_contributors_and_quote_is_pinned(self):
        quote = {"catalog": self.catalog, "source_url": credits.SOURCE_URL, "fetched_at": self.catalog["fetched_at"],
                 "source_sha256": self.catalog["source_sha256"], "stale": True}
        usage = {"status": "partial", "contributors": [
            {"worker_id": "w1", "status": "complete"}, {"worker_id": "w2", "status": "unavailable"}]}
        result = credits.estimate_run([self.row(worker="w1")], usage, quote)
        self.assertEqual(result["basis"], "codex-standard-credit-equivalent")
        self.assertEqual(result["unit"], "credits")
        self.assertEqual({w["worker_id"] for w in result["workers"]}, {"w1", "w2"})
        self.assertEqual(result["workers"][1]["status"], "unavailable")
        self.assertNotIn("catalog", result["quote"])
        from decimal import Decimal
        self.assertEqual(Decimal(result["priced_subtotal_credits"]), Decimal("0.5"))

    def test_refresh_falls_back_to_bundled_catalog_and_daily_attempt_is_pinned(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(credits, "_download", side_effect=OSError("offline")) as download:
                quote = credits.refresh_catalog(temp, "2026-12-10T10:00:00Z")
                self.assertIsNotNone(quote["catalog"])
                self.assertTrue(quote["stale"])
                self.assertIn("offline", quote["refresh_error"])
                # A second same-day call observes the failure marker and does not retry.
                credits.refresh_catalog(temp, "2026-12-10T16:00:00Z")
                download.assert_called_once()

    def test_parser_rejects_malformed_catalog_and_wrong_section(self):
        with self.assertRaises(ValueError):
            credits.parse_standard("# Pricing\n## Token rates\n<table><tr><td>bad</td></tr></table>", "2026-12-09T00:00:00Z")
        invalid = dict(self.catalog)
        invalid["models"] = {"gpt-6-luna": invalid["models"]["gpt-6-luna"]}
        with self.assertRaises(ValueError):
            credits._validate(invalid)

    def test_fixture_table_parses_to_published_rates(self):
        markdown = (ROOT / "tests/fixtures/model-credits/standard.md").read_text(encoding="utf-8")
        parsed = credits.parse_standard(markdown, self.catalog["fetched_at"])
        self.assertEqual(parsed["models"], self.catalog["models"])
        self.assertEqual(parsed["source_sha256"], self.catalog["source_sha256"])


if __name__ == "__main__":
    unittest.main()
