"""Automatic planning and finishing (`fte.execution-brief.v1`): the user says what to run, FTE works out how.

`plan` needs only the cases (an Azure/local cases document or an FTD handoff). Everything else is discovered in the
workspace or derived, and every decision states its reason:

- from a handoff alone, local cases bound to FTD identities;
- readiness signals, blocking Questions, consolidated checks, variant rows, resets and predecessors from FTD;
- installed native tools (read-only inventory);
- reusable automation from the knowledge index, but only when it is QUALIFIED and still current;
- resume state from the journal: reconcile, re-import, continue or done;
- lanes over isolated environments, sequential unless a declared, calibrated saving is relevant;
- what needs a person (authorization, credentials, physical action, an open Question).

Mechanical decisions are the runtime's. Semantic ones (how to perform a step, whether automation is faithful, what
a failure means) stay with the agent and an independent reviewer, and the brief says so. A brief is not an execution,
carries no verdict and authorizes nothing: publication, external environments and destructive actions keep needing
explicit approval.

`finish` takes one run folder (`mapping.json`, `evidence.json`, optional `report.json` and `review.json`) and does
the bookkeeping in one go: import, per-check verdicts for consolidated FTD cases, the local report and a refreshed
knowledge index.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import evidence
import ftd_context
import ftd_export
import ftd_handoff
import journal
import knowledge
import lanes
import reporting
import tool_inventory

SCHEMA = "fte.execution-brief.v1"
NOT_AUTHORIZED = ["publication of results", "writes to external or production environments", "destructive actions",
                  "installing tools", "credentials beyond those the user supplied"]


def _read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path: Path, value: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def plan(workspace: Path, *, cases: Path | None = None, handoff: Path | None = None, project: Path | None = None,
         resources: Path | None = None, context: Path | None = None, probe_tools: bool = True) -> dict[str, Any]:
    workspace = Path(workspace)
    if cases is None and handoff is None:
        raise ValueError("Give the cases to execute: --cases (Azure or local cases) or --handoff (FTD handoff)")
    decisions: list[dict[str, str]] = []
    package = handoff_plan = None
    export = None
    if handoff is not None and ftd_export.is_export_package(_read(handoff)):
        # an older FTD run without an execution handoff: its export package still carries the cases
        export, handoff = _read(handoff), None
        decisions.append({"topic": "handoff", "decision": "FTD export package (no execution handoff)",
                          "why": "cases taken verbatim from the export; FTD status decides readiness; the revision is "
                                 "FTE-derived because the package carries no definition_digest"})
        if cases is None:
            cases = _write(workspace / "cases.json", ftd_export.local_cases(export))
    if handoff is not None:
        package = ftd_handoff.load(handoff)
        handoff_plan = ftd_handoff.plan(package, _read(cases) if cases else None)
        _write(workspace / "handoff-plan.json", handoff_plan)
        decisions.append({"topic": "handoff", "decision": f"validated; scope {handoff_plan['scope'].get('kind')}",
                          "why": "package digest re-derived; identity is export_key + definition_digest"})
    if cases is None:
        cases = _write(workspace / "cases.json", ftd_handoff.local_cases(package))
        decisions.append({"topic": "cases", "decision": f"local cases written to {cases}",
                          "why": "no Azure cases given: run without Azure, bound to FTD definitions; never published"})
    cases_doc = _read(cases)
    rows = {r["export_key"]: r for r in (handoff_plan or {}).get("cases", [])}
    tools = None
    if probe_tools:
        tools = tool_inventory.inventory(tool_inventory.load_probes(None), project)
        found = [t["tool"] for t in tools["tools"] if t["state"] == "FOUND"]
        decisions.append({"topic": "tools", "decision": "found: " + (", ".join(found) or "none"),
                          "why": "read-only inventory; the agent chooses per case, nothing is installed"})
    journal_path = workspace / "journal.jsonl"
    resume = journal.status(journal_path, cases_doc, evidence.case_digest)["instances"] if journal_path.is_file() else {}
    if resume:
        decisions.append({"topic": "resume", "decision": f"journal found with {len(resume)} instance(s)",
                          "why": "next actions come from recorded attempts; uncertain effects are reconciled first"})
    index_dir = workspace / "knowledge"
    has_index = (index_dir / "knowledge.json").is_file()
    resources_doc = _read(resources) if resources else None
    lane_plan = lanes.plan(cases_doc, resources_doc)
    decisions.append({"topic": "concurrency", "decision": lane_plan["recommendation"], "why": lane_plan["why"]})
    context_view = None
    if context is not None:
        context_view = ftd_context.view(ftd_context.load(context), package)
        decisions.append({"topic": "context", "decision": f"{len(context_view.get('signals') or [])} context signal(s)",
                          "why": "FTD project context used as supplied facts; the cases stay the authority"})
    instances, people = [], []
    loaded = None  # the knowledge index, read once for all instances
    for item in lanes.instances(cases_doc):
        case = item["case"]
        row = rows.get((case.get("ftd") or {}).get("ftd_key")) or case.get("handoff") or {}
        key = journal.instance_key(item["case_id"], item["point"], item["iteration"])
        state = (resume.get(key) or {}).get("next_action")
        reuse, candidates, failures, outdated = [], [], [], []
        if has_index:
            loaded = loaded or knowledge.load(index_dir, cases_doc, case_digest=evidence.case_digest)
            found = knowledge.query(index_dir, cases_doc, case_id=item["case_id"], kinds=["AUTOMATION", "KNOWN_FAILURE"],
                                    include_stale=True, case_digest=evidence.case_digest, loaded=loaded)["matches"]
            # one line per earlier script that no longer matches, so nobody rewrites what only needs a revision
            outdated = list({(m["data"]["file"], m["data"]["title"]): {
                "file": m["data"]["file"], "title": m["data"]["title"], "changed": m["changed"],
                "mapping": m["source"]["path"]} for m in found if m["standing"] == "STALE"
                and m["kind"] == "AUTOMATION" and m["binding"].get("variant_row") == item["variant_row"]}.values())
            found = [m for m in found if m["standing"] == "CURRENT"]
            automations = [m for m in found if m["kind"] == "AUTOMATION"
                           and m["binding"].get("variant_row") == item["variant_row"]]
            # `mapping` is the bound run to replay: copy its binding, run the same automation, then `finish`.
            summary = [{"file": m["data"]["file"], "title": m["data"]["title"], "qualification": m["data"]["qualification"],
                        "automation_sha256": m["binding"].get("automation_sha256"),
                        "mapping": m["source"]["path"]} for m in automations]
            for automation, match in zip(summary, automations):
                automation["dependencies_complete"] = match["data"].get("dependencies_complete")
            # replay without a new review only when the dependency closure is known; otherwise review and reuse
            reuse = [a for a in summary if a["qualification"] == "QUALIFIED" and a["dependencies_complete"]]
            candidates = [a for a in summary if a not in reuse]
            failures = [{"step": m["data"]["step"], "build": m["data"]["build"], "message": m["data"]["message"][:160]}
                        for m in found if m["kind"] == "KNOWN_FAILURE"
                        and m["binding"].get("variant_row") == item["variant_row"]]
        needs = []
        classification = row.get("classification")
        if classification == "BLOCKED_BY_TC_CONTRACT":
            needs += [f"answer {r.split(':', 1)[1]} in FTD (blocking Question)" for r in row.get("reasons") or []
                      if r.startswith("BLOCKING_QUESTION:")] or ["resolve the case contract in FTD"]
        elif classification in ("BLOCKED_PER_FTD", "REVIEW_REQUIRED_PER_FTD"):
            needs.append(f"FTD marks this case {row.get('ftd_status')}: " + (", ".join(row.get("reasons") or []) or "resolve in FTD"))
        elif classification == "DEFINITION_REVIEW_REQUIRED":
            needs.append("the Azure and FTD definitions differ: resolve in FTD before executing either")
        if state in ("MANUAL_RECONCILIATION_REQUIRED", "CLEANUP_FAILED_REVIEW_RESIDUAL_STATE"):
            needs.append(f"journal: {state}")
        if state in ("RECONCILE_BEFORE_RETRY",):
            next_action = "RECONCILE_FIRST"
        elif state in ("REIMPORT_EVIDENCE", "CONTINUE_ATTEMPT", "DONE", "STALE_CASE_REVISION"):
            next_action = state
        elif needs:
            next_action = "NEEDS_PERSON"
        elif classification == "NOT_RUNNABLE_PER_METADATA":
            next_action = "NOT_NORMATIVE_PER_FTD"  # e.g. EXPLORATORY_ONLY: may be explored, never a verdict
        elif reuse:
            next_action = "REPLAY_QUALIFIED_AUTOMATION"
        elif candidates:
            next_action = "REVIEW_AND_REUSE_CANDIDATE"
        elif outdated:
            next_action = "REVISE_EXISTING_AUTOMATION"
        else:
            next_action = "AUTHOR_AND_EXECUTE"
        if needs:
            people.append({"instance": item["key"], "needs": needs})
        lane = next((n for n, l in enumerate(lane_plan["lanes"]) if item["key"] in l["instances"]), 0)
        instances.append({"instance": item["key"], "case_id": item["case_id"], "title": case.get("title"),
                          **({"ftd": {"export_key": row.get("export_key"), "definition_digest": row.get("definition_digest")}}
                             if row else {}),
                          **({"variant_row": item["variant_row"]} if item["variant_row"] else {}),
                          "next": next_action, "lane": lane,
                          "facts": {k: row[k] for k in ("signals", "checks", "continue_after_failure", "restoration",
                                                        "execution_order") if row.get(k)},
                          "reuse": reuse, "candidates": candidates,
                          **({"outdated": outdated} if next_action == "REVISE_EXISTING_AUTOMATION" else {}),
                          "known_failures": failures})
    if not has_index:
        decisions.append({"topic": "reuse", "decision": "no knowledge index yet",
                          "why": "it is built by `finish`; nothing is reused without a qualified, current automation"})
    counts: dict[str, int] = {}
    for item in instances:
        counts[item["next"]] = counts.get(item["next"], 0) + 1
    return {"schema": SCHEMA, "workspace": workspace.as_posix(), "cases": Path(cases).as_posix(),
            "scope": (handoff_plan or {}).get("scope") or {"kind": "SELECTED_CASES"},
            "counts": counts, "decisions": decisions, "instances": instances, "lanes": lane_plan["lanes"],
            "needs_person": people, "tools": tools,
            "context_signals": (context_view or {}).get("signals"),
            "left_to_the_agent": ["how each step is performed and which tool runs it",
                                  "authoring or adapting automation faithful to each written step and oracle",
                                  "an independent review of every verdict (not by the author)",
                                  "diagnosing failures; reconciling uncertain external effects from the system of record"],
            "not_authorized_by_this_brief": NOT_AUTHORIZED,
            "rules": ["A brief is not an execution and carries no verdict.",
                      "A selection is never a full-suite result.",
                      "Only QUALIFIED, current automation is replayed; the replay is a new run, never a cached PASS."]}


def finish(workspace: Path, run: Path, *, cases: Path, automation_root: Path | None = None,
           handoff: Path | None = None) -> dict[str, Any]:
    workspace, run = Path(workspace), Path(run)
    if not run.resolve().is_relative_to(workspace.resolve()):
        raise ValueError("The run folder must be inside the workspace (the evidence root)")
    for name in ("mapping.json", "evidence.json"):
        if not (run / name).is_file():
            raise ValueError(f"{run}: a run folder needs {name}")
    review = run / "review.json"
    report = run / "report.json"
    # Independent reviews of earlier runs in this workspace attest the fidelity of unchanged automation, so a
    # clean replay needs no new review; only what failed, changed or is ambiguous goes to a reviewer.
    earlier = sorted(p for p in workspace.rglob("review.json")
                     if p.parent.resolve() != run.resolve() and (p.parent / "evidence.json").is_file())
    document = evidence.import_playwright(cases, run / "mapping.json", report if report.is_file() else None, workspace,
                                          evidence_path=run / "evidence.json",
                                          review_path=review if review.is_file() else None,
                                          automation_root=automation_root, attestation_paths=earlier)
    _write(run / "results.json", document)
    summary: dict[str, Any] = {"schema": SCHEMA + "#finish", "run": run.as_posix(), "results": {}}
    for row in document["results"]:
        summary["results"][row["status"]] = summary["results"].get(row["status"], 0) + 1
    import native_evidence  # noqa: PLC0415
    bases = [it["review"].get("basis") for row in document["results"] for it in row["verification"]["iterations"]]
    summary["review_basis"] = {b or "NONE": bases.count(b) for b in set(bases)}
    pending = {(r["test_case_id"], r["test_point_id"], it["iteration"],
                native_evidence.variant_label(r.get("variant_row")))
               for r in document["results"] for it in r["verification"]["iterations"]
               if r["verification"]["level"] != "ASSERTION_VERIFIED"}
    if pending and not review.is_file():
        summary["review"] = (f"{len(pending)} instance(s) need an independent review (review.json); "
                             "the others are verified or attested")
        template_case_map = {c["id"]: c for c in _read(cases).get("test_cases") or []}
        _write(run / "review-template.json", native_evidence.review_template(
            template_case_map, _read(run / "mapping.json"), run / "evidence.json", evidence.case_digest,
            only=pending))
        summary["review_template"] = (run / "review-template.json").as_posix()
    if handoff is not None:
        plan_doc = ftd_handoff.plan(ftd_handoff.load(handoff))
        by_key = {r["export_key"]: r for r in plan_doc["cases"] if r.get("checks")}
        cases_by_id = {c["id"]: c for c in _read(cases).get("test_cases") or []}
        items = []
        for row in document["results"]:
            case = cases_by_id.get(row["test_case_id"]) or {}
            handoff_row = by_key.get((case.get("ftd") or {}).get("ftd_key"))
            if handoff_row:
                items.append({"export_key": handoff_row["export_key"], "test_case_id": row["test_case_id"],
                              "case_status": row["status"],
                              "checks": ftd_handoff.check_verdicts(handoff_row, row,
                                                                   (case.get("runner_steps") or {}).get("offset", 0))})
        if items:
            _write(run / "check-verdicts.json", {"schema": "fte.check-verdicts.v1", "items": items})
            summary["checks"] = len(items)
    verified = evidence.verified_instances(cases, document, workspace)
    report_doc = reporting.write_report(_read(cases), document, run / "report", verified)
    defects = sorted({r["test_case_id"] for r in document["results"] for it in r["verification"]["iterations"]
                      if it["reasons"] == ["TEST_CASE_DEFECT"]})
    if defects:
        summary["test_cases_to_revise"] = {
            "cases": defects, "next": "the reviewer found the case, not the product, out of date: record it with "
                                      "`fte.py observe --kind DISCREPANCY` and revise the case at its source"}
    summary["report"] = {"path": (run / "report").as_posix(), "verified": report_doc["verified_instances"],
                         "selected": report_doc["selected_instances"]}
    runs = sorted(p.parent for p in workspace.rglob("results.json") if (p.parent / "mapping.json").is_file())
    journals = [p for p in [workspace / "journal.jsonl"] if p.is_file()]
    roots = {}
    for other in runs:  # where each run's automation lives, so `plan` can re-hash it and see an edited script
        recorded = (_read(other / "finish.json").get("automation_root") if (other / "finish.json").is_file() else None)
        if recorded:
            roots[other.as_posix()] = recorded
    if automation_root is not None:
        roots[run.as_posix()] = Path(automation_root).resolve().as_posix()
        summary["automation_root"] = roots[run.as_posix()]
    index = knowledge.build(Path(cases), runs, journals, case_digest=evidence.case_digest, automation_roots=roots)
    knowledge.write(index, workspace / "knowledge")
    summary["knowledge"] = {"entries": len(index["entries"]), "runs": len(runs)}
    return summary
