"""Record real FTD producer output for the v2.9.0 candidate contracts FTE consumes (synthetic data only).

Runs FTD's own code and its own synthetic test packs from an FTD checkout. Nothing is installed and
nothing contacts a service. The fixture holds:

- `plan_matrix`: the `saas-accounts` pack with a declared execution plan (PM-33), a variant matrix (T04)
  and a shared-reset restoration (H05). Recorded as the canonical handoff, the effective handoff of an
  ADR round (a created case is unplanned), every execution selection (front T), the project context
  (`ftd-project-context/1`) of the canonical run and of the ADR round, and the `fte` slice;
- `consolidated`: the `logistics-storage` pack under a BALANCED profile with one consolidated case
  (two checks, each judged on its own step) and human fixture details (T07).

Usage: python -I qualification/ftd-compat/generate_v2_9_fixture.py FTD_CHECKOUT OUT.json COMMIT [TAG]

Give TAG only for a published FTD release tag whose commit is COMMIT; without it the fixture is
recorded as unreleased (a candidate snapshot).
"""
from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path


def main() -> int:
    checkout, out, commit = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3]
    tag = sys.argv[4] if len(sys.argv) > 4 else None
    sys.path[:0] = [str(checkout / "scripts"), str(checkout / "tests")]
    import test_azure_publish  # type: ignore  # noqa: F401  (puts FTD scripts on the path first)
    import adr  # type: ignore
    import adr_support as fx  # type: ignore
    import azure_export as az  # type: ignore
    from integrations import azure_devops as ado  # type: ignore
    import handoff  # type: ignore
    import pipeline  # type: ignore
    import project_context as pc  # type: ignore
    from support import PackRun, procedure  # type: ignore
    from test_profiles import consolidate_transfer  # type: ignore
    from test_variant_matrix_projection import SOURCE, add_matrix_authority  # type: ignore

    def declare(pack):
        add_matrix_authority(pack)
        item = procedure(pack, "T1")
        item["cleanup"] = ["The harness restores the shared seed accounts before the next case."]
        item["restoration"] = "REQUIRES_FIXTURE_RESET"

    run = PackRun("saas-accounts", declare)
    try:
        run.through("expansion")
        payload = deepcopy(run.pack["stages"]["procedures"])
        payload["execution_plan"] = {
            "phases": [{"name": "Independent starting states", "parallel": True,
                        "cases": [p["test"] for p in payload["procedures"] if p["test"] not in ("T3", "T1")]},
                       {"name": "Invitation lifecycle checks", "cases": ["T3", "TC-001"]}],
            "dependencies": [{"before": "T3", "after": "T1",
                              "reason": "The available seat must be restored before reusing the account.",
                              "evidence": {"source": "docs/requirements.md", "reference": "BR-01"}}]}
        payload["variant_matrices"] = [{
            "name": "Invitation configurations", "axes": ["Input channel", "Dropdown selection"],
            "rows": [{"values": ["Member page", "New"], "cases": ["T1", "T3"],
                      "evidence": {"source": SOURCE, "reference": "member page"}},
                     {"values": ["Invitation link", "Expired"], "cases": ["TC-004"],
                      "evidence": {"source": SOURCE, "reference": "expired link"}}]}]
        pipeline.submit_stage(run.run_dir, "procedures", payload)
        pipeline.finalize_run(run.run_dir, ["JSON"])
        canonical = handoff.build_handoff(run.run_dir)
        smoke = {"execution_selection": "smoke", "cases": [
            {"id": "TC-001", "rationale": "Invitation acceptance is the main revenue path for accounts"}]}
        selections = {"full": handoff.build_handoff(run.run_dir, selection="full"),
                      "critical": handoff.build_handoff(run.run_dir, selection="critical",
                                                        declaration={"execution_selection": "critical", "cases": [
                                                            {"id": "TC-002", "rationale": "Declared critical for this synthetic release check"}]}),
                      "smoke": handoff.build_handoff(run.run_dir, selection="smoke", declaration=smoke)}
        context = pc.build(run.run_dir, project="fte-synthetic-saas")
        corpus = run.root / "docs" / "adr"
        fx.write_corpus(corpus)
        adr_id = adr.start_adr(run.run_dir, corpus)["adr_run_id"]
        adr.submit_analysis(run.run_dir, adr_id, fx.analysis())
        adr.submit_procedures(run.run_dir, adr_id, fx.procedures())
        adr.finalize_adr(run.run_dir, adr_id)
        effective = handoff.build_handoff(run.run_dir, adr_id)
        selections["impacted"] = handoff.build_handoff(run.run_dir, adr_id, selection="impacted")
        adr_context = pc.build(run.run_dir, adr_id, project="fte-synthetic-saas")
        fte_slice = pc.slice_for(context, "fte")
        # PM-32 Azure runner steps (`--setup-step`): FTD's own mapper, as Prepare/Apply/Verify use it.
        exported = json.loads(Path(az.convert_run(run.run_dir)["package"]).read_text(encoding="utf-8"))
        runner_wire = {}
        for item in exported["test_cases"]:
            payload = ado.map_test_case({**item, "id": item["export_key"], "tags": item["execution_tags"]})
            runner_wire[item["export_key"]] = ado.work_item_fields({**payload, "setup_step": True}, item["export_key"])
            if item["export_key"] == "canonical:TC-001":
                # a case with a declared cleanup but nothing to set up: a trailing step and no offset
                bare = {**payload, "setup_step": True, "preconditions": [], "test_data": [],
                        "execution": {**(payload.get("execution") or {}), "variants": []}}
                runner_wire["cleanup_only:TC-001"] = ado.work_item_fields(bare, item["export_key"])
    finally:
        run.close()

    consolidated_run = PackRun("logistics-storage", consolidate_transfer)
    try:
        consolidated_run.finalize(("JSON",))
        consolidated = handoff.build_handoff(consolidated_run.run_dir)
    finally:
        consolidated_run.close()

    release = canonical["producer"].get("release")
    fixture = {
        "fixture": "ftd_v2_9_0_candidate",
        "producer_commit": commit,
        "producer_tag": tag,
        "producer_release": release if tag else f"{release} (unreleased candidate)",
        "generated_by": "qualification/ftd-compat/generate_v2_9_fixture.py",
        "notes": "Real FTD output from its own synthetic packs and test scenarios. No private data.",
        "plan_matrix": {"canonical": canonical, "adr_round": adr_id, "effective": effective,
                        "selections": selections, "context": context, "adr_context": adr_context,
                        "fte_slice": fte_slice, "runner_wire": runner_wire},
        "consolidated": {"canonical": consolidated},
        "observation_schema": pc.OBSERVATION_SCHEMA,
        "observation_kinds": list(pc.OBSERVATION_KINDS),
    }
    Path(out).write_text(json.dumps(fixture, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(out), "release": fixture["producer_release"], "commit": commit}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
