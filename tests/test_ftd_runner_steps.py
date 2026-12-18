"""FTD PM-32 Azure runner steps (`runner_step_offset`, `runner_trailing_steps` in FTD_METADATA_V1).

With `--setup-step`, FTD publishes [setup] + canonical steps + [cleanup] to the Azure runner. Oracle and check
numbers stay canonical. FTE must join the definition on canonical steps only, translate oracle/check numbers by
the offset, never turn a failed setup step into FAIL, and record a failed cleanup step apart from the verdict.
Wire fields come from FTD's own `work_item_fields` (fixture generated at 720a133)."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import ado  # noqa: E402
import ftd_handoff  # noqa: E402
from test_assertion_evidence import AssertionEvidenceTests, steps  # noqa: E402
from test_ftd_compat import entry, plan  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_9_0_candidate.json").read_text(encoding="utf-8"))
WIRE = FIXTURE["plan_matrix"]["runner_wire"]
HANDOFF = FIXTURE["plan_matrix"]["canonical"]


def cases_from(wires: dict[int, dict]) -> dict[int, dict]:
    document = ado.build_cases_document(plan({80: [entry(cid, fields) for cid, fields in wires.items()]}))
    return {c["id"]: c for c in document["test_cases"]}, document


class RunnerRoleTests(unittest.TestCase):
    def setUp(self):
        self.cases, self.document = cases_from({1: WIRE["canonical:TC-001"], 2: WIRE["canonical:TC-002"],
                                                3: WIRE["cleanup_only:TC-001"]})

    def roles(self, cid):
        return [s.get("runner_role") for s in self.cases[cid]["steps"]]

    def test_roles_follow_the_declared_offset_and_trailing_steps(self):
        self.assertEqual(["SETUP", "CANONICAL", "CANONICAL", "CLEANUP"], self.roles(1))
        self.assertEqual(["SETUP", "CANONICAL", "CANONICAL"], self.roles(2))
        self.assertEqual(["CANONICAL", "CANONICAL", "CLEANUP"], self.roles(3))
        self.assertEqual([1, 2], [s["canonical_index"] for s in self.cases[1]["steps"] if "canonical_index" in s])
        self.assertEqual({"offset": 1, "trailing": 1}, self.cases[1]["runner_steps"])
        self.assertEqual([], self.cases[1]["ftd_metadata_issues"])

    def test_cases_without_runner_steps_are_unchanged(self):
        legacy, _ = cases_from({9: json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_6_0_wire.json").read_text(
            encoding="utf-8"))["cases"][0]["fields"]})
        self.assertNotIn("runner_steps", legacy[9])
        self.assertFalse(any("runner_role" in s for s in legacy[9]["steps"]))

    def test_malformed_or_inconsistent_declarations_are_issues(self):
        description = WIRE["canonical:TC-002"]["System.Description"]
        for bad, code in (('"runner_step_offset":1', '"runner_step_offset":true'),
                          ('"runner_step_offset":1', '"runner_step_offset":-1'),
                          ('"runner_step_offset":1', '"runner_step_offset":7')):
            with self.subTest(code=code):
                q = lambda text: text.replace('"', "&quot;")  # the producer HTML-escapes the block
                fields = dict(WIRE["canonical:TC-002"], **{"System.Description": description.replace(q(bad), q(code))})
                self.assertNotEqual(description, fields["System.Description"])
                cases, _ = cases_from({5: fields})
                issues = cases[5]["ftd_metadata_issues"]
                self.assertTrue(any(i.startswith("FTD_METADATA_INVALID_FIELD:runner_step_offset")
                                    or i == "FTD_RUNNER_STEPS_INCONSISTENT" for i in issues), issues)
                self.assertNotIn("runner_steps", cases[5])


class HandoffJoinTests(unittest.TestCase):
    def test_runner_steps_do_not_make_a_definition_mismatch(self):
        _, document = cases_from({1: WIRE["canonical:TC-001"], 2: WIRE["canonical:TC-002"]})
        rows = {r["export_key"]: r for r in ftd_handoff.plan(HANDOFF, document)["cases"]}
        for key in ("canonical:TC-001", "canonical:TC-002"):
            with self.subTest(key=key):
                self.assertEqual("DEFINITION_MATCH", rows[key]["azure"])
                handed = next(c for c in HANDOFF["test_cases"] if c["export_key"] == key)
                self.assertEqual([n + 1 for n in handed["oracle_steps"]], rows[key]["azure_oracle_steps"])

    def test_without_the_declaration_the_extra_steps_are_a_mismatch(self):
        # the v0.3.0 first-round behaviour: runner steps read as canonical steps
        stripped = dict(WIRE["canonical:TC-001"])
        stripped["System.Description"] = stripped["System.Description"].replace("&quot;runner_step_offset&quot;:1,", "") \
            .replace("&quot;runner_trailing_steps&quot;:1,", "")
        self.assertNotIn("runner_step_offset", stripped["System.Description"])
        _, document = cases_from({1: stripped})
        row = next(r for r in ftd_handoff.plan(HANDOFF, document)["cases"] if r["export_key"] == "canonical:TC-001")
        self.assertEqual("DEFINITION_MISMATCH", row["azure"])

    def test_check_numbers_translate_by_the_offset(self):
        row = {"checks": [{"claim_id": "C1", "step_refs": [1]}, {"claim_id": "C2", "step_refs": [2]}],
               "continue_after_failure": True}
        result = {"status": "FAIL", "verification": {"level": "ASSERTION_VERIFIED"}, "failed_step": 3,
                  "steps": [{"index": i, "executed": True, "error": None,
                             "assertions": [{"executed": True, "passed": i != 3, "literal": False}]} for i in (1, 2, 3)]}
        verdicts = {v["claim_id"]: (v["verdict"], v["runner_steps"]) for v in ftd_handoff.check_verdicts(row, result, 1)}
        self.assertEqual({"C1": ("PASS", [2]), "C2": ("FAIL", [3])}, verdicts)


class RunnerStepDecisionTests(AssertionEvidenceTests):
    """CASE has two steps; the tests give them runner roles."""

    def roles(self, first, second):
        self.case["steps"][0]["runner_role"], self.case["steps"][1]["runner_role"] = first, second

    def fail_step_one(self):
        out = [s for s in steps() if not s["title"].startswith("2:") and s["title"] not in ("Fill", "[A2.1] listed")]
        for item in out:
            if item["title"] in ("1: Sign in", "[A1.1] catalog shown"):
                item["error"] = {"message": "expect(locator).toBeVisible() failed"}
        self.attempts[0].update(status="failed", steps=out)

    def test_a_failed_setup_step_is_never_fail(self):
        self.roles("SETUP", "CANONICAL")
        self.fail_step_one()
        self.review_item.update(verdict="FAIL", diagnosis={"classification": "PRODUCT_DEFECT"})
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("RUNNER_SETUP_STEP_NOT_MET", row["observed"])

    def test_a_reviewed_environment_setup_failure_is_blocked(self):
        self.roles("SETUP", "CANONICAL")
        self.fail_step_one()
        self.review_item.update(verdict="INCONCLUSIVE", diagnosis={"classification": "ENVIRONMENT"})
        self.assertEqual("BLOCKED", self.status()[0])

    def test_a_failed_cleanup_step_does_not_change_a_verified_pass(self):
        self.roles("CANONICAL", "CLEANUP")
        self.attempts[0].update(status="failed", steps=steps(a2_error="expect(locator).toHaveCount(1) failed"))
        self.review_item.update(verdict="PASS")
        status, row = self.status()
        self.assertEqual("PASS", status)
        iteration = row["verification"]["iterations"][0]
        self.assertEqual(("CLEANUP", "REVIEW_BEFORE_NEXT_CASE"),
                         (iteration["runner_step"]["role"], iteration["runner_step"]["residual_state"]))
        self.assertIn("RUNNER_CLEANUP_STEP_FAILED", {f["code"] for f in iteration["flags"]})

    def test_a_cleanup_failure_after_a_canonical_failure_keeps_the_fail(self):
        self.roles("CANONICAL", "CLEANUP")
        self.fail_step_one()
        self.review_item.update(verdict="FAIL", diagnosis={"classification": "PRODUCT_DEFECT"})
        self.assertEqual("FAIL", self.status()[0])

    def test_cleanup_failure_without_a_pass_review_is_not_pass(self):
        self.roles("CANONICAL", "CLEANUP")
        self.attempts[0].update(status="failed", steps=steps(a2_error="cleanup check failed"))
        self.review_item.update(verdict="INCONCLUSIVE")
        self.assertNotEqual("PASS", self.status()[0])


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    for case in (RunnerRoleTests, HandoffJoinTests):
        suite.addTests(loader.loadTestsFromTestCase(case))
    suite.addTests(RunnerStepDecisionTests(n) for n in vars(RunnerStepDecisionTests) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
