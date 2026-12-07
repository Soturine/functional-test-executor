"""Producer/consumer compatibility: real FTD v2.6.0 wire output, legacy and malformed variants,
Shared Steps, Shared Parameters, iterations and multi-suite/multi-configuration identity.

All data is synthetic. Wire fields come from tests/fixtures/ftd_v2_6_0_wire.json, which
qualification/ftd-compat/generate_fixture.py produced with the producer's own serializer.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ado  # noqa: E402
import evidence  # noqa: E402
import fte  # noqa: E402

WIRE = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_6_0_wire.json").read_text(encoding="utf-8"))


def entry(case_id, fields, points=((5001, 1, "standard"),), rev=1):
    fields = dict(fields)
    fields.setdefault("System.Rev", rev)
    return {"workItem": {"id": case_id, "name": fields.get("System.Title"),
                         "workItemFields": [{k: v} for k, v in fields.items()]},
            "pointAssignments": [{"id": p, "configurationId": c, "configurationName": n} for p, c, n in points],
            "order": 1}


def plan(suites, shared_steps=None, shared_parameters=None):
    doc = {"project": "Synthetic", "organization_url": "https://dev.azure.com/synthetic",
           "plan": {"id": 70, "name": "Library"}, "suite_id": None,
           "suites": [{"id": int(s), "name": f"Suite {s}"} for s in suites],
           "suite_test_cases": {str(s): v for s, v in suites.items()}}
    if shared_steps is not None:
        doc["shared_steps"] = shared_steps
    if shared_parameters is not None:
        doc["shared_parameters"] = shared_parameters
    return doc


def wire(key):
    return next(c for c in WIRE["cases"] if c["export_key"] == key)["fields"]


class ProducerWireTests(unittest.TestCase):
    def setUp(self):
        self.doc = ado.build_cases_document(plan({
            80: [entry(1001, wire("canonical:TC-001")), entry(1002, wire("canonical:TC-002"))],
            81: [entry(1003, wire("canonical:TC-003")), entry(1004, wire("chaos:run-7:CH-001"))],
        }))
        self.cases = {c["id"]: c for c in self.doc["test_cases"]}

    def test_provenance_is_recorded(self):
        self.assertEqual("2.6.0", WIRE["provenance"]["version"])
        self.assertTrue(WIRE["provenance"]["commit"].startswith("c8dfb7f"))

    def test_ready_case_round_trips_without_issues(self):
        case = self.cases[1001]
        self.assertEqual([], case["ftd_metadata_issues"])
        self.assertEqual("READY", case["ftd_metadata"]["status"])
        self.assertEqual("canonical:TC-001", case["ftd"]["ftd_key"])
        self.assertEqual(3, len(case["steps"]))
        self.assertEqual("The catalog page is shown for the librarian.", case["steps"][0]["expected"])
        self.assertEqual("NEEDS_AGENT_REVIEW", fte.diagnose_readiness(case)["classification"])

    def test_non_ready_statuses_are_not_runnable(self):
        for case_id in (1002, 1003, 1004):
            item = fte.diagnose_readiness(self.cases[case_id])
            self.assertEqual("NOT_RUNNABLE_PER_METADATA", item["classification"], case_id)
        self.assertIn("OPEN_QUESTION_REFS:Q-007", fte.diagnose_readiness(self.cases[1002])["signals"])
        self.assertIn("READINESS_BLOCKERS:PHYSICAL_SCANNER", fte.diagnose_readiness(self.cases[1003])["signals"])

    def test_chaos_identity_and_request_contract(self):
        case = self.cases[1004]
        self.assertEqual(("CHAOS", "run-7", "CH-001"),
                         (case["ftd"]["source_kind"], case["ftd"]["chaos_run_id"], case["ftd"]["ftd_id"]))
        self.assertEqual("/api/loans", case["execution"]["request_contract"]["endpoint"])


class MetadataVariantTests(unittest.TestCase):
    def classify(self, fields):
        case = ado.build_cases_document(plan({80: [entry(1, fields)]}))["test_cases"][0]
        return case, fte.diagnose_readiness(case)["classification"]

    def test_unknown_metadata_version_is_not_ready(self):
        fields = dict(wire("canonical:TC-001"))
        fields["System.Description"] = fields["System.Description"].replace("FTD_METADATA_V1", "FTD_METADATA_V2")
        case, label = self.classify(fields)
        self.assertIsNone(case["ftd_metadata"])
        self.assertIn("FTD_METADATA_UNKNOWN_VERSION:FTD_METADATA_V2", case["ftd_metadata_issues"])
        self.assertEqual("METADATA_REQUIRES_REVIEW", label)

    def test_newer_block_beside_v1_is_reported(self):
        fields = dict(wire("canonical:TC-001"))
        fields["System.Description"] += "<pre>FTD_METADATA_V3 {}</pre>"
        case, label = self.classify(fields)
        self.assertIn("FTD_METADATA_UNKNOWN_VERSION_IGNORED:FTD_METADATA_V3", case["ftd_metadata_issues"])
        self.assertEqual("METADATA_REQUIRES_REVIEW", label)

    def test_malformed_missing_and_conflicting_are_distinct(self):
        good = wire("canonical:TC-001")
        malformed = dict(good, **{"System.Description": good["System.Description"].replace("&quot;status&quot;", "status")})
        missing = dict(good, **{"System.Description": "<h3>Preconditions</h3><ul><li>x</li></ul>"})
        conflicting = dict(good, **{"System.Tags": good["System.Tags"].replace("FTD_STATUS:READY", "FTD_STATUS:BLOCKED")})
        unknown_status = dict(good, **{"System.Description": good["System.Description"].replace("&quot;READY&quot;}", "&quot;APPROVED&quot;}")})
        expectations = [(malformed, "FTD_METADATA_INVALID_JSON"), (missing, "FTD_METADATA_MISSING"),
                        (conflicting, "FTD_METADATA_TAG_CONFLICT:FTD_STATUS"), (unknown_status, "FTD_METADATA_UNKNOWN_STATUS")]
        for fields, issue in expectations:
            case, label = self.classify(fields)
            self.assertIn(issue, case["ftd_metadata_issues"])
            self.assertEqual("METADATA_REQUIRES_REVIEW", label, issue)

    def test_legacy_manual_case_without_ftd_is_supported(self):
        case, label = self.classify({"System.Title": "Legacy manual", "System.Tags": "regression",
                                     "Microsoft.VSTS.TCM.Steps": '<steps id="0"><step id="2" type="ValidateStep">'
                                     '<parameterizedString isformatted="true">Open home</parameterizedString>'
                                     '<parameterizedString isformatted="true">Home shown</parameterizedString>'
                                     '<description/></step></steps>'})
        self.assertIsNone(case["ftd_metadata"])
        self.assertEqual([], case["ftd_metadata_issues"])
        self.assertEqual("NEEDS_AGENT_REVIEW", label)


SHARED_REF_XML = ('<steps id="0" last="4"><step id="2" type="ActionStep"><parameterizedString isformatted="true">'
                  'Open the catalog</parameterizedString><parameterizedString isformatted="true">Catalog shown'
                  '</parameterizedString></step><compref id="3" ref="900" /><step id="4" type="ValidateStep">'
                  '<parameterizedString isformatted="true">Borrow @isbn</parameterizedString><parameterizedString '
                  'isformatted="true">Loan confirmed</parameterizedString></step></steps>')
SHARED_BODY_XML = ('<steps id="0" last="3"><step id="2" type="ActionStep"><parameterizedString isformatted="true">'
                   'Enter member credentials</parameterizedString><parameterizedString isformatted="true">'
                   '</parameterizedString></step><step id="3" type="ValidateStep"><parameterizedString '
                   'isformatted="true">Submit</parameterizedString><parameterizedString isformatted="true">Member '
                   'home shown</parameterizedString></step></steps>')
SHARED_PARAMS_XML = ('<parameterSet><paramNames><param>member_isbn</param></paramNames><paramData lastId="2">'
                     '<dataRow id="1"><kvp key="member_isbn" value="9780000000017"/></dataRow>'
                     '<dataRow id="2"><kvp key="member_isbn" value="9780000000024"/></dataRow></paramData></parameterSet>')
SHARED_MAPPING = json.dumps({"parameterMap": [{"localParamName": "isbn", "sharedParameterName": "member_isbn",
                                               "sharedParameterDataSetId": 950}],
                             "sharedParameterDataSetIds": [950], "rowMappingType": 0})


class SharedStepsAndParameterTests(unittest.TestCase):
    def fields(self, **extra):
        return {"System.Title": "Borrow", "Microsoft.VSTS.TCM.Steps": SHARED_REF_XML,
                "Microsoft.VSTS.TCM.Parameters": '<parameters><param name="isbn" bind="default"/></parameters>', **extra}

    def shared(self, rev=5):
        return {"900": {"id": 900, "rev": rev, "fields": {"System.Title": "Member sign-in", "System.Rev": rev,
                                                          "Microsoft.VSTS.TCM.Steps": SHARED_BODY_XML}}}

    def params(self, rev=2):
        return {"950": {"id": 950, "rev": rev, "fields": {"System.Rev": rev, "Microsoft.VSTS.TCM.Parameters": SHARED_PARAMS_XML}}}

    def test_references_are_discovered_for_get_only_fetch(self):
        raw = plan({80: [entry(1, self.fields(**{"Microsoft.VSTS.TCM.LocalDataSource": SHARED_MAPPING}))]})
        self.assertEqual(([900], [950]), ado.referenced_work_items(raw))

    def test_shared_steps_expand_in_order_with_revision(self):
        case = ado.build_cases_document(plan({80: [entry(1, self.fields())]}, self.shared()))["test_cases"][0]
        self.assertEqual(["Open the catalog", "Enter member credentials", "Submit", "Borrow @isbn"],
                         [s["action"] for s in case["steps"]])
        self.assertEqual([1, 2, 3, 4], [s["index"] for s in case["steps"]])
        self.assertEqual((900, 5, 3), (case["steps"][2]["shared_steps_id"], case["steps"][2]["shared_steps_revision"],
                                       case["steps"][2]["shared_step_reference_id"]))
        self.assertEqual([{"id": 900, "revision": 5, "title": "Member sign-in", "reference_step_id": 3}], case["shared_steps"])
        self.assertNotIn("UNKNOWN", fte.diagnose_readiness(case)["classification"])

    def test_shared_step_revision_changes_case_digest(self):
        one = ado.build_cases_document(plan({80: [entry(1, self.fields())]}, self.shared(5)))["test_cases"][0]
        two = ado.build_cases_document(plan({80: [entry(1, self.fields())]}, self.shared(6)))["test_cases"][0]
        self.assertNotEqual(evidence.case_digest(one), evidence.case_digest(two))

    def test_unfetched_shared_steps_stay_unresolved(self):
        case = ado.build_cases_document(plan({80: [entry(1, self.fields())]}))["test_cases"][0]
        self.assertEqual("shared_steps", case["steps"][1]["kind"])
        self.assertEqual("UNKNOWN", fte.diagnose_readiness(case)["classification"])

    def test_shared_parameter_iterations(self):
        fields = self.fields(**{"Microsoft.VSTS.TCM.LocalDataSource": SHARED_MAPPING})
        case = ado.build_cases_document(plan({80: [entry(1, fields)]}, self.shared(), self.params()))["test_cases"][0]
        self.assertEqual([{"iteration": 1, "values": {"isbn": "9780000000017"}, "source": "shared:950@2"},
                          {"iteration": 2, "values": {"isbn": "9780000000024"}, "source": "shared:950@2"}],
                         case["iterations"])
        missing = ado.build_cases_document(plan({80: [entry(1, fields)]}, self.shared(), {}))["test_cases"][0]
        self.assertEqual(["SHARED_PARAMETERS_NOT_RESOLVED:950"], missing["parameter_issues"])
        self.assertEqual("UNKNOWN", fte.diagnose_readiness(missing)["classification"])

    def test_local_parameter_iterations_and_missing_values(self):
        local = self.fields(**{"Microsoft.VSTS.TCM.LocalDataSource":
                               "<NewDataSet><Table1><isbn>1</isbn></Table1><Table1><isbn>2</isbn></Table1></NewDataSet>"})
        case = ado.build_cases_document(plan({80: [entry(1, local)]}, self.shared()))["test_cases"][0]
        self.assertEqual([1, 2], [i["iteration"] for i in case["iterations"]])
        bare = ado.build_cases_document(plan({80: [entry(1, self.fields())]}, self.shared()))["test_cases"][0]
        self.assertIn("PARAMETERS_WITHOUT_VALUES", fte.diagnose_readiness(bare)["tc_contract_gaps"])


class SharedFetchTransportTests(unittest.TestCase):
    def test_shared_work_items_are_fetched_with_get_only(self):
        import io
        import urllib.parse

        fields = SharedStepsAndParameterTests().fields(**{"Microsoft.VSTS.TCM.LocalDataSource": SHARED_MAPPING})
        routes = {"testplan/plans/70": {"id": 70, "name": "Library"},
                  "testplan/Plans/70/suites": [{"id": 80, "name": "S"}],
                  "testplan/Plans/70/Suites/80/TestCase": [entry(1, fields)],
                  "wit/workitems": None}
        shared = {**SharedStepsAndParameterTests().shared(), **SharedStepsAndParameterTests().params()}
        seen = []

        class Response(io.BytesIO):
            headers: dict = {}

        def opener(request, timeout=None):
            seen.append((request.get_method(), request.full_url))
            path = urllib.parse.urlparse(request.full_url).path.split("/_apis/", 1)[1]
            if path == "wit/workitems":
                ids = urllib.parse.parse_qs(urllib.parse.urlparse(request.full_url).query)["ids"][0].split(",")
                body = {"value": [shared[i] for i in ids]}
            else:
                value = routes[path]
                body = value if isinstance(value, dict) else {"value": value}
            return Response(json.dumps(body).encode())

        class Credential:
            def authorization_header(self):
                return "Bearer synthetic"

        client = ado.AzureReadClient("https://dev.azure.com/o", "Synthetic", Credential(), opener=opener)
        case = client.fetch_cases(70)["test_cases"][0]
        self.assertEqual({"GET"}, {m for m, _ in seen})
        self.assertEqual(4, len(case["steps"]))
        self.assertEqual(2, len(case["iterations"]))


class SuiteAndConfigurationIdentityTests(unittest.TestCase):
    def test_same_case_in_two_suites_is_one_definition_with_distinct_points(self):
        fields = wire("canonical:TC-001")
        doc = ado.build_cases_document(plan({
            80: [entry(1001, fields, points=((5001, 1, "standard"), (5002, 2, "compact")))],
            81: [entry(1001, fields, points=((5101, 1, "standard"),))]}))
        self.assertEqual(1, len(doc["test_cases"]))
        case = doc["test_cases"][0]
        self.assertEqual([5001, 5002, 5101], [p["id"] for p in case["point_assignments"]])
        # Two configurations may carry independent outcomes; no implicit fan-out.
        results = {"results": [{"test_case_id": 1001, "test_point_id": 5001, "status": "BLOCKED", "reason": "x"},
                               {"test_case_id": 1001, "test_point_id": 5002, "status": "NOT_RUN"}]}
        self.assertEqual([], fte.validate_results(doc, results)[0])
        ambiguous = {"results": [{"test_case_id": 1001, "configuration_id": 1, "status": "BLOCKED", "reason": "x"}]}
        self.assertTrue(fte.validate_results(doc, ambiguous)[0])


if __name__ == "__main__":
    unittest.main()
