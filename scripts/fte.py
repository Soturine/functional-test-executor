#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ado import (
    AUTH_TYPES,
    AzureDevOpsError,
    AzureReadClient,
    AzureWriteClient,
    azure_result_rows,
    build_cases_document,
)
import fidelity

VALID_STATUSES = {"PASS", "FAIL", "BLOCKED", "ERROR", "MANUAL_REQUIRED"}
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
    cases = case_map(cases_doc)
    seen: set[int] = set()

    for index, result in enumerate(results_doc.get("results", []), start=1):
        try:
            case_id = int(result.get("test_case_id"))
        except (TypeError, ValueError):
            errors.append(f"result[{index}]: test_case_id is required")
            continue

        if case_id in seen:
            errors.append(f"result[{index}]: duplicate Test Case {case_id}")
        seen.add(case_id)

        if case_id not in cases:
            errors.append(
                f"result[{index}]: Test Case {case_id} is not in cases.json"
            )
            continue

        status = str(result.get("status", "")).upper()
        if status not in VALID_STATUSES:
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
                if int(failed_step) not in step_ids:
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


# Readiness is a diagnostic about future automation, never a gate. It reads
# only the Azure case. TC contract gaps (the test itself lacks information)
# are kept apart from automation harness needs (base URL, credentials,
# selectors, fixtures), which a TC is not expected to contain.
READINESS = (
    "PLAYWRIGHT_CANDIDATE", "NEEDS_HARNESS", "BLOCKED_BY_TC_CONTRACT",
    "MANUAL_REQUIRED", "PHYSICAL", "LOAD", "API_CANDIDATE", "UNKNOWN",
)
# Physical/manual/load/api are judged from what a step asks someone to do;
# device or quantity nouns in data ("RFID portal", "physical stock") are not
# physical actions.
_ACTION_SIGNALS = {
    "physical": r"fisicamente|physically|zona de leitura|diante do leitor|in front of the reader|reading zone",
    "manual": r"visualmente|visually|inspe[çc][ãa]o visual|manualmente|manually|anotar\b|write down",
    "load": r"\bcarga\b|load test|stress test|throughput|requisi[çc][õo]es por segundo|requests per second|usu[áa]rios simult[âa]neos|concurrent users",
    "api": r"\b(GET|POST|PUT|PATCH|DELETE)\b\s+(?:para\s+|to\s+)?/|cliente HTTP|HTTP client|\bendpoint\b",
}
_CONTEXT_SIGNALS = {
    "backend_access": r"persist[êe]ncia|persistence|banco de dados|database|\bSQL\b|logs? do servidor|server logs?|inspecionar as requisi",
    "parallel_sessions": r"simult[âa]ne|mesmo instante|same instant|at the same time|concurrent|em paralelo|in parallel",
    "clock_control": r"\bexpir|timeout|tempo limite",
    "device_surface": r"\bcoletor\b|handheld|dispositivo m[óo]vel|mobile device|app m[óo]vel|mobile app",
}
_DATA_TOKEN = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]*[A-Z0-9]\b")


def diagnose_readiness(case: dict[str, Any]) -> dict[str, Any]:
    execution = case.get("execution") or {}
    steps = case.get("steps") or []
    actions = " ".join(s.get("action", "") for s in steps)
    step_text = " ".join(s.get("action", "") + " " + s.get("expected", "") for s in steps)
    context = " ".join(
        [step_text]
        + list(case.get("preconditions") or [])
        + list(execution.get("required_resources") or [])
        + list(execution.get("environment_requirements") or [])
    )
    signals = sorted(
        [n for n, rx in _ACTION_SIGNALS.items()
         if re.search(rx, actions, re.I)]
        + [n for n, rx in _CONTEXT_SIGNALS.items() if re.search(rx, context, re.I)]
    )

    gaps: list[str] = []
    if not steps:
        gaps.append("NO_STEPS")
    for step in steps:
        if step.get("kind") == "shared_steps":
            gaps.append(f"SHARED_STEPS_NOT_RESOLVED:{step.get('shared_steps_id')}")
            continue
        if not step.get("action"):
            gaps.append(f"STEP_{step['index']}_WITHOUT_ACTION")
        if not step.get("expected"):
            gaps.append(f"STEP_{step['index']}_WITHOUT_EXPECTED_RESULT")

    data_names = {row.get("name") for row in case.get("test_data") or []}
    defined = " ".join(
        [str(row.get("description")) for row in case.get("test_data") or []]
        + list(case.get("preconditions") or [])
    )
    undefined = sorted(
        {t for t in _DATA_TOKEN.findall(step_text)}
        - data_names
        - {t for t in _DATA_TOKEN.findall(defined)}
    )
    gaps += [f"UNDEFINED_TEST_DATA:{name}" for name in undefined]

    harness = ["base_url", "selectors"]
    actors = sorted(set(re.findall(r"\b(?:Como|As)\s+([A-Z][A-Z0-9_]+)", step_text)))
    harness += [f"credentials:{a}" for a in actors] or ["credentials"]
    harness += [f"fixture:{n}" for n in sorted(n for n in data_names if n)]
    if execution.get("state_contract") == "REQUIRES_FIXTURE_RESET":
        harness.append("fixture_reset")
    special = [s for s in signals if s in {"backend_access", "parallel_sessions",
                                           "clock_control", "device_surface"}]
    special += [f"resource:{r}" for r in execution.get("required_resources") or []]
    special += [f"environment:{e}" for e in execution.get("environment_requirements") or []]
    harness += special
    harness += [f"variant:{v.get('kind')}" for v in execution.get("variants") or []]

    structural = [g for g in gaps if not g.startswith("UNDEFINED_TEST_DATA")]
    if any(g.startswith("SHARED_STEPS") for g in structural):
        classification = "UNKNOWN"
    elif structural:
        classification = "BLOCKED_BY_TC_CONTRACT"
    elif "physical" in signals:
        classification = "PHYSICAL"
    elif "manual" in signals:
        classification = "MANUAL_REQUIRED"
    elif "load" in signals:
        classification = "LOAD"
    elif "api" in signals or execution.get("request_contract"):
        classification = "API_CANDIDATE"
    elif special:
        classification = "NEEDS_HARNESS"
    else:
        classification = "PLAYWRIGHT_CANDIDATE"

    return {
        "test_case_id": case.get("id"),
        "ftd_key": (case.get("ftd") or {}).get("ftd_key"),
        "title": case.get("title"),
        "classification": classification,
        "tc_contract_gaps": gaps,
        "automation_harness_gaps": harness,
        "signals": signals,
    }


def readiness_report(cases_doc: dict[str, Any]) -> dict[str, Any]:
    cases = [diagnose_readiness(c) for c in cases_doc.get("test_cases", [])]
    counts = {name: 0 for name in READINESS}
    for item in cases:
        counts[item["classification"]] += 1
    return {
        "schema_version": "0.1",
        "purpose": "diagnostic for future automation; not a gate",
        "summary": {
            "cases": len(cases),
            "classification": counts,
            "cases_with_tc_contract_gaps": sum(1 for c in cases if c["tc_contract_gaps"]),
        },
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
    client = AzureWriteClient.from_config(config, args.auth)

    if args.dry_run:
        count = len(results_doc.get("results", []))
        print(
            f"Dry run: would publish {count} result(s) to plan {plan_id}"
        )
        return 0

    run_id = client.create_run(plan_id, title)
    published = 0
    attachments = 0

    for result in results_doc.get("results", []):
        case_id = int(result["test_case_id"])
        case = cases[case_id]
        enriched = enrich_result(case, result)
        rows = azure_result_rows(case, enriched)
        azure_rows = client.add_results(
            run_id, [body for _, body in rows]
        )

        by_point: dict[int, int] = {}
        for index, item in enumerate(azure_rows):
            try:
                result_id = int(item.get("id"))
            except (TypeError, ValueError):
                continue

            raw_point_id = (item.get("testPoint") or {}).get("id")
            try:
                point_id = int(raw_point_id)
            except (TypeError, ValueError):
                point_id = rows[index][0] if index < len(rows) else -1

            if point_id >= 0:
                by_point[point_id] = result_id

        for point_id, _ in rows:
            result_id = by_point.get(point_id)
            if result_id is None:
                continue

            for artifact in result_artifacts(enriched):
                path = artifact["path"]
                if not path.exists():
                    continue
                client.attach_result_file(
                    run_id,
                    result_id,
                    path,
                    comment=f"Functional Test Executor {artifact['kind']} evidence",
                )
                attachments += 1

        published += 1

    if bool(publish_cfg.get("complete_run", True)):
        client.complete_run(run_id)

    summary = {
        "run_id": run_id,
        "published_test_cases": published,
        "uploaded_attachments": attachments,
        "completed": bool(publish_cfg.get("complete_run", True)),
    }

    if args.summary_out:
        save_json(args.summary_out, summary)

    print(json.dumps(summary, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fte",
        description="Functional Test Executor helper",
    )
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
    publish.set_defaults(func=cmd_publish)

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
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
