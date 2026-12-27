"""Decision table for native_evidence.decide, written after Cosmic Ray showed that the end-to-end tests
left its filtering rules unpinned (surviving mutants on step ordering, setup/cleanup exceptions and
verdict/diagnosis equality). Inputs are the objective analysis, flags and review item decide() receives.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import native_evidence as ne  # noqa: E402


def flag(code, step=None, blocking=True):
    return ne._flag(code, step=step, blocking=blocking)


def failure(category="ASSERTION_FAILED", step=2, assertion="A2.1"):
    return json.loads(json.dumps({"earliest_failure": {"category": category, "step": step, "assertion": assertion},
            "steps": [{"assertions": [{"id": "A1.1"}]}, {"assertions": [{"id": "A2.1"}]},
                      {"assertions": [{"id": "A3.1"}]}]}))


def item(verdict="FAIL", diagnosis="PRODUCT_DEFECT"):
    # Parsed like a real review file, so strings are not the interned literals of the code under test.
    return json.loads(json.dumps({"verdict": verdict, "diagnosis": {"classification": diagnosis} if diagnosis else None}))


class CompleteRunTests(unittest.TestCase):
    def test_pass_needs_review_pass(self):
        self.assertEqual(("PASS", "ASSERTION_VERIFIED", []), ne.decide("COMPLETE", {}, [], [], item("PASS", None)))

    def test_disagreeing_review_is_named(self):
        status, level, reasons = ne.decide("COMPLETE", {}, [], [], item("INCONCLUSIVE", None))
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY"), (status, level))
        self.assertEqual(["REVIEW_DISAGREES_WITH_RUNNER:INCONCLUSIVE"], reasons)

    def test_missing_review_is_named(self):
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY", ["REVIEW_MISSING"]), ne.decide("COMPLETE", {}, [], [], None))

    def test_review_blocking_flag_prevents_pass(self):
        status, _, reasons = ne.decide("COMPLETE", {}, [], [flag("REVIEW_ASSERTION_NOT_FAITHFUL", 1)], item("PASS", None))
        self.assertEqual("INCONCLUSIVE", status)
        self.assertEqual(["REVIEW_ASSERTION_NOT_FAITHFUL"], reasons)


class FailedRunTests(unittest.TestCase):
    def decide(self, flags=(), review=(), it=None, analysis=None):
        return ne.decide("FAILED", analysis or failure(), list(flags), list(review), it if it is not None else item())

    def test_verified_product_failure(self):
        self.assertEqual(("FAIL", "ASSERTION_VERIFIED", []), self.decide())

    def test_flag_after_failed_step_does_not_hide_contradiction(self):
        self.assertEqual("FAIL", self.decide([flag("EMPTY_STEP", 3)])[0])

    def test_flag_before_or_at_failed_step_blocks_fail(self):
        self.assertEqual("INCONCLUSIVE", self.decide([flag("EMPTY_STEP", 1)])[0])
        self.assertEqual("INCONCLUSIVE", self.decide([flag("EMPTY_STEP", 2)])[0])
        self.assertEqual("INCONCLUSIVE", self.decide([flag("SWALLOWED_ERROR")])[0])

    def test_setup_flag_only_matters_for_setup_failure(self):
        self.assertEqual("FAIL", self.decide([flag("SETUP_FAILED")])[0])

    def test_cleanup_flag_after_contradiction_keeps_fail(self):
        self.assertEqual("FAIL", self.decide([flag("CLEANUP_FAILED")])[0])

    def test_unexecuted_assertion_in_failing_step_is_expected(self):
        self.assertEqual("FAIL", self.decide([flag("ASSERTION_NOT_EXECUTED", 2)])[0])
        self.assertEqual("INCONCLUSIVE", self.decide([flag("ASSERTION_NOT_EXECUTED", 1)])[0])
        self.assertEqual("INCONCLUSIVE", self.decide([flag("EMPTY_STEP", 2), flag("ASSERTION_NOT_EXECUTED", 3)])[0])

    def test_review_flag_after_failed_step_does_not_block(self):
        self.assertEqual("FAIL", self.decide(review=[flag("REVIEW_STEP_NOT_FAITHFUL", 3)])[0])
        self.assertEqual("INCONCLUSIVE", self.decide(review=[flag("REVIEW_STEP_NOT_FAITHFUL", 2)])[0])
        self.assertEqual("INCONCLUSIVE", self.decide(review=[flag("REVIEW_STEP_NOT_FAITHFUL", 1)])[0])

    def test_fail_needs_fail_verdict_and_product_diagnosis(self):
        for verdict in ("INCONCLUSIVE", "ERROR", "BLOCKED", "PASS", "FAILED"):
            self.assertNotEqual("FAIL", self.decide(it=item(verdict))[0], verdict)
        for diagnosis in ("TEST_CASE_DEFECT", "UNKNOWN", "PRODUCT", "QUALITY"):
            self.assertEqual("INCONCLUSIVE", self.decide(it=item("FAIL", diagnosis))[0], diagnosis)

    def test_unbound_assertion_failure_is_never_fail(self):
        status, _, reasons = self.decide(analysis=failure(assertion="A9.9"))
        self.assertEqual(("INCONCLUSIVE", ["UNBOUND_ASSERTION_FAILED"]), (status, reasons))

    def test_reviewed_harness_and_environment_assertion_failures(self):
        self.assertEqual(("ERROR", "RUNNER_ONLY", ["HARNESS_DEFECT"]), self.decide(it=item("ERROR", "HARNESS_DEFECT")))
        self.assertEqual(("BLOCKED", "RUNNER_ONLY", ["ENVIRONMENT"]), self.decide(it=item("BLOCKED", "ENVIRONMENT")))
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY", ["TEST_CASE_DEFECT"]),
                         self.decide(it=item("FAIL", "TEST_CASE_DEFECT")))
        self.assertNotIn("TEST_CASE_DEFECT", self.decide(review=[flag("REVIEW_NOT_INDEPENDENT")],
                                                         it=item("FAIL", "TEST_CASE_DEFECT"))[2])
        orphan = failure(category="ACTION_ERROR", assertion=None)  # the control named by the case is not in the build
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY", ["TEST_CASE_DEFECT"]),
                         self.decide(analysis=orphan, it=item("INCONCLUSIVE", "TEST_CASE_DEFECT")))
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY", ["FAILURE_NOT_DIAGNOSED"]),
                         self.decide(it=item("INCONCLUSIVE", "UNKNOWN")))

    def test_stale_review_cannot_downgrade_to_error_or_blocked(self):
        for diagnosis in ("HARNESS_DEFECT", "ENVIRONMENT"):
            status = self.decide(review=[flag("REVIEW_STALE")], it=item("ERROR", diagnosis))[0]
            self.assertEqual("INCONCLUSIVE", status, diagnosis)

    def test_non_assertion_failures(self):
        action = failure(category="ACTION_ERROR", assertion=None)
        self.assertEqual(("BLOCKED", "RUNNER_ONLY", ["ACTION_ERROR"]),
                         self.decide(analysis=action, it=item("BLOCKED", "ENVIRONMENT")))
        self.assertEqual(("ERROR", "RUNNER_ONLY", ["ACTION_ERROR"]),
                         self.decide(analysis=action, it=item("ERROR", "HARNESS_DEFECT")))
        self.assertEqual(("ERROR", "RUNNER_ONLY", ["ACTION_ERROR"]),
                         self.decide(analysis=action, it=item("BLOCKED", "ENVIRONMENT"),
                                     review=[flag("REVIEW_NOT_INDEPENDENT")]))
        cleanup = failure(category="CLEANUP_FAILED", assertion=None)
        self.assertEqual(("ERROR", "RUNNER_ONLY", ["CLEANUP_FAILED"]),
                         self.decide(analysis=cleanup, it=item("BLOCKED", "ENVIRONMENT")))
        browser = failure(category="BROWSER_CLOSED", assertion=None)
        self.assertEqual(("BLOCKED", "RUNNER_ONLY", ["BROWSER_CLOSED"]),
                         self.decide(analysis=browser, it=item("BLOCKED", "ENVIRONMENT")))
        unknown = {"earliest_failure": None, "steps": []}
        self.assertEqual(("BLOCKED", "RUNNER_ONLY", ["UNCLASSIFIED_ERROR"]),
                         self.decide(analysis=unknown, it=item("BLOCKED", "ENVIRONMENT")))
        self.assertEqual(("ERROR", "RUNNER_ONLY", ["UNCLASSIFIED_ERROR"]), self.decide(analysis=unknown, it={}))


class OtherObjectiveTests(unittest.TestCase):
    def test_skipped_interrupted_incomplete(self):
        self.assertEqual("SKIPPED", ne.decide("SKIPPED", {}, [], [], item("PASS", None))[0])
        self.assertEqual("ABORTED", ne.decide("INTERRUPTED", {}, [], [], item("PASS", None))[0])
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY", ["EMPTY_STEP"]),
                         ne.decide("INCOMPLETE", {}, [flag("EMPTY_STEP", 1)], [], item("PASS", None)))


if __name__ == "__main__":
    unittest.main()
