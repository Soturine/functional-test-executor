"""Record real FTD producer output for the v2.7.0 contracts FTE consumes (synthetic data only).

Runs FTD's own code and its own synthetic test scenarios from an FTD checkout (a `git archive` of
the commit is enough; nothing is installed and nothing contacts a service):

- the canonical `ftd-execution-handoff/1` package of the synthetic `saas-accounts` pack;
- the handoff after an ADR consolidation round (retired alias, survivor lineage);
- Azure wire fields (`work_item_fields`, `adr_fields`) carrying the additive FTD_METADATA_V1 keys
  `blocking_question_refs` and `maintenance`, plus the same case without them.

Usage: python -I qualification/ftd-compat/generate_handoff_fixture.py FTD_CHECKOUT OUT.json COMMIT [TAG]

Give TAG only for a published FTD release tag whose commit is COMMIT; without it the fixture is
recorded as unreleased.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    checkout, out, commit = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3]
    tag = sys.argv[4] if len(sys.argv) > 4 else None
    sys.path[:0] = [str(checkout / "scripts"), str(checkout / "tests")]
    import adr  # type: ignore
    import adr_azure  # type: ignore
    import azure_export as az  # type: ignore
    import handoff  # type: ignore
    import test_adr_maintenance as maintenance  # type: ignore
    from adr_support import AdrRun, write_corpus  # type: ignore
    from integrations import azure_devops as ado  # type: ignore
    from support import PackRun  # type: ignore

    run = PackRun("saas-accounts")
    try:
        run.finalize()
        canonical = handoff.build_handoff(run.run_dir)
    finally:
        run.close()

    # The consolidation scenario of FTD's own tests (TC-013 absorbed into TC-004).
    class Consolidation(maintenance.MaintenanceCase):
        create_duplicate = maintenance.ConsolidationTests.create_duplicate
        merge = maintenance.ConsolidationTests.merge
        entry = maintenance.ConsolidationTests.entry

        def runTest(self):  # noqa: N802
            pass

    case = Consolidation()
    case.setUp()
    try:
        case.create_duplicate()
        case.corpus({maintenance.DUP_FILE: maintenance.DUP_TEXT, maintenance.MERGE_FILE: maintenance.MERGE_TEXT})
        # The survivor as published before the consolidation (FTD's local export of the current suite).
        exported = json.loads(Path(az.convert_run(case.run.run_dir)["package"]).read_text(encoding="utf-8"))
        wire_pre_consolidation = {
            item["export_key"]: ado.work_item_fields(ado.map_test_case(
                {**item, "id": item["export_key"], "tags": item["execution_tags"]}), item["export_key"])
            for item in exported["test_cases"] if item["export_key"] == "canonical:TC-004"}
        adr_id = adr.start_adr(case.run.run_dir, case.run.corpus)["adr_run_id"]
        adr.submit_analysis(case.run.run_dir, adr_id, case.merge([case.entry()]))
        adr.submit_procedures(case.run.run_dir, adr_id, {"procedures": []})
        adr.finalize_adr(case.run.run_dir, adr_id)
        consolidated = handoff.build_handoff(case.run.run_dir, adr_id)
        # Azure wire of both rounds: the one that created the duplicate, then the consolidation.
        wire_consolidation = {}
        for round_dir in sorted((case.run.artifacts / "output" / "adr").iterdir()):
            package_path = round_dir / "azure" / "azure-adr-export-package.json"
            if not package_path.is_file():
                continue
            round_package = json.loads(package_path.read_text(encoding="utf-8"))
            wire_consolidation[round_dir.name] = {
                item["export_key"]: adr_azure.adr_fields(item, ado.map_test_case(
                    {**item, "id": item["export_key"], "tags": item["execution_tags"]}))
                for item in round_package["test_cases"]}
    finally:
        case.tearDown()

    # A blocking Question made machine-visible (the record FTD's own export test uses).
    record = {"export_key": "canonical:TC-001", "local_id": "TC-001", "title": "Lend a copy", "priority": "HIGH",
              "status": "READY", "steps": [{"action": "Lend.", "expected_result": "Lent."}],
              "question_refs": ["Q-001", "Q-002"], "execution_tags": []}
    questions = [{"id": "Q-001", "question": "How long is a hold?", "blocking": True, "impact": "hold expiry"},
                 {"id": "Q-002", "question": "Exact message?", "blocking": False, "impact": "wording"}]
    plain = ado.work_item_fields(ado.map_test_case({**record, "id": record["export_key"]}), record["export_key"])
    detailed = az.attach_question_details({"test_cases": [dict(record)]}, questions)["test_cases"][0]
    blocking = ado.work_item_fields(ado.map_test_case({**detailed, "id": detailed["export_key"]}), detailed["export_key"])

    # An ADR UPDATE round finalized by the candidate: `maintenance` inside V1.
    adr_run = AdrRun()
    try:
        write_corpus(adr_run.corpus)
        converted = az.convert_run(adr_run.run_dir)  # local export of the canonical suite, before any ADR round
        before_package = json.loads(Path(converted["package"]).read_text(encoding="utf-8"))
        adr_run.round()
        package = json.loads((adr_run.artifacts / "output" / "adr" / "adr-001" / "azure" /
                               "azure-adr-export-package.json").read_text(encoding="utf-8"))
    finally:
        adr_run.close()
    wire_before = {}
    for item in before_package["test_cases"]:
        if item["export_key"] in {r["export_key"] for r in package["test_cases"]}:
            payload = ado.map_test_case({**item, "id": item["export_key"], "tags": item["execution_tags"]})
            wire_before[item["export_key"]] = ado.work_item_fields(payload, item["export_key"])
    wire_adr = {}
    for item in package["test_cases"]:
        payload = ado.map_test_case({**item, "id": item["export_key"], "tags": item["execution_tags"]})
        wire_adr[item["export_key"]] = adr_azure.adr_fields(item, payload)

    document = {"provenance": {"producer": "functional-test-designer", "tag": tag,
                               "commit": commit, "released": tag is not None,
                               "producer_reports_release": canonical["producer"]["release"],
                               "functions": ["scripts/handoff.py:build_handoff",
                                             "scripts/integrations/azure_devops.py:work_item_fields",
                                             "scripts/azure_export.py:attach_question_details",
                                             "scripts/adr_azure.py:adr_fields"],
                               "note": "Synthetic FTD test scenarios; regenerate with this script, never hand-edit."},
                "handoff_canonical": canonical, "handoff_consolidated": consolidated,
                "wire": {"question_plain": plain, "question_blocking": blocking,
                         "before_adr_round": wire_before, "adr_round": wire_adr,
                         "consolidation_rounds": wire_consolidation,
                         "before_consolidation": wire_pre_consolidation}}
    out.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
