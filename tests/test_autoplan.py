"""Automatic planning and finishing (fte.execution-brief.v1) from cases or an FTD handoff alone."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import autoplan  # noqa: E402
import evidence  # noqa: E402
import ftd_handoff  # noqa: E402
import journal  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_9_0_candidate.json").read_text(encoding="utf-8"))


class AutoplanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / ".fte"
        self.handoff = self.root / "handoff.json"
        self.handoff.write_text(json.dumps(FIXTURE["plan_matrix"]["canonical"]), encoding="utf-8")

    def brief(self, **kw):
        return autoplan.plan(self.workspace, handoff=self.handoff, probe_tools=False, **kw)

    def test_a_handoff_alone_is_enough(self):
        brief = self.brief()
        self.assertTrue((self.workspace / "cases.json").is_file())
        self.assertEqual("SEQUENTIAL", next(d for d in brief["decisions"] if d["topic"] == "concurrency")["decision"])
        nexts = {i["ftd"]["export_key"].split(":")[-1]: i["next"] for i in brief["instances"]}
        self.assertEqual("NOT_NORMATIVE_PER_FTD", nexts["TC-011"])  # FTD EXPLORATORY_ONLY
        self.assertEqual("AUTHOR_AND_EXECUTE", nexts["TC-001"])
        self.assertIn("publication of results", brief["not_authorized_by_this_brief"])
        self.assertTrue(brief["left_to_the_agent"])

    def test_nothing_to_run_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Give the cases"):
            autoplan.plan(self.workspace, probe_tools=False)

    def test_a_blocking_question_needs_a_person(self):
        package = copy.deepcopy(FIXTURE["plan_matrix"]["canonical"])
        package["test_cases"][0]["execution"]["blocking_questions"] = ["Q-9"]
        package["package_digest"] = ftd_handoff.package_digest(package)
        self.handoff.write_text(json.dumps(package), encoding="utf-8")
        brief = self.brief()
        self.assertEqual("NEEDS_PERSON", brief["instances"][0]["next"])
        self.assertIn("Q-9", brief["needs_person"][0]["needs"][0])

    def test_the_journal_drives_resume(self):
        self.brief()
        cases = json.loads((self.workspace / "cases.json").read_text(encoding="utf-8"))
        first = cases["test_cases"][0]
        key = journal.instance_key(first["id"], first["point_assignments"][0]["id"], None)
        path = self.workspace / "journal.jsonl"
        journal.init(path, cases, [(first["id"], first["point_assignments"][0]["id"], None)], evidence.case_digest)
        journal.record(path, key, "attempt-start")
        journal.record(path, key, "external-effect", description="POST sent; no response", certainty="UNCERTAIN")
        brief = autoplan.plan(self.workspace, cases=self.workspace / "cases.json", handoff=self.handoff,
                              probe_tools=False)
        self.assertEqual("RECONCILE_FIRST", brief["instances"][0]["next"])

    def test_finish_needs_a_run_folder_inside_the_workspace(self):
        self.brief()
        outside = self.root / "elsewhere"
        outside.mkdir()
        with self.assertRaisesRegex(ValueError, "inside the workspace"):
            autoplan.finish(self.workspace, outside, cases=self.workspace / "cases.json")
        inside = self.workspace / "runs" / "r1"
        inside.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "mapping.json"):
            autoplan.finish(self.workspace, inside, cases=self.workspace / "cases.json")


if __name__ == "__main__":
    unittest.main()
