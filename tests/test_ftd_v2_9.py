"""FTD producer output with the contracts of v2.9, recorded at tag v2.10.0 (c12a518) and consumed by FTE.

The fixture is real FTD output (qualification/ftd-compat/generate_v2_9_fixture.py). These tests check what
FTE derives from it: selection scope, the execution schedule, consolidated checks, declared variant rows,
restoration and fixture guidance, the optional project context and FTE's execution observations.
Malformed or tampered producer output must fail closed."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ftd_context  # noqa: E402
import ftd_handoff  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_10_0.json").read_text(encoding="utf-8"))
PM = FIXTURE["plan_matrix"]


def redigest(package):
    package["package_digest"] = ftd_handoff.package_digest(package)
    return package


def rows(plan):
    return {r["case_id"]: r for r in plan["cases"]}


class ProducerFixtureTests(unittest.TestCase):
    def test_fixture_is_pinned_to_the_snapshot(self):
        self.assertEqual("c12a51811d910b573569907a783ece377151d52b", FIXTURE["producer_commit"])
        self.assertEqual(("2.10.0", "v2.10.0"), (FIXTURE["producer_release"], FIXTURE["producer_tag"]))

    def test_every_recorded_package_validates(self):
        packages = [PM["canonical"], PM["effective"], FIXTURE["consolidated"]["canonical"], *PM["selections"].values()]
        for package in packages:
            with self.subTest(selection=(package.get("execution_selection") or {}).get("mode")):
                ftd_handoff.validate(copy.deepcopy(package))


class SelectionScopeTests(unittest.TestCase):
    def test_full_package_and_selections_are_reported_differently(self):
        self.assertEqual("FULL_PACKAGE", ftd_handoff.plan(PM["canonical"])["scope"]["kind"])
        smoke = ftd_handoff.plan(PM["selections"]["smoke"])
        self.assertEqual("SELECTION", smoke["scope"]["kind"])
        self.assertEqual({"included": 1, "excluded": 11, "total": 12}, smoke["scope"]["counts"])
        self.assertEqual(11, len(smoke["scope"]["excluded"]))
        self.assertIn("never a full-suite result", smoke["scope"]["rule"])

    def test_a_selection_names_the_full_package_it_came_from(self):
        for mode, package in PM["selections"].items():
            with self.subTest(mode=mode):
                scope = ftd_handoff.plan(package)["scope"]
                expected = PM["effective"] if mode == "impacted" else PM["canonical"]
                self.assertEqual(expected["package_digest"], scope["full_package_digest"])

    def test_an_inventory_that_hides_a_case_is_refused(self):
        package = copy.deepcopy(PM["selections"]["smoke"])
        package["execution_selection"]["excluded"].pop()
        with self.assertRaisesRegex(ValueError, "counts do not add up|inventory"):
            ftd_handoff.validate(redigest(package))

    def test_an_unknown_selection_mode_is_refused(self):
        package = copy.deepcopy(PM["selections"]["smoke"])
        package["execution_selection"]["mode"] = "everything-passed"
        with self.assertRaisesRegex(ValueError, "unknown mode"):
            ftd_handoff.validate(redigest(package))


class ScheduleTests(unittest.TestCase):
    def test_a_mandatory_predecessor_is_a_wait_not_an_order_hint(self):
        schedule = ftd_handoff.plan(PM["canonical"])["schedule"]
        self.assertIn({"case_id": "TC-001", "requires_passed": "TC-003"}, schedule["waits"])
        self.assertEqual([True, False], [p["parallel"] for p in schedule["phases"]])
        self.assertIn("BLOCKED, not FAIL", schedule["rule"])

    def test_a_case_created_by_an_adr_round_is_unplanned(self):
        plan = ftd_handoff.plan(PM["effective"])
        self.assertEqual(["TC-013"], plan["schedule"]["unplanned"])
        self.assertNotIn("execution_order", rows(plan)["TC-013"])

    def test_a_predecessor_outside_the_selection_is_named(self):
        schedule = ftd_handoff.plan(PM["selections"]["smoke"])["schedule"]
        self.assertIn({"case_id": "TC-001", "requires_passed": "TC-003", "predecessor": "NOT_IN_THIS_PACKAGE"},
                      schedule["waits"])

    def test_a_retired_predecessor_requires_explicit_state_restoration(self):
        package = copy.deepcopy(PM["canonical"])
        case = next(c for c in package["test_cases"] if c["case_id"] == "TC-001")
        case["execution_order"]["retired_predecessors"] = ["TC-099"]
        waits = ftd_handoff.plan(redigest(package))["schedule"]["waits"]
        self.assertIn({"case_id": "TC-001", "requires_state_of": "TC-099",
                       "predecessor": "RETIRED_RESTORE_STATE_EXPLICITLY"}, waits)

    def test_a_dependency_cycle_is_refused(self):
        package = copy.deepcopy(PM["canonical"])
        package["execution_plan"]["dependencies"].append(
            {"before": "TC-001", "after": "TC-003", "reason": "cycle", "evidence": {}})
        with self.assertRaisesRegex(ValueError, "cycle"):
            ftd_handoff.validate(redigest(package))


class VariantRowTests(unittest.TestCase):
    def test_only_declared_rows_become_instances(self):
        plan = rows(ftd_handoff.plan(PM["canonical"]))
        first = plan["TC-001"]["execution_instances"]
        self.assertEqual(1, len(first))
        self.assertEqual(["Member page", "New"], first[0]["values"])
        self.assertEqual(["TC-003"], first[0]["judged_with"])
        self.assertEqual([{"instance": "single"}], plan["TC-002"]["execution_instances"])
        declared = sum(len(r["execution_instances"]) for r in plan.values()
                       if r["execution_instances"] != [{"instance": "single"}])
        self.assertEqual(3, declared)  # one per declared (row, case); no combination generated

    def test_a_row_partner_outside_the_selection_is_named(self):
        instance = rows(ftd_handoff.plan(PM["selections"]["smoke"]))["TC-001"]["execution_instances"][0]
        self.assertEqual(["TC-003"], instance["judged_with_not_listed"])

    def test_a_malformed_row_is_refused(self):
        package = copy.deepcopy(PM["canonical"])
        next(c for c in package["test_cases"] if c["case_id"] == "TC-001")["variant_rows"] = [{"matrix": "m"}]
        with self.assertRaisesRegex(ValueError, "variant_rows"):
            ftd_handoff.validate(redigest(package))


class ReadinessFacetTests(unittest.TestCase):
    def test_a_shared_reset_is_a_replay_signal(self):
        case = rows(ftd_handoff.plan(PM["canonical"]))["TC-001"]
        self.assertEqual("REQUIRES_FIXTURE_RESET", case["restoration"])
        self.assertIn("RESET_REQUIRED:REQUIRES_FIXTURE_RESET", case["signals"])

    def test_fixture_guidance_reaches_the_executor(self):
        case = rows(ftd_handoff.plan(FIXTURE["consolidated"]["canonical"]))["TC-002"]
        self.assertTrue(case["fixtures"])
        self.assertTrue(all(f.get("how_to_obtain") for f in case["fixtures"]))


class ConsolidatedCheckTests(unittest.TestCase):
    def setUp(self):
        self.package = FIXTURE["consolidated"]["canonical"]
        self.row = rows(ftd_handoff.plan(self.package))["TC-002"]

    def result(self, status, failed=None, steps=None, level="ASSERTION_VERIFIED"):
        item = {"status": status, "verification": {"level": level}, "steps": steps or []}
        if failed:
            item["failed_step"] = failed
        return item

    @staticmethod
    def step(index, passed=True):
        return {"index": index, "executed": True, "error": None if passed else "x",
                "assertions": [{"id": f"A{index}.1", "executed": True, "passed": passed, "literal": False}]}

    def verdicts(self, result, row=None):
        return {v["claim_id"]: v["verdict"] for v in ftd_handoff.check_verdicts(row or self.row, result)}

    def test_checks_are_carried_with_their_steps(self):
        self.assertEqual([[2], [3]], [c["step_refs"] for c in self.row["checks"]])
        self.assertTrue(self.row["continue_after_failure"])
        self.assertIn("CONSOLIDATED_CHECKS:2", self.row["signals"])

    def test_a_verified_pass_passes_every_check(self):
        self.assertEqual({"PASS"}, set(self.verdicts(self.result("PASS")).values()))

    def test_a_failure_does_not_invent_a_verdict_for_a_later_check(self):
        result = self.result("FAIL", 2, [self.step(1), self.step(2, False)])
        self.assertEqual({"CLAIM-002": "FAIL", "CLAIM-003": "NOT_EVALUATED_DEPENDENCY"}, self.verdicts(result))

    def test_an_earlier_completed_check_keeps_its_own_pass(self):
        result = self.result("FAIL", 3, [self.step(1), self.step(2), self.step(3, False)])
        self.assertEqual({"CLAIM-002": "PASS", "CLAIM-003": "FAIL"}, self.verdicts(result))

    def test_no_continuation_is_respected(self):
        row = dict(self.row, continue_after_failure=False)
        result = self.result("FAIL", 2, [self.step(1), self.step(2, False), self.step(3)])
        self.assertEqual("NOT_EVALUATED_DEPENDENCY", self.verdicts(result, row)["CLAIM-003"])

    def continued(self, step3_passed=True, flags=(), checks=None):
        result = self.result("FAIL", 2, [self.step(1), self.step(2, False), self.step(3, step3_passed)])
        result["verification"]["iterations"] = [{"blocking_flags": list(flags),
                                                 "review": {"checks": checks} if checks else {}}]
        return result

    def test_a_later_independent_oracle_that_ran_after_a_failure_keeps_its_own_pass(self):
        self.assertEqual({"CLAIM-002": "FAIL", "CLAIM-003": "PASS"}, self.verdicts(self.continued()))

    def test_a_later_pass_is_withheld_when_its_step_carries_blocking_evidence(self):
        for flag in ({"code": "LITERAL_ASSERTION", "step": 3}, {"code": "REVIEW_STEP_NOT_FAITHFUL", "step": None}):
            with self.subTest(flag=flag):
                self.assertEqual("NOT_EVALUATED_DEPENDENCY", self.verdicts(self.continued(flags=[flag]))["CLAIM-003"])

    def test_a_second_failure_needs_the_reviewer_per_check_diagnosis(self):
        self.assertEqual("NOT_EVALUATED_DEPENDENCY", self.verdicts(self.continued(False))["CLAIM-003"])
        judged = {"CLAIM-003": {"verdict": "FAIL", "diagnosis": "PRODUCT_DEFECT"}}
        self.assertEqual("FAIL", self.verdicts(self.continued(False, checks=judged))["CLAIM-003"])
        judged = {"CLAIM-003": {"verdict": "FAIL", "diagnosis": "HARNESS_DEFECT"}}
        self.assertEqual("NOT_EVALUATED_DEPENDENCY", self.verdicts(self.continued(False, checks=judged))["CLAIM-003"])

    def test_unverified_or_inconclusive_results_are_never_split_into_pass_or_fail(self):
        for result in (self.result("INCONCLUSIVE"), self.result("FAIL", 2, level="RUNNER_ONLY"),
                       self.result("PASS", level="RUNNER_ONLY")):
            with self.subTest(result=result):
                self.assertFalse({"PASS", "FAIL"} & set(self.verdicts(result).values()))

    def test_malformed_checks_are_refused(self):
        mutations = {
            "same step": lambda c: c["checks"][1].update(step_refs=[2]),
            "missing step": lambda c: c["checks"][1].update(step_refs=[99]),
            "no continuation": lambda c: c.pop("continue_after_failure"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                package = copy.deepcopy(self.package)
                mutate(next(c for c in package["test_cases"] if c["case_id"] == "TC-002"))
                with self.assertRaises(ValueError):
                    ftd_handoff.validate(redigest(package))


class ProjectContextTests(unittest.TestCase):
    def test_full_context_and_slice_validate(self):
        ftd_context.validate(copy.deepcopy(PM["context"]))
        ftd_context.validate(copy.deepcopy(PM["adr_context"]))
        ftd_context.validate(copy.deepcopy(PM["fte_slice"]))

    def test_tampering_and_unknown_vocabulary_are_refused(self):
        context = copy.deepcopy(PM["context"])
        context["entries"][0]["statement"] += " (edited)"
        with self.assertRaisesRegex(ValueError, "digest"):
            ftd_context.validate(context)
        context = copy.deepcopy(PM["fte_slice"])
        context["entries"][0]["authority"] = "PROVEN"
        with self.assertRaisesRegex(ValueError, "unknown authority"):
            ftd_context.validate(context)
        context = dict(copy.deepcopy(PM["context"]), schema="ftd-project-context/2")
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            ftd_context.validate(context)

    def test_context_binds_only_to_the_same_suite_version(self):
        bound = ftd_context.view(PM["context"], PM["canonical"])["binding"]
        self.assertEqual("BOUND", bound["status"])
        other = ftd_context.view(PM["adr_context"], PM["canonical"])["binding"]
        self.assertEqual("NOT_BOUND", other["status"])
        self.assertEqual("CONTEXT_FOR_ANOTHER_SUITE_VERSION", other["suite"])
        self.assertEqual("BOUND", ftd_context.view(PM["adr_context"], PM["effective"])["binding"]["status"])

    def test_a_slice_cannot_prove_case_identity(self):
        binding = ftd_context.view(PM["fte_slice"], PM["canonical"])["binding"]
        self.assertIn("limit", binding)
        self.assertNotIn("status", binding)

    def test_view_states_its_limits(self):
        document = ftd_context.view(PM["context"])
        self.assertTrue(any("not proof" in limit for limit in document["limits"]))
        self.assertEqual(len(PM["context"]["entries"]), sum(document["authority_counts"].values()))


class ObservationTests(unittest.TestCase):
    context = PM["context"]
    verified = {"status": "PASS", "verification": {"level": "ASSERTION_VERIFIED"}, "test_case_id": 1,
                "test_point_id": 10, "test_case_revision": 3, "attempt_statuses": ["passed"]}

    def test_a_discrepancy_is_bound_to_the_definition(self):
        record = ftd_context.observation(self.context, "TC-001", "DISCREPANCY",
                                         "The pending label was missing after the invitation.", "fte-test")
        case = self.context["cases"]["TC-001"]
        self.assertEqual((case["export_key"], case["definition_digest"]), (record["export_key"], record["definition_digest"]))
        self.assertEqual(self.context["context_digest"], record["context_digest"])

    def test_a_result_needs_a_verified_row(self):
        with self.assertRaisesRegex(ValueError, "needs the FTE result"):
            ftd_context.observation(self.context, "TC-001", "RESULT", "Passed.", "fte-test")
        unverified = dict(self.verified, verification={"level": "RUNNER_ONLY"})
        with self.assertRaisesRegex(ValueError, "unverified"):
            ftd_context.observation(self.context, "TC-001", "RESULT", "Passed.", "fte-test", result=unverified)
        record = ftd_context.observation(self.context, "TC-001", "RESULT", "Passed.", "fte-test", result=self.verified)
        self.assertEqual("ASSERTION_VERIFIED", record["result"]["verification_level"])
        inconclusive = dict(self.verified, status="INCONCLUSIVE", verification={"level": "RUNNER_ONLY"})
        record = ftd_context.observation(self.context, "TC-001", "RESULT", "Not decided.", "fte-test", result=inconclusive)
        self.assertEqual("INCONCLUSIVE", record["result"]["status"])

    def test_a_verdict_shows_readable_attempts_ending_as_ftd_requires(self):  # FTD S.42
        def build(status, attempts):
            row = dict(self.verified, status=status, attempt_statuses=attempts)
            return ftd_context.observation(self.context, "TC-001", "RESULT", "x", "fte-test", result=row)
        self.assertEqual(["failed", "passed"], build("PASS", ["failed", "passed"])["result"]["attempt_statuses"])
        build("FAIL", ["failed"])
        for status, attempts, message in (("FAIL", ["timedOut"], "cannot end"), ("PASS", ["failed"], "cannot end"),
                                          ("FAIL", [], "needs the attempts"), ("PASS", ["passed", None], "unreadable"),
                                          ("FAIL", ["exploded"], "unreadable")):
            with self.subTest(status=status, attempts=attempts), self.assertRaisesRegex(ValueError, message):
                build(status, attempts)
        error = dict(self.verified, status="ERROR", verification={"level": "RUNNER_ONLY"}, attempt_statuses=["timedOut"])
        self.assertEqual("ERROR", ftd_context.observation(self.context, "TC-001", "RESULT", "x", "fte-test",
                                                          result=error)["result"]["status"])

    def test_unbound_or_secret_observations_are_refused(self):
        cases = [("TC-999", "DISCREPANCY", "x y", "unknown case"),
                 ("TC-001", "PASS_ALL", "x y", "kind"),
                 ("TC-001", "EVIDENCE", "login with password: hunter2hunter2", "credential"),
                 ("TC-001", "EVIDENCE", "see https://user:pw@example.test/x", "credential")]
        for case_id, kind, statement, _ in cases:
            with self.subTest(statement=statement), self.assertRaises(ValueError):
                ftd_context.observation(self.context, case_id, kind, statement, "fte-test")
        with self.assertRaisesRegex(ValueError, "slice"):
            ftd_context.observation(PM["fte_slice"], "TC-001", "EVIDENCE", "x", "fte-test")

    def test_observations_are_written_once(self):
        record = ftd_context.observation(self.context, "TC-001", "IMPEDIMENT", "Seed accounts not reset.", "fte-test")
        with tempfile.TemporaryDirectory() as folder:
            first = ftd_context.write_observation(record, Path(folder))
            self.assertEqual(first, ftd_context.write_observation(record, Path(folder)))
            first.write_text(json.dumps(dict(record, statement="changed")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different observation"):
                ftd_context.write_observation(record, Path(folder))


if __name__ == "__main__":
    unittest.main()
