"""Frozen pricing tests. Network access is always mocked in refresh tests."""
from decimal import Decimal, localcontext
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("model_pricing", ROOT / ".agents/skills/dev-team/scripts/model_pricing.py")
pricing = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pricing)
FIXTURE = (ROOT / "tests/fixtures/model-pricing/standard.md").read_text(encoding="utf-8")
NOW = "2026-12-08T12:00:00Z"


def response(model="gpt-6.2-sol", worker="sol", input=1000, cached=600,
             output=200, writes=0, w30=None, w12=None):
    return {"worker_id": worker, "thread_id": "thread", "turn_id": "turn", "response_id": worker + "-response",
            "usage": {"input_tokens": input, "cached_input_tokens": cached, "output_tokens": output},
            "pricing_metadata": {"model": model, "input_tokens": input, "cached_input_tokens": cached,
                                 "cache_write_tokens": writes, "ttl_30m_tokens": w30,
                                 "ttl_12h_tokens": w12, "conflicts": []}}


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.catalog = pricing.parse_standard(FIXTURE, NOW)

    def estimate(self, **kwargs):
        return pricing.estimate_response(response(**kwargs), self.catalog)

    def test_exact_standard_section_and_published_context_annotation(self):
        self.assertEqual(set(self.catalog["models"]), {"gpt-6.2-sol", "gpt-6.2-astra", "gpt-6-luna", "gpt-5.5", "legacy", "no-cache"})
        self.assertEqual(self.catalog["models"]["gpt-6.2-sol"]["short"]["input"], "2")
        self.assertIsNone(self.catalog["models"]["gpt-5.5"]["short"]["write_30m"])
        self.assertEqual(self.catalog["source_sha256"], hashlib.sha256(FIXTURE.encode()).hexdigest())
        self.assertEqual(self.catalog["models"]["legacy"]["all"]["input"], "1.25")

    def test_reject_malformed_duplicate_and_unknown_schema(self):
        for document in ("### Batch pricing data\n", FIXTURE + "\n### Standard pricing data\n",
                         FIXTURE.replace("$2 | $10", "NaN | $10"),
                         FIXTURE.replace("Short context input", "Unknown input"),
                         FIXTURE.replace("$2 | $10 |", "$2 |"),
                         FIXTURE.replace("legacy |", "gpt-6.2-sol |")):
            with self.subTest(document=document[:40]), self.assertRaises(ValueError):
                pricing.parse_standard(document, NOW)

    def test_normal_examples_and_mixed_models(self):
        sol, astra = self.estimate(), self.estimate(model="gpt-6.2-astra")
        self.assertEqual(sol["status"], "complete")
        self.assertEqual(Decimal(sol["priced_subtotal_usd"]), Decimal("0.00286"))
        self.assertEqual(Decimal(astra["priced_subtotal_usd"]), Decimal("0.01144"))
        quote = {"catalog": self.catalog, "source_url": pricing.SOURCE_URL, "fetched_at": NOW,
                 "source_sha256": self.catalog["source_sha256"], "stale": False, "pinned_at": NOW}
        result = pricing.estimate_run([response(), response(model="gpt-6.2-astra", worker="astra")],
                                      {"status": "complete"}, quote)
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.01430"))
        self.assertEqual(result["status"], "complete")
        self.assertEqual([worker["worker_id"] for worker in result["workers"]], ["sol", "astra"])
        self.assertNotIn("catalog", result["quote"])
        self.assertEqual(result["quote"]["pinned_at"], NOW)

    def test_cache_writes_replace_ordinary_input(self):
        result = self.estimate(input=12000, cached=4000, writes=7000, w30=3000, w12=4000, output=100)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["categories"]["input"]["tokens"], 1000)
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.0309"))

    def test_context_boundary_uses_response_input_only(self):
        short = self.estimate(input=272000, cached=0, output=900000)
        long = self.estimate(input=272001, cached=0, output=0)
        self.assertEqual(short["context"], "short")
        self.assertEqual(long["context"], "long")
        self.assertEqual(short["categories"]["output"]["rate_per_million"], "10")
        self.assertEqual(long["categories"]["input"]["rate_per_million"], "4")
        rows = [response(input=200000, cached=0, worker="a"), response(input=200000, cached=0, worker="b")]
        result = pricing.estimate_run(rows, {"status": "complete"}, {"catalog": self.catalog})
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.804"))

    def test_missing_cache_writes_and_ttl_retain_known_output(self):
        for changes in ({"cached": None}, {"writes": None}, {"writes": 10}, {"writes": 10, "w30": 5}):
            with self.subTest(changes=changes):
                result = self.estimate(**changes)
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["categories"]["output"]["usd"], "0.002")
                if changes.get("cached", 600) is None or changes.get("writes", 0) is None:
                    self.assertIsNone(result["categories"]["input"]["usd"])
                else:
                    self.assertEqual(Decimal(result["categories"]["input"]["usd"]), Decimal("0.00078"))
        row = response()
        del row["pricing_metadata"]["cache_write_tokens"]
        self.assertEqual(pricing.estimate_response(row, self.catalog)["status"], "partial")

    def test_known_write_total_preserves_ordinary_input_without_ttl_split(self):
        result = self.estimate(input=12000, cached=4000, writes=7000, output=100)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["categories"]["input"]["tokens"], 1000)
        self.assertEqual(Decimal(result["categories"]["input"]["usd"]), Decimal("0.002"))
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.0034"))
        self.assertIsNone(result["categories"]["write_30m"]["usd"])
        self.assertIsNone(result["categories"]["write_12h"]["usd"])
        self.assertEqual(result["coverage"]["priced_categories"], 3)

    def test_one_known_write_ttl_prices_independently(self):
        for ttl, expected in (({"w30": 3000}, "0.0109"), ({"w12": 4000}, "0.0234")):
            with self.subTest(ttl=ttl):
                result = self.estimate(input=12000, cached=4000, writes=7000, output=100, **ttl)
                self.assertEqual(result["status"], "partial")
                self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal(expected))
                self.assertEqual(result["coverage"]["priced_categories"], 4)
                unknown = "write_12h" if "w30" in ttl else "write_30m"
                self.assertIsNone(result["categories"][unknown]["usd"])

    def test_missing_model_exact_matching_and_legacy_placeholder(self):
        for model in (None, "sol", "GPT-6.2-SOL", "gpt-6.2-sol-2026-12-08"):
            result = self.estimate(model=model)
            self.assertEqual(result["status"], "unavailable")
            self.assertIsNone(result["priced_subtotal_usd"])
        legacy = pricing.estimate_response({"worker_id": "legacy", "usage": {"input_tokens": 42}}, self.catalog)
        self.assertEqual(legacy["status"], "unavailable")
        self.assertTrue(legacy["reasons"])

    def test_missing_rates_are_unknown_and_known_zero_is_real(self):
        result = self.estimate(model="no-cache")
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["categories"]["cached_input"]["usd"])
        zero = self.estimate(input=0, cached=0, output=0)
        self.assertEqual(zero["status"], "complete")
        self.assertEqual(Decimal(zero["priced_subtotal_usd"]), 0)
        self.assertEqual(self.estimate(model="no-cache", cached=0)["status"], "complete")

    def test_invalid_overlap_ttl_and_conflicts_only_price_known_output(self):
        for changes in ({"cached": 1001}, {"cached": 500, "writes": 600, "w30": 600, "w12": 0},
                        {"writes": 0, "w30": 1}, {"writes": 10, "w30": 3, "w12": 3},
                        {"writes": 10, "w30": 11}):
            with self.subTest(changes=changes):
                result = self.estimate(**changes)
                self.assertEqual(result["coverage"]["priced_categories"], 1)
                self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.002"))
        row = response()
        row["pricing_metadata"]["conflicts"] = ["cached input token disagreement"]
        row["pricing_metadata"]["conflict_fields"] = ["cached_input_tokens"]
        self.assertEqual(pricing.estimate_response(row, self.catalog)["coverage"]["priced_categories"], 1)

    def test_model_conflict_never_uses_retained_original_model(self):
        row = response()
        row["pricing_metadata"].update(conflicts=["Model differs between owned response records"], conflict_fields=["model"])
        result = pricing.estimate_response(row, self.catalog)
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["priced_subtotal_usd"])
        self.assertEqual(result["coverage"]["priced_categories"], 0)
        self.assertTrue(all(category["usd"] is None for category in result["categories"].values()))

    def test_input_conflict_allows_only_context_independent_output(self):
        for model, expected in (("gpt-6.2-sol", None), ("legacy", "0.002")):
            with self.subTest(model=model):
                row = response(model=model)
                row["pricing_metadata"].update(conflicts=["Response input differs"], conflict_fields=["input_tokens"])
                result = pricing.estimate_response(row, self.catalog)
                self.assertEqual(result["categories"]["output"]["usd"], expected)
                self.assertTrue(all(result["categories"][name]["usd"] is None for name in pricing.CATEGORIES[:-1]))
                self.assertEqual(result["status"], "partial" if expected is not None else "unavailable")
        catalog = {**self.catalog, "models": {**self.catalog["models"]}}
        catalog["models"]["same-output"] = {
            "short": {**self.catalog["models"]["gpt-6.2-sol"]["short"]},
            "long": {**self.catalog["models"]["gpt-6.2-sol"]["long"], "output": "10"}}
        row = response(model="same-output")
        row["pricing_metadata"].update(conflict_fields=["input_tokens"])
        result = pricing.estimate_response(row, catalog)
        self.assertEqual(result["categories"]["output"]["usd"], "0.002")
        self.assertEqual(result["status"], "partial")

    def test_generic_or_unknown_conflicts_cannot_verify_model_or_context(self):
        for flags in (None, [], ["unknown_field"]):
            with self.subTest(flags=flags):
                row = response()
                row["pricing_metadata"]["conflicts"] = ["Unclassified pricing metadata conflict"]
                if flags is not None:
                    row["pricing_metadata"]["conflict_fields"] = flags
                result = pricing.estimate_response(row, self.catalog)
                self.assertEqual(result["status"], "unavailable")
                self.assertIsNone(result["priced_subtotal_usd"])

    def test_classified_cache_conflicts_preserve_unambiguous_output(self):
        for field in ("cached_input_tokens", "cache_write_tokens", "ttl_30m_tokens", "ttl_12h_tokens"):
            with self.subTest(field=field):
                row = response()
                row["pricing_metadata"].update(conflicts=[f"Conflicting {field}"], conflict_fields=[field])
                result = pricing.estimate_response(row, self.catalog)
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["context"], "short")
                self.assertEqual(result["priced_subtotal_usd"], "0.002")
                self.assertEqual(result["coverage"]["priced_categories"], 1)

    def test_output_conflict_preserves_unambiguous_input_categories(self):
        row = response()
        row["pricing_metadata"].update(conflicts=["Response output differs"], conflict_fields=["output_tokens"])
        result = pricing.estimate_response(row, self.catalog)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.00086"))
        self.assertIsNone(result["categories"]["output"]["usd"])
        self.assertEqual(result["coverage"]["priced_categories"], 4)

    def test_missing_context_cannot_select_short_rate(self):
        result = self.estimate(input=None)
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["categories"]["output"]["usd"])
        self.assertEqual(result["coverage"]["priced_categories"], 2)  # reported write zeros
        self.assertEqual(self.estimate(model="legacy", input=None)["categories"]["output"]["usd"], "0.002")

    def test_decimal_sums_are_unrounded_even_in_small_decimal_context(self):
        with localcontext() as ctx:
            ctx.prec = 2
            result = pricing.estimate_run([response(worker=str(i)) for i in range(137)],
                                          {"status": "complete"}, {"catalog": self.catalog})
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.39182"))

    def test_tiny_positive_amounts_use_fixed_point_json(self):
        row = response(model="gpt-6-luna", input=1, cached=1, output=0)
        result = pricing.estimate_response(row, self.catalog)
        self.assertEqual(result["categories"]["cached_input"]["usd"], "0.00000001")
        self.assertEqual(result["priced_subtotal_usd"], "0.00000001")
        run = pricing.estimate_run([row], {"status": "complete"}, {"catalog": self.catalog})
        self.assertEqual(run["priced_subtotal_usd"], "0.00000001")
        self.assertEqual(run["workers"][0]["priced_subtotal_usd"], "0.00000001")
        self.assertGreater(Decimal(run["priced_subtotal_usd"]), 0)

    def test_unresolved_source_placeholder_does_not_invent_observed_response(self):
        placeholder = {"worker_id": "unknown", "response_id": None, "pricing_metadata": None}
        estimate = pricing.estimate_response(placeholder, self.catalog)
        self.assertEqual(estimate["status"], "unavailable")
        self.assertIsNone(estimate["priced_subtotal_usd"])
        self.assertEqual(estimate["coverage"], {"observed_responses": 0, "priced_responses": 0,
                         "priced_categories": 0, "total_categories": 0, "unresolved_sources": 1})
        self.assertEqual(estimate["categories"], {})
        actual = response(writes=None)
        result = pricing.estimate_run([placeholder, actual], {"status": "partial"}, {"catalog": self.catalog})
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["coverage"], {"observed_responses": 1, "priced_responses": 1,
                         "priced_categories": 2, "total_categories": 5, "unresolved_sources": 1})
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.00206"))
        unknown_worker = next(worker for worker in result["workers"] if worker["worker_id"] == "unknown")
        self.assertEqual(unknown_worker["coverage"]["observed_responses"], 0)
        self.assertEqual(unknown_worker["coverage"]["unresolved_sources"], 1)
        self.assertTrue(any("identity" in reason for reason in result["reasons"]))

    def test_missing_identity_never_prices_retained_placeholder_totals(self):
        placeholder = response()
        placeholder["response_id"] = None
        estimate = pricing.estimate_response(placeholder, self.catalog)
        self.assertIsNone(estimate["priced_subtotal_usd"])
        self.assertEqual(estimate["coverage"]["observed_responses"], 0)
        self.assertEqual(estimate["coverage"]["priced_categories"], 0)

    def test_worker_identity_expected_missing_workers_and_coordinator(self):
        rows = [response(worker="same-role-1"), response(worker="same-role-2"), response(worker="coordinator")]
        coverage = {"status": "complete", "contributors": [{"worker_id": name, "status": "complete"}
                    for name in ("same-role-1", "same-role-2", "coordinator", "no-rows")]}
        result = pricing.estimate_run(rows, coverage, {"catalog": self.catalog})
        workers = {worker["worker_id"]: worker for worker in result["workers"]}
        self.assertEqual(set(workers), {"same-role-1", "same-role-2", "coordinator", "no-rows"})
        self.assertEqual(workers["no-rows"]["status"], "unavailable")
        self.assertIsNone(workers["no-rows"]["priced_subtotal_usd"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(Decimal(result["priced_subtotal_usd"]), Decimal("0.00858"))

    def test_usage_pending_partial_unavailable(self):
        for coverage, expected in (("pending", "pending"), ("partial", "partial"), ("unavailable", "partial")):
            self.assertEqual(pricing.estimate_run([response()], {"status": coverage},
                                                 {"catalog": self.catalog})["status"], expected)
        self.assertEqual(pricing.estimate_run([], {"status": "complete"}, {})["status"], "unavailable")

    def test_worker_with_several_bindings_preserves_incomplete_coverage(self):
        coverage = {"status": "partial", "contributors": [
            {"worker_id": "sol", "status": "unavailable"},
            {"worker_id": "sol", "status": "complete"}]}
        result = pricing.estimate_run([response()], coverage, {"catalog": self.catalog})
        self.assertEqual(result["workers"][0]["status"], "partial")
        self.assertEqual(result["status"], "partial")

    def test_refresh_success_once_daily_and_provenance(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(pricing, "_download", return_value=FIXTURE) as fetch:
            quote = pricing.refresh_catalog(directory, NOW)
            again = pricing.refresh_catalog(directory, "2026-12-08T23:59:59Z")
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(quote["source_sha256"], self.catalog["source_sha256"])
            self.assertFalse(quote["stale"])
            self.assertEqual(quote, again)
            pricing.refresh_catalog(directory, "2026-12-09T00:00:00Z")
            self.assertEqual(fetch.call_count, 2)

    def test_offline_failed_attempt_counts_and_preserves_valid_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model-pricing.json"
            pricing._atomic_json(path, self.catalog)
            original = path.read_bytes()
            with patch.object(pricing, "_download", side_effect=TimeoutError("offline")) as fetch:
                quote = pricing.refresh_catalog(directory, "2026-12-09T10:00:00Z")
                again = pricing.refresh_catalog(directory, "2026-12-09T11:00:00Z")
            self.assertEqual(fetch.call_count, 1)
            self.assertTrue(quote["stale"])
            self.assertIn("offline", quote["refresh_error"])
            self.assertEqual(again, quote)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(quote["catalog"], self.catalog)

    def test_malformed_refresh_preserves_bundle_and_corrupt_cache_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "model-pricing.json").write_text("invalid", encoding="utf-8")
            with patch.object(pricing, "BUNDLED_PATH", Path(directory) / "bundled.json"), \
                    patch.object(pricing, "_download", return_value="not a pricing document"):
                pricing._atomic_json(pricing.BUNDLED_PATH, self.catalog)
                quote = pricing.refresh_catalog(directory, NOW)
            self.assertEqual(quote["catalog"], self.catalog)
            self.assertTrue(quote["stale"])
            self.assertIn("ValueError", quote["refresh_error"])
            self.assertEqual((Path(directory) / "model-pricing.json").read_text(), "invalid")

    def test_unusable_fallback_leaves_unknown_amount(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(pricing, "BUNDLED_PATH", Path(directory) / "missing.json"), \
                patch.object(pricing, "_download", side_effect=OSError("offline")):
            quote = pricing.refresh_catalog(directory, NOW)
            self.assertIsNone(quote["catalog"])
            self.assertIsNone(pricing.estimate_run([response()], {"status": "complete"}, quote)["priced_subtotal_usd"])

    def test_download_timeout_size_and_redirect_bounds(self):
        from unittest.mock import MagicMock
        opener = MagicMock()
        remote = opener.open.return_value.__enter__.return_value
        remote.geturl.return_value = pricing.SOURCE_URL
        remote.read.return_value = b"x" * (pricing.MAX_BYTES + 1)
        with patch.object(pricing.urllib.request, "build_opener", return_value=opener), self.assertRaises(ValueError):
            pricing._download()
        self.assertEqual(opener.open.call_args.kwargs["timeout"], 5)
        remote.read.assert_called_once_with(pricing.MAX_BYTES + 1)
        with self.assertRaises(ValueError):
            pricing._OfficialRedirect().redirect_request(None, None, 302, "", {}, "http://example.com")

    def test_bundled_snapshot_is_valid_with_verified_rates(self):
        bundled = pricing._read_catalog(pricing.BUNDLED_PATH)
        self.assertIsNotNone(bundled)
        self.assertEqual(bundled["models"]["gpt-6.2-sol"]["short"]["write_30m"], "2.50")
        self.assertEqual(bundled["models"]["gpt-6.2-astra"]["long"]["output"], "60.00")


if __name__ == "__main__":
    unittest.main()
