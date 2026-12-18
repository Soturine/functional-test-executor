"""FTD29-05 variant-row result identity and JF-03 handoff-only runs bound to the FTD definition."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import evidence  # noqa: E402
import ftd_handoff  # noqa: E402
import reporting  # noqa: E402
from test_assertion_evidence import AssertionEvidenceTests, steps  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_9_0_candidate.json").read_text(encoding="utf-8"))
V27 = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_7_0.json").read_text(encoding="utf-8"))
ROW_A = {"matrix": "Channels", "values": ["Member page", "New"]}
ROW_B = {"matrix": "Channels", "values": ["Invitation link", "Expired"]}


class VariantRowTests(AssertionEvidenceTests):
    def setUp(self):
        super().setUp()
        self.case["variant_rows"] = [ROW_A, ROW_B]
        self.binding["variant_row"] = ROW_A
        self.review_item["variant_row"] = ROW_A
        failing = [{"retry": 0, "status": "failed", "duration_ms": 5, "errors": [],
                    "annotations": [{"type": "fte:build", "description": "build-1"}],
                    "steps": steps(a2_error="expect(locator).toHaveCount(1) failed")}]
        second = dict(copy.deepcopy(self.binding), title="TC-7 expired link", variant_row=ROW_B)
        self.extra = [(second, failing, dict(copy.deepcopy(self.review_item), verdict="FAIL", variant_row=ROW_B,
                                             diagnosis={"classification": "PRODUCT_DEFECT"}))]

    def results(self):
        return {r["variant_row"]["values"][1]: r for r in self.run_import()["results"]}

    def test_each_declared_row_keeps_its_own_verdict(self):
        rows = self.results()
        self.assertEqual(("PASS", "FAIL"), (rows["New"]["status"], rows["Expired"]["status"]))
        self.assertEqual({11}, {r["test_point_id"] for r in rows.values()})  # same point, two instances

    def test_a_review_of_one_row_does_not_cover_another(self):
        self.extra[0][2]["variant_row"] = ROW_A  # both review items name the same row
        with self.assertRaisesRegex(ValueError, "Duplicate review item"):
            self.run_import()

    def test_a_run_without_its_row_or_with_an_undeclared_row_is_refused(self):
        self.extra = []
        del self.binding["variant_row"]
        with self.assertRaisesRegex(ValueError, "declares variant rows"):
            self.run_import()
        self.binding["variant_row"] = {"matrix": "Channels", "values": ["Fax", "New"]}
        with self.assertRaisesRegex(ValueError, "not one of the case's declared rows"):
            self.run_import()

    def test_report_lists_every_declared_row_and_marks_missing_ones(self):
        self.extra = []
        document = self.run_import()
        cases = json.loads((self.root / "cases.json").read_text(encoding="utf-8"))
        report = reporting.build_report(cases, document)
        by_row = {r["variant_row"]: r["claimed_status"] for r in report["instances"] if r["point_id"] == 11}
        self.assertEqual({"Channels: Member page / New": "PASS", "Channels: Invitation link / Expired": "NOT_RUN"}, by_row)

    def test_variant_results_are_never_published_to_a_test_point(self):
        document = self.run_import()
        with self.assertRaisesRegex(ValueError, "variant-row result is not an Azure Test Point"):
            evidence.verify_for_publication(self.root / "cases.json", document, self.root)


class LocalCasesTests(unittest.TestCase):
    def test_handoff_cases_are_bound_to_the_definition(self):
        package = FIXTURE["plan_matrix"]["effective"]
        document = ftd_handoff.local_cases(package)
        self.assertEqual(len(package["test_cases"]), len(document["test_cases"]))
        first = document["test_cases"][0]
        handed = package["test_cases"][0]
        self.assertEqual((handed["export_key"], handed["definition_digest"]),
                         (first["ftd"]["ftd_key"], first["ftd"]["definition_digest"]))
        self.assertEqual([s["step"] for s in handed["steps"]], [s["index"] for s in first["steps"]])
        self.assertEqual(handed["oracle_steps"], first["handoff"]["oracle_steps"])
        with_rows = [c for c in document["test_cases"] if c.get("variant_rows")]
        self.assertEqual(3, sum(len(c["variant_rows"]) for c in with_rows))
        self.assertIn("never published", document["rule"])

    def test_retired_cases_never_become_local_cases(self):
        document = ftd_handoff.local_cases(V27["handoff_consolidated"])
        self.assertTrue(document["retired_not_included"])
        keys = {c["ftd"]["ftd_key"] for c in document["test_cases"]}
        self.assertFalse(keys & {r["export_key"] for r in document["retired_not_included"]})

    def test_a_selection_keeps_its_scope(self):
        document = ftd_handoff.local_cases(FIXTURE["plan_matrix"]["selections"]["smoke"])
        self.assertEqual("SELECTION", document["scope"]["kind"])
        self.assertEqual(1, len(document["test_cases"]))


class LocalRunResultTests(AssertionEvidenceTests):
    def test_results_of_a_handoff_case_carry_the_ftd_definition(self):
        self.case["ftd"] = {"ftd_key": "canonical:TC-007", "managed": True, "definition_digest": "d" * 64}
        result = self.run_import()["results"][0]
        self.assertEqual({"export_key": "canonical:TC-007", "definition_digest": "d" * 64}, result["ftd"])

    def test_azure_cases_without_a_definition_digest_are_unchanged(self):
        self.assertNotIn("ftd", self.run_import()["results"][0])


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite(loader.loadTestsFromTestCase(LocalCasesTests))
    for case in (VariantRowTests, LocalRunResultTests):
        suite.addTests(case(n) for n in vars(case) if n.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
