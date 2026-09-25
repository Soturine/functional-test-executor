from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ado  # noqa: E402
import fte  # noqa: E402


def suite_entry(case_id: int, title: str, suite_id: int, point_id: int, **fields):
    work_item_fields = [{"System.Title": title}]
    work_item_fields += [{name: value} for name, value in fields.items()]
    return {
        "workItem": {"id": case_id, "name": title, "workItemFields": work_item_fields},
        "pointAssignments": [
            {"id": point_id, "configurationId": 1, "configurationName": "Chrome"}
        ],
        "order": 1,
    }


PLAN = {
    "project": "Demo",
    "plan": {"id": 7, "name": "Plan"},
    "suite_id": None,
    "suites": [
        {"id": 8, "name": "Root"},
        {"id": 9, "name": "Checkout", "parentSuite": {"id": 8}},
        {"id": 10, "name": "Security", "parentSuite": {"id": 8}},
    ],
    "suite_test_cases": {
        "8": [],
        "9": [suite_entry(100, "Pay", 9, 900), suite_entry(101, "Refund", 9, 901)],
        "10": [suite_entry(100, "Pay", 10, 1000)],
    },
}


class FakeResponses:
    """Serves GET paths from a dict and records every method used."""

    def __init__(self, routes: dict[str, list[dict]]):
        self.routes = routes
        self.methods: list[str] = []

    def __call__(self, method, path, *, query=None, body=None):
        self.methods.append(method)
        value = self.routes[path]
        if isinstance(value, dict):
            return value, {}
        return {"value": value}, {}


class PlanReadTests(unittest.TestCase):
    def test_plan_wide_read_dedupes_and_keeps_memberships(self) -> None:
        document = ado.build_cases_document(PLAN)
        cases = {case["id"]: case for case in document["test_cases"]}

        self.assertEqual([100, 101], sorted(cases))
        self.assertEqual(3, len(document["source"]["suites"]))
        self.assertEqual(
            ["Checkout", "Security"],
            [m["suite_name"] for m in cases[100]["suites"]],
        )
        self.assertEqual(
            [900, 1000], [p["id"] for p in cases[100]["point_assignments"]]
        )
        self.assertEqual(["Checkout"], [m["suite_name"] for m in cases[101]["suites"]])

    def test_read_plan_visits_every_suite_or_one_explicit_suite(self) -> None:
        client = ado.AzureDevOpsClient("https://dev.azure.com/o", "Demo", "t")
        fake = FakeResponses(
            {
                "testplan/plans/7": PLAN["plan"],
                "testplan/Plans/7/suites": PLAN["suites"],
                **{
                    f"testplan/Plans/7/Suites/{sid}/TestCase": entries
                    for sid, entries in PLAN["suite_test_cases"].items()
                },
            }
        )
        client.request = fake

        whole = client.fetch_cases(7)
        self.assertEqual(2, len(whole["test_cases"]))

        one = client.fetch_cases(7, suite_id=10)
        self.assertEqual([100], [c["id"] for c in one["test_cases"]])
        self.assertEqual(10, one["source"]["suite_id"])

        with self.assertRaises(ado.AzureDevOpsError):
            client.fetch_cases(7, suite_id=999)
        self.assertEqual({"GET"}, set(fake.methods))


class AzureNormalizationTests(unittest.TestCase):
    def test_parse_steps(self) -> None:
        raw = (
            '<steps id="0" last="2">'
            '<step id="1" type="ActionStep">'
            '<parameterizedString isformatted="true">&lt;DIV&gt;Open login&lt;/DIV&gt;</parameterizedString>'
            '<parameterizedString isformatted="true">&lt;DIV&gt;Login is visible&lt;/DIV&gt;</parameterizedString>'
            '</step>'
            '<step id="2" type="ActionStep">'
            '<parameterizedString isformatted="true">Submit&lt;br/&gt;credentials</parameterizedString>'
            '<parameterizedString isformatted="true">Dashboard</parameterizedString>'
            '</step>'
            '</steps>'
        )
        steps = ado.parse_steps(raw)
        self.assertEqual(2, len(steps))
        self.assertEqual("Open login", steps[0]["action"])
        self.assertEqual("Login is visible", steps[0]["expected"])
        self.assertEqual("Submit\ncredentials", steps[1]["action"])

    def test_normalize_fields_accepts_list_shape(self) -> None:
        fields = ado.normalize_work_item_fields(
            [
                {
                    "workItemFieldReference": {
                        "referenceName": "System.Title"
                    },
                    "value": "TC",
                },
                {
                    "fieldName": "System.Tags",
                    "value": "smoke; regression",
                },
            ]
        )
        self.assertEqual("TC", fields["System.Title"])
        self.assertEqual("smoke; regression", fields["System.Tags"])

    def test_azure_rows_use_test_points(self) -> None:
        case = {
            "id": 123,
            "point_assignments": [
                {"id": 10, "configuration_id": 1},
                {"id": 20, "configuration_id": 2},
            ],
        }
        rows = ado.azure_result_rows(
            case,
            {"status": "PASS", "duration_ms": 10},
        )
        self.assertEqual([10, 20], [point for point, _ in rows])
        self.assertTrue(
            all(body["outcome"] == "Passed" for _, body in rows)
        )

    def test_configuration_filters_points(self) -> None:
        case = {
            "id": 123,
            "point_assignments": [
                {"id": 10, "configuration_id": 1},
                {"id": 20, "configuration_id": 2},
            ],
        }
        rows = ado.azure_result_rows(
            case,
            {"status": "FAIL", "configuration_id": 2},
        )
        self.assertEqual([20], [point for point, _ in rows])


class ResultValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cases = {
            "test_cases": [
                {
                    "id": 72,
                    "steps": [
                        {
                            "index": 1,
                            "action": "Open",
                            "expected": "Page",
                        },
                        {
                            "index": 2,
                            "action": "Click",
                            "expected": "Tree",
                        },
                    ],
                }
            ]
        }

    def test_fail_requires_failed_step(self) -> None:
        errors, _ = fte.validate_results(
            self.cases,
            {
                "results": [
                    {
                        "test_case_id": 72,
                        "status": "FAIL",
                    }
                ]
            },
        )
        self.assertTrue(
            any("failed_step" in item for item in errors)
        )

    def test_missing_screenshot_is_warning_not_gate(self) -> None:
        errors, warnings = fte.validate_results(
            self.cases,
            {
                "results": [
                    {
                        "test_case_id": 72,
                        "status": "FAIL",
                        "failed_step": 2,
                        "observed": "Tree did not load",
                        "artifacts": [],
                    }
                ]
            },
        )
        self.assertEqual([], errors)
        self.assertTrue(
            any("screenshot" in item for item in warnings)
        )

    def test_enrich_result_uses_expected_from_tc(self) -> None:
        result = fte.enrich_result(
            self.cases["test_cases"][0],
            {
                "test_case_id": 72,
                "status": "FAIL",
                "failed_step": 2,
            },
        )
        self.assertEqual("Click", result["action"])
        self.assertEqual("Tree", result["expected"])

    def test_validate_existing_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            artifact = Path(temp) / "failure.png"
            artifact.write_bytes(b"png")

            errors, warnings = fte.validate_results(
                self.cases,
                {
                    "results": [
                        {
                            "test_case_id": 72,
                            "status": "FAIL",
                            "failed_step": 2,
                            "observed": "Tree did not load",
                            "artifacts": [str(artifact)],
                        }
                    ]
                },
            )

            self.assertEqual([], errors)
            self.assertEqual([], warnings)


if __name__ == "__main__":
    unittest.main()
