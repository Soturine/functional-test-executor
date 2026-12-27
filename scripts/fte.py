#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Sibling modules are imported explicitly so the CLI also works under `python -I` and from any directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ado import (  # noqa: E402
    AUTH_TYPES,
    AzureDevOpsError,
    AzureReadClient,
    AzureWriteClient,
    azure_result_rows,
    build_cases_document,
)
import fidelity
import ftd_context
import ftd_handoff
import evidence
import autoplan
import draft_binding
import journal
import knowledge
import lanes
import maintenance
import native_evidence
import publication
import reporting
import tool_inventory

VALID_STATUSES = {"PASS", "FAIL", "BLOCKED", "ERROR", "MANUAL_REQUIRED", "NOT_RUN", "SKIPPED", "INCONCLUSIVE", "ABORTED"}
ARTIFACT_KINDS = {"screenshot", "trace", "video", "console", "network", "log", "other"}
_KIND_BY_SUFFIX = {
    ".png": "screenshot", ".jpg": "screenshot", ".jpeg": "screenshot",
    ".webp": "screenshot", ".zip": "trace", ".webm": "video", ".mp4": "video",
    ".har": "network", ".log": "log", ".txt": "log",
}


def result_artifacts(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Artifacts as [{path, kind}]; plain path strings are still accepted."""
    items = []
    for raw in result.get("artifacts") or []:
        if isinstance(raw, dict):
            path = Path(str(raw.get("path") or ""))
            kind = str(raw.get("kind") or "").lower()
        else:
            path, kind = Path(str(raw)), ""
        items.append({"path": path, "kind": kind or _KIND_BY_SUFFIX.get(path.suffix.lower(), "other")})
    return items


def result_summary(result: dict[str, Any]) -> str:
    return str(result.get("summary") or result.get("reason") or "").strip()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_config(path: Path) -> dict[str, Any]:
    value = load_json(path)
    if not isinstance(value, dict):
        raise ValueError("Config must be a JSON object")
    return value


def case_map(document: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(item["id"]): item for item in document.get("test_cases", [])}


def validate_results(
    cases_doc: dict[str, Any], results_doc: dict[str, Any]
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(cases_doc, dict) or not isinstance(results_doc, dict):
        return ["Case and result documents must be objects"], []
    if not isinstance(cases_doc.get("test_cases"), list) or not isinstance(results_doc.get("results"), list):
        return ["Case and result collections must be lists"], []
    cases = case_map(cases_doc)
    seen: set[tuple[int, Any]] = set()

    for index, result in enumerate(results_doc.get("results", []), start=1):
        if not isinstance(result, dict):
            errors.append(f"result[{index}]: expected object")
            continue
        try:
            case_id = int(result.get("test_case_id"))
        except (TypeError, ValueError):
            errors.append(f"result[{index}]: test_case_id is required")
            continue

        if case_id not in cases:
            errors.append(
                f"result[{index}]: Test Case {case_id} is not in cases.json"
            )
            continue

        try:
            points = cases[case_id].get("point_assignments") or []
            if points:
                point = evidence.unique_point(cases[case_id], result)
            else:
                point = None
            identity = (case_id, point)
            if identity in seen:
                errors.append(f"TC {case_id}: duplicate execution point {point}")
            seen.add(identity)
        except (ValueError, AzureDevOpsError, TypeError) as exc:
            errors.append(str(exc))
        status = result.get("status", "")
        if not isinstance(status, str) or status not in VALID_STATUSES:
            errors.append(f"TC {case_id}: invalid status {status!r}")
            continue

        if status == "FAIL":
            failed_step = result.get("failed_step")
            if failed_step is None:
                errors.append(f"TC {case_id}: FAIL requires failed_step")
            else:
                step_ids = {
                    int(step.get("index"))
                    for step in cases[case_id].get("steps", [])
                }
                try:
                    valid_step = int(failed_step) in step_ids
                except (ValueError, TypeError):
                    valid_step = False
                if not valid_step:
                    errors.append(
                        f"TC {case_id}: failed_step {failed_step} is not present in the TC"
                    )

            if not str(result.get("observed") or "").strip():
                warnings.append(f"TC {case_id}: FAIL has no observed behavior")

            if not any(a["kind"] == "screenshot" for a in result_artifacts(result)):
                warnings.append(f"TC {case_id}: FAIL has no screenshot artifact")

        if (
            status in {"BLOCKED", "ERROR", "MANUAL_REQUIRED"}
            and not result_summary(result)
        ):
            warnings.append(f"TC {case_id}: {status} has no summary")

        for artifact in result_artifacts(result):
            path = artifact["path"]
            if artifact["kind"] not in ARTIFACT_KINDS:
                warnings.append(
                    f"TC {case_id}: unknown artifact kind {artifact['kind']!r}"
                )
            if not path.exists():
                warnings.append(
                    f"TC {case_id}: artifact does not exist: {path}"
                )

    return errors, warnings


def cmd_case_digests(args: argparse.Namespace) -> int:
    document = load_json(args.cases)
    rows = [{"test_case_id": c["id"], "revision": c.get("revision"),
             "case_digest": evidence.case_digest(c),
             "point_assignments": c.get("point_assignments", [])}
            for c in document["test_cases"]]
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


def cmd_import_playwright(args: argparse.Namespace) -> int:
    document = evidence.import_playwright(args.cases, args.mapping, args.report, args.root,
                                          evidence_path=args.evidence, review_path=args.review,
                                          automation_root=args.automation_root)
    save_json(args.out, document)
    counts: dict[str, int] = {}
    for row in document["results"]:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(f"Imported {len(document['results'])} execution(s) -> {args.out}: "
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0


def _selection(values: list[str]) -> list[tuple[int, int | None, int | None]]:
    selection = []
    for value in values:
        parts = value.split(":")
        if len(parts) not in (2, 3):
            raise ValueError("Select instances as CASE:POINT[:ITERATION] (POINT may be 'local')")
        point = None if parts[1] == "local" else int(parts[1])
        selection.append((int(parts[0]), point, int(parts[2]) if len(parts) == 3 else None))
    return selection


def cmd_journal(args: argparse.Namespace) -> int:
    if args.action == "init":
        journal.init(args.journal, load_json(args.cases), _selection(args.select), evidence.case_digest)
        print(f"Journal -> {args.journal}")
        return 0
    if args.action == "record":
        data: dict[str, Any] = {}
        for pair in args.data or []:
            key, _, value = pair.partition("=")
            data[key] = {"true": True, "false": False}.get(value, value)
        entry = journal.record(args.journal, args.instance, args.event, root=args.root, **data)
        print(json.dumps(entry, ensure_ascii=False))
        return 0
    cases = load_json(args.cases) if args.cases else None
    state = journal.status(args.journal, cases, evidence.case_digest)
    summary = {k: {"next_action": v["next_action"], "attempts": v["attempts"], "outcomes": v["outcomes"]}
               for k, v in state["instances"].items()}
    print(json.dumps({"selected": state["selected"], "pending": state["pending"], "instances": summary},
                     ensure_ascii=False, indent=2))
    return 0


def cmd_plan_reexecution(args: argparse.Namespace) -> int:
    document = maintenance.plan(load_json(args.before), load_json(args.after),
                                load_json(args.results) if args.results else None)
    save_json(args.out, document)
    print(f"{len(document['execute'])} instance(s) to execute, {len(document['historical_results'])} "
          f"historical result(s) not inherited -> {args.out}")
    return 0


def cmd_handoff(args: argparse.Namespace) -> int:
    document = ftd_handoff.plan(ftd_handoff.load(args.handoff), load_json(args.cases) if args.cases else None)
    save_json(args.out, document)
    counts = ", ".join(f"{k} {v}" for k, v in sorted(document["counts"].items()))
    scope = document["scope"]
    label = ("full package" if scope["kind"] == "FULL_PACKAGE" else
             f"{scope['mode']} selection of {scope['counts']['included']}/{scope['counts']['total']} cases "
             "(never a full-suite result)")
    print(f"{len(document['cases'])} handoff case(s), {label}: {counts}; {len(document['discrepancies'])} definition "
          f"discrepancy(ies) -> {args.out}")
    return 0


def cmd_handoff_cases(args: argparse.Namespace) -> int:
    document = ftd_handoff.local_cases(ftd_handoff.load(args.handoff))
    save_json(args.out, document)
    rows = sum(len(c.get("variant_rows") or []) for c in document["test_cases"])
    print(f"{len(document['test_cases'])} local case(s) bound to export_key + definition_digest, {rows} declared "
          f"variant row(s), {len(document['retired_not_included'])} retired left out -> {args.out}")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    brief = autoplan.plan(args.workspace, cases=args.cases, handoff=args.handoff, project=args.project,
                          resources=args.resources, context=args.context, probe_tools=not args.no_tools)
    out = save_json(args.workspace / "brief.json", brief) or args.workspace / "brief.json"
    print(f"{len(brief['instances'])} instance(s): " + ", ".join(f"{k} {v}" for k, v in sorted(brief["counts"].items())))
    for decision in brief["decisions"]:
        print(f"  {decision['topic']}: {decision['decision']} ({decision['why']})")
    grouped: dict[str, list[str]] = {}
    for person in brief["needs_person"]:
        grouped.setdefault(person["needs"][0].split(":")[0], []).append(person["instance"].split(":")[0])
    for need, ids in grouped.items():  # one line per kind of need; the details are in the brief
        print(f"  needs a person ({len(ids)}): {need}: cases {', '.join(ids[:12])}{' ...' if len(ids) > 12 else ''}")
    print(f"-> {out}. Not authorized by this brief: {', '.join(brief['not_authorized_by_this_brief'])}.")
    return 0


def cmd_finish(args: argparse.Namespace) -> int:
    summary = autoplan.finish(args.workspace, args.run, cases=args.cases, automation_root=args.automation_root,
                              handoff=args.handoff)
    save_json(args.run / "finish.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def cmd_knowledge(args: argparse.Namespace) -> int:
    if args.action == "build":
        index = knowledge.build(args.cases, args.run or [], args.journal or [], case_digest=evidence.case_digest)
        knowledge.write(index, args.out)
        counts: dict[str, int] = {}
        for entry in index["entries"]:
            counts[entry["kind"]] = counts.get(entry["kind"], 0) + 1
        print(f"{len(index['entries'])} entries ({', '.join(f'{k} {v}' for k, v in sorted(counts.items()))}) -> {args.out}")
        return 0
    result = knowledge.query(args.out, load_json(args.cases), case_id=args.case, export_key=args.export_key,
                             text=args.text, kinds=args.kind, include_stale=args.include_stale,
                             automation_root=args.automation_root, case_digest=evidence.case_digest)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


def cmd_lanes(args: argparse.Namespace) -> int:
    durations = lanes.durations_from_results([load_json(p) for p in args.durations or []])
    document = lanes.plan(load_json(args.cases), load_json(args.resources) if args.resources else None, durations)
    save_json(args.out, document)
    print(f"{document['recommendation']}: {len(document['lanes'])} lane(s), {len(document['instances'])} instance(s); "
          f"{document['why']} -> {args.out}")
    return 0


def cmd_checks(args: argparse.Namespace) -> int:
    """Per-check verdicts of consolidated FTD cases, from verified results joined by ftd-key."""
    plan_doc = ftd_handoff.plan(ftd_handoff.load(args.handoff))
    by_key = {row["export_key"]: row for row in plan_doc["cases"] if row.get("checks")}
    cases = load_json(args.cases)
    keys = {c["id"]: (c.get("ftd") or {}).get("ftd_key") for c in cases.get("test_cases", [])}
    offsets = {c["id"]: (c.get("runner_steps") or {}).get("offset", 0) for c in cases.get("test_cases", [])}
    output = []
    for result in load_json(args.results).get("results", []):
        row = by_key.get(keys.get(result.get("test_case_id")))
        if row is None:
            continue
        output.append({"export_key": row["export_key"], "definition_digest": row["definition_digest"],
                       "test_case_id": result["test_case_id"], "test_point_id": result.get("test_point_id"),
                       "case_status": result.get("status"),
                       "checks": ftd_handoff.check_verdicts(row, result, offsets.get(result["test_case_id"], 0))})
    save_json(args.out, {"schema": "fte.check-verdicts.v1", "package_digest": plan_doc["package_digest"],
                         "items": output})
    print(f"{len(output)} consolidated result(s) split into per-check verdicts -> {args.out}")
    return 0


def cmd_context(args: argparse.Namespace) -> int:
    context = ftd_context.load(args.context)
    handoff = ftd_handoff.load(args.handoff) if args.handoff else None
    document = ftd_context.view(context, handoff)
    save_json(args.out, document)
    binding = document["binding"]
    state = binding.get("status", "not checked") if binding["checked"] else "not checked"
    print(f"{context['schema']}: {len(context['entries'])} entr(ies) {document['authority_counts']}; "
          f"{len(document['signals'])} signal(s); binding to handoff: {state} -> {args.out}")
    return 0


def cmd_observe(args: argparse.Namespace) -> int:
    context = ftd_context.load(args.context)
    result = None
    if args.result:
        rows = [r for r in load_json(args.result).get("results", [])
                if (args.test_case_id is None or r.get("test_case_id") == args.test_case_id)
                and (args.test_point_id is None or r.get("test_point_id") == args.test_point_id)]
        if len(rows) != 1:
            raise SystemExit(f"--result must select exactly one result row (found {len(rows)}); "
                             "use --test-case-id and --test-point-id")
        result = rows[0]
    record = ftd_context.observation(context, args.case, args.kind, args.statement, args.observed_by,
                                     result=result, environment=args.environment, evidence_refs=args.evidence_ref)
    path = ftd_context.write_observation(record, args.out_dir)
    print(f"{record['kind']} observation for {record['export_key']} written locally -> {path} "
          "(FTD validates it on contribute; it never edits an oracle)")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    document = tool_inventory.inventory(tool_inventory.load_probes(args.probes), args.cwd)
    save_json(args.out, document)
    for item in document["tools"]:
        print(f"  {item['state']:<13} {item['tool']:<28} {item.get('version_line', '')}")
    print(f"{document['counts']} -> {args.out} (presence is not qualification; nothing installed)")
    return 0


def cmd_draft_binding(args: argparse.Namespace) -> int:
    document = draft_binding.draft(load_json(args.cases), args.evidence, case_digest=evidence.case_digest,
                                   origin=args.origin, build=args.build,
                                   previous=[load_json(p) for p in args.previous or []])
    save_json(args.out, document)
    left = document["draft"]
    print(f"{len(document['bindings'])} binding(s) drafted, {len(left['to_resolve'])} point(s) to resolve, "
          f"{len(left['cases_without_a_test'])} case(s) without a test -> {args.out}")
    for item in left["to_resolve"]:
        print(f"  {item['reason']}: {item['title']} {item.get('detail', '')}")
    return 0


def cmd_review_template(args: argparse.Namespace) -> int:
    cases = case_map(load_json(args.cases))
    mapping = load_json(evidence.safe_file(args.root, args.mapping))
    document = native_evidence.review_template(cases, mapping, evidence.safe_file(args.root, args.evidence),
                                               evidence.case_digest)
    save_json(args.out, document)
    print(f"Review skeleton for {len(document['items'])} binding(s) -> {args.out}")
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    client = AzureReadClient.from_config(config, args.auth)
    document = client.fetch_cases(args.plan_id, args.suite_id)
    document["fetched_at"] = datetime.now(timezone.utc).isoformat()
    save_json(args.out, document)
    suites = len(document["source"]["suites"])
    print(
        f"Fetched {len(document['test_cases'])} test case(s) "
        f"from {suites} suite(s) -> {args.out}"
    )
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    """GET-only plan inspection, optionally compared with an FTD package."""
    if args.raw:
        raw_plan = load_json(args.raw)
    else:
        if args.config is None or args.plan_id is None:
            raise ValueError("--config and --plan-id are required unless --raw is given")
        client = AzureReadClient.from_config(load_config(args.config), args.auth)
        raw_plan = client.read_plan(args.plan_id, args.suite_id)
        raw_plan["fetched_at"] = datetime.now(timezone.utc).isoformat()
        save_json(args.out / "azure-raw.json", raw_plan)

    document = build_cases_document(raw_plan)
    document["fetched_at"] = raw_plan.get("fetched_at")
    save_json(args.out / "cases.json", document)
    placements = sum(len(c["suites"]) for c in document["test_cases"])
    print(
        f"Inspected {len(document['source']['suites'])} suite(s), "
        f"{len(document['test_cases'])} unique test case(s), "
        f"{placements} suite placement(s) -> {args.out}"
    )

    readiness = readiness_report(document)
    save_json(args.out / "readiness.json", readiness)
    print(
        "Readiness (diagnostic): "
        + ", ".join(f"{k} {v}" for k, v in readiness["summary"]["classification"].items() if v)
    )

    if args.ftd_package:
        package = load_json(args.ftd_package)
        report = fidelity.compare(document, package)
        report["readiness_vs_ftd"] = fidelity.readiness_crosstab(readiness, package)
        save_json(args.out / "fidelity.json", report)
        (args.out / "fidelity.md").write_text(
            fidelity.render_markdown(report), encoding="utf-8"
        )
        labels = report["summary"]["labels"]
        print("Fidelity: " + " / ".join(f"{k} {v}" for k, v in labels.items()))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    cases_doc = load_json(args.cases)
    results_doc = load_json(args.results)
    errors, warnings = validate_results(cases_doc, results_doc)

    for message in warnings:
        print(f"WARNING: {message}")
    for message in errors:
        print(f"ERROR: {message}", file=sys.stderr)

    if errors:
        return 2

    print(
        f"Valid: {len(results_doc.get('results', []))} result(s), "
        f"{len(warnings)} warning(s)"
    )
    return 0


# Structural diagnostics only. The host agent owns semantic routing. No label here means READY:
# the best structural outcome is NEEDS_AGENT_REVIEW, because only the agent can judge executability.
READINESS = ("NEEDS_AGENT_REVIEW", "BLOCKED_BY_TC_CONTRACT", "UNKNOWN",
             "NOT_RUNNABLE_PER_METADATA", "METADATA_REQUIRES_REVIEW")


def diagnose_readiness(case: dict[str, Any]) -> dict[str, Any]:
    gaps = []
    signals = []
    steps = case.get("steps") or []
    if not steps:
        gaps.append("NO_STEPS")
    for step in steps:
        if step.get("kind") == "shared_steps":
            gaps.append(f"SHARED_STEPS_NOT_RESOLVED:{step.get('shared_steps_id')}")
            continue
        if not step.get("action"):
            gaps.append(f"STEP_{step['index']}_WITHOUT_ACTION")
    gaps.extend(case.get("parameter_issues") or [])
    if case.get("parameters") and not case.get("iterations") and not case.get("parameter_values"):
        gaps.append("PARAMETERS_WITHOUT_VALUES")
    metadata = case.get("ftd_metadata") or {}
    issues = case.get("ftd_metadata_issues") or []
    if case.get("iterations"):
        signals.append(f"ITERATIONS:{len(case['iterations'])}")
    for shared in case.get("shared_steps") or []:
        signals.append(f"SHARED_STEPS_RESOLVED:{shared['id']}@{shared['revision']}")
    if metadata.get("question_refs"):
        signals.append("OPEN_QUESTION_REFS:" + ",".join(map(str, metadata["question_refs"])))
    blocking_questions = metadata.get("blocking_question_refs")
    if isinstance(blocking_questions, list):
        # A blocking Question is a contract gap even on a READY case (FTD v2.7.0 declares them in V1).
        gaps.extend(f"BLOCKING_QUESTION:{q}" for q in blocking_questions)
    if isinstance(metadata.get("maintenance"), dict) and metadata["maintenance"]:
        signals.append("FTD_LINEAGE:" + json.dumps(metadata["maintenance"], sort_keys=True, separators=(",", ":")))
    blockers = (metadata.get("automation") or {}).get("readiness_blockers") if isinstance(metadata.get("automation"), dict) else None
    if blockers:
        signals.append("READINESS_BLOCKERS:" + ",".join(map(str, blockers)))
    classification = "NEEDS_AGENT_REVIEW"
    if any(g.startswith(("SHARED_STEPS", "SHARED_PARAMETER")) for g in gaps):
        classification = "UNKNOWN"
    elif gaps:
        classification = "BLOCKED_BY_TC_CONTRACT"
    elif issues:
        # Missing, malformed, conflicting or unknown-version metadata never reads as READY.
        classification = "METADATA_REQUIRES_REVIEW"
    elif metadata and metadata.get("status") != "READY":
        classification = "NOT_RUNNABLE_PER_METADATA"
    return {
        "test_case_id": case.get("id"),
        "ftd_key": (case.get("ftd") or {}).get("ftd_key"),
        "title": case.get("title"),
        "classification": classification,
        "tc_contract_gaps": gaps,
        "automation_harness_gaps": [],
        "signals": signals,
        "metadata_issues": issues,
        "published_status": metadata.get("status"),
        "published_automation": metadata.get("automation"),
        "requires_semantic_review": True,
    }


def readiness_report(cases_doc: dict[str, Any]) -> dict[str, Any]:
    cases = [diagnose_readiness(c) for c in cases_doc.get("test_cases", [])]
    counts = {name: 0 for name in READINESS}
    for item in cases:
        counts[item["classification"]] += 1
    return {
        "schema_version": "0.2",
        "purpose": "structural diagnostic only; agent determines executability",
        "summary": {"cases": len(cases), "classification": counts,
                    "cases_with_tc_contract_gaps": sum(1 for c in cases if c["tc_contract_gaps"])},
        "cases": cases,
    }


def enrich_result(
    case: dict[str, Any], result: dict[str, Any]
) -> dict[str, Any]:
    enriched = dict(result)
    enriched["status"] = str(enriched.get("status", "")).upper()
    failed_step = enriched.get("failed_step")

    if failed_step is not None:
        for step in case.get("steps", []):
            if int(step.get("index")) == int(failed_step):
                enriched.setdefault("action", step.get("action"))
                enriched.setdefault("expected", step.get("expected"))
                break

    return enriched


def cmd_publish(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    cases_doc = load_json(args.cases)
    results_doc = load_json(args.results)

    errors, warnings = validate_results(cases_doc, results_doc)
    for message in warnings:
        print(f"WARNING: {message}")

    if errors:
        for message in errors:
            print(f"ERROR: {message}", file=sys.stderr)
        return 2

    cases = case_map(cases_doc)
    plan_id = int(
        cases_doc.get("source", {}).get("plan_id")
        or args.plan_id
        or 0
    )
    if not plan_id:
        raise ValueError(
            "plan_id is missing from cases.json and --plan-id was not supplied"
        )

    publish_cfg = config.get("publish", {})
    title = args.title or str(
        publish_cfg.get("run_title") or "Functional Test Executor"
    )
    # All local checks before credentials or remote writes.
    evidence.verify_for_publication(args.cases, results_doc, args.evidence_root)
    source = cases_doc.get("source") or {}
    azure = config.get("azure") or {}
    if (not source.get("organization_url") or source["organization_url"].rstrip("/") != str(azure.get("organization_url", "")).rstrip("/")
            or source.get("project") != azure.get("project")):
        raise ValueError("Fetched source and publication destination do not match; fetch again")
    if args.plan_id is not None and args.plan_id != plan_id:
        raise ValueError("Explicit plan differs from fetched source")
    prepared = []
    for result in results_doc["results"]:
        case = cases[int(result["test_case_id"])]
        enriched = enrich_result(case, result)
        rows = azure_result_rows(case, enriched)
        prepared.append((enriched, rows))
    plan = {"schema_version": "1.0", "organization": source["organization_url"],
            "project": source["project"], "plan_id": plan_id, "title": title,
            "complete_run": bool(publish_cfg.get("complete_run", True)),
            "cases_digest": evidence.digest(cases_doc), "results_digest": evidence.digest(results_doc),
            "rows": [{"case": result["test_case_id"], "revision": result["test_case_revision"],
                      "point": point, "body": body, "artifacts": result.get("artifacts", [])}
                     for result, rows in prepared for point, body in rows]}
    plan_hash = evidence.digest(plan)
    if args.dry_run:
        save_json(args.plan_out, {"plan": plan, "sha256": plan_hash})
        print(json.dumps({"plan": plan, "sha256": plan_hash}, ensure_ascii=False, indent=2))
        return 0
    if not args.approve or not args.approved_digest:
        raise ValueError("Publication requires --approve --approved-digest from reviewed dry-run")
    saved = load_json(args.plan_out)
    if saved.get("sha256") != plan_hash or evidence.digest(saved.get("plan")) != plan_hash or args.approved_digest != plan_hash:
        raise ValueError("Publication plan changed or approval digest mismatch; prepare again")
    client = AzureWriteClient.from_config(config, args.auth)
    fresh = client.fetch_cases(plan_id, source.get("suite_id"))
    remote = case_map(fresh)
    for result, rows in prepared:
        case = cases[int(result["test_case_id"])]
        current = remote.get(case["id"])
        if not current or case.get("revision") is None or current.get("revision") != case["revision"]:
            raise ValueError(f"TC {case['id']}: stale or missing revision; fetch again")
        if evidence.case_digest(current) != evidence.case_digest(case):
            raise ValueError(f"TC {case['id']}: remote case changed; fetch again")
    # Durable journal + read-back reconciliation: a retry adopts existing remote state, never duplicates.
    try:
        summary = publication.publish(client, plan, plan_hash, plan["rows"], args.summary_out,
                                      evidence.safe_file, args.evidence_root)
    except publication.ReconciliationRequired as exc:
        raise ValueError(f"Reconciliation required: {exc}") from exc
    print(json.dumps(summary, ensure_ascii=False))
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    cases_doc, results_doc = load_json(args.cases), load_json(args.results)
    errors, _ = validate_results(cases_doc, results_doc)
    if errors:
        raise ValueError("; ".join(errors))
    verified = evidence.verified_instances(args.cases, results_doc, args.root) if args.root else {}
    doc = reporting.write_report(cases_doc, results_doc, args.out, verified)
    print(f"Local report -> {args.out}: selected {doc['selected_instances']}, attempted {doc['attempted_instances']}, "
          f"verified {doc['verified_instances']}, unverified claims {doc['unverified_claims']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fte",
        description="Functional Test Executor helper",
    )
    parser.add_argument("--version", action="version", version=f"fte {reporting.VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser(
        "fetch",
        help="Fetch Test Cases from Azure DevOps Test Plans",
    )
    fetch.add_argument("--config", type=Path, required=True)
    fetch.add_argument("--plan-id", type=int, required=True)
    fetch.add_argument("--auth", choices=AUTH_TYPES, help="Override azure.auth_type")
    fetch.add_argument(
        "--suite-id",
        type=int,
        help="Read one suite only; omit to read every suite in the plan",
    )
    fetch.add_argument(
        "--out",
        type=Path,
        default=Path(".fte/cases.json"),
    )
    fetch.set_defaults(func=cmd_fetch)

    inspect = sub.add_parser(
        "inspect",
        help="Read a Test Plan (GET only) and optionally compare it with an FTD package",
    )
    inspect.add_argument("--config", type=Path)
    inspect.add_argument("--plan-id", type=int)
    inspect.add_argument("--suite-id", type=int)
    inspect.add_argument("--auth", choices=AUTH_TYPES, help="Override azure.auth_type")
    inspect.add_argument(
        "--raw",
        type=Path,
        help="Re-inspect a saved azure-raw.json instead of reading Azure",
    )
    inspect.add_argument(
        "--ftd-package",
        type=Path,
        help="Optional FTD azure-export-package.json used only as an audit oracle",
    )
    inspect.add_argument("--out", type=Path, default=Path(".fte/inspection"))
    inspect.set_defaults(func=cmd_inspect)

    validate = sub.add_parser(
        "validate",
        help="Validate local execution results",
    )
    validate.add_argument(
        "--cases",
        type=Path,
        default=Path(".fte/cases.json"),
    )
    validate.add_argument(
        "--results",
        type=Path,
        default=Path(".fte/results.json"),
    )
    validate.set_defaults(func=cmd_validate)

    publish = sub.add_parser(
        "publish",
        help="Publish results and evidence to Azure DevOps",
    )
    publish.add_argument("--config", type=Path, required=True)
    publish.add_argument(
        "--cases",
        type=Path,
        default=Path(".fte/cases.json"),
    )
    publish.add_argument(
        "--results",
        type=Path,
        default=Path(".fte/results.json"),
    )
    publish.add_argument("--plan-id", type=int)
    publish.add_argument("--auth", choices=AUTH_TYPES, help="Override azure.auth_type")
    publish.add_argument("--title")
    publish.add_argument(
        "--summary-out",
        type=Path,
        default=Path(".fte/publish-summary.json"),
    )
    publish.add_argument("--dry-run", action="store_true")
    publish.add_argument("--approve", action="store_true")
    publish.add_argument("--approved-digest")
    publish.add_argument("--plan-out", type=Path, default=Path(".fte/publication-plan.json"))
    publish.add_argument("--evidence-root", type=Path, default=Path(".fte"))
    publish.set_defaults(func=cmd_publish)

    digests = sub.add_parser("case-digests", help="Print case revision/digest/point bindings")
    digests.add_argument("--cases", type=Path, default=Path(".fte/cases.json"))
    digests.set_defaults(func=cmd_case_digests)
    imp = sub.add_parser("import-playwright", help="Import native Playwright JSON report with explicit case mapping")
    imp.add_argument("--cases", type=Path, required=True)
    imp.add_argument("--mapping", type=Path, required=True)
    imp.add_argument("--report", type=Path, help="Native Playwright JSON report (required for legacy bindings)")
    imp.add_argument("--evidence", type=Path, help="FTE evidence reporter output (fte.binding.v2)")
    imp.add_argument("--review", type=Path, help="Independent semantic review (fte.review.v1)")
    imp.add_argument("--automation-root", type=Path, help="Playwright rootDir, to detect edits after the run")
    imp.add_argument("--root", type=Path, default=Path(".fte"))
    imp.add_argument("--out", type=Path, default=Path(".fte/results.json"))
    imp.set_defaults(func=cmd_import_playwright)
    drf = sub.add_parser("draft-binding", help="Draft mapping.json from the run evidence and the cases, to confirm")
    drf.add_argument("--cases", type=Path, required=True)
    drf.add_argument("--evidence", type=Path, required=True)
    drf.add_argument("--origin", required=True, help="Origin the run was meant to test, e.g. http://127.0.0.1:4310")
    drf.add_argument("--build", help="Build the run was meant to test, when the system reports one")
    drf.add_argument("--previous", type=Path, nargs="*", help="Earlier mapping.json files, for tests that stopped early")
    drf.add_argument("--out", type=Path, required=True)
    drf.set_defaults(func=cmd_draft_binding)
    tmpl = sub.add_parser("review-template", help="Skeleton semantic review bound to exact digests")
    tmpl.add_argument("--cases", type=Path, required=True)
    tmpl.add_argument("--mapping", type=Path, required=True)
    tmpl.add_argument("--evidence", type=Path, required=True)
    tmpl.add_argument("--root", type=Path, default=Path(".fte"))
    tmpl.add_argument("--out", type=Path, default=Path(".fte/review.json"))
    tmpl.set_defaults(func=cmd_review_template)
    jour = sub.add_parser("journal", help="Append-only execution journal for safe case-level restart")
    jour.add_argument("action", choices=("init", "record", "status"))
    jour.add_argument("--journal", type=Path, default=Path(".fte/journal.jsonl"))
    jour.add_argument("--cases", type=Path)
    jour.add_argument("--select", nargs="+", help="CASE:POINT[:ITERATION] instances (init)")
    jour.add_argument("--instance", help="CASE:POINT:ITERATION key as printed by status (record)")
    jour.add_argument("--event", choices=journal.EVENTS)
    jour.add_argument("--data", nargs="*", help="key=value pairs, e.g. outcome=BLOCKED status=ok path=...")
    jour.add_argument("--root", type=Path, default=Path(".fte"))
    jour.set_defaults(func=cmd_journal)
    reex = sub.add_parser("plan-reexecution", help="Impact of case maintenance between two snapshots")
    reex.add_argument("--before", type=Path, required=True)
    reex.add_argument("--after", type=Path, required=True)
    reex.add_argument("--results", type=Path)
    reex.add_argument("--out", type=Path, default=Path(".fte/reexecution-plan.json"))
    reex.set_defaults(func=cmd_plan_reexecution)
    hand = sub.add_parser("handoff", help="Read an FTD execution handoff (ftd-execution-handoff/1); offline")
    hand.add_argument("--handoff", type=Path, required=True)
    hand.add_argument("--cases", type=Path, help="Azure snapshot from fetch/inspect, joined by ftd-key")
    hand.add_argument("--out", type=Path, default=Path(".fte/handoff-plan.json"))
    hand.set_defaults(func=cmd_handoff)
    doc = sub.add_parser("doctor", help="Read-only inventory of native tools on this host; never installs")
    doc.add_argument("--probes", type=Path, help="fte.tool-probes.v1 file (default: references/tool-probes.json)")
    doc.add_argument("--cwd", type=Path, help="Directory to probe project-local tools from")
    doc.add_argument("--out", type=Path, default=Path(".fte/tool-inventory.json"))
    doc.set_defaults(func=cmd_doctor)
    hcs = sub.add_parser("handoff-cases", help="Local cases from an FTD handoff for runs without Azure; offline")
    hcs.add_argument("--handoff", type=Path, required=True)
    hcs.add_argument("--out", type=Path, default=Path(".fte/cases.json"))
    hcs.set_defaults(func=cmd_handoff_cases)
    chk = sub.add_parser("checks", help="Per-check verdicts of consolidated FTD cases from verified results; offline")
    chk.add_argument("--handoff", type=Path, required=True)
    chk.add_argument("--cases", type=Path, required=True, help="Azure snapshot whose cases carry ftd-key")
    chk.add_argument("--results", type=Path, required=True)
    chk.add_argument("--out", type=Path, default=Path(".fte/check-verdicts.json"))
    chk.set_defaults(func=cmd_checks)
    pln = sub.add_parser("plan", help="Start here: work out how to execute the given cases (brief, no execution)")
    pln.add_argument("--cases", type=Path, help="Azure or local cases document")
    pln.add_argument("--handoff", type=Path, help="FTD execution handoff; local cases are derived when --cases is absent")
    pln.add_argument("--workspace", type=Path, default=Path(".fte"))
    pln.add_argument("--project", type=Path, help="Project folder for the tool inventory (default: current folder)")
    pln.add_argument("--resources", type=Path, help="Optional override: fte.resources.v1 (isolated environments)")
    pln.add_argument("--context", type=Path, help="Optional FTD project context")
    pln.add_argument("--no-tools", action="store_true", help="Skip the tool inventory")
    pln.set_defaults(func=cmd_plan)
    fin = sub.add_parser("finish", help="After a run: import, per-check verdicts, report and knowledge in one step")
    fin.add_argument("--run", type=Path, required=True, help="Run folder with mapping.json, evidence.json[, report.json, review.json]")
    fin.add_argument("--cases", type=Path, required=True)
    fin.add_argument("--workspace", type=Path, default=Path(".fte"))
    fin.add_argument("--automation-root", type=Path)
    fin.add_argument("--handoff", type=Path)
    fin.set_defaults(func=cmd_finish)
    kno = sub.add_parser("knowledge", help="Derived execution knowledge index bound to FTD identities; offline")
    kno.add_argument("action", choices=("build", "query"))
    kno.add_argument("--cases", type=Path, required=True, help="Cases the entries are bound to (query: current cases)")
    kno.add_argument("--run", type=Path, nargs="*", help="Run folders with mapping.json and results.json (build)")
    kno.add_argument("--journal", type=Path, nargs="*", help="Execution journals (build)")
    kno.add_argument("--out", type=Path, default=Path(".fte/knowledge"))
    kno.add_argument("--case", type=int)
    kno.add_argument("--export-key")
    kno.add_argument("--text")
    kno.add_argument("--kind", nargs="*", choices=("CASE", "RESULT", "AUTOMATION", "KNOWN_FAILURE", "EXTERNAL_EFFECT",
                                                   "RECOVERY"))
    kno.add_argument("--include-stale", action="store_true")
    kno.add_argument("--automation-root", type=Path, help="Re-check automation entries against the current files")
    kno.set_defaults(func=cmd_knowledge)
    lns = sub.add_parser("lanes", help="Conservative distribution of instances over isolated environments; plans only")
    lns.add_argument("--cases", type=Path, required=True)
    lns.add_argument("--resources", type=Path, help="fte.resources.v1: environments and what each instance touches")
    lns.add_argument("--durations", type=Path, nargs="*", help="Earlier results whose durations are reused as estimates")
    lns.add_argument("--out", type=Path, default=Path(".fte/lanes.json"))
    lns.set_defaults(func=cmd_lanes)
    ctx = sub.add_parser("context", help="Validate an optional FTD project context (ftd-project-context/1); offline")
    ctx.add_argument("--context", type=Path, required=True, help="Full context or a slice for fte")
    ctx.add_argument("--handoff", type=Path, help="Bind the context to this handoff's case identities")
    ctx.add_argument("--out", type=Path, default=Path(".fte/context-view.json"))
    ctx.set_defaults(func=cmd_context)
    obs = sub.add_parser("observe", help="Write an ftd-execution-observation/1 record locally (never into FTD)")
    obs.add_argument("--context", type=Path, required=True, help="The full ftd-project-context/1 document")
    obs.add_argument("--case", required=True, help="FTD case id, e.g. TC-001")
    obs.add_argument("--kind", required=True, choices=("RESULT", "EVIDENCE", "IMPEDIMENT", "DISCREPANCY"))
    obs.add_argument("--statement", required=True)
    obs.add_argument("--observed-by", required=True, help="Executor identity, e.g. fte-0.3.0/<host>")
    obs.add_argument("--result", type=Path, help="FTE results file; required for RESULT")
    obs.add_argument("--test-case-id", type=int, help="Azure/local test case id of the result row")
    obs.add_argument("--test-point-id", type=int, help="Test Point of the result row")
    obs.add_argument("--environment", help="Environment label (no URL credentials)")
    obs.add_argument("--evidence-ref", action="append", default=[], help="Evidence reference, repeatable")
    obs.add_argument("--out-dir", type=Path, default=Path(".fte/observations"))
    obs.set_defaults(func=cmd_observe)
    report = sub.add_parser("report", help="Render offline selected-scope execution report")
    report.add_argument("--cases", type=Path, default=Path(".fte/cases.json"))
    report.add_argument("--results", type=Path, default=Path(".fte/results.json"))
    report.add_argument("--out", type=Path, default=Path(".fte/report"))
    report.add_argument("--root", type=Path, help="Evidence root; re-derives assertion-verified PASS/FAIL from v2 receipts")
    report.set_defaults(func=cmd_report)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        return int(args.func(args))
    except (
        AzureDevOpsError,
        ValueError,
        OSError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
