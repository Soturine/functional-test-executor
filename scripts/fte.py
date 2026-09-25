#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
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

            artifacts = [Path(str(p)) for p in result.get("artifacts", [])]
            if not any(
                p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
                for p in artifacts
            ):
                warnings.append(f"TC {case_id}: FAIL has no screenshot artifact")

        if (
            status in {"BLOCKED", "ERROR", "MANUAL_REQUIRED"}
            and not str(result.get("summary") or "").strip()
        ):
            warnings.append(f"TC {case_id}: {status} has no summary")

        for raw_path in result.get("artifacts", []):
            path = Path(str(raw_path))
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

    if args.ftd_package:
        report = fidelity.compare(document, load_json(args.ftd_package))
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

            for raw_path in enriched.get("artifacts", []):
                path = Path(str(raw_path))
                if not path.exists():
                    continue
                client.attach_result_file(
                    run_id,
                    result_id,
                    path,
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
