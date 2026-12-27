"""Derived execution knowledge bound to FTD identities (fte.knowledge.v1)."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import evidence  # noqa: E402
import knowledge  # noqa: E402

CASE = {"id": 1, "revision": "ftd:abc", "title": "Bulk cancel releases stock",
        "ftd": {"ftd_key": "canonical:TC-1", "definition_digest": "d" * 64, "case_id": "TC-1"},
        "test_data": [{"name": "ITEM_X"}],
        "steps": [{"index": 1, "action": "Cancel both orders", "expected": "Both CANCELLED"}],
        "point_assignments": [{"id": 1}]}


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cases = self.root / "cases.json"
        self.cases.write_text(json.dumps({"test_cases": [CASE]}), encoding="utf-8")
        self.spec = self.root / "auto" / "a.spec.js"
        self.spec.parent.mkdir()
        self.spec.write_text("test('x')", encoding="utf-8")
        sha = evidence.sha256_file(self.spec) if hasattr(evidence, "sha256_file") else knowledge._sha(self.spec)
        run = self.root / "run"
        run.mkdir()
        (run / "mapping.json").write_text(json.dumps({"environment": {"base_url_origin": "http://127.0.0.1:1", "build": "b1"},
            "bindings": [{"test_case_id": 1, "test_point_id": 1, "file": "a.spec.js", "title": "TC-1",
                          "automation_sha256": sha, "steps": [{"index": 1, "native_step": "1: Cancel", "assertions": ["A1.1"]}]}]}),
            encoding="utf-8")
        (run / "review.json").write_text(json.dumps({"reviewer": {"independent_of_author": True}}), encoding="utf-8")
        failure = {"step": 1, "assertion": "A1.1", "message": "Expected CANCELLED, received OPEN"}
        (run / "results.json").write_text(json.dumps({"results": [{"test_case_id": 1, "test_point_id": 1, "status": "FAIL",
            "failed_step": 1, "attempt_statuses": ["failed"], "verification": {"level": "ASSERTION_VERIFIED", "iterations": [
                {"earliest_failure": failure, "review": {"diagnosis": "PRODUCT_DEFECT"},
                 "steps": [{"index": 1, "actions": ["POST", "GET"]}]}]}}]}), encoding="utf-8")
        self.journal = self.root / "journal.jsonl"
        self.journal.write_text(json.dumps({"event": "external-effect", "instance": "1:1:-", "attempt": 1,
                                            "description": "POST sent; response lost", "certainty": "UNCERTAIN"}) + "\n" +
                                json.dumps({"event": "reconcile", "instance": "1:1:-", "attempt": 1,
                                            "finding": "EFFECT_FOUND_COMPENSATED", "observed": "orphan cancelled"}) + "\n",
                                encoding="utf-8")
        self.out = self.root / "k"
        knowledge.write(knowledge.build(self.cases, [run], [self.journal], case_digest=evidence.case_digest), self.out)

    def query(self, cases=None, **kw):
        return knowledge.query(self.out, cases or {"test_cases": [CASE]}, case_digest=evidence.case_digest, **kw)

    def test_entries_are_bound_to_ftd_identity_with_separate_authority(self):
        found = self.query(case_id=1)["matches"]
        kinds = {e["kind"]: e for e in found}
        self.assertEqual({"CASE", "RESULT", "AUTOMATION", "KNOWN_FAILURE", "EXTERNAL_EFFECT", "RECOVERY"}, set(kinds))
        self.assertEqual("SOURCE_OF_RECORD", kinds["CASE"]["authority"])
        self.assertEqual("canonical:TC-1", kinds["RESULT"]["binding"]["export_key"])
        self.assertEqual("QUALIFIED", kinds["AUTOMATION"]["data"]["qualification"])
        self.assertEqual(["POST", "GET"], kinds["AUTOMATION"]["data"]["steps"][0]["observed_actions"])
        self.assertEqual("PRODUCT_DEFECT", kinds["KNOWN_FAILURE"]["data"]["diagnosis"])

    def test_text_search_and_export_key_lookup(self):
        self.assertEqual({"KNOWN_FAILURE"}, {e["kind"] for e in self.query(text="received OPEN")["matches"]})
        self.assertTrue(self.query(text="releases")["matches"])
        self.assertFalse(self.query(text="release")["matches"])  # whole words
        self.assertFalse(self.query(text="received CLOSED")["matches"])  # every term
        self.assertEqual([self.out / "knowledge.json"], list(self.out.iterdir()))  # no second copy to keep in step
        self.assertTrue(self.query(export_key="canonical:TC-1")["matches"])
        self.assertFalse(self.query(export_key="canonical:TC-9")["matches"])

    def test_a_changed_definition_or_script_makes_entries_stale(self):
        changed = copy.deepcopy(CASE)
        changed["ftd"]["definition_digest"] = "e" * 64
        result = self.query({"test_cases": [changed]}, case_id=1)
        self.assertEqual([], result["matches"])
        self.assertEqual(6, result["stale_left_out"])
        self.assertTrue(all(e["standing"] == "STALE" for e in
                            self.query({"test_cases": [changed]}, case_id=1, include_stale=True)["matches"]))
        self.assertTrue(self.query(kinds=["AUTOMATION"], automation_root=self.spec.parent)["matches"])
        self.spec.write_text("test('edited')", encoding="utf-8")
        self.assertFalse(self.query(kinds=["AUTOMATION"], automation_root=self.spec.parent)["matches"])
        stale = self.query(kinds=["AUTOMATION"], automation_root=self.spec.parent, include_stale=True)["matches"]
        self.assertEqual(["a.spec.js"], stale[0]["changed"])

    def test_an_unreviewed_run_gives_only_candidates_and_claims(self):
        run = self.root / "run"
        (run / "review.json").unlink()
        data = json.loads((run / "results.json").read_text())
        data["results"][0]["verification"]["level"] = "RUNNER_ONLY"
        data["results"][0]["status"] = "INCONCLUSIVE"
        (run / "results.json").write_text(json.dumps(data))
        index = knowledge.build(self.cases, [run], case_digest=evidence.case_digest)
        auto = next(e for e in index["entries"] if e["kind"] == "AUTOMATION")
        self.assertEqual(("AUTHOR_CLAIM", "CANDIDATE"), (auto["authority"], auto["data"]["qualification"]))
        self.assertFalse([e for e in index["entries"] if e["kind"] == "KNOWN_FAILURE"])


if __name__ == "__main__":
    unittest.main()
