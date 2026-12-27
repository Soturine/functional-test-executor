"""Assertion-level verification (fte.binding.v2). Synthetic evidence in the reporter's real shape.

These are runtime contract tests, not browser executions; real runs are in qualification/dogfood.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence  # noqa: E402
import native_evidence  # noqa: E402

SPEC = "add.spec.js"
SPEC_SHA = "a" * 64
CASE = {"id": 7, "revision": 3, "steps": [
    {"index": 1, "kind": "step", "action": "Sign in", "expected": "Catalog shown"},
    {"index": 2, "kind": "step", "action": "Add book", "expected": "Book listed after reload"}],
    "iterations": [], "point_assignments": [{"id": 11, "configuration_id": 1}, {"id": 12, "configuration_id": 2}]}


def steps(*, a2_source="await expect(row, '[A2.1] listed').toHaveCount(1);", a2_error=None, a2_parent="s2",
          skip2=False, empty2=False, swallowed=False, setup_error=False, cleanup_error=False):
    seq = iter(range(1, 100))
    ids = {}
    out = []

    def add(key, title, category, parent=None, error=None, source=None, annotations=None):
        ids[key] = next(seq)
        out.append({"seq": ids[key], "parent_seq": ids.get(parent), "title": title, "category": category,
                    "file": SPEC, "line": 1, "duration_ms": 1, "annotations": annotations or [],
                    "error": {"message": error} if error else None, "source": source})
    add("before", "Before Hooks", "hook", error="fixture failed" if setup_error else None)
    add("fx", 'Fixture "catalog"', "fixture", "before", error="ENOENT fixture" if setup_error else None)
    if setup_error:
        return out
    add("s1", "1: Sign in", "test.step")
    add("a1", "Click", "pw:api", "s1")
    add("e1", "[A1.1] catalog shown", "expect", "s1", source="await expect(heading, '[A1.1] catalog shown').toBeVisible();")
    add("s2", "2: Add book", "test.step", annotations=["skip"] if skip2 else [], error=a2_error)
    if not empty2 and not skip2:
        add("a2", "Fill", "pw:api", "s2", error="TimeoutError: page.click: Timeout 300ms exceeded." if swallowed else None)
        add("e2", "[A2.1] listed", "expect", a2_parent if a2_parent != "top" else None, error=a2_error, source=a2_source)
    add("after", "After Hooks", "hook", error="cleanup verification failed" if cleanup_error else None)
    add("fx2", 'Fixture "catalog"', "fixture", "after", error="cleanup verification failed" if cleanup_error else None)
    return out


class AssertionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.case = copy.deepcopy(CASE)
        self.attempts = [{"retry": 0, "status": "passed", "duration_ms": 5, "errors": [],
                          "annotations": [{"type": "fte:build", "description": "build-1"}], "steps": steps()}]
        self.signals = []
        self.binding = {"test_case_id": 7, "test_point_id": 11, "iteration": None, "file": SPEC, "title": "TC-7",
                        "project": "standard", "automation_sha256": SPEC_SHA,
                        "steps": [{"index": 1, "native_step": "1: Sign in", "assertions": ["A1.1"]},
                                  {"index": 2, "native_step": "2: Add book", "assertions": ["A2.1"]}]}
        self.mapping_extra = {"configurations": {"1": "standard", "2": "compact"},
                              "environment": {"base_url_origin": "http://127.0.0.1:4310", "build": "build-1"}}
        self.review_item = {"verdict": "PASS", "diagnosis": None, "interception": "NONE",
                            "steps": {"1": {"verdict": "FAITHFUL"}, "2": {"verdict": "FAITHFUL"}},
                            "assertions": {"A1.1": {"verdict": "FAITHFUL"}, "A2.1": {"verdict": "FAITHFUL"}}}
        self.independent = True
        self.review = True
        self.projects = [{"name": "standard", "base_url_origin": "http://127.0.0.1:4310"},
                         {"name": "compact", "base_url_origin": "http://127.0.0.1:4310"}]
        self.extra = []  # (binding, attempts, review_item) for additional native tests
        self.dependencies = {SPEC: {"fingerprint": "f" * 64, "complete": True},
                             "other.spec.js": {"fingerprint": "o" * 64, "complete": True}}

    def write(self):
        entries = [(self.binding, self.attempts, self.review_item)] + list(self.extra)
        for binding, _, _ in entries:
            binding.setdefault("case_digest", None)
            if not binding.get("keep_digest"):
                binding["case_digest"] = evidence.case_digest(self.case)
        cases = self.root / "cases.json"
        cases.write_text(json.dumps({"test_cases": [self.case]}), encoding="utf-8")
        bindings = [{k: v for k, v in b.items() if k != "keep_digest"} for b, _, _ in entries]
        mapping = {"schema": "fte.binding.v2", "bindings": bindings, **self.mapping_extra}
        (self.root / "mapping.json").write_text(json.dumps(mapping), encoding="utf-8")
        doc = {"schema": "fte.native-evidence.v1", "reporter_version": "0.2.0-dev", "playwright_version": "1.64.0",
               "run_nonce": "n", "started_at": "t", "projects": self.projects,
               "sources": {SPEC: SPEC_SHA}, "source_signals": {SPEC: self.signals}, "global_errors": [],
               "dependencies": self.dependencies,
               "tests": [{"file": SPEC, "title": b["title"], "project": b["project"], "attempts": a}
                         for b, a, _ in entries]}
        ev = self.root / "evidence.json"
        ev.write_text(json.dumps(doc), encoding="utf-8")
        review_path = None
        if self.review:
            items = [dict(r, test_case_id=7, test_point_id=b["test_point_id"], iteration=b.get("iteration"),
                          case_digest=evidence.case_digest(self.case), automation_sha256=SPEC_SHA,
                          evidence_sha256=hashlib.sha256(ev.read_bytes()).hexdigest())
                     for b, _, r in entries if r is not None]
            review_path = self.root / "review.json"
            review_path.write_text(json.dumps({"schema": "fte.review.v1", "reviewer": {
                "kind": "agent", "identity": "reviewer", "independent_of_author": self.independent},
                "items": items}), encoding="utf-8")
        return cases, review_path

    def run_import(self):
        cases, review = self.write()
        return evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                          evidence_path=self.root / "evidence.json", review_path=review)

    def status(self):
        row = self.run_import()["results"][0]
        return row["status"], row

    def codes(self, row):
        return {f["code"] for it in row["verification"]["iterations"] for f in it["flags"]} | \
               set(row["verification"]["iterations"][0]["reasons"])

    # --- PASS path and the publication block -------------------------------------------------
    def test_complete_evidence_with_independent_review_is_verified_pass(self):
        status, row = self.status()
        self.assertEqual("PASS", status)
        self.assertEqual("ASSERTION_VERIFIED", row["verification"]["level"])

    def test_verified_pass_is_still_not_publishable(self):
        document = self.run_import()
        with self.assertRaisesRegex(ValueError, "normative publication is disabled"):
            evidence.verify_for_publication(self.root / "cases.json", document, self.root)

    def test_runner_pass_without_review_is_inconclusive(self):
        self.review = False
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("REVIEW_MISSING", self.codes(row))

    def test_non_independent_or_stale_review_cannot_verify(self):
        self.independent = False
        self.assertEqual("INCONCLUSIVE", self.status()[0])
        self.independent = True
        cases, review = self.write()
        data = json.loads(review.read_text())
        data["items"][0]["evidence_sha256"] = "0" * 64
        review.write_text(json.dumps(data))
        row = evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                         evidence_path=self.root / "evidence.json", review_path=review)["results"][0]
        self.assertEqual("INCONCLUSIVE", row["status"])

    def test_review_rejecting_an_assertion_blocks_pass(self):
        self.review_item["assertions"]["A2.1"] = {"verdict": "NOT_FAITHFUL", "rationale": "navigation only"}
        self.assertEqual("INCONCLUSIVE", self.status()[0])

    # --- objective false-positive controls ---------------------------------------------------
    def test_objective_false_positive_controls_never_pass(self):
        variants = {
            "TAUTOLOGICAL_ASSERTION": dict(a2_source="expect(true, '[A2.1] listed').toBe(true);"),
            "EMPTY_STEP": dict(empty2=True),
            "STEP_SKIPPED": dict(skip2=True),
            "SWALLOWED_ERROR": dict(swallowed=True),
            "ASSERTION_OUTSIDE_STEP": dict(a2_parent="s1"),
        }
        for code, options in variants.items():
            with self.subTest(code=code):
                self.attempts[0]["steps"] = steps(**options)
                status, row = self.status()
                self.assertEqual("INCONCLUSIVE", status)
                self.assertIn(code, self.codes(row))

    def test_same_argument_tautology_is_detected(self):
        self.assertTrue(native_evidence.is_literal_assertion("expect(count, '[A1]').toBe(1)") is False)
        self.assertTrue(native_evidence.is_literal_assertion("expect(count).toBe(count)"))
        self.assertTrue(native_evidence.is_literal_assertion("expect.soft('x').toBe('x')"))

    def test_missing_assertion_for_expected_result(self):
        self.binding["steps"][1]["assertions"] = []
        self.review_item["assertions"].pop("A2.1")
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("ASSERTION_MISSING_FOR_EXPECTED_RESULT", self.codes(row))

    def test_unreviewed_network_interception_blocks_pass(self):
        self.signals = [{"kind": "NETWORK_INTERCEPTION", "line": 4}]
        self.assertEqual("INCONCLUSIVE", self.status()[0])
        self.review_item["interception"] = "ACCEPTED"
        self.assertEqual("PASS", self.status()[0])

    def test_destinations_in_source_must_be_declared(self):
        self.signals = [{"kind": "ABSOLUTE_DESTINATION", "line": 3, "origin": "http://127.0.0.1:4310"}]
        self.assertEqual("PASS", self.status()[0])  # the declared base URL origin
        self.signals.append({"kind": "ABSOLUTE_DESTINATION", "line": 5, "origin": "https://partner.example"})
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("UNDECLARED_DESTINATION", self.codes(row))
        self.mapping_extra["environment"]["allowed_origins"] = ["https://partner.example"]
        self.assertEqual("PASS", self.status()[0])
        self.signals.append({"kind": "URL_CREDENTIALS", "line": 5})
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("URL_CREDENTIALS_IN_SOURCE", self.codes(row))
        self.mapping_extra["environment"]["allowed_origins"] = "https://partner.example"
        with self.assertRaisesRegex(ValueError, "allowed_origins"):
            self.status()

    def test_wrong_build_or_target_blocks_pass(self):
        self.mapping_extra["environment"]["build"] = "other-build"
        self.assertEqual("INCONCLUSIVE", self.status()[0])
        self.mapping_extra["environment"] = {"base_url_origin": "http://127.0.0.1:9999"}
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("WRONG_TARGET", self.codes(row))

    def test_stale_automation_blocks_pass(self):
        self.binding["automation_sha256"] = "b" * 64
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("STALE_AUTOMATION", self.codes(row))

    def test_flaky_retry_success_is_not_pass(self):
        failed = {"retry": 0, "status": "failed", "duration_ms": 5, "errors": ["x"], "annotations": [],
                  "steps": steps(a2_error="expect failed")}
        self.attempts.insert(0, failed)
        self.attempts[1]["retry"] = 1
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertEqual(["failed", "passed"], row["attempt_statuses"])
        self.assertIn("FLAKY_RETRY_PASS", self.codes(row))

    # --- attestation: an earlier independent review of the same automation and case revision ----
    def prior_run(self, **review_changes):
        """A reviewed earlier run moved to prior/, then a fresh run without its own review."""
        self.review_item.update(review_changes)
        self.write()
        prior = self.root / "prior"
        prior.mkdir(exist_ok=True)
        for name in ("evidence.json", "review.json"):
            (self.root / name).replace(prior / name)
        self.attempts[0]["duration_ms"] = 9  # a different run: different evidence bytes
        self.review = False
        return prior / "review.json"

    def replay(self, attestation):
        cases, _ = self.write()
        return evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                          evidence_path=self.root / "evidence.json",
                                          attestation_paths=[attestation])

    def test_attested_clean_replay_is_verified_without_a_new_review(self):
        document = self.replay(self.prior_run())
        row = document["results"][0]
        self.assertEqual(("PASS", "ASSERTION_VERIFIED"), (row["status"], row["verification"]["level"]))
        self.assertEqual("ATTESTED_AUTOMATION", row["verification"]["iterations"][0]["review"]["basis"])
        self.assertEqual("prior/review.json", document["native_receipt"]["attestations"][0]["review"])
        self.assertIn((7, 11), {k[:2] for k in evidence.verified_instances(self.root / "cases.json", document, self.root)})

    def test_attestation_never_supplies_a_verdict_for_a_failure(self):
        attestation = self.prior_run()
        self.failing()
        row = self.replay(attestation)["results"][0]
        self.assertEqual("INCONCLUSIVE", row["status"])
        self.assertIn("FAILURE_NOT_DIAGNOSED", self.codes(row))

    def test_attestation_needs_the_same_automation_and_case_revision(self):
        attestation = self.prior_run()
        self.case["steps"][1]["expected"] = "Book listed once after reload"
        self.assertEqual("INCONCLUSIVE", self.replay(attestation)["results"][0]["status"])
        self.case = copy.deepcopy(CASE)
        self.binding["steps"][1]["assertions"] = ["A2.1", "A2.2"]  # an assertion nobody attested
        row = self.replay(attestation)["results"][0]
        self.assertEqual("INCONCLUSIVE", row["status"])

    def test_attestation_must_be_independent_bound_and_not_refused(self):
        self.independent = False
        self.assertEqual("INCONCLUSIVE", self.replay(self.prior_run())["results"][0]["status"])
        self.independent, self.review = True, True
        self.assertEqual("INCONCLUSIVE", self.replay(self.prior_run(attest_automation=False))["results"][0]["status"])
        self.review = True
        attestation = self.prior_run(attest_automation=True)
        (attestation.parent / "evidence.json").write_text("{}", encoding="utf-8")  # review no longer bound to its run
        self.assertEqual("INCONCLUSIVE", self.replay(attestation)["results"][0]["status"])

    def test_attestation_follows_the_dependency_closure(self):
        attestation = self.prior_run()
        self.dependencies["other.spec.js"]["fingerprint"] = "p" * 64  # an unrelated spec's helper changed
        self.assertEqual("PASS", self.replay(attestation)["results"][0]["status"])
        self.dependencies[SPEC]["fingerprint"] = "g" * 64  # a helper or config this spec loads changed
        row = self.replay(attestation)["results"][0]
        self.assertEqual("INCONCLUSIVE", row["status"])
        self.assertIn("ATTESTATION_REFUSED", self.codes(row))
        self.dependencies[SPEC] = {"fingerprint": "f" * 64, "complete": False}  # dynamic or unresolved import
        self.assertEqual("INCONCLUSIVE", self.replay(attestation)["results"][0]["status"])
        del self.dependencies[SPEC]  # evidence from a reporter without closures
        self.assertEqual("INCONCLUSIVE", self.replay(attestation)["results"][0]["status"])

    def test_objective_flags_still_block_an_attested_replay(self):
        attestation = self.prior_run()
        self.mapping_extra["environment"]["build"] = "build-2"  # the run reports build-1
        self.assertIn("WRONG_BUILD", self.codes(self.replay(attestation)["results"][0]))

    # --- FAIL, ERROR and BLOCKED --------------------------------------------------------------
    def failing(self):
        self.attempts[0].update(status="failed", steps=steps(a2_error="Error: expect(locator).toHaveCount(expected) failed\nExpected: 1\nReceived: 0"))

    def test_faithful_assertion_failure_with_product_diagnosis_is_fail(self):
        self.failing()
        self.review_item.update(verdict="FAIL", diagnosis={"classification": "PRODUCT_DEFECT"})
        status, row = self.status()
        self.assertEqual("FAIL", status)
        self.assertEqual(2, row["failed_step"])
        self.assertEqual("Book listed after reload", row["expected"])
        self.assertIn("Received: 0", row["actual"])

    def test_assertion_failure_without_diagnosis_is_inconclusive(self):
        self.failing()
        self.review = False
        self.assertEqual("INCONCLUSIVE", self.status()[0])

    def test_harness_diagnosis_is_error_not_fail(self):
        self.failing()
        self.review_item.update(verdict="ERROR", diagnosis={"classification": "HARNESS_DEFECT"})
        self.assertEqual("ERROR", self.status()[0])

    def test_setup_failure_is_error_or_blocked_never_pass(self):
        self.attempts[0].update(status="failed", steps=steps(setup_error=True))
        self.review = False
        status, row = self.status()
        self.assertEqual("ERROR", status)
        self.assertEqual("SETUP_FAILED", row["verification"]["iterations"][0]["earliest_failure"]["category"])
        self.review = True
        self.review_item.update(verdict="BLOCKED", diagnosis={"classification": "ENVIRONMENT"})
        self.assertEqual("BLOCKED", self.status()[0])

    def test_cleanup_failure_is_reported_as_error(self):
        self.attempts[0].update(status="failed", steps=steps(cleanup_error=True))
        status, row = self.status()
        self.assertEqual("ERROR", status)
        self.assertEqual("CLEANUP_FAILED", row["verification"]["iterations"][0]["earliest_failure"]["category"])
        self.assertTrue(all(a["passed"] for s in row["steps"] for a in s["assertions"]))
        # Regression (dogfood S12): an ENVIRONMENT diagnosis must not turn a cleanup failure into BLOCKED.
        self.review_item.update(verdict="ERROR", diagnosis={"classification": "ENVIRONMENT"})
        self.assertEqual("ERROR", self.status()[0])

    def test_failure_classification_uses_native_facts(self):
        by_seq = {}
        attempt = {"status": "failed"}
        cases = [({"category": "pw:api", "error": {"message": "page.goto: net::ERR_CONNECTION_REFUSED"}}, "NETWORK_ERROR"),
                 ({"category": "pw:api", "error": {"message": "Target page, context or browser has been closed"}}, "BROWSER_CLOSED"),
                 ({"category": "pw:api", "error": {"message": "Timeout 3000ms exceeded.\n- waiting for getByRole('button')"}}, "LOCATOR_TIMEOUT"),
                 ({"category": "expect", "error": {"message": "Received: <element(s) not found>"}}, "ASSERTION_TARGET_NOT_FOUND"),
                 ({"category": "expect", "error": {"message": "Expected: 1\nReceived: 0\n- waiting for getByRole('x')"}}, "ASSERTION_FAILED")]
        for step, expected in cases:
            self.assertEqual(expected, native_evidence.classify_failure(dict(step, seq=1, parent_seq=None), attempt, by_seq))
        self.assertEqual("TEST_TIMEOUT", native_evidence.classify_failure(None, {"status": "timedOut"}, by_seq))

    def test_interrupted_and_skipped(self):
        self.attempts[0]["status"] = "interrupted"
        self.assertEqual("ABORTED", self.status()[0])
        self.attempts[0]["status"] = "skipped"
        self.assertEqual("SKIPPED", self.status()[0])

    # --- identity ----------------------------------------------------------------------------
    def test_wrong_configuration_and_stale_case_are_rejected(self):
        self.binding["test_point_id"] = 12  # compact point bound to the standard project
        with self.assertRaisesRegex(ValueError, "not mapped to native project"):
            self.run_import()
        self.binding["test_point_id"] = 11
        cases, review = self.write()
        self.case["revision"] = 4
        cases.write_text(json.dumps({"test_cases": [self.case]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "stale case binding"):
            evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                       evidence_path=self.root / "evidence.json", review_path=review)

    def test_native_json_report_must_agree_with_evidence(self):
        cases, review = self.write()
        report = self.root / "report.json"
        report.write_text(json.dumps({"stats": {}, "suites": [{"specs": [{"file": SPEC, "title": "TC-7", "tests": [
            {"projectName": "standard", "results": [{"status": "failed"}]}]}]}]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "disagrees"):
            evidence.import_playwright(cases, self.root / "mapping.json", report, self.root,
                                       evidence_path=self.root / "evidence.json", review_path=review)

    def test_tampered_result_and_evidence_are_rejected(self):
        self.failing()
        self.review = False
        document = self.run_import()
        evidence.verify_for_publication(self.root / "cases.json", document, self.root)
        forged = copy.deepcopy(document)
        forged["results"][0]["status"] = "FAIL"
        with self.assertRaises(ValueError):
            evidence.verify_for_publication(self.root / "cases.json", forged, self.root)
        (self.root / "evidence.json").write_text((self.root / "evidence.json").read_text() + " ", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Native evidence changed"):
            evidence.verify_for_publication(self.root / "cases.json", document, self.root)

    def test_iterations_must_all_be_present(self):
        self.case["iterations"] = [{"iteration": 1, "values": {"x": "1"}}, {"iteration": 2, "values": {"x": "2"}}]
        self.binding["iteration"] = 1
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("INCOMPLETE_ITERATIONS:2", row["verification"]["aggregate_reasons"])
        self.binding["iteration"] = None
        with self.assertRaisesRegex(ValueError, "iteration"):
            self.run_import()

    def test_one_failing_iteration_fails_the_point(self):
        rows = [{"iteration": 1, "status": "PASS"}, {"iteration": 2, "status": "FAIL"}]
        case = {"iterations": [{"iteration": 1}, {"iteration": 2}]}
        self.assertEqual(("FAIL", []), native_evidence.aggregate(case, rows))
        self.assertEqual(("ERROR", []), native_evidence.aggregate(case, [{"iteration": 1, "status": "PASS"},
                                                                         {"iteration": 2, "status": "ERROR"}]))

    # --- identity and integrity edges found by mutation testing ---------------------------------
    def second(self, iteration, attempts=None, review=True, title="TC-7 #2"):
        binding = copy.deepcopy(self.binding)
        binding.update(title=title, iteration=iteration)
        self.extra.append((binding, attempts or copy.deepcopy(self.attempts),
                           copy.deepcopy(self.review_item) if review else None))
        return binding

    def test_automation_edited_after_the_run_is_detected(self):
        global SPEC_SHA
        original = SPEC_SHA
        self.addCleanup(lambda: globals().__setitem__("SPEC_SHA", original))
        source = self.root / "automation" / SPEC
        source.parent.mkdir()
        source.write_text("test('TC-7', async () => {});", encoding="utf-8")
        SPEC_SHA = hashlib.sha256(source.read_bytes()).hexdigest()
        self.binding["automation_sha256"] = SPEC_SHA
        cases, review = self.write()

        def run():
            return evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                              evidence_path=self.root / "evidence.json", review_path=review,
                                              automation_root=self.root / "automation")["results"][0]
        self.assertEqual("PASS", run()["status"])
        source.write_text("test('TC-7', async () => { /* weakened */ });", encoding="utf-8")
        row = run()
        self.assertEqual("INCONCLUSIVE", row["status"])
        self.assertIn("AUTOMATION_CHANGED_AFTER_RUN", self.codes(row))

    def test_stale_automation_digest_in_either_direction(self):
        for value in ("0" * 64, "f" * 64):
            self.binding["automation_sha256"] = value
            status, row = self.status()
            self.assertEqual("INCONCLUSIVE", status, value)
            self.assertIn("STALE_AUTOMATION", self.codes(row))

    def test_target_and_build_are_compared_exactly(self):
        self.projects = [{"name": "compact", "base_url_origin": "http://127.0.0.1:9"},
                         {"name": "standard", "base_url_origin": "http://127.0.0.1:4310"}]
        self.attempts[0]["annotations"] += [{"type": "a-note", "description": "zzz"},
                                            {"type": "zz-note", "description": "aaa"}]
        self.signals = [{"kind": "A_SIGNAL"}, {"kind": "ZZ_SIGNAL"}]
        self.assertEqual("PASS", self.status()[0])
        for origin in ("http://127.0.0.1:1", "http://127.0.0.1:9"):
            self.mapping_extra["environment"]["base_url_origin"] = origin
            status, row = self.status()
            self.assertIn("WRONG_TARGET", self.codes(row), origin)
        self.mapping_extra["environment"]["base_url_origin"] = "http://127.0.0.1:4310"
        for build in ("build-0", "build-9"):
            self.mapping_extra["environment"]["build"] = build
            self.assertIn("WRONG_BUILD", self.codes(self.status()[1]), build)

    def test_retry_after_timeout_and_final_timeout(self):
        self.attempts = [dict(self.attempts[0], status="timedOut", retry=0), dict(self.attempts[0], retry=1)]
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("FLAKY_RETRY_PASS", self.codes(row))
        self.attempts = [dict(self.attempts[0], status="timedOut", duration_ms=0)]
        status, row = self.status()
        self.assertNotIn(status, ("PASS", "SKIPPED"))
        self.assertEqual(0, row["duration_ms"])

    def test_evidence_schema_and_native_test_identity(self):
        cases, review = self.write()
        bad = json.loads((self.root / "evidence.json").read_text(encoding="utf-8"))
        bad["schema"] = "fte.native-evidence.v0"
        (self.root / "evidence.json").write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "evidence"):
            evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                       evidence_path=self.root / "evidence.json", review_path=review)
        cases, review = self.write()
        mapping = json.loads((self.root / "mapping.json").read_text(encoding="utf-8"))
        mapping["bindings"][0]["title"] = "TC-7 renamed"  # no such native test
        (self.root / "mapping.json").write_text(json.dumps(mapping), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "native test"):
            evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                       evidence_path=self.root / "evidence.json", review_path=review)
        self.second(None, title="TC-7")  # two native tests with the same identity
        with self.assertRaises(ValueError):
            self.run_import()

    def test_point_order_configuration_and_digest_direction(self):
        self.case["point_assignments"] = list(reversed(self.case["point_assignments"]))
        self.assertEqual("PASS", self.status()[0])
        self.binding["project"] = "compact"  # point 11 is configuration 1 = standard
        with self.assertRaisesRegex(ValueError, "not mapped to native project"):
            self.run_import()
        self.binding["project"] = "standard"
        for digest in ("0" * 64, "f" * 64):
            self.binding.update(case_digest=digest, keep_digest=True)
            with self.assertRaisesRegex(ValueError, "stale case binding", msg=digest):
                self.run_import()

    def test_iteration_identity(self):
        self.binding["iteration"] = 1  # the case declares no iterations
        with self.assertRaisesRegex(ValueError, "iteration"):
            self.run_import()
        self.case["iterations"] = [{"iteration": 1}, {"iteration": 2}]
        self.second(1)
        with self.assertRaises(ValueError):
            self.run_import()

    def test_report_disagreement_in_either_direction(self):
        self.failing()
        self.review_item.update(verdict="FAIL", diagnosis={"classification": "PRODUCT_DEFECT"})
        cases, review = self.write()
        report = self.root / "report.json"
        report.write_text(json.dumps({"stats": {}, "suites": [{"specs": [], "suites": [{"specs": [{"file": SPEC, "title": "TC-7",
            "tests": [{"projectName": "standard", "results": [{"status": "passed"}]}]}]}]}]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "disagrees"):
            evidence.import_playwright(cases, self.root / "mapping.json", report, self.root,
                                       evidence_path=self.root / "evidence.json", review_path=review)
        report.write_text(json.dumps({"stats": {}, "suites": [{"specs": [], "suites": [{"specs": [{"file": SPEC, "title": "TC-7",
            "tests": [{"projectName": "standard", "results": [{"status": "failed"}]}]}]}]}]}), encoding="utf-8")
        self.assertEqual("FAIL", evidence.import_playwright(cases, self.root / "mapping.json", report, self.root,
                                                            evidence_path=self.root / "evidence.json",
                                                            review_path=review)["results"][0]["status"])

    def test_iterations_aggregate_with_the_deciding_row_first(self):
        self.case["iterations"] = [{"iteration": 1}, {"iteration": 2}]
        self.binding["iteration"] = 1
        self.second(2)
        status, row = self.status()
        self.assertEqual(("PASS", "ASSERTION_VERIFIED"), (status, row["verification"]["level"]))
        self.assertEqual([1, 2], [it["iteration"] for it in row["verification"]["iterations"]])
        self.extra = []
        failing_attempts = [{"retry": 0, "status": "failed", "duration_ms": 5, "errors": [],
                             "annotations": [{"type": "fte:build", "description": "build-1"}],
                             "steps": steps(a2_error="Error: expect(locator).toHaveCount(expected) failed")}]
        failing_review = dict(copy.deepcopy(self.review_item), verdict="FAIL",
                              diagnosis={"classification": "PRODUCT_DEFECT", "failed_step": 2,
                                         "expected": "Book listed after reload", "actual": "0 rows"})
        self.second(2, attempts=failing_attempts)
        self.extra[0] = (self.extra[0][0], failing_attempts, failing_review)
        status, row = self.status()
        self.assertEqual(("FAIL", 2), (status, row.get("failed_step")))
        self.assertEqual("ASSERTION_VERIFIED", row["verification"]["level"])
        self.extra[0] = (self.extra[0][0], failing_attempts, None)
        status, row = self.status()
        self.assertEqual(("INCONCLUSIVE", "RUNNER_ONLY"), (status, row["verification"]["level"]))

    def test_aggregate_missing_iteration_in_any_position(self):
        case = {"iterations": [{"iteration": 1}, {"iteration": 2}]}
        for present in ([{"iteration": 1, "status": "PASS"}], [{"iteration": 2, "status": "PASS"}]):
            status, reasons = native_evidence.aggregate(case, present)
            self.assertEqual("INCONCLUSIVE", status, present)

    # --- gaps left by the final mutation run (8c5c002) -----------------------------------------
    def rewrite_evidence(self, change):
        cases, review = self.write()
        doc = json.loads((self.root / "evidence.json").read_text(encoding="utf-8"))
        change(doc)
        (self.root / "evidence.json").write_text(json.dumps(doc), encoding="utf-8")
        if review is not None:  # keep the review bound to the rewritten evidence
            data = json.loads(review.read_text(encoding="utf-8"))
            for item in data["items"]:
                item["evidence_sha256"] = hashlib.sha256((self.root / "evidence.json").read_bytes()).hexdigest()
            review.write_text(json.dumps(data), encoding="utf-8")
        return lambda: evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                                  evidence_path=self.root / "evidence.json", review_path=review)

    def test_a_later_evidence_schema_is_refused(self):
        run = self.rewrite_evidence(lambda doc: doc.update(schema="fte.native-evidence.v2"))
        with self.assertRaisesRegex(ValueError, "evidence"):
            run()

    def test_duplicate_native_test_in_the_evidence_is_ambiguous(self):
        run = self.rewrite_evidence(lambda doc: doc["tests"].append(copy.deepcopy(doc["tests"][0])))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            run()

    def test_duplicate_iteration_binding_is_refused(self):
        self.case["iterations"] = [{"iteration": 1}, {"iteration": 2}]
        self.binding["iteration"] = 1
        self.second(1, review=False)
        with self.assertRaisesRegex(ValueError, "duplicate iteration"):
            self.run_import()

    def test_duration_sums_every_attempt(self):
        self.attempts = [dict(self.attempts[0], status="failed", retry=0, duration_ms=7), dict(self.attempts[0], retry=1)]
        self.assertEqual(12, self.status()[1]["duration_ms"])

    def test_automation_deleted_after_the_run_is_detected(self):
        cases, review = self.write()
        (self.root / "automation").mkdir()
        row = evidence.import_playwright(cases, self.root / "mapping.json", None, self.root,
                                         evidence_path=self.root / "evidence.json", review_path=review,
                                         automation_root=self.root / "automation")["results"][0]
        self.assertIn("AUTOMATION_CHANGED_AFTER_RUN", self.codes(row))

    def test_iterations_are_reported_in_iteration_order_whatever_the_binding_order(self):
        self.case["iterations"] = [{"iteration": 1}, {"iteration": 2}]
        self.binding["iteration"] = 2
        self.second(1)
        row = self.run_import()["results"][0]
        self.assertEqual([1, 2], [it["iteration"] for it in row["verification"]["iterations"]])

    def test_result_carries_the_bound_points_configuration(self):
        self.binding.update(test_point_id=12, project="compact")
        for order in (CASE["point_assignments"], list(reversed(CASE["point_assignments"]))):
            self.case["point_assignments"] = copy.deepcopy(order)
            row = self.run_import()["results"][0]
            self.assertEqual((12, 2), (row["test_point_id"], row["configuration_id"]))
        self.binding.update(test_point_id=11, project="standard")
        for order in (CASE["point_assignments"], list(reversed(CASE["point_assignments"]))):
            self.case["point_assignments"] = copy.deepcopy(order)
            self.assertEqual(1, self.run_import()["results"][0]["configuration_id"])

    # --- targeted review of the open, closed-vocabulary and identity survivors -----------------
    # Evidence goes through JSON, as in a real import, so string identity cannot stand in for equality.
    def analyze(self, attempt):
        attempt = json.loads(json.dumps(attempt))
        return native_evidence.analyze_attempt(attempt, json.loads(json.dumps(self.binding)), self.case)

    @staticmethod
    def at(trace, seq):
        return next(s for s in trace if s["seq"] == seq)

    def flag_codes(self, analysis):
        return [(f["code"], f.get("step")) for f in analysis["flags"]]

    def test_dangling_parent_is_an_assertion_outside_its_step(self):  # line 95
        self.at(self.attempts[0]["steps"], 8)["parent_seq"] = 999
        self.assertIn(("ASSERTION_OUTSIDE_STEP", 2), self.flag_codes(self.analyze(self.attempts[0])))
        self.assertNotEqual("PASS", self.status()[0])

    def test_assertion_in_a_nested_step_belongs_to_the_top_step(self):  # line 103
        trace = self.attempts[0]["steps"]
        trace.append({"seq": 50, "parent_seq": 6, "title": "2a: details", "category": "test.step", "file": SPEC,
                      "line": 1, "duration_ms": 1, "annotations": [], "error": None, "source": None})
        self.at(trace, 8)["parent_seq"] = 50
        self.assertNotIn("ASSERTION_OUTSIDE_STEP", [c for c, _ in self.flag_codes(self.analyze(self.attempts[0]))])
        self.assertEqual("PASS", self.status()[0])

    def test_failure_in_a_hook_nested_in_a_hook_is_setup(self):  # line 111
        trace = steps(setup_error=True)
        self.at(trace, 2).update(category="hook", title="beforeEach hook")
        attempt = dict(self.attempts[0], status="failed", steps=trace)
        self.assertEqual("SETUP_FAILED", self.analyze(attempt)["earliest_failure"]["category"])

    def test_assertion_id_on_a_non_expect_step_is_not_an_executed_assertion(self):  # line 168
        self.at(self.attempts[0]["steps"], 8).update(category="test.step", source=None)
        self.assertIn(("ASSERTION_NOT_EXECUTED", 2), self.flag_codes(self.analyze(self.attempts[0])))
        self.assertNotEqual("PASS", self.status()[0])

    def test_assertion_under_a_non_step_with_the_bound_title_is_outside(self):  # line 188
        trace = self.attempts[0]["steps"]
        trace.append({"seq": 60, "parent_seq": None, "title": "2: Add book", "category": "pw:api", "file": SPEC,
                      "line": 1, "duration_ms": 1, "annotations": [], "error": None, "source": None})
        self.at(trace, 8)["parent_seq"] = 60
        self.assertIn(("ASSERTION_OUTSIDE_STEP", 2), self.flag_codes(self.analyze(self.attempts[0])))
        self.assertNotEqual("PASS", self.status()[0])

    def test_a_missing_bound_assertion_is_not_also_reported_unbound(self):  # line 196
        self.attempts[0]["steps"] = [s for s in self.attempts[0]["steps"] if s["seq"] != 8]
        codes = self.flag_codes(self.analyze(self.attempts[0]))
        self.assertIn(("ASSERTION_NOT_EXECUTED", 2), codes)
        self.assertNotIn("UNBOUND_ASSERTION_ID", [c for c, _ in codes])

    def test_target_is_read_from_the_bound_project_by_exact_name(self):  # line 358
        self.projects = [{"name": "standard", "base_url_origin": "http://127.0.0.1:9"},
                         {"name": "compact", "base_url_origin": "http://127.0.0.1:4310"}]
        self.binding.update(test_point_id=12, project="compact")
        status, row = self.status()
        self.assertNotIn("WRONG_TARGET", self.codes(row))
        self.assertEqual("PASS", status)

    def test_retries_ending_in_failure_or_timeout_are_not_flaky_passes(self):  # line 370
        self.failing()
        self.attempts = [dict(self.attempts[0], retry=0), dict(self.attempts[0], retry=1)]
        self.review_item.update(verdict="FAIL", diagnosis={"classification": "PRODUCT_DEFECT"})
        status, row = self.status()
        self.assertEqual("FAIL", status)
        self.assertNotIn("FLAKY_RETRY_PASS", self.codes(row))
        self.attempts[1] = dict(self.attempts[1], status="timedOut")
        self.assertNotIn("FLAKY_RETRY_PASS", self.codes(self.status()[1]))

    def test_an_unknown_review_verdict_is_reported(self):  # line 304
        self.review_item["verdict"] = "UNSURE"
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("REVIEW_DISAGREES_WITH_RUNNER:UNSURE", row["verification"]["iterations"][0]["reasons"])

    def test_review_template_lists_every_step_and_assertion_unreviewed(self):
        self.case["iterations"] = [{"iteration": 1}, {"iteration": 2}]
        self.binding["iteration"] = 1
        self.second(2)
        self.write()
        mapping = json.loads((self.root / "mapping.json").read_text(encoding="utf-8"))
        template = native_evidence.review_template({7: self.case}, mapping, self.root / "evidence.json",
                                                   evidence.case_digest)
        self.assertEqual("fte.review.v1", template["schema"])
        self.assertIs(False, template["reviewer"]["independent_of_author"])
        self.assertEqual([1, 2], [i["iteration"] for i in template["items"]])
        item = template["items"][0]
        self.assertEqual((SPEC_SHA, evidence.case_digest(self.case)), (item["automation_sha256"], item["case_digest"]))
        self.assertEqual({"1", "2"}, set(item["steps"]))
        self.assertEqual({"A1.1", "A2.1"}, set(item["assertions"]))


if __name__ == "__main__":
    unittest.main()
