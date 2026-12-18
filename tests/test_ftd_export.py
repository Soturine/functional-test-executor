"""Pre-handoff FTD export packages (e.g. v2.8 azure-export-package.json) as local cases. Synthetic data."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import autoplan  # noqa: E402
import ftd_export  # noqa: E402


def case(key, status, **extra):
    return {"export_key": key, "local_id": key.split(":")[-1], "title": f"Case {key}", "status": status,
            "preconditions": ["CLERK_A is signed in"], "test_data": [{"name": "CLERK_A", "description": "clerk"}],
            "cleanup": [], "steps": [{"action": "Open the list", "expected_result": "The list is shown"},
                                     {"action": "Open item 1", "expected_result": "Item 1 details are shown"}],
            **extra}


PACKAGE = {"schema_version": 2, "source_run": {"run_id": "synthetic"}, "suites": [], "test_cases": [
    case("canonical:TC-1", "READY"),
    case("canonical:TC-2", "BLOCKED_EXTERNAL_DEPENDENCY", readiness_blockers=["EXTERNAL_DEPENDENCY_UNAVAILABLE"]),
    case("canonical:TC-3", "NEEDS_REVIEW", question_refs=["Q-1"]),
    case("canonical:TC-4", "EXPLORATORY"),
    case("canonical:TC-5", "SOMETHING_NEW")]}


class FtdExportTests(unittest.TestCase):
    def test_steps_and_expected_results_are_kept_verbatim(self):
        doc = ftd_export.local_cases(PACKAGE)
        first = doc["test_cases"][0]
        self.assertEqual("canonical:TC-1", first["ftd"]["ftd_key"])
        self.assertIsNone(first["ftd"]["definition_digest"])  # never presented as FTD's digest
        self.assertTrue(first["revision"].startswith("fte-derived:"))
        self.assertEqual(["The list is shown", "Item 1 details are shown"], [s["expected"] for s in first["steps"]])

    def test_the_revision_follows_the_exported_definition(self):
        changed = json.loads(json.dumps(PACKAGE))
        changed["test_cases"][0]["steps"][1]["expected_result"] = "Item 1 is shown"
        self.assertNotEqual(ftd_export.local_cases(PACKAGE)["test_cases"][0]["revision"],
                            ftd_export.local_cases(changed)["test_cases"][0]["revision"])

    def test_ftd_status_decides_readiness_and_unknown_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "azure-export-package.json"
            path.write_text(json.dumps(PACKAGE), encoding="utf-8")
            brief = autoplan.plan(Path(temp) / ".fte", handoff=path, probe_tools=False)
        nexts = [i["next"] for i in brief["instances"]]
        self.assertEqual(["AUTHOR_AND_EXECUTE", "NEEDS_PERSON", "NEEDS_PERSON", "NOT_NORMATIVE_PER_FTD",
                          "NOT_NORMATIVE_PER_FTD"], nexts)

    def test_duplicates_and_non_packages_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            ftd_export.local_cases(dict(PACKAGE, test_cases=PACKAGE["test_cases"][:1] * 2))
        with self.assertRaisesRegex(ValueError, "Not an FTD export"):
            ftd_export.local_cases({"test_cases": []})


if __name__ == "__main__":
    unittest.main()
