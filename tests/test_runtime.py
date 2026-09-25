from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ado  # noqa: E402
import fidelity  # noqa: E402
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


class FakeOpener:
    """Stands in for urlopen: serves paths from a dict, records every method."""

    PREFIX = "/o/Demo/_apis/"

    def __init__(self, routes: dict[str, list[dict] | dict]):
        self.routes = routes
        self.methods: list[str] = []

    def __call__(self, request, timeout=None):
        self.methods.append(request.get_method())
        path = urllib.parse.urlparse(request.full_url).path[len(self.PREFIX):]
        value = self.routes[path]
        body = value if isinstance(value, dict) else {"value": value}
        return FakeResponse(json.dumps(body).encode("utf-8"))


class FakeResponse(io.BytesIO):
    headers: dict[str, str] = {}


class StaticCredential:
    def authorization_header(self) -> str:
        return "Bearer test"


def plan_client(client_class=None):
    opener = FakeOpener(
        {
            "testplan/plans/7": PLAN["plan"],
            "testplan/Plans/7/suites": PLAN["suites"],
            **{
                f"testplan/Plans/7/Suites/{sid}/TestCase": entries
                for sid, entries in PLAN["suite_test_cases"].items()
            },
        }
    )
    client_class = client_class or ado.AzureReadClient
    client = client_class(
        "https://dev.azure.com/o", "Demo", StaticCredential(), opener=opener
    )
    return client, opener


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
        client, fake = plan_client()

        whole = client.fetch_cases(7)
        self.assertEqual(2, len(whole["test_cases"]))

        one = client.fetch_cases(7, suite_id=10)
        self.assertEqual([100], [c["id"] for c in one["test_cases"]])
        self.assertEqual(10, one["source"]["suite_id"])

        with self.assertRaises(ado.AzureDevOpsError):
            client.fetch_cases(7, suite_id=999)
        self.assertEqual({"GET"}, set(fake.methods))


class ReadOnlyPathTests(unittest.TestCase):
    def test_read_client_has_no_write_surface(self) -> None:
        client, _ = plan_client()
        for name in ("_send", "request", "create_run", "add_results",
                     "attach_result_file", "complete_run"):
            self.assertFalse(hasattr(client, name), name)

    def test_fetch_issues_only_gets_even_on_the_write_client(self) -> None:
        client, opener = plan_client(ado.AzureWriteClient)
        client.fetch_cases(7)
        self.assertEqual({"GET"}, set(opener.methods))

    def test_write_client_rejects_non_publishing_methods(self) -> None:
        client, opener = plan_client(ado.AzureWriteClient)
        for method in ("DELETE", "PUT", "GET"):
            with self.assertRaises(ado.AzureDevOpsError):
                client._send(method, "test/runs", query={}, body={})
        self.assertEqual([], opener.methods)


class FakeCompleted:
    def __init__(self, stdout: str, returncode: int = 0) -> None:
        self.stdout = stdout
        self.stderr = ""
        self.returncode = returncode


class AuthenticationTests(unittest.TestCase):
    def test_azure_cli_resolves_windows_shim_and_uses_argv(self) -> None:
        calls = []

        def runner(argv, **kwargs):
            calls.append((argv, kwargs))
            return FakeCompleted("secret-token\n")

        shim = r"C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin\az.cmd"
        with mock.patch.object(ado.shutil, "which", return_value=shim) as which:
            credential = ado.AzureCliCredential(runner=runner)
            self.assertEqual("Bearer secret-token", credential.authorization_header())
            self.assertEqual("Bearer secret-token", credential.authorization_header())

        which.assert_called_with("az")
        self.assertEqual(1, len(calls), "token is cached in memory")
        argv, kwargs = calls[0]
        self.assertIsInstance(argv, list)
        self.assertEqual(shim, argv[0])
        self.assertIn(ado.AZURE_DEVOPS_RESOURCE, argv)
        self.assertNotIn("shell", kwargs)
        self.assertNotIn("secret-token", repr(credential.__dict__.keys()))

    def test_azure_cli_missing_or_logged_out(self) -> None:
        with mock.patch.object(ado.shutil, "which", return_value=None):
            with self.assertRaises(ado.AzureDevOpsError):
                ado.AzureCliCredential(runner=None).authorization_header()
        with mock.patch.object(ado.shutil, "which", return_value="/usr/bin/az"):
            credential = ado.AzureCliCredential(runner=lambda *a, **k: FakeCompleted("", 1))
            with self.assertRaises(ado.AzureDevOpsError):
                credential.authorization_header()

    def test_interactive_credential_is_created_once_and_reused(self) -> None:
        created = []

        class Browser:
            def __init__(self) -> None:
                created.append(self)
                self.scopes = []

            def get_token(self, scope):
                self.scopes.append(scope)
                return mock.Mock(token="t")

        credential = ado.InteractiveCredential(factory=Browser)
        for _ in range(3):
            self.assertEqual("Bearer t", credential.authorization_header())
        self.assertEqual(1, len(created))
        self.assertEqual([f"{ado.AZURE_DEVOPS_RESOURCE}/.default"] * 3, created[0].scopes)

    def test_config_selects_credential(self) -> None:
        azure = {"auth_type": "pat", "token_env": "FTE_TEST_PAT"}
        self.assertIsInstance(ado.credential_from_config(azure), ado.EnvironmentTokenCredential)
        self.assertIsInstance(
            ado.credential_from_config(azure, "azure-cli"), ado.AzureCliCredential
        )
        self.assertIsInstance(
            ado.credential_from_config(azure, "interactive"), ado.InteractiveCredential
        )
        with self.assertRaises(ado.AzureDevOpsError):
            ado.credential_from_config({"auth_type": "password"})
        with mock.patch.dict(ado.os.environ, {"FTE_TEST_PAT": "x"}):
            header = ado.credential_from_config(azure).authorization_header()
        self.assertTrue(header.startswith("Basic "))


STEPS_XML = (
    '<steps id="0" last="3">'
    '<step id="2" type="ValidateStep">'
    '<parameterizedString isformatted="true">Open &lt;b&gt;cart&lt;/b&gt;</parameterizedString>'
    '<parameterizedString isformatted="true">Cart is shown</parameterizedString>'
    '<description/></step>'
    '<compref id="3" ref="555" />'
    '</steps>'
)


class RawPreservationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.description = "<h3>Preconditions</h3><ul><li>A &amp; B</li></ul>"
        entry = suite_entry(
            100,
            "Pay",
            9,
            900,
            **{
                "System.Description": self.description,
                "System.Tags": "ftd-managed; smoke",
                "Microsoft.VSTS.TCM.Steps": STEPS_XML,
                "Microsoft.VSTS.Common.Priority": 2,
                "Microsoft.VSTS.TCM.Parameters": (
                    '<parameters><param name="user" bind="default"/></parameters>'
                ),
                "Microsoft.VSTS.TCM.LocalDataSource": (
                    "<NewDataSet><Table1><user>ana</user></Table1></NewDataSet>"
                ),
                "System.Rev": 4,
            },
        )
        self.case = ado.normalize_case(entry, plan_id=7, suite={"id": 9, "name": "S"})

    def test_raw_fields_are_kept_verbatim(self) -> None:
        raw = self.case["raw"]
        self.assertEqual(100, raw["work_item_id"])
        self.assertEqual(4, raw["revision"])
        self.assertEqual(self.description, raw["fields"]["System.Description"])
        self.assertEqual(STEPS_XML, raw["fields"]["Microsoft.VSTS.TCM.Steps"])
        self.assertIn("Microsoft.VSTS.TCM.AutomationStatus", raw["fields"])

    def test_normalized_view_of_the_same_fields(self) -> None:
        self.assertEqual("Preconditions\nA & B", self.case["description"])
        self.assertEqual(2, self.case["priority"])
        self.assertEqual(4, self.case["revision"])
        self.assertEqual(["ftd-managed", "smoke"], self.case["tags"])
        self.assertEqual(["user"], self.case["parameters"])
        self.assertEqual([{"user": "ana"}], self.case["parameter_values"])

    def test_steps_keep_position_azure_id_and_shared_steps(self) -> None:
        first, shared = self.case["steps"]
        self.assertEqual((1, 2, "Open cart"), (first["index"], first["step_id"], first["action"]))
        self.assertEqual("Cart is shown", first["expected"])
        self.assertEqual(("shared_steps", 555), (shared["kind"], shared["shared_steps_id"]))


FTD_DESCRIPTION = (
    "<h3>Preconditions</h3><ul><li>ADMIN_A is signed in.</li></ul>"
    "<h3>Test data</h3><ul><li>ADMIN_A: admin of ACCOUNT_A</li>"
    "<li>BOX_A: box with tag &lt;EPC_A&gt;</li></ul>"
    "<h3>Cleanup</h3><ul><li>Delete BOX_A.</li></ul>"
    "<h3>State contract</h3><ul><li>SELF_CLEANING</li></ul>"
    "<h3>Request contract</h3><ul><li>method: POST</li>"
    "<li>endpoint: /api/v1/scan/</li>"
    "<li>parameters: [&#x27;reader=PORTAL_A&#x27;]</li></ul>"
    "<h3>Execution variants</h3><ul>"
    "<li>PHYSICAL_DEVICE: pass BOX_A through PORTAL_A: exit side</li></ul>"
    "<h3>Required resources</h3><ul><li>PORTAL_A installed</li></ul>"
    "<h3>Environment</h3><ul><li>portals integrated with the API</li></ul>"
    "<h3>Notes</h3><p>free text</p>"
)


class FtdDescriptionTests(unittest.TestCase):
    def setUp(self) -> None:
        entry = suite_entry(
            100,
            "Scan",
            9,
            900,
            **{
                "System.Description": FTD_DESCRIPTION,
                "System.Tags": "ftd-managed; ftd-key:canonical:TC-042; RN001",
            },
        )
        self.case = ado.normalize_case(entry, plan_id=7, suite={"id": 9, "name": "S"})

    def test_sections_are_parsed_and_raw_is_kept(self) -> None:
        self.assertEqual(["ADMIN_A is signed in."], self.case["preconditions"])
        self.assertEqual(["Delete BOX_A."], self.case["cleanup"])
        self.assertEqual(FTD_DESCRIPTION, self.case["raw"]["fields"]["System.Description"])
        self.assertEqual({"Notes": ["free text"]}, self.case["other_description_sections"])

    def test_absent_section_is_none(self) -> None:
        self.assertIsNone(self.case["postconditions"])
        empty = ado.parse_description_sections("<h3>Cleanup</h3><ul></ul>")
        self.assertEqual([], empty["cleanup"])

    def test_test_data_keeps_names_and_escaped_text(self) -> None:
        self.assertEqual(
            [
                {"name": "ADMIN_A", "description": "admin of ACCOUNT_A"},
                {"name": "BOX_A", "description": "box with tag <EPC_A>"},
            ],
            self.case["test_data"],
        )

    def test_execution_contract_sections(self) -> None:
        execution = self.case["execution"]
        self.assertEqual("SELF_CLEANING", execution["state_contract"])
        self.assertEqual(
            {"method": "POST", "endpoint": "/api/v1/scan/", "parameters": "['reader=PORTAL_A']"},
            execution["request_contract"],
        )
        self.assertEqual(
            [{"kind": "PHYSICAL_DEVICE", "description": "pass BOX_A through PORTAL_A: exit side"}],
            execution["variants"],
        )
        self.assertEqual(["PORTAL_A installed"], execution["required_resources"])
        self.assertEqual(
            ["portals integrated with the API"], execution["environment_requirements"]
        )

    def test_plain_description_has_no_sections(self) -> None:
        entry = suite_entry(1, "Plain", 9, 1, **{"System.Description": "<div>Just text</div>"})
        case = ado.normalize_case(entry, plan_id=7, suite={"id": 9})
        self.assertEqual("Just text", case["description"])
        self.assertIsNone(case["preconditions"])
        self.assertIsNone(case["execution"]["request_contract"])


class FtdIdentityTests(unittest.TestCase):
    def test_canonical_key(self) -> None:
        identity = ado.parse_ftd_identity(["ftd-managed", "ftd-key:canonical:TC-042"])
        self.assertEqual(
            ("canonical:TC-042", "TC-042", "CANONICAL", True, []),
            (identity["ftd_key"], identity["ftd_id"], identity["source_kind"],
             identity["managed"], identity["diagnostics"]),
        )

    def test_chaos_scoped_key(self) -> None:
        identity = ado.parse_ftd_identity(["ftd-key:chaos:chaos-001:CH-003"])
        self.assertEqual(("CH-003", "CHAOS", "chaos-001"),
                         (identity["ftd_id"], identity["source_kind"], identity["chaos_run_id"]))

    def test_missing_malformed_and_ambiguous_keys_are_diagnostics(self) -> None:
        self.assertEqual(["FTD_KEY_MISSING"], ado.parse_ftd_identity(["smoke"])["diagnostics"])
        malformed = ado.parse_ftd_identity(["ftd-key:TC 42"])
        self.assertEqual(["FTD_KEY_MALFORMED"], malformed["diagnostics"])
        self.assertEqual("TC 42", malformed["ftd_key"])
        self.assertIsNone(malformed["ftd_id"])
        ambiguous = ado.parse_ftd_identity(["ftd-key:canonical:TC-1", "ftd-key:canonical:TC-2"])
        self.assertEqual(["FTD_KEY_AMBIGUOUS"], ambiguous["diagnostics"])

    def test_title_is_never_used_as_identity(self) -> None:
        entry = suite_entry(5, "TC-042 Scan", 9, 1)
        case = ado.normalize_case(entry, plan_id=7, suite={"id": 9})
        self.assertIsNone(case["ftd"]["ftd_key"])
        self.assertIsNone(case["ftd"]["ftd_id"])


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


class ResultContractTests(unittest.TestCase):
    CASES = {"test_cases": [{"id": 72, "steps": [
        {"index": 1, "action": "Open", "expected": "Page"},
        {"index": 2, "action": "Click", "expected": "Tree"},
    ], "point_assignments": [{"id": 10, "configuration_id": 1}]}]}

    def test_typed_and_plain_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            shot = Path(temp) / "step-2.png"
            trace = Path(temp) / "trace.zip"
            shot.write_bytes(b"png")
            trace.write_bytes(b"zip")
            result = {
                "test_case_id": 72, "status": "FAIL", "failed_step": 2,
                "observed": "Tree did not load", "duration_ms": 900,
                "artifacts": [str(shot), {"path": str(trace), "kind": "trace"}],
            }
            errors, warnings = fte.validate_results(self.CASES, {"results": [result]})
            self.assertEqual(([], []), (errors, warnings))
            kinds = [a["kind"] for a in fte.result_artifacts(result)]
            self.assertEqual(["screenshot", "trace"], kinds)

    def test_unknown_kind_and_reason_alias(self) -> None:
        result = {"test_case_id": 72, "status": "BLOCKED", "reason": "No base URL",
                  "artifacts": [{"path": "missing.log", "kind": "hologram"}]}
        errors, warnings = fte.validate_results(self.CASES, {"results": [result]})
        self.assertEqual([], errors)
        self.assertTrue(any("unknown artifact kind" in w for w in warnings))
        self.assertFalse(any("no summary" in w for w in warnings))

    def test_failure_message_names_step_and_expected(self) -> None:
        case = self.CASES["test_cases"][0]
        enriched = fte.enrich_result(case, {"test_case_id": 72, "status": "FAIL",
                                            "failed_step": 2, "observed": "Blank page",
                                            "technical_error": "Timeout 30000ms"})
        (_, body), = ado.azure_result_rows(case, enriched)
        self.assertEqual("Failed", body["outcome"])
        self.assertEqual("Step 2 expected: Tree\n\nBlank page\n\nTimeout 30000ms",
                         body["errorMessage"])


def ftd_package_case(**overrides):
    case = {
        "export_key": "canonical:TC-042",
        "local_id": "TC-042",
        "source_kind": "CANONICAL",
        "chaos_run_id": None,
        "title": "Scan",
        "priority": "HIGH",
        "status": "READY",
        "preconditions": ["ADMIN_A is signed in."],
        "test_data": [
            {"name": "ADMIN_A", "description": "admin of ACCOUNT_A"},
            {"name": "BOX_A", "description": "box with tag <EPC_A>"},
        ],
        "steps": [{"action": "Open cart", "expected_result": "Cart is shown"}],
        "postconditions": [],
        "cleanup": ["Delete BOX_A."],
        "state_contract": "SELF_CLEANING",
        "request_contract": {
            "method": "POST",
            "endpoint": "/api/v1/scan/",
            "parameters": ["reader=PORTAL_A"],
            "fixture_pool": None,
        },
        "execution_variants": [
            {"kind": "PHYSICAL_DEVICE", "description": "pass BOX_A through PORTAL_A: exit side"}
        ],
        "required_resources": ["PORTAL_A installed"],
        "environment_requirements": ["portals integrated with the API"],
        "automation_suitability": "HIGH",
        "automation_readiness": "READY",
        "readiness_blockers": [],
        "automation_layer": "UI",
        "automation_tool_hint": "NONE",
        "requirement_refs": ["RN001"],
        "related_test_cases": [],
        "execution_tags": ["RN001"],
    }
    case.update(overrides)
    return case


def azure_readback(**fields):
    base = {
        "System.Description": FTD_DESCRIPTION,
        "System.Tags": "ftd-managed; ftd-key:canonical:TC-042; RN001",
        "Microsoft.VSTS.TCM.Steps": STEPS_XML,
        "Microsoft.VSTS.Common.Priority": 2,
    }
    base.update(fields)
    return {
        "project": "Demo",
        "plan": {"id": 7, "name": "Plan"},
        "suite_id": None,
        "suites": [{"id": 9, "name": "RF001"}],
        "suite_test_cases": {"9": [suite_entry(100, "Scan", 9, 900, **base)]},
    }


PACKAGE = {"suites": [{"suite_name": "RF001", "test_case_refs": ["canonical:TC-042"]}]}


class FidelityTests(unittest.TestCase):
    def compare(self, ftd_case=None, **azure_fields):
        cases = ado.build_cases_document(azure_readback(**azure_fields))
        report = fidelity.compare(
            cases, {**PACKAGE, "test_cases": [ftd_case or ftd_package_case()]}
        )
        self.assertEqual(1, report["summary"]["compared"])
        return {k: v["label"] for k, v in report["cases"][0]["fields"].items()}, report

    def test_labels_for_a_faithful_readback(self) -> None:
        labels, _ = self.compare()
        for field in ("identity", "title", "preconditions", "test_data", "cleanup",
                      "state_contract", "execution_variants", "required_resources",
                      "environment", "expected_results", "suite_memberships",
                      "execution_tags", "postconditions"):
            self.assertEqual("EXACT", labels[field], field)
        self.assertEqual("TRANSFORMED", labels["priority"])
        self.assertEqual("TRANSFORMED", labels["request_contract"])
        self.assertEqual("TRANSFORMED", labels["traceability.requirements"])

    def test_steps_markup_is_transformed(self) -> None:
        labels, _ = self.compare(ftd_package_case(
            steps=[{"action": "Open  cart", "expected_result": "Cart is shown"}]))
        self.assertEqual("TRANSFORMED", labels["steps"])

    def test_unpublished_automation_metadata_is_missing(self) -> None:
        labels, report = self.compare()
        for field in ("automation.suitability", "automation.readiness",
                      "automation.layer", "automation.tool_hint"):
            self.assertEqual("MISSING", labels[field], field)
        self.assertEqual("EXACT", labels["automation.readiness_blockers"])
        self.assertEqual(1, report["summary"]["by_field"]["automation.layer"]["MISSING"])

    def test_automation_metadata_is_recovered_when_azure_carries_it(self) -> None:
        tags = "ftd-key:canonical:TC-042; RN001; automation.layer:UI"
        labels, _ = self.compare(**{"System.Tags": tags})
        self.assertEqual("EXACT", labels["automation.layer"])

    def test_partial_and_missing(self) -> None:
        description = FTD_DESCRIPTION.replace("<li>Delete BOX_A.</li>", "")
        description = description.replace(
            "<h3>Preconditions</h3><ul><li>ADMIN_A is signed in.</li></ul>", "")
        labels, _ = self.compare(**{"System.Description": description,
                                    "Microsoft.VSTS.Common.Priority": 4})
        self.assertEqual("MISSING", labels["preconditions"])
        self.assertEqual("MISSING", labels["cleanup"])
        self.assertEqual("PARTIAL", labels["priority"])

    def test_unmatched_cases_are_listed_not_matched_by_title(self) -> None:
        cases = ado.build_cases_document(azure_readback(**{"System.Tags": "smoke"}))
        report = fidelity.compare(cases, {**PACKAGE, "test_cases": [ftd_package_case()]})
        self.assertEqual(0, report["summary"]["compared"])
        self.assertEqual(["canonical:TC-042"], [c["ftd_key"] for c in report["unmatched_ftd"]])
        self.assertEqual([100], [c["work_item_id"] for c in report["unmatched_azure"]])

    def test_inspect_from_saved_raw_writes_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fte.save_json(root / "azure-raw.json", azure_readback())
            fte.save_json(root / "package.json", {**PACKAGE, "test_cases": [ftd_package_case()]})
            args = fte.build_parser().parse_args([
                "inspect", "--raw", str(root / "azure-raw.json"),
                "--ftd-package", str(root / "package.json"), "--out", str(root / "out"),
            ])
            with mock.patch("sys.stdout", new=io.StringIO()):
                self.assertEqual(0, args.func(args))
            written = sorted(p.name for p in (root / "out").iterdir())
            self.assertEqual(["cases.json", "fidelity.json", "fidelity.md", "readiness.json"], written)
            self.assertIn("automation.layer", (root / "out" / "fidelity.md").read_text("utf-8"))


def readiness_case(steps, **overrides):
    case = {
        "id": 1,
        "title": "t",
        "steps": [
            {"index": n, "kind": "step", "action": a, "expected": e}
            for n, (a, e) in enumerate(steps, 1)
        ],
        "preconditions": ["ADMIN_A is signed in."],
        "test_data": [{"name": "ADMIN_A", "description": "admin; owns BOX_A"}],
        "execution": {"state_contract": "REQUIRES_FIXTURE_RESET"},
    }
    case.update(overrides)
    return case


class ReadinessDiagnosticTests(unittest.TestCase):
    def classify(self, *steps, **overrides):
        return fte.diagnose_readiness(readiness_case(steps, **overrides))

    def test_ui_case_is_candidate_and_harness_needs_are_not_contract_gaps(self) -> None:
        item = self.classify(("As ADMIN_A, open Assets and click Add.", "The form is shown."))
        self.assertEqual("PLAYWRIGHT_CANDIDATE", item["classification"])
        self.assertEqual([], item["tc_contract_gaps"])
        self.assertIn("selectors", item["automation_harness_gaps"])
        self.assertIn("base_url", item["automation_harness_gaps"])
        self.assertIn("credentials:ADMIN_A", item["automation_harness_gaps"])
        self.assertIn("fixture_reset", item["automation_harness_gaps"])

    def test_missing_expected_result_blocks_by_contract(self) -> None:
        item = self.classify(("Open Assets.", "Assets list."), ("Click Add.", ""))
        self.assertEqual("BLOCKED_BY_TC_CONTRACT", item["classification"])
        self.assertEqual(["STEP_2_WITHOUT_EXPECTED_RESULT"], item["tc_contract_gaps"])
        self.assertEqual("BLOCKED_BY_TC_CONTRACT",
                         fte.diagnose_readiness(readiness_case([]))["classification"])

    def test_physical_action_versus_device_noun(self) -> None:
        physical = self.classify(("Carry BOX_A physically through the reader.", "Read is sent."))
        self.assertEqual("PHYSICAL", physical["classification"])
        noun = self.classify(("Select the RFID portal in the modal.", "Portal is selected."))
        self.assertEqual("PLAYWRIGHT_CANDIDATE", noun["classification"])

    def test_api_candidate_from_steps_or_request_contract(self) -> None:
        by_step = self.classify(("Send POST to /api/v1/scan/ with EPC_X.", "HTTP 200."))
        self.assertEqual("API_CANDIDATE", by_step["classification"])
        by_contract = self.classify(
            ("Send the read.", "Accepted."),
            execution={"request_contract": {"method": "POST"}},
        )
        self.assertEqual("API_CANDIDATE", by_contract["classification"])

    def test_special_harness_and_load(self) -> None:
        self.assertEqual("NEEDS_HARNESS", self.classify(
            ("On the handheld, open the query.", "Screen loads."))["classification"])
        self.assertEqual("LOAD", self.classify(
            ("Run a load test with 100 reads.", "All accepted."))["classification"])

    def test_undefined_test_data_is_reported_without_demoting(self) -> None:
        item = self.classify(("As ADMIN_A, open BOX_A and ORDER_Z.", "Order shown."))
        self.assertEqual(["UNDEFINED_TEST_DATA:ORDER_Z"], item["tc_contract_gaps"])
        self.assertEqual("PLAYWRIGHT_CANDIDATE", item["classification"])

    def test_shared_steps_are_unknown(self) -> None:
        case = readiness_case([("Open.", "Shown.")])
        case["steps"].append({"index": 2, "kind": "shared_steps", "shared_steps_id": 9,
                              "action": "", "expected": ""})
        self.assertEqual("UNKNOWN", fte.diagnose_readiness(case)["classification"])

    def test_report_counts_every_label(self) -> None:
        report = fte.readiness_report({"test_cases": [readiness_case([("Open.", "Shown.")])]})
        self.assertEqual(set(fte.READINESS), set(report["summary"]["classification"]))
        self.assertEqual(1, report["summary"]["classification"]["PLAYWRIGHT_CANDIDATE"])


if __name__ == "__main__":
    unittest.main()
