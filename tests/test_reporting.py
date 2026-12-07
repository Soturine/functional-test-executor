import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reporting


class ReportingTests(unittest.TestCase):
    def test_denominator_and_unverified_pass(self):
        cases = {"test_cases": [{"id": 1, "title": "<script>alert(1)</script>",
                 "point_assignments": [{"id": 10}, {"id": 11}]}]}
        results = {"results": [{"test_case_id": 1, "test_point_id": 10, "status": "PASS"}]}
        doc = reporting.build_report(cases, results)
        self.assertEqual(2, doc["selected_instances"])
        self.assertEqual({"INCONCLUSIVE": 1, "NOT_RUN": 1}, doc["counts"])
        with tempfile.TemporaryDirectory() as tmp:
            reporting.write_report(cases, results, Path(tmp))
            html = (Path(tmp) / "report.html").read_text(encoding="utf-8")
            self.assertNotIn("<script>alert", html)
            self.assertIn("&lt;script&gt;", html)
            self.assertTrue((Path(tmp) / "report.json").exists())
            self.assertTrue((Path(tmp) / "report.md").exists())

    def test_only_re_derived_verdicts_are_verified_and_ctrf_keeps_status(self):
        cases = {"test_cases": [{"id": 1, "point_assignments": [{"id": 10}, {"id": 11}, {"id": 12}]}]}
        results = {"results": [{"test_case_id": 1, "test_point_id": 10, "status": "PASS"},
                               {"test_case_id": 1, "test_point_id": 11, "status": "FAIL"},
                               {"test_case_id": 1, "test_point_id": 12, "status": "BLOCKED", "attempt_statuses": ["failed", "failed"]}]}
        doc = reporting.build_report(cases, results, verified={(1, 10): {}})
        by_point = {r["point_id"]: r for r in doc["instances"]}
        self.assertEqual(("PASS", True), (by_point[10]["status"], by_point[10]["verified"]))
        self.assertEqual(("INCONCLUSIVE", "FAIL"), (by_point[11]["status"], by_point[11]["claimed_status"]))
        self.assertEqual((1, 1, 3, 1), (doc["verified_instances"], doc["unverified_claims"],
                                        doc["attempted_instances"], doc["retried_instances"]))
        exported_doc = reporting.ctrf(doc)
        self.assertEqual(("CTRF", "0.3.0"), (exported_doc["reportFormat"], exported_doc["specVersion"]))
        tests = exported_doc["results"]["tests"]
        exported = {t["extra"]["fte_status"]: t["status"] for t in tests}
        self.assertEqual({"PASS": "passed", "INCONCLUSIVE": "other", "BLOCKED": "other"}, exported)
        self.assertEqual({"INCONCLUSIVE", "BLOCKED"}, {t["rawStatus"] for t in tests if "rawStatus" in t})
        allowed = {"passed", "failed", "skipped", "pending", "other"}
        self.assertTrue(all(t["status"] in allowed for t in tests))

    def test_version_comes_from_the_version_file(self):
        expected = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(expected, reporting.VERSION)
        doc = reporting.build_report({"test_cases": [{"id": 1}]}, {"results": []})
        self.assertEqual(expected, reporting.ctrf(doc)["results"]["tool"]["version"])
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f'version: "{expected}"', skill)

    def test_local_case_without_point(self):
        doc = reporting.build_report({"test_cases": [{"id": 1}]}, {"results": []})
        self.assertEqual({"NOT_RUN": 1}, doc["counts"])


if __name__ == "__main__":
    unittest.main()
