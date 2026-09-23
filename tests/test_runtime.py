from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ado  # noqa: E402
import fte  # noqa: E402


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
