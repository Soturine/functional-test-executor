"""Draft mapping copied from titles, step numbers and assertion ids; everything else is left to resolve."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import draft_binding  # noqa: E402
import evidence  # noqa: E402

CASE = {"id": 3, "revision": "r1", "title": "Reserved tool", "ftd": {"case_id": "TC-003"},
        "test_data": [{"name": "MEMBER_A"}, {"name": "MEMBER_B"}],
        "steps": [{"index": 1, "action": "Ask for the tool", "expected": "Refused"},
                  {"index": 2, "action": "Read the list", "expected": "Nothing new"}],
        "point_assignments": [{"id": 9, "configuration_id": 0, "configuration_name": "local"}]}


def step(title, category="test.step"):
    return {"title": title, "category": category}


STEPS = [step("Before Hooks", "hook"), step("1: ask"), step("[A1.1] refused", "expect"), step("2: read"),
         step("[A2.1] nothing new", "expect"), step("[A2.2] the other keeps it", "expect")]


class DraftBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.case = copy.deepcopy(CASE)
        self.test = {"file": "a.spec.js", "title": "TC-003 reserved tool", "project": "local",
                     "attempts": [{"status": "passed", "steps": copy.deepcopy(STEPS),
                                   "annotations": [{"type": "fte:actor", "description": "MEMBER_B"}]}]}

    def draft(self, *tests, cases=None, **kw):
        path = Path(self.temp.name) / "evidence.json"
        path.write_text(json.dumps({"sources": {"a.spec.js": "s" * 64}, "tests": list(tests) or [self.test]}),
                        encoding="utf-8")
        return draft_binding.draft({"test_cases": cases or [self.case]}, path, case_digest=evidence.case_digest,
                                   origin="http://127.0.0.1:1", **kw)

    def reasons(self, document):
        return [i["reason"] for i in document["draft"]["to_resolve"]]

    def test_the_names_give_the_binding(self):
        document = self.draft()
        self.assertEqual([{"test_case_id": 3, "test_point_id": 9, "iteration": None,
                           "case_digest": evidence.case_digest(self.case), "automation_sha256": "s" * 64,
                           "file": "a.spec.js", "title": "TC-003 reserved tool", "project": "local", "actor": ["MEMBER_B"],
                           "steps": [{"index": 1, "native_step": "1: ask", "assertions": ["A1.1"]},
                                     {"index": 2, "native_step": "2: read", "assertions": ["A2.1", "A2.2"]}]}],
                         document["bindings"])
        self.assertEqual(({"0": "local"}, []), (document["configurations"], self.reasons(document)))

    def test_a_similar_title_or_a_repeated_id_is_not_a_link(self):
        for title in ("reserved tool", "TC-0031 reserved tool", "about TC-003"):
            self.test["title"] = title
            document = self.draft()
            self.assertEqual(([], ["TITLE_HAS_NO_CASE_ID"], [3]), (
                document["bindings"], self.reasons(document), document["draft"]["cases_without_a_test"]), title)
        self.test["title"] = "TC-003 reserved tool"
        twin = {**copy.deepcopy(CASE), "id": 4}
        self.assertEqual(["CASE_AMBIGUOUS"], self.reasons(self.draft(cases=[self.case, twin])))

    def test_choices_belong_to_the_agent(self):
        self.case["variant_rows"] = [{"matrix": "m", "values": ["x"]}]
        self.assertEqual(["CHOOSE_ITERATION_OR_VARIANT_ROW"], self.reasons(self.draft()))
        del self.case["variant_rows"]
        self.case["point_assignments"] = [{"id": 1, "configuration_name": "desktop"}, {"id": 2, "configuration_name": "compact"}]
        self.assertEqual(["CHOOSE_TEST_POINT"], self.reasons(self.draft()))

    def test_steps_must_match_the_case(self):
        self.test["attempts"][0]["steps"].append(step("3: extra"))
        self.assertEqual(["STEP_TITLES_DO_NOT_MATCH_THE_CASE"], self.reasons(self.draft()))
        self.test["attempts"][0]["steps"] = [s for s in STEPS if "A1.1" not in s["title"]]
        document = self.draft()
        self.assertEqual(["STEPS_OR_ASSERTIONS_NOT_OBSERVED"], self.reasons(document))
        self.assertEqual([1], document["draft"]["to_resolve"][0]["detail"]["expected_results_without_assertion"])

    def test_a_test_that_stopped_early_needs_an_earlier_mapping_of_the_same_script(self):
        complete = self.draft()
        stopped = copy.deepcopy(self.test)
        stopped["attempts"][0].update(status="failed", steps=STEPS[:5])  # A2.2 never ran, and nothing else says so
        self.assertEqual(["RUN_STOPPED_EARLY"], self.reasons(self.draft(stopped)))
        self.assertEqual(complete["bindings"], self.draft(stopped, previous=[complete])["bindings"])
        complete["bindings"][0]["automation_sha256"] = "t" * 64
        self.assertEqual(["RUN_STOPPED_EARLY"], self.reasons(self.draft(stopped, previous=[complete])))

    def test_a_case_whose_test_is_left_to_resolve_has_a_test(self):
        stopped = copy.deepcopy(self.test)
        stopped["attempts"][0]["status"] = "failed"  # every step ran and the last assertion failed: the usual failure
        without = {**copy.deepcopy(CASE), "id": 4, "title": "Nobody wrote it", "ftd": {"case_id": "TC-004"}}
        document = self.draft(stopped, cases=[self.case, without])
        self.assertEqual((["RUN_STOPPED_EARLY"], []), (self.reasons(document), document["bindings"]))
        self.assertEqual([4], document["draft"]["cases_without_a_test"])

    def test_an_actor_the_case_does_not_name_is_reported_not_declared(self):
        self.test["attempts"][0]["annotations"][0]["description"] = "ADMIN"
        document = self.draft()
        self.assertNotIn("actor", document["bindings"][0])
        self.assertEqual(["ACTOR_NOT_IN_THE_CASE"], self.reasons(document))


if __name__ == "__main__":
    unittest.main()
