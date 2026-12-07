"""FTD v2.7.0 interoperability: the `ftd-execution-handoff/1` package and the additive FTD_METADATA_V1
keys (`blocking_question_refs`, `maintenance`), from real producer output.

tests/fixtures/ftd_v2_7_0.json was written by qualification/ftd-compat/generate_handoff_fixture.py running
FTD's own code and synthetic scenarios at the v2.7.0 release tag. v2.6.0 compatibility stays pinned by
tests/test_ftd_compat.py.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]

import ado  # noqa: E402
import fte  # noqa: E402
import ftd_handoff  # noqa: E402
import maintenance  # noqa: E402
from test_ftd_compat import entry, plan  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_7_0.json").read_text(encoding="utf-8"))


def resealed(package):
    package["package_digest"] = ftd_handoff.package_digest(package)
    return package


def azure(*records, rev=1):
    return ado.build_cases_document(plan({80: [entry(1000 + i, fields, points=((5000 + i, 1, "standard"),), rev=rev)
                                               for i, fields in enumerate(records)]}))


class HandoffContractTests(unittest.TestCase):
    def test_provenance(self):
        provenance = FIXTURE["provenance"]
        self.assertEqual((True, "v2.7.0", "2.7.0", "functional-test-designer"),
                         (provenance["released"], provenance["tag"], provenance["producer_reports_release"],
                          provenance["producer"]))
        self.assertTrue(provenance["commit"].startswith("ca67230"))
        for name in ("handoff_canonical", "handoff_consolidated"):
            self.assertEqual("2.7.0", FIXTURE[name]["producer"]["release"])

    def test_producer_packages_validate_and_ftds_digest_is_reproduced(self):
        for name in ("handoff_canonical", "handoff_consolidated"):
            package = FIXTURE[name]
            self.assertEqual(package["package_digest"], ftd_handoff.package_digest(package))
            ftd_handoff.validate(copy.deepcopy(package))

    def test_tampering_and_unknown_versions_are_refused(self):
        base = FIXTURE["handoff_canonical"]
        tampered = copy.deepcopy(base)
        tampered["test_cases"][0]["steps"][0]["expected_result"] = "Anything goes."
        cases = {
            "edited expected result": tampered,
            "next major version": resealed(dict(copy.deepcopy(base), schema="ftd-execution-handoff/2")),
            "not a handoff": resealed(dict(copy.deepcopy(base), schema="something-else/1")),
        }
        broken = copy.deepcopy(base)
        del broken["test_cases"][0]["definition_digest"]
        cases["missing field"] = resealed(broken)
        bad_key = copy.deepcopy(base)
        bad_key["test_cases"][0]["export_key"] = "Owner invites a user by email"
        cases["title used as identity"] = resealed(bad_key)
        duplicate = copy.deepcopy(base)
        duplicate["test_cases"].append(copy.deepcopy(duplicate["test_cases"][0]))
        cases["duplicate export_key"] = resealed(duplicate)
        eligibility = copy.deepcopy(base)
        eligibility["test_cases"][0]["execution"]["eligibility"] = "RUN_IT"
        cases["unknown eligibility"] = resealed(eligibility)
        oracle = copy.deepcopy(base)
        oracle["test_cases"][0]["oracle_steps"] = [99]
        cases["oracle step out of range"] = resealed(oracle)
        for name, package in cases.items():
            with self.assertRaises(ValueError, msg=name):
                ftd_handoff.validate(package)

    def test_additive_fields_are_tolerated(self):
        package = copy.deepcopy(FIXTURE["handoff_canonical"])
        package["test_cases"][0]["new_field_in_v1"] = {"x": 1}
        package["future_section"] = []
        ftd_handoff.validate(resealed(package))


class HandoffPlanTests(unittest.TestCase):
    def test_canonical_eligibility_maps_to_fte_readiness(self):
        result = ftd_handoff.plan(FIXTURE["handoff_canonical"])
        by_key = {r["export_key"]: r for r in result["cases"]}
        for item in FIXTURE["handoff_canonical"]["test_cases"]:
            expected = "NEEDS_AGENT_REVIEW" if item["execution"]["eligibility"] == "ELIGIBLE" else "NOT_RUNNABLE_PER_METADATA"
            self.assertEqual(expected, by_key[item["export_key"]]["classification"], item["export_key"])
            self.assertIn("NO_CONFIGURATION_STATED", by_key[item["export_key"]]["signals"])
        self.assertNotIn("READY", json.dumps(result["counts"]))

    def test_consolidated_alias_is_retired_and_survivor_carries_lineage(self):
        by_key = {r["export_key"]: r for r in ftd_handoff.plan(FIXTURE["handoff_consolidated"])["cases"]}
        self.assertEqual("RETIRED_DO_NOT_EXECUTE", by_key["adr:TC-013"]["classification"])
        survivor = by_key["canonical:TC-004"]
        self.assertEqual("NEEDS_AGENT_REVIEW", survivor["classification"])
        self.assertIn('LINEAGE:{"change_kind":"ABSORB","retired_aliases":["adr:TC-013"]}', survivor["signals"])

    def test_retired_alias_is_never_executed_even_if_listed_as_active(self):
        package = copy.deepcopy(FIXTURE["handoff_consolidated"])
        retired = next(c for c in package["test_cases"] if c["export_key"] == "adr:TC-013")
        retired["lineage"]["state"] = "ACTIVE"
        retired["execution"].pop("retired", None)
        retired["execution"]["eligibility"] = "ELIGIBLE"
        row = next(r for r in ftd_handoff.plan(resealed(package))["cases"] if r["export_key"] == "adr:TC-013")
        self.assertEqual(("RETIRED_DO_NOT_EXECUTE", ["RETIRED_ALIAS_OF_SURVIVOR"]), (row["classification"], row["reasons"]))

    def test_blocking_question_keeps_an_eligible_case_off_execution(self):
        package = copy.deepcopy(FIXTURE["handoff_canonical"])
        item = next(c for c in package["test_cases"] if c["execution"]["eligibility"] == "ELIGIBLE")
        item["execution"]["blocking_questions"] = ["Q-009"]
        row = next(r for r in ftd_handoff.plan(resealed(package))["cases"] if r["export_key"] == item["export_key"])
        self.assertEqual(("BLOCKED_BY_TC_CONTRACT", ["BLOCKING_QUESTION:Q-009"]), (row["classification"], row["reasons"]))

    def test_join_with_azure_by_ftd_key(self):
        before = FIXTURE["wire"]["before_adr_round"]["canonical:TC-002"]
        result = ftd_handoff.plan(FIXTURE["handoff_canonical"], azure(before))
        row = next(r for r in result["cases"] if r["export_key"] == "canonical:TC-002")
        self.assertEqual(("DEFINITION_MATCH", 1000, [5000]), (row["azure"], row["azure_case_id"], row["azure_points"]))
        self.assertEqual([], result["discrepancies"])
        others = {r["azure"] for r in result["cases"] if r["export_key"] != "canonical:TC-002"}
        self.assertEqual({"NOT_IN_AZURE_SNAPSHOT"}, others)

    def test_definition_drift_is_a_discrepancy_never_a_silent_winner(self):
        updated = FIXTURE["wire"]["adr_round"]["canonical:TC-002"]
        created = FIXTURE["wire"]["adr_round"]["adr:TC-013"]
        result = ftd_handoff.plan(FIXTURE["handoff_canonical"], azure(updated, created))
        row = next(r for r in result["cases"] if r["export_key"] == "canonical:TC-002")
        self.assertEqual(("DEFINITION_MISMATCH", "DEFINITION_REVIEW_REQUIRED"), (row["azure"], row["classification"]))
        self.assertEqual(["canonical:TC-002"], [d["export_key"] for d in result["discrepancies"]])
        self.assertEqual([{"export_key": "adr:TC-013", "azure_case_ids": [1001]}], result["azure_cases_not_in_handoff"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "handoff.json"
            package.write_text(json.dumps(FIXTURE["handoff_consolidated"]), encoding="utf-8")
            out = Path(tmp) / "plan.json"
            proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "fte.py"), "handoff", "--handoff", str(package),
                                   "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertEqual("fte.handoff-plan.v1", json.loads(out.read_text(encoding="utf-8"))["schema"])


class MetadataV1AdditiveKeyTests(unittest.TestCase):
    def readiness(self, fields):
        case = azure(fields)["test_cases"][0]
        return case, fte.diagnose_readiness(case)

    def test_blocking_question_refs_are_machine_visible(self):
        case, plain = self.readiness(FIXTURE["wire"]["question_plain"])
        self.assertEqual(([], "NEEDS_AGENT_REVIEW"), (case["ftd_metadata_issues"], plain["classification"]))
        case, blocked = self.readiness(FIXTURE["wire"]["question_blocking"])
        self.assertEqual([], case["ftd_metadata_issues"])
        self.assertEqual(("BLOCKED_BY_TC_CONTRACT", ["BLOCKING_QUESTION:Q-001"]),
                         (blocked["classification"], blocked["tc_contract_gaps"]))

    def test_maintenance_lineage_is_read_without_issues(self):
        case, item = self.readiness(FIXTURE["wire"]["adr_round"]["canonical:TC-002"])
        self.assertEqual([], case["ftd_metadata_issues"])
        self.assertIn('FTD_LINEAGE:{"change_kind":"UPDATE"}', item["signals"])

    def test_malformed_additive_keys_are_issues(self):
        fields = FIXTURE["wire"]["question_blocking"]
        marker = "&quot;blocking_question_refs&quot;:[&quot;Q-001&quot;]"
        self.assertIn(marker, fields["System.Description"])
        for key, replacement in (("blocking_question_refs", "&quot;blocking_question_refs&quot;:&quot;Q-001&quot;"),
                                 ("maintenance", marker + ",&quot;maintenance&quot;:[&quot;UPDATE&quot;]")):
            changed = fields["System.Description"].replace(marker, replacement)
            case = azure(dict(fields, **{"System.Description": changed}))["test_cases"][0]
            self.assertIn(f"FTD_METADATA_INVALID_FIELD:{key}", case["ftd_metadata_issues"], key)
            self.assertNotEqual("NEEDS_AGENT_REVIEW", fte.diagnose_readiness(case)["classification"], key)

    def test_adr_created_case_has_a_valid_identity_on_the_wire(self):
        case, item = self.readiness(FIXTURE["wire"]["adr_round"]["adr:TC-013"])
        self.assertEqual({"ftd_key": "adr:TC-013", "ftd_id": "TC-013", "source_kind": "CANONICAL", "diagnostics": []},
                         {k: case["ftd"][k] for k in ("ftd_key", "ftd_id", "source_kind", "diagnostics")})
        self.assertEqual(([], "NEEDS_AGENT_REVIEW"), (case["ftd_metadata_issues"], item["classification"]))

    def test_consolidation_round_reexecutes_the_survivor_only(self):
        wire = FIXTURE["wire"]
        alias = wire["consolidation_rounds"]["adr-001"]["adr:TC-013"]  # created by the first ADR round
        before = azure(wire["before_consolidation"]["canonical:TC-004"], alias)
        after = azure(wire["consolidation_rounds"]["adr-002"]["canonical:TC-004"], alias, rev=2)
        results = {"results": [{"test_case_id": 1000, "test_point_id": 5000, "status": "PASS", "test_case_revision": 1},
                               {"test_case_id": 1001, "test_point_id": 5001, "status": "PASS", "test_case_revision": 1}]}
        planned = maintenance.plan(before, after, results)
        decisions = {d["test_case_id"]: d for d in planned["decisions"]}
        self.assertEqual(("REVISED_REEXECUTE", "ABSORB"), (decisions[1000]["decision"], decisions[1000]["declared_change_kind"]))
        self.assertEqual(("RETIRED_ALIAS_DO_NOT_EXECUTE", "canonical:TC-004", []),
                         (decisions[1001]["decision"], decisions[1001]["canonical"], decisions[1001]["points"]))
        self.assertEqual([{"test_case_id": 1000, "test_point_id": 5000}], planned["execute"])
        self.assertEqual({"HISTORICAL_ONLY_NOT_INHERITED"}, {h["use"] for h in planned["historical_results"]})
        for case in after["test_cases"]:
            self.assertEqual(([], []), (case["ftd"]["diagnostics"], case["ftd_metadata_issues"]), case["ftd"]["ftd_key"])

    def test_reexecution_after_a_real_adr_update_round(self):
        before = azure(FIXTURE["wire"]["before_adr_round"]["canonical:TC-002"])
        after = azure(FIXTURE["wire"]["adr_round"]["canonical:TC-002"], FIXTURE["wire"]["adr_round"]["adr:TC-013"], rev=2)
        results = {"results": [{"test_case_id": 1000, "test_point_id": 5000, "status": "PASS",
                                "test_case_revision": 1}]}
        decisions = {d["test_case_id"]: d for d in maintenance.plan(before, after, results)["decisions"]}
        self.assertEqual("REVISED_REEXECUTE", decisions[1000]["decision"])
        self.assertEqual("NEW_EXECUTE", decisions[1001]["decision"])


if __name__ == "__main__":
    unittest.main()
