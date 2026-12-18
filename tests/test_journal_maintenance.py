"""Resumable execution journal (interruption points) and maintenance re-execution planning."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence  # noqa: E402
import journal  # noqa: E402
import maintenance  # noqa: E402

CASES = {"test_cases": [
    {"id": 1, "revision": 2, "steps": [{"index": 1, "action": "A", "expected": "E"}], "iterations": [],
     "point_assignments": [{"id": 10, "configuration_id": 1}, {"id": 11, "configuration_id": 2}]},
    {"id": 2, "revision": 1, "steps": [{"index": 1, "action": "B", "expected": "F"}],
     "iterations": [{"iteration": 1}, {"iteration": 2}], "point_assignments": [{"id": 20, "configuration_id": 1}]},
]}


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "journal.jsonl"
        journal.init(self.path, CASES, [(1, 10, None), (1, 11, None), (2, 20, 1), (2, 20, 2)], evidence.case_digest)
        self.key = "1:10:-"

    def action(self, key=None):
        return journal.status(self.path)["instances"][key or self.key]["next_action"]

    def rec(self, event, **data):
        return journal.record(self.path, self.key, event, root=self.root, **data)

    def test_scope_is_explicit(self):
        with self.assertRaises(ValueError):
            journal.init(self.root / "j2.jsonl", CASES, [(1, None, None)], evidence.case_digest)
        with self.assertRaises(ValueError):
            journal.init(self.root / "j3.jsonl", CASES, [(2, 20, None)], evidence.case_digest)
        with self.assertRaises(ValueError):
            journal.record(self.path, "1:99:-", "attempt-start")
        self.assertEqual(4, journal.status(self.path)["selected"])

    def test_interrupted_before_setup_restarts_safely(self):
        self.rec("attempt-start")
        self.assertEqual("SAFE_CASE_RESTART", self.action())

    def test_interrupted_after_setup_requires_reconciliation(self):
        self.rec("attempt-start")
        self.rec("setup-done")
        self.assertEqual("RECONCILE_BEFORE_RETRY", self.action())
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.rec("attempt-start")
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.rec("attempt-start", reconciled=True)  # a bare flag is no longer a reconciliation
        self.rec("reconcile", finding="NO_EFFECT_FOUND", observed="fixture reset confirmed by read-back")
        self.assertEqual("SAFE_CASE_RESTART", self.action())
        self.rec("attempt-start")
        self.assertEqual(2, journal.status(self.path)["instances"][self.key]["attempts"])

    def test_an_uncertain_effect_needs_reconciliation_even_after_the_attempt_ended(self):
        self.rec("attempt-start")
        self.rec("external-effect", description="POST /orders sent; response lost", certainty="UNCERTAIN")
        self.rec("attempt-end", outcome="ERROR")
        self.assertEqual("RECONCILE_BEFORE_RETRY", self.action())
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.rec("attempt-start")
        for bad in ({"finding": "MAYBE", "observed": "x"}, {"finding": "NO_EFFECT_FOUND", "observed": " "}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.rec("reconcile", **bad)
        self.rec("reconcile", finding="UNDETERMINED", observed="order list unavailable")
        self.assertEqual("MANUAL_RECONCILIATION_REQUIRED", self.action())
        with self.assertRaisesRegex(ValueError, "human"):
            self.rec("attempt-start")
        self.rec("reconcile", finding="EFFECT_FOUND_COMPENSATED", observed="orphan order 7 found and cancelled")
        self.assertEqual("DONE", self.action())
        self.rec("attempt-start")
        self.assertEqual(["ERROR"], journal.status(self.path)["instances"][self.key]["outcomes"])

    def test_an_adopted_effect_continues_the_attempt_and_is_never_retried(self):  # seen in an agentic run
        evidence_file = self.root / "http.log"
        evidence_file.write_text("x", encoding="utf-8")
        self.rec("attempt-start")
        self.rec("external-effect", description="POST /orders; no response", certainty="UNCERTAIN")
        self.rec("reconcile", finding="EFFECT_FOUND_ADOPTED", observed="exactly one new order, as requested")
        self.assertEqual("CONTINUE_ATTEMPT", self.action())
        with self.assertRaisesRegex(ValueError, "continue the open attempt"):
            self.rec("attempt-start")
        self.rec("attempt-end", outcome="PASS")
        self.assertEqual("DONE", self.action())
        self.rec("evidence", path=str(evidence_file))  # evidence may land after the end
        self.rec("cleanup", status="not_needed")
        with self.assertRaisesRegex(ValueError, "attempt-start first"):
            self.rec("setup-done")
        with self.assertRaisesRegex(ValueError, "one event per file"):
            self.rec("evidence", path=str(self.root))

    def test_a_confirmed_effect_of_a_completed_attempt_needs_no_reconciliation(self):
        self.rec("attempt-start")
        self.rec("external-effect", description="order created")
        self.rec("cleanup", status="ok")
        self.rec("attempt-end", outcome="PASS")
        self.assertEqual("DONE", self.action())
        with self.assertRaises(ValueError):
            self.rec("external-effect", description="x", certainty="PERHAPS")

    def test_interrupted_after_external_action_before_evidence(self):
        self.rec("attempt-start")
        self.rec("external-effect", description="loan created")
        self.assertEqual("RECONCILE_BEFORE_RETRY", self.action())

    def test_interrupted_during_cleanup(self):
        self.rec("attempt-start")
        self.rec("setup-done")
        self.rec("cleanup", status="failed", residual="loan remains")
        self.assertEqual("RECONCILE_BEFORE_RETRY", self.action())

    def test_interrupted_after_native_completion_reimports_instead_of_rerunning(self):
        evidence_file = self.root / "evidence.json"
        evidence_file.write_text("{}", encoding="utf-8")
        self.rec("attempt-start")
        self.rec("evidence", path=str(evidence_file))
        self.rec("native-complete")
        self.assertEqual("REIMPORT_EVIDENCE", self.action())
        with self.assertRaisesRegex(ValueError, "re-import"):
            self.rec("attempt-start")
        self.rec("result-materialized")
        self.rec("cleanup", status="ok")
        self.rec("attempt-end", outcome="INCONCLUSIVE")
        self.assertEqual("DONE", self.action())

    def test_evidence_outside_root_is_refused(self):
        self.rec("attempt-start")
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "x.txt"
            outside.write_text("x")
            with self.assertRaises(ValueError):
                self.rec("evidence", path=str(outside))

    def test_retries_keep_all_attempts_and_first_outcome(self):
        self.rec("attempt-start")
        self.rec("attempt-end", outcome="ERROR")
        self.rec("attempt-start")
        self.rec("attempt-end", outcome="PASS")
        state = journal.status(self.path)["instances"][self.key]
        self.assertEqual(["ERROR", "PASS"], state["outcomes"])
        self.assertEqual("ERROR", state["first_attempt_outcome"])
        self.assertTrue(state["mixed_outcomes"])

    def test_failed_cleanup_after_completion_is_visible(self):
        self.rec("attempt-start")
        self.rec("cleanup", status="failed")
        self.rec("attempt-end", outcome="ERROR")
        self.assertEqual("CLEANUP_FAILED_REVIEW_RESIDUAL_STATE", self.action())

    def test_case_revision_change_marks_stale(self):
        changed = copy.deepcopy(CASES)
        changed["test_cases"][0]["revision"] = 3
        state = journal.status(self.path, changed, evidence.case_digest)
        self.assertEqual("STALE_CASE_REVISION", state["instances"][self.key]["next_action"])
        self.assertEqual("EXECUTE", state["instances"]["2:20:1"]["next_action"])

    def test_edited_journal_is_detected(self):
        self.rec("attempt-start")
        self.rec("attempt-end", outcome="PASS")
        lines = self.path.read_text(encoding="utf-8").splitlines()
        lines[-1] = lines[-1].replace("PASS", "FAIL")
        lines.insert(1, lines[1])
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "chain broken"):
            journal.status(self.path)


def ftd(case_id, key, rev, expected="E", maintenance_meta=None, points=((10, 1),)):
    metadata = {"schema": "FTD_METADATA_V1", "status": "READY"}
    if maintenance_meta:
        metadata["maintenance"] = maintenance_meta
    return {"id": case_id, "revision": rev, "ftd": {"ftd_key": key}, "ftd_metadata": metadata,
            "steps": [{"index": 1, "action": "A", "expected": expected}],
            "point_assignments": [{"id": p, "configuration_id": c} for p, c in points]}


class MaintenanceTests(unittest.TestCase):
    def test_corrected_case_reexecutes_and_old_pass_is_historical(self):
        before = {"test_cases": [ftd(1, "canonical:TC-1", 2)]}
        after = {"test_cases": [ftd(1, "canonical:TC-1", 3, expected="E corrected",
                                    maintenance_meta={"change_kind": "TEST_CASE_CORRECTION"})]}
        results = {"results": [{"test_case_id": 1, "test_point_id": 10, "test_case_revision": 2, "status": "PASS"}]}
        plan = maintenance.plan(before, after, results)
        decision = plan["decisions"][0]
        self.assertEqual("REVISED_REEXECUTE", decision["decision"])
        self.assertIn("oracle", decision["changed_facets"])
        self.assertEqual("TEST_CASE_CORRECTION", decision["declared_change_kind"])
        self.assertEqual([{"test_case_id": 1, "test_point_id": 10}], plan["execute"])
        self.assertEqual("HISTORICAL_ONLY_NOT_INHERITED", plan["historical_results"][0]["use"])

    def test_unchanged_case_is_not_reexecuted_but_new_point_is(self):
        before = {"test_cases": [ftd(1, "canonical:TC-1", 2)]}
        self.assertEqual([], maintenance.plan(before, copy.deepcopy(before))["execute"])
        after = {"test_cases": [ftd(1, "canonical:TC-1", 2, points=((10, 1), (11, 2)))]}
        self.assertEqual([{"test_case_id": 1, "test_point_id": 11}], maintenance.plan(before, after)["execute"])

    def test_consolidation_and_retired_alias_do_not_duplicate_execution(self):
        before = {"test_cases": [ftd(1, "canonical:TC-1", 2), ftd(2, "canonical:TC-2", 1, points=((20, 1),))]}
        after = {"test_cases": [ftd(1, "canonical:TC-1", 3, maintenance_meta={"retired_aliases": ["canonical:TC-2"]}),
                                ftd(2, "canonical:TC-2", 2, points=((20, 1),))]}
        plan = maintenance.plan(before, after, {"results": [
            {"test_case_id": 2, "test_point_id": 20, "test_case_revision": 1, "status": "PASS"}]})
        by_id = {d["test_case_id"]: d for d in plan["decisions"]}
        self.assertEqual("RETIRED_ALIAS_DO_NOT_EXECUTE", by_id[2]["decision"])
        self.assertEqual("REVISED_REEXECUTE", by_id[1]["decision"])
        self.assertEqual([1], sorted({e["test_case_id"] for e in plan["execute"]}))
        self.assertEqual(2, plan["historical_results"][0]["test_case_id"])

    def test_duplicate_identity_needs_review(self):
        after = {"test_cases": [ftd(1, "canonical:TC-1", 1), ftd(5, "canonical:TC-1", 1)]}
        decisions = maintenance.plan({"test_cases": []}, after)["decisions"]
        self.assertEqual({"DUPLICATE_IDENTITY_REVIEW"}, {d["decision"] for d in decisions})


if __name__ == "__main__":
    unittest.main()
