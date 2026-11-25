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

    def test_local_case_without_point(self):
        doc = reporting.build_report({"test_cases": [{"id": 1}]}, {"results": []})
        self.assertEqual({"NOT_RUN": 1}, doc["counts"])


if __name__ == "__main__":
    unittest.main()
