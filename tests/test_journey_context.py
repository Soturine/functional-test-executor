"""JF-01 (journey fidelity visibility) and JF-02 (execution context binding) on the v2 evidence path.

The runtime does not decide whether a direct navigation is allowed: that is the reviewer's judgment against
the approved case. It records, per step, the native actions Playwright reports, marks steps that navigate
directly, puts those facts in front of the reviewer, and binds the declared actor to what the run observed.
Synthetic evidence in the reporter's real shape (titles as Playwright 1.64 reports them)."""
from __future__ import annotations

import json
import unittest

from test_assertion_evidence import AssertionEvidenceTests, steps

import native_evidence  # noqa: E402


def navigating_steps():
    """Step 2 opens the page directly ("Navigate") instead of acting through the interface."""
    out = steps()
    for item in out:
        if item["title"] == "Fill":
            item["title"] = "Navigate"
    return out


class JourneyVisibilityTests(AssertionEvidenceTests):
    def test_each_step_records_its_native_actions(self):
        _, row = self.status()
        actions = {s["index"]: s["actions"] for s in row["steps"]}
        self.assertEqual({1: ["Click"], 2: ["Fill"]}, actions)

    def test_a_navigating_step_is_signalled_without_blocking(self):
        self.attempts[0]["steps"] = navigating_steps()
        status, row = self.status()
        self.assertEqual("PASS", status)  # the reviewer judged the route faithful; the signal stays visible
        flags = [f for it in row["verification"]["iterations"] for f in it["flags"] if f["code"] == "STEP_NAVIGATES"]
        self.assertEqual([(2, False)], [(f["step"], f["blocking"]) for f in flags])

    def test_a_shortcut_the_reviewer_rejects_is_never_pass(self):
        self.attempts[0]["steps"] = navigating_steps()
        self.review_item["steps"]["2"] = {"verdict": "NOT_FAITHFUL",
                                          "rationale": "the case requires opening the form through the menu"}
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("REVIEW_STEP_NOT_FAITHFUL", self.codes(row))

    def test_the_review_template_shows_the_actions_per_step(self):
        self.attempts[0]["steps"] = navigating_steps()
        cases, _ = self.write()
        mapping = json.loads((self.root / "mapping.json").read_text(encoding="utf-8"))
        case_map = {c["id"]: c for c in json.loads(cases.read_text(encoding="utf-8"))["test_cases"]}
        template = native_evidence.review_template(case_map, mapping, self.root / "evidence.json",
                                                   __import__("evidence").case_digest)
        steps_ = template["items"][0]["steps"]
        self.assertEqual(["Navigate"], steps_["2"]["observed_actions"])
        self.assertIn("recorded_annotations", template["items"][0])
        self.assertEqual("UNREVIEWED", steps_["2"]["verdict"])

    def test_older_navigation_titles_are_recognised(self):
        self.assertTrue(native_evidence.NAVIGATION.match('page.goto("/reservations")'))
        self.assertFalse(native_evidence.NAVIGATION.match("Click"))


class ExecutionContextTests(AssertionEvidenceTests):
    def test_declared_actor_must_be_observed(self):
        self.binding["actor"] = "LIBRARIAN"
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("ACTOR_NOT_OBSERVED", self.codes(row))

    def test_wrong_actor_blocks_pass(self):
        self.binding["actor"] = "LIBRARIAN"
        self.attempts[0]["annotations"].append({"type": "fte:actor", "description": "MEMBER"})
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("WRONG_ACTOR", self.codes(row))

    def test_observed_actor_passes_and_is_recorded(self):
        self.binding["actor"] = "LIBRARIAN"
        self.attempts[0]["annotations"].append({"type": "fte:actor", "description": "LIBRARIAN"})
        status, row = self.status()
        self.assertEqual("PASS", status)
        context = row["verification"]["iterations"][0]["execution_context"]
        self.assertEqual({"declared": "LIBRARIAN", "observed": "LIBRARIAN"}, context["actor"])
        self.assertEqual({"declared": "build-1", "observed": "build-1"}, context["build"])

    def test_a_multi_actor_case_needs_exactly_its_actors(self):
        self.binding["actor"] = ["AUDITOR_B", "CLERK_A"]
        self.attempts[0]["annotations"] += [{"type": "fte:actor", "description": "AUDITOR_B"},
                                            {"type": "fte:actor", "description": "CLERK_A"}]
        self.assertEqual("PASS", self.status()[0])
        self.attempts[0]["annotations"].append({"type": "fte:actor", "description": "ADMIN"})
        status, row = self.status()
        self.assertEqual("INCONCLUSIVE", status)
        self.assertIn("WRONG_ACTOR", self.codes(row))

    def test_a_later_actor_missing_after_a_failure_does_not_hide_the_failure(self):
        # found on the real Q1 run: the product failed before the second actor could act
        self.binding["actor"] = ["AUDITOR_B", "CLERK_A"]
        self.attempts[0]["annotations"].append({"type": "fte:actor", "description": "AUDITOR_B"})
        self.attempts[0]["status"] = "failed"
        self.attempts[0]["steps"] = steps(a2_error="expect(received).toBe(expected) failed")
        self.review_item.update(verdict="FAIL", diagnosis={"classification": "PRODUCT_DEFECT"})
        status, row = self.status()
        self.assertEqual("FAIL", status)
        flag = next(f for it in row["verification"]["iterations"] for f in it["flags"] if f["code"] == "ACTOR_NOT_OBSERVED")
        self.assertEqual((["CLERK_A"], False), (flag["detail"], flag["blocking"]))

    def test_unobserved_values_are_unknown_not_copied(self):
        _, row = self.status()
        context = row["verification"]["iterations"][0]["execution_context"]
        self.assertEqual({"declared": "UNKNOWN", "observed": "UNKNOWN"}, context["actor"])
        self.assertEqual("UNKNOWN", context["browser_channel"])
        self.assertEqual(1, context["attempts"])

    def test_wrong_actor_does_not_hide_a_verified_failure_before_it(self):
        # an actor mismatch is not tied to a step: it keeps a FAIL from being verified as well
        self.binding["actor"] = "LIBRARIAN"
        self.attempts[0]["annotations"].append({"type": "fte:actor", "description": "MEMBER"})
        self.attempts[0]["status"] = "failed"
        self.attempts[0]["steps"] = steps(a2_error="expect(locator).toHaveCount(1) failed")
        self.review_item.update(verdict="FAIL", diagnosis={"classification": "PRODUCT_DEFECT"})
        status, _ = self.status()
        self.assertNotEqual("FAIL", status)


def load_tests(loader, tests, pattern):
    """Only the tests defined here; the inherited ones already run in test_assertion_evidence."""
    suite = unittest.TestSuite()
    for case in (JourneyVisibilityTests, ExecutionContextTests):
        suite.addTests(case(name) for name in vars(case) if name.startswith("test_"))
    return suite

if __name__ == "__main__":
    unittest.main()
