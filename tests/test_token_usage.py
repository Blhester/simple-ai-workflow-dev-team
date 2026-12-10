"""Synthetic logs only; every test uses an isolated CODEX_HOME."""

import importlib.util
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/dev-team/scripts/token_usage.py"
SPEC = importlib.util.spec_from_file_location("token_usage", SCRIPT)
usage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(usage)
THREAD = "11111111-1111-4111-8111-111111111111"
PARENT = "22222222-2222-4222-8222-222222222222"
TURN = "33333333-3333-4333-8333-333333333333"
NEXT = "44444444-4444-4444-8444-444444444444"


def response(identity="response-1", inputs=20, outputs=5, cached=10, thread=THREAD, turn=TURN, **extra):
    counters = dict(input_tokens=inputs, output_tokens=outputs,
                    cached_input_tokens=cached, total_tokens=inputs + outputs)
    counters.update(extra)
    return {"type": "token_usage_record", "payload": {
        "thread_id": thread, "turn_id": turn, "response_id": identity,
        "usage": counters, "turn_token_usage": {"total_tokens": 100000},
        "thread_token_usage": {"total_tokens": 200000}}}


def cumulative(inputs, outputs=10, cached=0):
    return {"type": "event_msg", "payload": {"type": "token_count", "info": {
        "total_token_usage": dict(input_tokens=inputs, output_tokens=outputs,
                                  cached_input_tokens=cached, total_tokens=inputs + outputs),
        "last_token_usage": {"input_tokens": 99999}}}}


def completed(turn=TURN):
    return {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": turn}}


class TokenUsageTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="dev-team-token-test-")
        self.addCleanup(scratch.cleanup)
        self.project = Path(scratch.name) / "project"
        self.project.mkdir()
        self.codex = Path(scratch.name) / "codex"
        self.codex.mkdir()
        # Keep the patcher itself for deterministic environment restoration.
        self.environment = patch.dict(os.environ, {"CODEX_HOME": str(self.codex), "CODEX_THREAD_ID": THREAD})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.log = self.codex / "sessions" / "2026" / f"rollout-{THREAD}.jsonl"
        self.log.parent.mkdir(parents=True)
        self.log.touch()

    def write(self, *records):
        with self.log.open("a", encoding="utf-8") as stream:
            for record in records:
                stream.write(json.dumps(record) + "\n")

    def bind(self, **changes):
        values = dict(project=self.project, run_id="run", worker_id="worker",
                      thread_id=THREAD, turn_id=TURN, session_path=self.log)
        values.update(changes)
        return usage.bind(**values)

    def summary(self, **changes):
        return usage.summary(self.project, "run", **changes)

    def collect(self, maximum=262144):
        return usage.collect(self.project, maximum)

    def test_inherited_parent_and_other_turn_excluded_and_cached_is_subset(self):
        self.write({"type": "session_meta", "payload": {"id": PARENT}},
                   response(thread=PARENT), response(turn=NEXT),
                   cumulative(100000), response(reasoning_output_tokens=3), completed())
        self.bind()
        self.collect()
        result = self.summary()
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["totals"], dict(input_tokens=20, output_tokens=5,
                         cached_input_tokens=10, total_tokens=25, reasoning_output_tokens=3))

    def test_replay_deduplication_persists_across_poll_and_module_restart(self):
        record = response()
        self.bind()
        self.write(record, record)
        self.collect()
        self.collect()
        new_module = importlib.util.module_from_spec(SPEC)
        SPEC.loader.exec_module(new_module)
        self.write(record, response("response-2", inputs=30))
        new_module.collect(self.project)
        self.assertEqual(new_module.summary(self.project, "run")["totals"]["total_tokens"], 60)

    def test_same_turn_global_ownership_cross_projects_and_idempotent_binding(self):
        self.assertFalse(self.bind()["existing"])
        self.assertTrue(self.bind()["existing"])
        other = self.project.parent / "other-project"
        other.mkdir()
        for changes in ({"project": other}, {"run_id": "other-run"}, {"worker_id": "other-worker"}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "already belongs"):
                self.bind(**changes)

    def test_no_implicit_collection_and_missing_data_is_not_zero(self):
        self.bind()
        self.write(response())
        first = self.summary()
        self.assertIsNone(first["totals"])
        self.assertIsNone(first["last_sync_at"])
        self.assertEqual(first["status"], "pending")
        self.collect()
        self.assertEqual(self.summary()["status"], "pending")
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_final_usage_after_activity_idle_and_run_closure_still_reconciles(self):
        # Independent activity store can already be idle/closed: collection never
        # consults it and must still read final usage through task_complete.
        local = self.project / ".dev-team"
        local.mkdir()
        with closing(sqlite3.connect(local / "workplace.sqlite3")) as db, db:
            db.execute("CREATE TABLE runs(id TEXT, closed REAL)")
            db.execute("INSERT INTO runs VALUES ('run', 1)")
        self.bind()
        self.write(response())
        self.collect()
        self.assertEqual(self.summary()["status"], "pending")
        self.write(response("final"), completed(), response("next", turn=NEXT))
        self.collect()
        self.assertEqual(self.summary()["status"], "complete")
        self.assertEqual(self.summary()["totals"]["total_tokens"], 50)
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 50)

    def test_partial_trailing_line_retried_without_persisting_raw_text(self):
        self.bind()
        encoded = json.dumps(response()).encode()
        self.log.write_bytes(encoded[:80])
        self.collect()
        self.assertIsNone(self.summary()["totals"])
        with self.log.open("ab") as stream:
            stream.write(encoded[80:] + b"\n")
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_bounded_reads_eventually_skip_oversized_unrelated_line(self):
        self.bind()
        self.log.write_bytes((json.dumps({"type": "unrelated", "prompt": "SECRET-NEVER-RETAIN-" * 200}) + "\n").encode())
        self.write(response(), completed())
        ledger = self.codex / "dev-team/token-usage.sqlite3"
        previous = 0
        for unused in range(40):
            self.collect(512)
            with closing(sqlite3.connect(ledger)) as db:
                cursor = db.execute("SELECT cursor FROM bindings").fetchone()[0]
            self.assertLessEqual(cursor - previous, 512)
            previous = cursor
            if self.summary()["totals"]:
                break
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.assertEqual(self.summary()["status"], "partial")
        self.assertNotIn(b"SECRET-NEVER-RETAIN", ledger.read_bytes())

    def test_chunk_boundary_does_not_discard_normal_trailing_record(self):
        self.bind()
        self.write({"type": "unrelated", "payload": {}}, response(), completed())
        self.collect(512)
        self.collect(512)
        self.assertEqual(self.summary()["status"], "complete")
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_missing_worker_and_missing_source_preserve_observed_subtotal(self):
        self.bind()
        self.write(response(), completed())
        usage.bind(self.project, "run", "missing-log", PARENT, NEXT, self.log.parent / "missing.jsonl")
        self.collect()
        result = self.summary(expected_worker_ids=["worker", "missing-log", "coordinator"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["totals"]["total_tokens"], 25)
        self.assertEqual([entry["status"] for entry in result["contributors"]].count("unavailable"), 2)

    def test_unavailable_registration_and_read_without_ledger(self):
        self.assertEqual(self.summary()["status"], "unavailable")
        self.assertFalse((self.codex / "dev-team").exists())
        usage.register(self.project, "run", "worker", reason="Client has no usage source")
        result = self.summary()
        self.assertIsNone(result["totals"])
        self.assertIn("Client has no usage source", result["reasons"][0])
        self.bind()
        self.assertEqual(len(self.summary()["contributors"]), 1)

    def test_zero_usage_is_distinct_from_unknown(self):
        self.bind()
        self.write(response(inputs=0, outputs=0, cached=0), completed())
        self.collect()
        self.assertEqual(self.summary()["status"], "complete")
        self.assertEqual(self.summary()["totals"]["total_tokens"], 0)

    def test_conflicting_response_id_and_malformed_owned_usage_mark_partial(self):
        self.bind()
        self.write(response(), response(inputs=40), response("bad", cached=100),
                   response("bad-total", total_tokens=999), completed())
        self.collect()
        result = self.summary()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["totals"]["total_tokens"], 25)
        self.assertTrue(any("conflicting" in reason for reason in result["reasons"]))

    def test_known_counter_strings_and_booleans_do_not_become_invented_zeroes(self):
        self.bind()
        bad_cached = response("bad-cached")
        bad_cached["payload"]["usage"]["cached_input_tokens"] = "unknown"
        bad_total = response("bad-total")
        bad_total["payload"]["usage"]["total_tokens"] = True
        self.write(bad_cached, bad_total, completed())
        self.collect()
        self.assertIsNone(self.summary()["totals"])
        self.assertEqual(self.summary()["status"], "unavailable")

    def test_missing_cached_subset_preserves_primary_counts_and_propagates_unknown(self):
        self.bind()
        unknown = response("unknown-cache")
        del unknown["payload"]["usage"]["cached_input_tokens"]
        self.write(unknown, response("explicit-zero", cached=0), completed())
        self.collect()
        result = self.summary()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["totals"]["input_tokens"], 40)
        self.assertEqual(result["totals"]["output_tokens"], 10)
        self.assertEqual(result["totals"]["total_tokens"], 50)
        self.assertIsNone(result["totals"]["cached_input_tokens"])
        self.assertIsNone(result["contributors"][0]["totals"]["cached_input_tokens"])
        self.assertTrue(any("Cached input" in reason for reason in result["reasons"]))
        self.assertNotIn("reasoning_output_tokens", result["totals"])
        self.assertNotIn("cache_write_tokens", result["totals"])

    def test_missing_cached_subset_propagates_across_contributors_and_packet(self):
        self.bind()
        usage.bind(self.project, "run", "other", PARENT, NEXT, self.log)
        unknown = response("unknown", thread=PARENT, turn=NEXT)
        del unknown["payload"]["usage"]["cached_input_tokens"]
        self.write(response(cached=0), completed(), unknown, completed(NEXT))
        self.collect()
        packet = usage.review_packet(self.project, "run")
        result = packet["usage"]
        self.assertEqual(result["totals"]["total_tokens"], 50)
        self.assertIsNone(result["totals"]["cached_input_tokens"])
        self.assertEqual(result["status"], "partial")
        by_worker = {entry["worker_id"]: entry for entry in result["contributors"]}
        self.assertEqual(by_worker["worker"]["totals"]["cached_input_tokens"], 0)
        self.assertIsNone(by_worker["other"]["totals"]["cached_input_tokens"])

    def test_optional_breakdowns_are_unknown_when_some_responses_omit_them(self):
        self.bind()
        self.write(response("details", reasoning_output_tokens=2, cache_write_tokens=3), response("no-details"), completed())
        self.collect()
        totals = self.summary()["totals"]
        self.assertEqual(totals["total_tokens"], 50)
        self.assertIsNone(totals["reasoning_output_tokens"])
        self.assertIsNone(totals["cache_write_tokens"])
        self.assertEqual(self.summary()["status"], "partial")

    def test_auto_structured_preference_in_same_poll_discards_cumulative_amounts(self):
        self.bind()
        self.write(cumulative(100), cumulative(130), response(), completed())
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.assertEqual(self.summary()["contributors"][0]["adapter"], "structured")
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.assertEqual(self.summary()["status"], "complete")

    def test_auto_structured_later_poll_replaces_legacy_and_backfills_without_duplicates(self):
        self.bind()
        self.write(cumulative(100), cumulative(130))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 30)
        self.assertTrue(any("provisional" in reason for reason in self.summary()["reasons"]))
        self.write(response(), response(), completed())
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.collect()
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.assertEqual(self.summary()["status"], "complete")

    def test_auto_completion_does_not_hide_late_canonical_final_usage(self):
        self.bind()
        self.write(cumulative(100), cumulative(130), completed())
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 30)
        self.write(response(), response("next-turn", turn=NEXT))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.assertEqual(self.summary()["status"], "complete")
        self.write(response("late-final"), response("more-next", turn=NEXT))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 50)

    def test_auto_family_reconciliation_remains_bounded_across_many_polls(self):
        self.bind()
        self.write(cumulative(100), cumulative(130))
        self.collect()
        self.write(*({"type": "unrelated", "payload": {"marker": index}} for index in range(50)))
        self.write(response(), response(), completed())
        switched = False
        for unused in range(100):
            self.collect(512)
            result = self.summary()
            if result["contributors"][0]["adapter"] == "structured":
                switched = True
                self.assertEqual(result["totals"]["total_tokens"], 25)
            if result["status"] == "complete":
                break
        self.assertTrue(switched)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["totals"]["total_tokens"], 25)

    def test_explicit_legacy_never_mixes_or_switches_to_structured(self):
        self.bind(adapter="legacy")
        self.write(cumulative(100), cumulative(130), response(), completed())
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 30)
        self.assertEqual(self.summary()["contributors"][0]["adapter"], "legacy")

    def test_nested_usage_details_and_optional_numeric_fields(self):
        self.bind()
        record = response()
        counters = record["payload"]["usage"]
        del counters["cached_input_tokens"]
        counters.update(input_tokens_details={"cached_tokens": 7},
                        output_tokens_details={"reasoning_tokens": 2}, auxiliary_tokens=4)
        self.write(record)
        self.collect()
        totals = self.summary()["totals"]
        self.assertEqual(totals["cached_input_tokens"], 7)
        self.assertEqual(totals["reasoning_output_tokens"], 2)
        self.assertEqual(totals["auxiliary_tokens"], 4)
        self.assertEqual(totals["total_tokens"], 25)

    def test_model_identity_is_retained_for_owned_usage_only(self):
        self.bind()
        own = response()
        own["payload"]["model"] = "test-model"
        inherited = response(thread=PARENT)
        inherited["payload"]["model"] = "parent-model"
        self.write(inherited, own, completed())
        self.collect()
        self.assertEqual(self.summary()["contributors"][0]["models"], ["test-model"])
        contributor = self.summary()["contributors"][0]
        self.assertEqual(contributor["reasoning_efforts"], [])
        self.assertTrue(any("unavailable" in reason for reason in contributor["metadata_reasons"]))
        packet = usage.review_packet(self.project, "run")
        self.assertEqual(packet["usage"]["contributors"][0]["models"], ["test-model"])

    def test_observed_turn_context_metadata_is_owned_and_kept_separate_from_response_models(self):
        self.bind()
        context = {"type": "turn_context", "payload": {"turn_id": TURN, "model": "context-model", "effort": "high"}}
        response_record = response()
        response_record["payload"]["model"] = "response-model"
        self.write({"type": "session_meta", "payload": {"id": PARENT}}, context, response_record)
        self.collect()
        contributor = self.summary()["contributors"][0]
        self.assertEqual(contributor["models"], ["response-model"])
        self.assertEqual(contributor["reasoning_efforts"], ["high"])
        self.assertEqual(contributor["execution_contexts"], [
            {"model": "context-model", "reasoning_effort": "high", "source": "turn_context"}])
        self.assertEqual(contributor["metadata_reasons"], [])

    def test_unverified_or_foreign_turn_context_cannot_enrich_execution_metadata(self):
        self.log = self.log.parent / "unidentified-session.jsonl"
        self.log.touch()
        self.bind()
        own = {"type": "turn_context", "payload": {"turn_id": TURN, "model": "own", "effort": "high"}}
        foreign = {"type": "turn_context", "payload": {"turn_id": NEXT, "model": "foreign", "effort": "low"}}
        self.write(own, foreign, response())
        self.collect()
        self.assertEqual(self.summary()["contributors"][0]["execution_contexts"], [])
        self.assertEqual(self.summary()["contributors"][0]["metadata_reasons"], [])

        # A turn context is not sufficient evidence without an owned structured response.
        other_thread = PARENT
        other_turn = NEXT
        other_log = self.log.parent / f"rollout-{other_thread}.jsonl"
        other_log.touch()
        usage.bind(self.project, "metadata-only", "metadata-only", other_thread, other_turn, other_log)
        other_log.write_text(json.dumps({"type": "turn_context", "payload": {
            "turn_id": other_turn, "model": "unconfirmed", "effort": "high"}}) + "\n")
        before = usage.checkpoint(self.project, "metadata-only", "progress", "before metadata-only collection", 0)
        self.collect()
        after = usage.checkpoint(self.project, "metadata-only", "progress", "after metadata-only collection", 0)
        self.assertEqual(before["totals"], after["totals"])
        self.assertEqual(before["signal"], after["signal"])
        self.assertEqual(before["tokens_since_previous"], after["tokens_since_previous"])
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.assertEqual(usage.summary(self.project, "metadata-only")["contributors"][0]["execution_contexts"], [])

    def test_mixed_and_unknown_observed_effort_is_explicit_without_inference(self):
        self.bind()
        self.write(response(),
                   {"type": "turn_context", "payload": {"turn_id": TURN, "model": "context-model", "effort": "high"}},
                   {"type": "turn_context", "payload": {"turn_id": TURN, "model": "context-model", "effort": "low"}},
                   {"type": "turn_context", "payload": {"turn_id": TURN, "model": "context-model"}})
        self.collect()
        contributor = self.summary()["contributors"][0]
        self.assertEqual(contributor["reasoning_efforts"], ["high", "low"])
        self.assertEqual(len(contributor["execution_contexts"]), 2)
        self.assertTrue(any("mixed" in reason for reason in contributor["metadata_reasons"]))
        self.assertTrue(any("incomplete" in reason for reason in contributor["metadata_reasons"]))
        self.assertEqual(contributor["models"], [])
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_context_before_late_response_survives_bounded_collection(self):
        self.bind()
        context = {"type": "turn_context", "payload": {"turn_id": TURN, "model": "context-model", "effort": "high"}}
        self.write(context, *({"type": "unrelated", "payload": {"marker": index}} for index in range(30)), response())
        self.collect(512)
        with closing(usage._database(create=False)) as db:
            self.assertTrue(json.loads(db.execute("SELECT pending_contexts FROM bindings").fetchone()[0]))
        for unused in range(20):
            self.collect(512)
        contributor = self.summary()["contributors"][0]
        self.assertEqual(contributor["reasoning_efforts"], ["high"])
        self.assertEqual(contributor["execution_contexts"][0]["model"], "context-model")
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_response_metadata_retains_each_actual_model_and_nested_ttl(self):
        self.bind()
        first = response("a", cached=4)
        first["payload"]["model"] = "model-a"
        first["payload"]["usage"]["input_tokens_details"] = {
            "cached_tokens": 4, "cache_write_tokens": 6,
            "cache_write_tokens_details": {"ttl_30m_tokens": 2, "ttl_12h_tokens": 4}}
        first["payload"]["prompt"] = "SECRET PROMPT NEVER RETAIN"
        second = response("b", cache_write_input_tokens=0)
        second["payload"]["model"] = "model-b"
        self.write(first, second, completed())
        self.collect()
        rows = usage.response_rows(self.project, "run")
        self.assertEqual([row["pricing_metadata"]["model"] for row in rows], ["model-a", "model-b"])
        self.assertEqual(rows[0]["pricing_metadata"], {
            "model": "model-a", "input_tokens": 20, "cached_input_tokens": 4,
            "cache_write_tokens": 6, "ttl_30m_tokens": 2, "ttl_12h_tokens": 4,
            "conflicts": [], "conflict_fields": []})
        self.assertEqual(rows[1]["pricing_metadata"]["ttl_30m_tokens"], 0)
        self.assertEqual(rows[1]["pricing_metadata"]["ttl_12h_tokens"], 0)
        self.assertNotIn("SECRET PROMPT", json.dumps(rows))
        with closing(usage._database(create=False)) as db:
            self.assertNotIn("SECRET PROMPT", "\n".join(db.iterdump()))

    def test_missing_write_ttl_remains_unknown_and_absent_writes_not_zero(self):
        self.bind()
        self.write(response("known-total", cache_write_input_tokens=3), response("unknown-total"))
        self.collect()
        rows = usage.response_rows(self.project, "run")
        self.assertEqual(rows[0]["pricing_metadata"]["cache_write_tokens"], 3)
        for row in rows:
            self.assertIsNone(row["pricing_metadata"]["ttl_30m_tokens"])
            self.assertIsNone(row["pricing_metadata"]["ttl_12h_tokens"])
        self.assertIsNone(rows[1]["pricing_metadata"]["cache_write_tokens"])

    def test_pricing_alias_conflicts_types_overlap_and_ttl_do_not_erase_tokens(self):
        self.bind()
        cases = [
            {"cache_write_tokens": 3, "cache_write_tokens_details": {"ttl_30m_tokens": 2, "ttl_12h_tokens": 1}},
            {"cache_write_tokens": "3"},
            {"cache_write_tokens": True},
            {"cache_write_tokens": 3.0},
            {"cache_write_tokens": 15},
            {"cache_write_tokens": 3, "cache_write_tokens_details": {"ttl_30m_tokens": 4}},
            {"cached_tokens": 9},
        ]
        for index, details in enumerate(cases):
            record = response(str(index))
            record["payload"]["usage"]["input_tokens_details"] = details
            if index == 0:
                record["payload"]["usage"]["cache_write_input_tokens"] = 0
            self.write(record)
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25 * len(cases))
        for row in usage.response_rows(self.project, "run"):
            self.assertTrue(row["pricing_metadata"]["conflicts"], row)

    def test_matching_owned_replay_enriches_unknown_metadata_without_recounting(self):
        self.bind()
        record = response()
        self.write(record)
        self.collect()
        before = self.summary()["totals"]
        self.assertEqual(self.summary()["contributors"][0]["models"], [])
        record["payload"]["model"] = "actual-model"
        record["payload"]["usage"]["input_tokens_details"] = {
            "cache_write_tokens": 3, "cache_write_tokens_details": {"ttl_30m_tokens": 1, "ttl_12h_tokens": 2}}
        self.write(record, record)
        self.collect()
        rows = usage.response_rows(self.project, "run")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["pricing_metadata"]["model"], "actual-model")
        self.assertEqual(rows[0]["pricing_metadata"]["ttl_12h_tokens"], 2)
        self.assertEqual(self.summary()["totals"], before)
        self.assertEqual(rows[0]["pricing_metadata"]["conflicts"], [])
        self.assertEqual(self.summary()["contributors"][0]["models"], ["actual-model"])
        packet = usage.review_packet(self.project, "run")
        self.assertEqual(packet["usage"]["contributors"][0]["models"], ["actual-model"])
        self.assertEqual(packet["usage"]["totals"], before)
        record["payload"]["model"] = "conflicting-model"
        self.write(record)
        self.collect()
        metadata = usage.response_rows(self.project, "run")[0]["pricing_metadata"]
        self.assertEqual(metadata["model"], "actual-model")
        self.assertIn("model", metadata["conflict_fields"])
        self.assertEqual(usage.review_packet(self.project, "run")["usage"]["contributors"][0]["models"], ["actual-model"])
        self.assertEqual(self.summary()["totals"], before)

    def test_flat_zero_write_with_nested_positive_ttl_is_conflicting(self):
        self.bind()
        record = response(cache_write_input_tokens=0)
        record["payload"]["usage"]["input_tokens_details"] = {
            "cache_write_tokens_details": {"ttl_30m_tokens": 1, "ttl_12h_tokens": 2}}
        self.write(record)
        self.collect()
        metadata = usage.response_rows(self.project, "run")[0]["pricing_metadata"]
        self.assertEqual(metadata["cache_write_tokens"], 0)
        self.assertEqual(metadata["ttl_30m_tokens"], 1)
        self.assertIn("ttl_30m_tokens", metadata["conflict_fields"])
        self.assertIn("cache_write_tokens", metadata["conflict_fields"])
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_replay_enrichment_validates_combined_breakdown(self):
        self.bind()
        record = response()
        record["payload"]["usage"]["input_tokens_details"] = {"cache_write_tokens": 3}
        self.write(record)
        self.collect()
        record["payload"]["usage"]["input_tokens_details"] = {
            "cache_write_tokens_details": {"ttl_30m_tokens": 5}}
        self.write(record)
        self.collect()
        metadata = usage.response_rows(self.project, "run")[0]["pricing_metadata"]
        self.assertEqual(metadata["cache_write_tokens"], 3)
        self.assertEqual(metadata["ttl_30m_tokens"], 5)
        self.assertIn("cache_write_tokens", metadata["conflict_fields"])
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_owned_conflicting_model_or_counters_flag_metadata_without_recount(self):
        self.bind()
        record = response()
        record["payload"]["model"] = "original"
        self.write(record)
        self.collect()
        record["payload"]["model"] = "changed"
        self.write(record, response(inputs=30))
        self.collect()
        row = usage.response_rows(self.project, "run")[0]
        self.assertEqual(row["pricing_metadata"]["model"], "original")
        self.assertIn("Conflicting response model", row["pricing_metadata"]["conflicts"])
        self.assertIn("model", row["pricing_metadata"]["conflict_fields"])
        self.assertIn("input_tokens", row["pricing_metadata"]["conflict_fields"])
        self.assertTrue(any("conflicting counters" in text for text in row["pricing_metadata"]["conflicts"]))
        self.assertEqual(row["usage"]["total_tokens"], 25)
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.write(response())
        self.collect()
        self.assertEqual(usage.response_rows(self.project, "run")[0], row)

    def test_changed_usage_never_enriches_unknown_model_and_flags_only_changed_fields(self):
        self.bind()
        self.write(response())
        self.collect()
        record = response(outputs=8)
        record["payload"]["model"] = "unverified-replay-model"
        self.write(record)
        self.collect()
        metadata = usage.response_rows(self.project, "run")[0]["pricing_metadata"]
        self.assertIsNone(metadata["model"])
        self.assertEqual(metadata["conflict_fields"], ["output_tokens"])
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_foreign_next_turn_and_response_collision_cannot_enrich_or_poison(self):
        self.bind()
        self.write(response())
        self.collect()
        before = usage.response_rows(self.project, "run")
        for record in (response(thread=PARENT), response(turn=NEXT)):
            record["payload"]["model"] = "foreign-model"
            self.write(record)
        self.collect()
        self.assertEqual(usage.response_rows(self.project, "run"), before)
        usage.bind(self.project, "other-run", "other", THREAD, NEXT, self.log)
        self.collect()
        self.assertEqual(usage.response_rows(self.project, "run"), before)
        self.assertEqual(usage.summary(self.project, "other-run")["contributors"][0]["models"], [])
        self.assertIsNone(usage.response_rows(self.project, "other-run")[0]["response_id"])

    def test_response_rows_read_only_missing_schema_and_unknown_sources(self):
        self.assertEqual(usage.response_rows(self.project, "run"), [])
        self.assertFalse((self.codex / "dev-team").exists())
        self.bind(adapter="legacy")
        self.write(cumulative(100), cumulative(110))
        self.collect()
        rows = usage.response_rows(self.project, "run")
        self.assertEqual(rows[0]["usage"]["total_tokens"], 10)
        self.assertIsNone(rows[0]["response_id"])
        self.assertIsNone(rows[0]["pricing_metadata"])
        usage.register(self.project, "run", "missing", reason="No source")
        self.assertEqual(len(usage.response_rows(self.project, "run")), 2)

    def test_historical_migration_is_read_only_until_collection_and_replay_is_bounded(self):
        self.bind()
        record = response()
        record["payload"]["model"] = "historical-model"
        record["payload"]["usage"]["input_tokens_details"] = {
            "cache_write_tokens": 4, "cache_write_tokens_details": {"ttl_30m_tokens": 3, "ttl_12h_tokens": 1}}
        self.write(*({"type": "unrelated", "payload": {"marker": index}} for index in range(25)),
                   {"type": "turn_context", "payload": {"turn_id": TURN, "model": "context-model", "effort": "high"}},
                   record, completed())
        self.collect()
        with closing(usage._database()) as db, db:
            db.execute("ALTER TABLE responses DROP COLUMN pricing_metadata")
            for name in ("reasoning_efforts", "execution_contexts", "metadata_reasons", "pending_contexts"):
                db.execute(f"ALTER TABLE bindings DROP COLUMN {name}")
            before = tuple(db.execute("SELECT totals,observed,completed FROM bindings").fetchone())
            cursor = db.execute("SELECT cursor FROM bindings").fetchone()[0]
        rows = usage.response_rows(self.project, "run")
        self.assertIsNone(rows[0]["pricing_metadata"])
        old_summary = usage.summary(self.project, "run")
        self.assertEqual(old_summary["contributors"][0]["reasoning_efforts"], [])
        self.assertEqual(old_summary["contributors"][0]["execution_contexts"], [])
        with closing(usage._database(create=False)) as db:
            self.assertEqual(db.execute("SELECT cursor FROM bindings").fetchone()[0], cursor)
            self.assertNotIn("pricing_metadata", [row["name"] for row in db.execute("PRAGMA table_info(responses)")])
            self.assertNotIn("execution_contexts", [row["name"] for row in db.execute("PRAGMA table_info(bindings)")])
        self.collect(1024)
        with closing(usage._database(create=False)) as db:
            after_cursor = db.execute("SELECT cursor FROM bindings").fetchone()[0]
            self.assertGreater(after_cursor, 0)
            self.assertLessEqual(after_cursor, 1024)
            self.assertEqual(tuple(db.execute("SELECT totals,observed,completed FROM bindings").fetchone()), before)
        restarted = importlib.util.module_from_spec(SPEC)
        SPEC.loader.exec_module(restarted)
        for unused in range(20):
            restarted.collect(self.project, 1024)
            with closing(restarted._database(create=False)) as db:
                current_cursor = db.execute("SELECT cursor FROM bindings").fetchone()[0]
            self.assertLessEqual(current_cursor - after_cursor, 1024)
            self.assertGreaterEqual(current_cursor, after_cursor)
            after_cursor = current_cursor
        row = restarted.response_rows(self.project, "run")[0]
        self.assertEqual(row["pricing_metadata"]["model"], "historical-model")
        self.assertEqual(row["pricing_metadata"]["ttl_30m_tokens"], 3)
        self.assertEqual(self.summary()["contributors"][0]["reasoning_efforts"], ["high"])
        self.assertEqual(self.summary()["contributors"][0]["execution_contexts"], [
            {"model": "context-model", "reasoning_effort": "high", "source": "turn_context"}])
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        with closing(usage._database(create=False)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM responses").fetchone()[0], 1)
            self.assertNotIn("rewritten", db.execute("SELECT reasons FROM bindings").fetchone()[0])

    def test_historical_missing_source_preserves_unknown_price_and_known_totals(self):
        self.bind()
        self.write(response(), completed())
        self.collect()
        with closing(usage._database()) as db, db:
            db.execute("ALTER TABLE responses DROP COLUMN pricing_metadata")
        self.log.unlink()
        self.collect()
        row = usage.response_rows(self.project, "run")[0]
        self.assertIsNone(row["pricing_metadata"])
        self.assertEqual(row["usage"]["total_tokens"], 25)
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_legacy_eof_registration_baseline_duplicates_deltas_and_reset(self):
        self.write(cumulative(9000))  # Inherited prefix never counted.
        self.bind(adapter="legacy")
        self.write(cumulative(10000))
        self.collect()
        self.assertIsNone(self.summary()["totals"])
        self.write(cumulative(10000), cumulative(10030, outputs=15), cumulative(2, outputs=1))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 35)
        self.write(cumulative(12, outputs=3), completed(), cumulative(100000))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 47)
        self.assertEqual(self.summary()["status"], "partial")
        self.assertTrue(any("reset" in reason for reason in self.summary()["reasons"]))

    def test_legacy_truncation_preserves_known_counts_and_rebaselines(self):
        self.bind(adapter="legacy")
        self.write(cumulative(100), cumulative(120))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 20)
        self.log.write_text("")
        self.collect()
        self.write(cumulative(10000), cumulative(10003))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 23)
        self.assertTrue(any("truncated" in reason for reason in self.summary()["reasons"]))

    def test_truncate_and_regrow_between_polls_detected_without_counter_jump(self):
        self.bind(adapter="legacy")
        self.write(cumulative(100), cumulative(110))
        self.collect()
        self.log.write_text("")
        self.write(cumulative(100000), cumulative(100003), cumulative(100003))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 13)
        self.assertTrue(any("rewritten" in reason for reason in self.summary()["reasons"]))

    def test_completed_turn_stops_at_boundary_and_later_turn_has_separate_owner(self):
        self.bind()
        self.write(response(), completed(), response("next", turn=NEXT))
        self.collect()
        first = self.summary()
        usage.bind(self.project, "other-run", "other-worker", THREAD, NEXT, self.log)
        self.collect()
        self.assertEqual(self.summary(), first)
        self.assertEqual(usage.summary(self.project, "other-run")["totals"]["total_tokens"], 25)

    def test_shared_physical_log_uses_one_bounded_budget(self):
        self.bind()
        usage.bind(self.project, "other-run", "other-worker", THREAD, NEXT, self.log)
        self.write(*({"type": "unrelated", "payload": {"marker": index}} for index in range(100)))
        self.collect(512)
        ledger = self.codex / "dev-team/token-usage.sqlite3"
        with closing(sqlite3.connect(ledger)) as db:
            cursors = [row[0] for row in db.execute("SELECT cursor FROM bindings")]
        self.assertLessEqual(sum(cursors), 512)

    def test_partial_completion_batch_stays_pending_until_owned_completion(self):
        self.bind()
        self.write(response(), response("second"), completed())
        self.collect(512)
        self.assertEqual(self.summary()["status"], "pending")
        self.collect(512)
        self.collect(512)
        self.assertEqual(self.summary()["status"], "complete")

    def test_auto_legacy_baseline_excludes_registration_prefix(self):
        self.write(cumulative(1000), cumulative(1000))
        self.bind()
        self.collect()
        self.assertIsNone(self.summary()["totals"])
        self.write(cumulative(10000), cumulative(10020), cumulative(10020))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 20)
        self.assertEqual(self.summary()["contributors"][0]["adapter"], "legacy")

    def test_parent_structured_format_cannot_select_adapter_before_owned_usage(self):
        self.write(response(thread=PARENT), cumulative(1000))
        self.bind()
        self.collect()
        self.assertEqual(self.summary()["contributors"][0]["adapter"], "legacy")
        self.write(cumulative(2000), response(), completed())
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)
        self.collect()
        self.assertEqual(self.summary()["status"], "complete")

    def test_unrelated_structured_transition_matrix_preserves_owned_state(self):
        states = {
            "unselected": [],
            "baseline": [cumulative(100)],
            "observed": [cumulative(100), cumulative(140)],
            "completed": [cumulative(100), cumulative(140), completed()],
        }
        identities = {
            "inherited-parent": (PARENT, NEXT),
            "wrong-thread": (PARENT, TURN),
            "next-turn": (THREAD, NEXT),
            "missing-thread": (None, TURN),
            "missing-turn": (THREAD, None),
        }
        columns = "adapter,baseline,completed,observed,totals,reasons,models"
        for state_name, initial in states.items():
            for placement in ("same-poll", "later-poll"):
                for identity, (thread, turn) in identities.items():
                    case = f"{state_name}-{placement}-{identity}"
                    with self.subTest(case=case), patch.dict(os.environ, {"CODEX_HOME": str(self.codex / case)}), patch.object(self, "log", self.project / f"{case}.jsonl"):
                        self.log.touch()
                        self.bind()
                        self.write(*initial)
                        before = None
                        if placement == "later-poll":
                            self.collect()
                            with closing(usage._database(create=False)) as db:
                                before = dict(db.execute(f"SELECT {columns} FROM bindings").fetchone())
                        foreign = response(thread=thread, turn=turn)
                        foreign["payload"]["model"] = "foreign-model"
                        self.write(foreign)
                        self.collect()
                        result = self.summary()
                        expected_total = 40 if state_name in {"observed", "completed"} else None
                        self.assertEqual(result["totals"]["total_tokens"] if result["totals"] else None, expected_total)
                        self.assertEqual(result["status"], "partial" if expected_total is not None else "pending")
                        with closing(usage._database(create=False)) as db:
                            after = dict(db.execute(f"SELECT {columns} FROM bindings").fetchone())
                            self.assertEqual(db.execute("SELECT COUNT(*) FROM responses").fetchone()[0], 0)
                        if before is not None:
                            self.assertEqual(after, before)
                        self.assertEqual(after["adapter"], "auto" if state_name == "unselected" else "legacy")
                        self.assertEqual(after["completed"], int(state_name == "completed"))
                        self.assertEqual(after["observed"], int(expected_total is not None))
                        expected_baseline = None if state_name == "unselected" else {
                            "input_tokens": 140 if expected_total is not None else 100,
                            "output_tokens": 10, "cached_input_tokens": 0,
                            "total_tokens": 150 if expected_total is not None else 110,
                        }
                        self.assertEqual(json.loads(after["baseline"]) if after["baseline"] else None, expected_baseline)
                        self.assertEqual(json.loads(after["models"]), [])
                        self.assertFalse(any("Structured usage" in reason or "Malformed owned" in reason
                                             for reason in json.loads(after["reasons"])))
                        own = response()
                        own["payload"]["model"] = "owned-model"
                        self.write(own, own, completed())
                        for unused in range(3):
                            self.collect()
                        replaced = self.summary()
                        self.assertEqual(replaced["totals"]["total_tokens"], 25)
                        self.assertEqual(replaced["status"], "complete")
                        self.assertEqual(replaced["contributors"][0]["adapter"], "structured")
                        self.assertEqual(replaced["contributors"][0]["models"], ["owned-model"])

    def test_completed_legacy_subtotal_survives_next_turn_context_and_structured_usage(self):
        self.bind()
        self.write(cumulative(100), cumulative(140), completed())
        self.collect()
        before = self.summary()
        self.write({"type": "turn_context", "payload": {"turn_id": NEXT}}, response("next-response", turn=NEXT))
        for unused in range(3):
            self.collect()
        after = self.summary()
        for key in ("totals", "status", "reasons"):
            self.assertEqual(after[key], before[key])
        self.assertEqual(after["totals"]["total_tokens"], 40)
        self.write(response(), completed())
        for unused in range(3):
            self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 25)

    def test_legacy_stops_at_next_turn_context(self):
        self.bind(adapter="legacy")
        self.write(cumulative(100), cumulative(105), {"type": "turn_context", "payload": {"id": NEXT}}, cumulative(500))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 5)

    def test_unsupported_completed_source_is_unavailable_not_zero(self):
        self.bind()
        self.write({"type": "unrelated", "payload": {}}, completed())
        self.collect()
        self.assertEqual(self.summary()["status"], "unavailable")
        self.assertIsNone(self.summary()["totals"])

    def test_checkpoint_evidence_deltas_handbacks_and_export(self):
        self.bind()
        for outcome, evidence, handbacks in (("no-progress", "", 0), ("progress", "test", -1), ("unknown", "test", 0)):
            with self.assertRaises(ValueError):
                usage.checkpoint(self.project, "run", outcome, evidence, handbacks)
        first = usage.checkpoint(self.project, "run", "no-progress", "No source evidence yet", 0)
        self.assertEqual(first["signal"], "insufficient-evidence")
        self.write(response())
        self.collect()
        # An unknown prior snapshot cannot establish an exact observed increase.
        second = usage.checkpoint(self.project, "run", "no-progress", "Tests still fail; no accepted output", 1)
        self.assertEqual(second["signal"], "insufficient-evidence")
        self.write(response("more"))
        self.collect()
        third = usage.checkpoint(self.project, "run", "no-progress", "Same failing regression after handback", 2)
        self.assertEqual(third["signal"], "review-needed")
        self.assertEqual(third["tokens_since_previous"], 25)
        packet = usage.review_packet(self.project, "run", ["worker", "coordinator"])
        self.assertEqual(len(packet["checkpoints"]), 3)
        self.assertEqual(packet["usage"]["status"], "partial")
        self.assertEqual(packet["usage"]["review"]["tokens_since_checkpoint"], 0)
        fourth = usage.checkpoint(self.project, "run", "progress", "Regression now passes", 2)
        self.assertEqual(fourth["signal"], "none")

    def test_initial_known_binding_baseline_allows_evidenced_review(self):
        self.bind()
        self.write(response())
        self.collect()
        result = usage.checkpoint(self.project, "run", "no-progress", "No tests pass and output was rejected", 1)
        self.assertEqual(result["signal"], "review-needed")
        self.assertEqual(result["tokens_since_previous"], 25)

    def test_recovered_source_does_not_fabricate_post_checkpoint_growth(self):
        self.bind()
        self.write(response())
        self.collect()
        second_log = self.log.parent / "second.jsonl"
        usage.bind(self.project, "run", "second-worker", PARENT, NEXT, second_log)
        self.collect()
        usage.checkpoint(self.project, "run", "progress", "First worker has output; second source missing", 0)
        second_log.write_text(json.dumps(response(thread=PARENT, turn=NEXT)) + "\n")
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 50)
        self.assertEqual(self.summary()["review"]["tokens_since_checkpoint"], 0)
        unchanged = usage.checkpoint(self.project, "run", "no-progress", "Recovered history proves no new output", 0)
        self.assertEqual(unchanged["signal"], "insufficient-evidence")
        self.assertEqual(unchanged["tokens_since_previous"], 0)
        self.write(response("new-known-output"))
        self.collect()
        self.assertEqual(self.summary()["review"]["tokens_since_checkpoint"], 25)
        result = usage.checkpoint(self.project, "run", "no-progress", "No new output since previous checkpoint", 0)
        self.assertEqual(result["signal"], "review-needed")
        self.assertEqual(result["tokens_since_previous"], 25)

    def test_legacy_inconsistent_subset_difference_rebaselines(self):
        self.bind(adapter="legacy")
        self.write(cumulative(100, cached=0), cumulative(101, cached=80))
        self.collect()
        self.assertIsNone(self.summary()["totals"])
        self.write(cumulative(110, cached=85))
        self.collect()
        self.assertEqual(self.summary()["totals"]["total_tokens"], 9)
        self.assertTrue(any("inconsistent" in reason for reason in self.summary()["reasons"]))

    def test_discover_own_thread_ignores_inherited_session_identity(self):
        self.write({"type": "session_meta", "payload": {"id": PARENT}},
                   {"type": "turn_context", "payload": {"id": NEXT}}, response())
        result = usage.discover()
        self.assertTrue(result["available"])
        self.assertEqual(result["thread_id"], THREAD)
        self.assertEqual(result["turn_id"], TURN)
        self.assertEqual(result["session_path"], str(self.log.resolve()))
        self.assertFalse(usage.discover(PARENT)["available"])

    def test_discover_missing_environment_and_turn_metadata(self):
        self.assertFalse(usage.discover()["available"])
        with patch.dict(os.environ, {}, clear=True):
            self.assertIn("CODEX_THREAD_ID", usage.discover()["reason"])


if __name__ == "__main__":
    unittest.main()
