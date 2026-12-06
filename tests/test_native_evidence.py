"""Synthetic contract tests; these are not actual browser executions."""
import hashlib
import html
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ado
import evidence
import fte


class NativeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.case = {"id": 7, "revision": 3, "steps": [{"index": 1, "action": "Open", "expected": "Visible"}],
                     "point_assignments": [{"id": 11, "configuration_id": 2}, {"id": 12, "configuration_id": 3}]}
        self.cases = self.root / "cases.json"
        self.mapping = self.root / "mapping.json"
        self.report = self.root / "report.json"
        self.binding = {"test_case_id": 7, "test_point_id": 11, "case_digest": evidence.case_digest(self.case),
                        "file": "a.spec.ts", "title": "TC", "project": "chromium", "step_titles": ["1: Open"]}
        self.test = {"projectName": "chromium", "expectedStatus": "passed", "status": "expected",
                     "results": [{"status": "passed", "duration": 10, "steps": [{"title": "1: Open"}]}]}
        self.write()

    def write(self):
        self.cases.write_text(json.dumps({"test_cases": [self.case]}), encoding="utf-8")
        self.mapping.write_text(json.dumps({"bindings": [self.binding]}), encoding="utf-8")
        self.report.write_text(json.dumps({"stats": {}, "errors": [], "suites": [{"specs": [
            {"file": "a.spec.ts", "title": "TC", "tests": [self.test]}]}]}), encoding="utf-8")

    def import_report(self):
        return evidence.import_playwright(self.cases, self.mapping, self.report, self.root)

    def test_native_runner_pass_is_not_functional_pass(self):
        result = self.import_report()
        self.assertEqual("INCONCLUSIVE", result["results"][0]["status"])
        self.assertEqual("passed", result["results"][0]["runner_status"])
        self.assertEqual(11, result["results"][0]["test_point_id"])
        evidence.verify_for_publication(self.cases, result, self.root)
        result["results"][0]["status"] = "PASS"
        with self.assertRaises(ValueError):
            evidence.verify_for_publication(self.cases, result, self.root)

    def test_missing_step_and_retry_are_inconclusive(self):
        self.test["results"][0]["steps"] = []
        self.write()
        self.assertEqual("INCONCLUSIVE", self.import_report()["results"][0]["status"])
        self.test["results"] = [{"status": "failed"}, {"status": "passed", "steps": [{"title": "1: Open"}]}]
        self.write()
        self.assertEqual("INCONCLUSIVE", self.import_report()["results"][0]["status"])

    def test_unresolved_variants_not_pass(self):
        self.case["parameters"] = ["name"]
        self.binding["case_digest"] = evidence.case_digest(self.case)
        self.write()
        self.assertEqual("INCONCLUSIVE", self.import_report()["results"][0]["status"])

    def test_forged_pass_rejected(self):
        with self.assertRaises(ValueError):
            evidence.verify_for_publication(self.cases, {"results": [
                {"test_case_id": 7, "test_point_id": 11, "test_case_revision": 3, "status": "PASS"}]}, self.root)

    def test_native_report_mutation_rejected(self):
        result = self.import_report()
        self.report.write_text(self.report.read_text() + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            evidence.verify_for_publication(self.cases, result, self.root)

    def test_local_oracle_change_rejected(self):
        result = self.import_report()
        self.case["preconditions"] = ["Different setup"]
        self.write()
        with self.assertRaises(ValueError):
            evidence.verify_for_publication(self.cases, result, self.root)

    def test_case_revision_change_rejected(self):
        result = self.import_report()
        self.case["revision"] = 4
        self.write()
        with self.assertRaises(ValueError):
            evidence.verify_for_publication(self.cases, result, self.root)

    def test_outside_root_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            file = Path(outside) / "secret.txt"
            file.write_text("synthetic")
            with self.assertRaises(ValueError):
                evidence.safe_file(self.root, file)

    def test_traversal_and_symlink_escape_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            secret = Path(outside) / "secret.txt"
            secret.write_text("synthetic")
            with self.assertRaises(ValueError):
                evidence.safe_file(self.root, self.root / ".." / Path(outside).name / "secret.txt")
            link = self.root / "looks-local.txt"
            try:
                link.symlink_to(secret)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation not permitted on this host")
            with self.assertRaises(ValueError):
                evidence.safe_file(self.root, link)

    def test_attachment_requires_review_and_digest(self):
        result = self.import_report()
        path = self.root / "evidence.txt"
        path.write_text("synthetic")
        result["results"][0]["artifacts"] = [{"path": str(path)}]
        with self.assertRaises(ValueError):
            evidence.verify_for_publication(self.cases, result, self.root)
        result["results"][0]["artifacts"][0].update(reviewed_for_secrets=True, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        evidence.verify_for_publication(self.cases, result, self.root)

    def test_distinct_points_allowed_same_case(self):
        results = {"results": [{"test_case_id": 7, "test_point_id": n, "status": "BLOCKED", "reason": "missing"} for n in (11, 12)]}
        self.assertEqual([], fte.validate_results({"test_cases": [self.case]}, results)[0])

    def test_no_ambiguous_point(self):
        with self.assertRaises(ado.AzureDevOpsError):
            evidence.unique_point(self.case, {})


class MetadataAndTransportTests(unittest.TestCase):
    def test_structured_ftd_contract(self):
        data = {"schema": "FTD_METADATA_V1", "export_key": "canonical:TC-001", "status": "READY",
                "automation": {"readiness": "READY"}, "request_contract": {"body": {"count": 0}, "method": "POST"}}
        description = "<h3>FTD metadata</h3><pre>FTD_METADATA_V1 " + html.escape(json.dumps(data)) + "</pre>"
        parsed, issues = ado.parse_ftd_metadata(description, ["FTD_STATUS:READY"], {"ftd_key": "canonical:TC-001"})
        self.assertEqual(data, parsed)
        self.assertEqual([], issues)
        _, issues = ado.parse_ftd_metadata(description, ["FTD_STATUS:BLOCKED"], {"ftd_key": "canonical:TC-002"})
        self.assertIn("FTD_METADATA_IDENTITY_CONFLICT", issues)
        self.assertIn("FTD_METADATA_TAG_CONFLICT:FTD_STATUS", issues)

    def test_credentials_not_sent_to_untrusted_host(self):
        for url in ("http://dev.azure.com/org", "https://example.org", "https://dev.azure.com.example.org"):
            with self.assertRaises(ado.AzureDevOpsError):
                ado.AzureReadClient(url, "Demo", None)


if __name__ == "__main__":
    unittest.main()
