"""Offline reporting; a claimed verdict is shown as verified only when re-derived from bound evidence."""
from __future__ import annotations

import json
from collections import Counter
from html import escape
from pathlib import Path

from ado import resolve_point_assignments
from native_evidence import variant_label

_VERSION_FILE = Path(__file__).resolve().parents[1] / "VERSION"
VERSION = _VERSION_FILE.read_text(encoding="utf-8").strip() if _VERSION_FILE.is_file() else "unknown"

ATTEMPTED = {"PASS", "FAIL", "BLOCKED", "ERROR", "INCONCLUSIVE", "ABORTED", "MANUAL_REQUIRED"}
CTRF_STATUS = {"PASS": "passed", "FAIL": "failed", "SKIPPED": "skipped", "NOT_RUN": "skipped"}


def build_report(cases_doc, results_doc, verified=None):
    verified = verified or {}
    cases = cases_doc["test_cases"]
    indexed = {}
    for result in results_doc["results"]:
        case = next(c for c in cases if c["id"] == int(result["test_case_id"]))
        points = resolve_point_assignments(case, result)
        key = (case["id"], points[0]["id"] if points else None, variant_label(result.get("variant_row")))
        if key in indexed:
            raise ValueError("Duplicate report instance")
        indexed[key] = result
    receipt = results_doc.get("native_receipt") or {}
    rows = []
    for case in cases:
        labels = [variant_label(r) for r in case.get("variant_rows") or []] or [None]
        for point, label in [(p, lb) for p in case.get("point_assignments") or [{"id": None}] for lb in labels]:
            key = (case["id"], point["id"], label)
            result = indexed.pop(key, {})
            claimed = result.get("status", "NOT_RUN")
            # (case, point) keys from earlier callers still mean the instance without a variant row
            is_verified = claimed in ("PASS", "FAIL") and (key in verified or (label is None and key[:2] in verified))
            status = claimed if claimed not in ("PASS", "FAIL") or is_verified else "INCONCLUSIVE"
            verification = result.get("verification") or {}
            iterations = verification.get("iterations") or []
            rows.append({"case_id": case["id"], "point_id": point["id"], "variant_row": label,
                         "revision": case.get("revision"), "title": case.get("title", ""),
                         "configuration": point.get("configuration_name"),
                         "configuration_id": point.get("configuration_id"),
                         "suites": [s.get("suite_name") for s in case.get("suites", [])], "status": status,
                         "claimed_status": claimed, "verified": is_verified,
                         "verification_level": "ASSERTION_VERIFIED" if is_verified else
                         ("RUNNER_ONLY" if result.get("engine") else ("NONE" if not result else "CLAIM_ONLY")),
                         "runner_status": result.get("runner_status"),
                         "engine": result.get("engine"), "expected_steps": case.get("steps", []),
                         "reported_steps": result.get("steps", []),
                         "iterations": [{"iteration": i.get("iteration"), "status": i.get("status"),
                                         "reasons": i.get("reasons"), "attempts": i.get("attempt_statuses"),
                                         "earliest_failure": (i.get("earliest_failure") or {}).get("category"),
                                         "review": i.get("review")} for i in iterations],
                         "observed": result.get("observed") or result.get("reason") or result.get("summary"),
                         "failed_step": result.get("failed_step"), "expected": result.get("expected"),
                         "actual": result.get("actual"),
                         "attempt_statuses": result.get("attempt_statuses", []),
                         "retried": len(result.get("attempt_statuses") or []) > 1,
                         "duration_ms": result.get("duration_ms"),
                         "artifact_count": len(result.get("artifacts") or [])})
    if indexed:
        raise ValueError("Result outside selected report scope")
    counts = Counter(r["status"] for r in rows)
    attempted = [r for r in rows if r["claimed_status"] in ATTEMPTED]
    definition_bound = sum(1 for r in rows if r["reported_steps"] and all(
        s.get("assertions") or not (next((e for e in r["expected_steps"] if e["index"] == s["index"]), {}).get("expected"))
        for s in r["reported_steps"]))
    return {"schema_version": "1.1", "scope": "all cases and points in supplied snapshot",
            "selected_instances": len(rows), "attempted_instances": len(attempted),
            "completed_instances": sum(1 for r in attempted if r["claimed_status"] != "ABORTED"),
            "verified_instances": sum(1 for r in rows if r["verified"]),
            "unverified_claims": sum(1 for r in rows if r["claimed_status"] in ("PASS", "FAIL") and not r["verified"]),
            "retried_instances": sum(1 for r in rows if r["retried"]),
            "definition_coverage": {"instances_with_every_expected_result_bound": definition_bound},
            "counts": dict(counts),
            "native_tools": {"engine": receipt.get("engine"), "playwright_version": receipt.get("playwright_version"),
                             "reporter_version": receipt.get("reporter_version"), "run_started_at": receipt.get("run_started_at")},
            "publication": "NOT_PUBLISHED: local report; normative PASS/FAIL publication is disabled in this candidate",
            "verification": ("PASS/FAIL shown only when re-derived from bound native evidence and an independent review; "
                             "other claims are reported, not verified"),
            "instances": rows}


def ctrf(doc):
    """CTRF 0.3.0 export. Statuses without a CTRF equivalent are 'other'; rawStatus and extra keep the FTE status."""
    tests = []
    for row in doc["instances"]:
        status = CTRF_STATUS.get(row["status"], "other")
        test = {"name": f"TC {row['case_id']} / point {row['point_id']} / {row['configuration'] or 'local'}"
                        + (f" / {row['variant_row']}" if row.get("variant_row") else ""),
                "status": status, "duration": int(row["duration_ms"] or 0),
                "extra": {"fte_status": row["status"], "claimed_status": row["claimed_status"],
                          "verification_level": row["verification_level"], "revision": row["revision"]}}
        if row["status"] not in ("PASS", "FAIL", "SKIPPED"):
            test["rawStatus"] = row["status"]
        tests.append(test)
    summary = Counter(t["status"] for t in tests)
    return {"reportFormat": "CTRF", "specVersion": "0.3.0",
            "results": {"tool": {"name": "functional-test-executor", "version": VERSION},
                        "summary": {"tests": len(tests), **{k: summary.get(k, 0) for k in
                                                            ("passed", "failed", "skipped", "pending", "other")},
                                    "start": 0, "stop": 0},
                        "tests": tests}}


def write_report(cases, results, out: Path, verified=None):
    doc = build_report(cases, results, verified)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "report.ctrf.json").write_text(json.dumps(ctrf(doc), ensure_ascii=False, indent=2), encoding="utf-8")
    e = lambda v: escape(str(v if v is not None else ""), quote=True)  # noqa: E731
    headline = [("Selected", doc["selected_instances"]), ("Attempted", doc["attempted_instances"]),
                ("Completed", doc["completed_instances"]), ("Verified", doc["verified_instances"]),
                ("Unverified claims", doc["unverified_claims"]), ("Retried", doc["retried_instances"])]
    md = ["# Functional Test Executor — local report", "", doc["verification"], "", doc["publication"], "",
          " · ".join(f"{k}: {v}" for k, v in headline), "",
          "| Case | Point | Configuration | Status | Claimed | Verification | Attempts | Failed step | Reasons |",
          "|---|---|---|---|---|---|---|---|---|"]
    html_rows = []
    for row in doc["instances"]:
        reasons = row["observed"] or ""
        md.append(f"| {row['case_id']} | {row['point_id']} | {row['configuration'] or ''} | {row['status']} | "
                  f"{row['claimed_status']} | {row['verification_level']} | {'/'.join(row['attempt_statuses'])} | "
                  f"{row['failed_step'] or ''} | {str(reasons).replace('|', '/')[:160]} |")
        html_rows.append("<tr>" + "".join("<td>" + e(row[k]) + "</td>" for k in
                         ("case_id", "point_id", "title", "configuration", "status", "claimed_status",
                          "verification_level", "runner_status"))
                         + "<td>" + e("/".join(row["attempt_statuses"])) + "</td>"
                         + "<td><details><summary>Details</summary><pre>" + e(json.dumps(row, ensure_ascii=False, indent=2))
                         + "</pre></details></td></tr>")
    summary = " · ".join(f"{k}: {v}" for k, v in sorted(doc["counts"].items()))
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>FTE report</title><style>
    body{font:15px system-ui;margin:2rem;color:#202833;background:#f8fafc}main{max-width:1200px;margin:auto}table{border-collapse:collapse;width:100%;background:white}td,th{text-align:left;padding:.7rem;border-bottom:1px solid #d8dee5;vertical-align:top}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-width:50vw}section{overflow:auto}small{color:#475569}@media(prefers-color-scheme:dark){body{background:#151a22;color:#e2e8f0}table{background:#202833}small{color:#cbd5e1}}
    </style><main><h1>Functional Test Executor</h1>"""
    page += "<p>" + e(doc["verification"]) + "</p><p>" + e(doc["publication"]) + "</p><h2>" + e(
        " · ".join(f"{k}: {v}" for k, v in headline)) + "</h2><p>" + e(summary) + "</p><section><table><thead><tr>"
    page += "".join("<th>" + h + "</th>" for h in ("Case", "Point", "Title", "Configuration", "Status", "Claim",
                                                   "Verification", "Runner", "Attempts", "Evidence details"))
    page += "</tr></thead><tbody>" + "".join(html_rows) + "</tbody></table></section></main></html>"
    (out / "report.html").write_text(page, encoding="utf-8")
    (out / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return doc
