"""Objective evidence rules pinned one by one, after mutation testing showed the end-to-end tests left them
unobserved (duplicated/skipped/out-of-order steps, top-level actions, unbound ids, phase of hook failures,
failure classification, binding validation and review coverage checks).

Inputs are JSON-parsed, as the reporter's output and review files are in production.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import native_evidence as ne  # noqa: E402
from test_assertion_evidence import CASE, steps  # noqa: E402


def parsed(value):
    return json.loads(json.dumps(value))


BINDING = parsed({"steps": [{"index": 1, "native_step": "1: Sign in", "assertions": ["A1.1"]},
                            {"index": 2, "native_step": "2: Add book", "assertions": ["A2.1"]}]})


def attempt(step_list, status="passed", errors=()):
    return parsed({"status": status, "errors": list(errors), "steps": step_list})


def analyze(step_list, status="passed", errors=(), binding=BINDING):
    return ne.analyze_attempt(attempt(step_list, status, errors), binding, parsed(CASE))


def codes(analysis, blocking=None):
    return [f["code"] for f in analysis["flags"] if blocking is None or f["blocking"] == blocking]


def step(seq, title, category, parent=None, error=None, source=None, annotations=()):
    return {"seq": seq, "parent_seq": parent, "title": title, "category": category, "annotations": list(annotations),
            "error": {"message": error} if error else None, "source": source}


def two_steps(first="1: Sign in", second="2: Add book", extra=()):
    return [step(1, first, "test.step"), step(2, "Click", "pw:api", 1),
            step(3, "[A1.1] catalog shown", "expect", 1, source="await expect(h, '[A1.1] x').toBeVisible();"),
            step(4, second, "test.step"), step(5, "Fill", "pw:api", 4),
            step(6, "[A2.1] listed", "expect", 4, source="await expect(r, '[A2.1] x').toHaveCount(1);"), *extra]


class StepMappingTests(unittest.TestCase):
    def test_clean_evidence_has_no_flags(self):
        result = analyze(steps())
        self.assertEqual([], codes(result))
        self.assertEqual([True, True], [r["executed"] for r in result["steps"]])
        self.assertEqual([False, False], [a["literal"] for r in result["steps"] for a in r["assertions"]])

    def test_duplicated_step(self):
        duplicated = two_steps(extra=[step(7, "2: Add book", "test.step"), step(8, "Fill", "pw:api", 7)])
        result = analyze(duplicated)
        self.assertIn("STEP_DUPLICATED", codes(result))
        self.assertFalse(result["steps"][1]["executed"])

    def test_skipped_step_is_not_executed_and_does_not_report_missing_assertions(self):
        result = analyze(steps(skip2=True))
        self.assertFalse(result["steps"][1]["executed"])
        self.assertIn("STEP_SKIPPED", codes(result))
        self.assertNotIn("ASSERTION_NOT_EXECUTED", codes(result))

    def test_missing_assertion_in_executed_step(self):
        result = analyze([s for s in two_steps() if s["seq"] != 6])
        self.assertIn({"code": "ASSERTION_NOT_EXECUTED", "blocking": True, "step": 2, "detail": "A2.1"}, result["flags"])
        self.assertFalse(result["steps"][1]["assertions"][0]["executed"])

    def test_order_mismatch(self):
        reordered = two_steps(first="2: Add book", second="1: Sign in")
        self.assertIn("STEP_ORDER_MISMATCH", codes(analyze(reordered)))
        self.assertNotIn("STEP_ORDER_MISMATCH", codes(analyze(two_steps())))

    def test_unmapped_native_step_and_top_level_action(self):
        result = analyze(two_steps(extra=[step(7, "3: Extra", "test.step"), step(8, "Click", "pw:api", 7),
                                          step(9, "Navigate", "pw:api")]))
        self.assertIn("UNMAPPED_NATIVE_STEP", codes(result, blocking=True))
        self.assertEqual(["UNMAPPED_ACTION"], codes(result, blocking=False))

    def test_assertion_in_the_wrong_step(self):
        moved = two_steps()
        moved[2]["parent_seq"] = 4  # A1.1 executed under step 2
        self.assertIn({"code": "ASSERTION_OUTSIDE_STEP", "blocking": True, "step": 1, "detail": "A1.1"},
                      analyze(moved)["flags"])

    def test_literal_and_unbound_assertions(self):
        extra = [step(7, "[A9.9] stray", "expect", 4, source="await expect(r, '[A9.9]').toBeVisible();"),
                 step(8, "toBe", "expect", 4, source="expect(true).toBe(true);")]
        result = analyze(two_steps(extra=extra))
        self.assertEqual(sorted(["LITERAL_ASSERTION_UNBOUND", "UNBOUND_ASSERTION_ID"]), sorted(codes(result, blocking=False)))
        tautology = analyze(steps(a2_source="expect(1).toBe(1);"))
        self.assertTrue(tautology["steps"][1]["assertions"][0]["literal"])
        self.assertIn("TAUTOLOGICAL_ASSERTION", codes(tautology))

    def test_hook_failure_phase(self):
        self.assertIn("SETUP_FAILED", codes(analyze(steps(setup_error=True), status="failed")))
        self.assertNotIn("CLEANUP_FAILED", codes(analyze(steps(setup_error=True), status="failed")))
        cleanup = codes(analyze(steps(cleanup_error=True), status="failed"))
        self.assertIn("CLEANUP_FAILED", cleanup)
        self.assertNotIn("SETUP_FAILED", cleanup)


class EarliestFailureTests(unittest.TestCase):
    def test_timed_out_attempt_is_analysed_as_failure(self):
        result = analyze(steps(a2_error="Timeout 5000ms exceeded."), status="timedOut")
        self.assertIsNotNone(result["earliest_failure"])
        self.assertNotIn("SWALLOWED_ERROR", codes(result))

    def test_failure_without_failing_step_uses_attempt_errors(self):
        failed = analyze(steps(), status="failed", errors=["worker crashed"])["earliest_failure"]
        self.assertEqual(("UNCLASSIFIED_ERROR", None, "worker crashed"),
                         (failed["category"], failed["step"], failed["message"]))
        timed = analyze(steps(), status="timedOut", errors=["Test timeout"])["earliest_failure"]
        self.assertEqual("TEST_TIMEOUT", timed["category"])

    def test_failure_categories(self):
        by_seq = {}
        fixture = parsed(step(2, "[A1.1] x", "expect", 1, error="expected 1"))
        by_seq = {1: parsed(step(1, 'Fixture "db"', "fixture")), 2: fixture}
        self.assertEqual("SETUP_FAILED", ne.classify_failure(fixture, {}, by_seq))
        thrown = parsed(step(1, "2: Add book", "test.step", error="Error: custom"))
        self.assertEqual("UNCLASSIFIED_ERROR", ne.classify_failure(thrown, {}, {1: thrown}))
        timeout_only = parsed(step(1, "Click", "pw:api", error="TimeoutError: page.click: Timeout 300ms exceeded."))
        self.assertEqual("ACTION_ERROR", ne.classify_failure(timeout_only, {}, {1: timeout_only}))
        failed = {"status": "failed"}
        self.assertEqual("UNCLASSIFIED_ERROR", ne.classify_failure(None, failed, {}))


class BindingValidationTests(unittest.TestCase):
    def check(self, binding_steps, case=CASE):
        return ne.validate_binding(parsed({"steps": binding_steps}), parsed(case))

    def test_rejections(self):
        good = BINDING["steps"]
        bad = {
            "missing step": good[:1],
            "reordered": [good[1], good[0]],
            "duplicate title": [good[0], dict(good[1], native_step="1: Sign in")],
            "blank title": [good[0], dict(good[1], native_step="  ")],
            "ids not a list": [good[0], dict(good[1], assertions="A2.1")],
            "malformed id": [good[0], dict(good[1], assertions=["X2.1"])],
            "id reused across steps": [good[0], dict(good[1], assertions=["A1.1"])],
            "id repeated in a step": [good[0], dict(good[1], assertions=["A2.1", "A2.1"])],
        }
        for name, value in bad.items():
            with self.assertRaises(ValueError, msg=name):
                self.check(value)
        self.assertEqual([], self.check(good))

    def test_shared_steps_and_missing_assertion_flags(self):
        case = parsed(CASE)
        case["steps"][0]["kind"] = "shared_steps"
        self.assertEqual(["SHARED_STEPS_UNRESOLVED"], [f["code"] for f in self.check(BINDING["steps"], case)])
        flags = self.check([BINDING["steps"][0], dict(BINDING["steps"][1], assertions=[])])
        self.assertEqual([{"code": "ASSERTION_MISSING_FOR_EXPECTED_RESULT", "blocking": True, "step": 2}], flags)


class ReviewCoverageTests(unittest.TestCase):
    DIGESTS = {"case_digest": "1" * 64, "automation_sha256": "2" * 64, "evidence_sha256": "3" * 64}

    def item(self, **changes):
        base = {**self.DIGESTS, "verdict": "PASS", "diagnosis": None, "interception": "NONE",
                "steps": {"1": {"verdict": "FAITHFUL"}, "2": {"verdict": "FAITHFUL"}},
                "assertions": {"A1.1": {"verdict": "FAITHFUL"}, "A2.1": {"verdict": "FAITHFUL"}}}
        base.update(changes)
        return parsed(base)

    def flags(self, item, interception=False, independent=True):
        reviewer = parsed({"identity": "r", "independent_of_author": independent})
        return ne.review_flags(item, reviewer, BINDING, self.DIGESTS, {}, interception)

    def test_covering_review_has_no_flags(self):
        flags, summary = self.flags(self.item())
        self.assertEqual(([], True, True), (flags, summary["present"], summary["independent"]))

    def test_missing_review(self):
        flags, summary = ne.review_flags(None, None, BINDING, self.DIGESTS, {}, False)
        self.assertEqual((["REVIEW_MISSING"], False), ([f["code"] for f in flags], summary["present"]))

    def test_each_stale_digest_is_detected(self):
        for key in self.DIGESTS:
            for value in ("0" * 64, "f" * 64):
                flags, _ = self.flags(self.item(**{key: value}))
                self.assertEqual([("REVIEW_STALE", key)], [(f["code"], f.get("detail")) for f in flags])

    def test_unreviewed_or_unfaithful_steps_and_assertions(self):
        flags, _ = self.flags(self.item(steps={"1": {"verdict": "FAITHFUL"}},
                                        assertions={"A1.1": {"verdict": "UNCERTAIN"}}))
        self.assertEqual([("REVIEW_ASSERTION_NOT_FAITHFUL", "A1.1:UNCERTAIN"), ("REVIEW_STEP_NOT_FAITHFUL", "UNREVIEWED"),
                          ("REVIEW_ASSERTION_NOT_FAITHFUL", "A2.1:UNREVIEWED")],
                         [(f["code"], f["detail"]) for f in flags])
        for verdict in ("NOT_FAITHFUL", "APPROVED", "faithful"):
            flags, _ = self.flags(self.item(steps={"1": {"verdict": verdict}, "2": {"verdict": "FAITHFUL"}}))
            self.assertEqual(["REVIEW_STEP_NOT_FAITHFUL"], [f["code"] for f in flags], verdict)

    def test_interception_needs_acceptance(self):
        for value in (None, "NONE", "REJECTED", "ACCEPTANCE_PENDING", "ACCEPTE"):
            flags, _ = self.flags(self.item(interception=value), interception=True)
            self.assertEqual(["INTERCEPTION_UNREVIEWED"], [f["code"] for f in flags], value)
        self.assertEqual([], self.flags(self.item(interception="ACCEPTED"), interception=True)[0])

    def test_invalid_diagnosis(self):
        for diagnosis in ("PRODUCT_DEFECT", {"classification": "BUG"}, {"classification": None}):
            flags, _ = self.flags(self.item(diagnosis=diagnosis))
            self.assertEqual(["REVIEW_DIAGNOSIS_INVALID"], [f["code"] for f in flags], diagnosis)


class ReviewFileTests(unittest.TestCase):
    def load(self, document):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            return ne.load_review(path)

    def test_review_file_contract(self):
        reviewer = {"identity": "r", "independent_of_author": True}
        item = {"test_case_id": 7, "test_point_id": 11, "iteration": None}
        items, loaded = self.load({"schema": "fte.review.v1", "reviewer": reviewer, "items": [item]})
        self.assertEqual(([(7, 11, None, None)], "r"), (list(items), loaded["identity"]))  # (case, point, iteration, variant row)
        for bad in ({"schema": "fte.review.v0", "reviewer": reviewer},
                    {"schema": "fte.review.v2", "reviewer": reviewer},
                    {"reviewer": reviewer},
                    {"schema": "fte.review.v1", "reviewer": {"independent_of_author": True}},
                    {"schema": "fte.review.v1", "reviewer": {"identity": "r"}},
                    {"schema": "fte.review.v1", "reviewer": {"identity": "r", "independent_of_author": "yes"}},
                    {"schema": "fte.review.v1", "reviewer": reviewer, "items": [item, item]}):
            with self.assertRaises(ValueError, msg=bad):
                self.load(bad)
        self.assertEqual(({}, None), ne.load_review(None))


class DecisionEdgeTests(unittest.TestCase):
    def test_non_assertion_failure_on_an_expect_step_never_becomes_fail(self):
        analysis = parsed({"earliest_failure": {"category": "BROWSER_CLOSED", "step": 2, "assertion": "A2.1"},
                           "steps": [{"assertions": [{"id": "A2.1"}]}]})
        item = parsed({"verdict": "FAIL", "diagnosis": {"classification": "PRODUCT_DEFECT"}})
        self.assertEqual("ERROR", ne.decide("FAILED", analysis, [], [], item)[0])

    def test_missing_assertion_flag_on_failing_step_blocks_fail(self):
        analysis = parsed({"earliest_failure": {"category": "ASSERTION_FAILED", "step": 2, "assertion": "A2.1"},
                           "steps": [{"assertions": [{"id": "A2.1"}]}]})
        item = parsed({"verdict": "FAIL", "diagnosis": {"classification": "PRODUCT_DEFECT"}})
        flags = [ne._flag("ASSERTION_MISSING_FOR_EXPECTED_RESULT", step=2)]
        self.assertEqual("INCONCLUSIVE", ne.decide("FAILED", analysis, flags, [], item)[0])
        undiagnosed = parsed({"verdict": "FAIL", "diagnosis": None})
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY", ["FAILURE_NOT_DIAGNOSED"]),
                         ne.decide("FAILED", analysis, [], [], undiagnosed))


if __name__ == "__main__":
    unittest.main()
