"""Offline reporting; never treats a claimed verdict as verified functional evidence."""
from __future__ import annotations
import json
from collections import Counter
from html import escape
from pathlib import Path
from ado import resolve_point_assignments


def build_report(cases_doc, results_doc):
    cases = cases_doc["test_cases"]
    indexed = {}
    for result in results_doc["results"]:
        case = next(c for c in cases if c["id"] == int(result["test_case_id"]))
        points = resolve_point_assignments(case, result)
        key = (case["id"], points[0]["id"] if points else None)
        if key in indexed:
            raise ValueError("Duplicate report instance")
        indexed[key] = result
    rows = []
    for case in cases:
        for point in case.get("point_assignments") or [{"id": None}]:
            key = (case["id"], point["id"])
            result = indexed.pop(key, {})
            claimed = result.get("status", "NOT_RUN")
            status = "INCONCLUSIVE" if claimed in ("PASS", "FAIL") else claimed
            rows.append({"case_id": case["id"], "point_id": point["id"],
                         "revision": case.get("revision"), "title": case.get("title", ""),
                         "configuration": point.get("configuration_name"),
                         "configuration_id": point.get("configuration_id"),
                         "suites": case.get("suites", []), "status": status,
                         "claimed_status": claimed, "runner_status": result.get("runner_status"),
                         "engine": result.get("engine"), "expected_steps": case.get("steps", []),
                         "reported_steps": result.get("steps", []),
                         "observed": result.get("observed") or result.get("reason") or result.get("summary"),
                         "attempt_statuses": result.get("attempt_statuses", []),
                         "duration_ms": result.get("duration_ms"),
                         "artifact_count": len(result.get("artifacts") or [])})
    if indexed:
        raise ValueError("Result outside selected report scope")
    return {"schema_version": "1.0", "scope": "all cases and points in supplied snapshot",
            "selected_instances": len(rows), "counts": dict(Counter(r["status"] for r in rows)),
            "verification": "NOT_VERIFIED: report does not attest execution or semantic verdicts",
            "instances": rows}


def write_report(cases, results, out: Path):
    doc = build_report(cases, results)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    e = lambda v: escape(str(v if v is not None else ""), quote=True)
    html_rows = []
    md = ["# Functional Test Executor — local report", "", doc["verification"], "",
          f"Selected instances: {doc['selected_instances']}", "", "| Case | Point | Status | Claimed |", "|---|---|---|---|"]
    for row in doc["instances"]:
        html_rows.append("<tr>" + "".join("<td>" + e(row[k]) + "</td>" for k in
                         ("case_id", "point_id", "title", "configuration", "status", "claimed_status", "runner_status"))
                         + "<td><details><summary>Details</summary><pre>" + e(json.dumps(row, ensure_ascii=False, indent=2)) + "</pre></details></td></tr>")
        md.append(f"| {row['case_id']} | {row['point_id']} | {row['status']} | {row['claimed_status']} |")
    summary = " · ".join(f"{k}: {v}" for k, v in sorted(doc["counts"].items()))
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>FTE report</title><style>
    body{font:15px system-ui;margin:2rem;color:#202833;background:#f8fafc}main{max-width:1200px;margin:auto}table{border-collapse:collapse;width:100%;background:white}td,th{text-align:left;padding:.7rem;border-bottom:1px solid #d8dee5;vertical-align:top}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-width:50vw}section{overflow:auto}small{color:#475569}@media(prefers-color-scheme:dark){body{background:#151a22;color:#e2e8f0}table{background:#202833}small{color:#cbd5e1}}
    </style><main><h1>Functional Test Executor</h1>"""
    page += "<p>" + e(doc["verification"]) + "</p><h2>Selected instances: " + e(doc["selected_instances"]) + "</h2><p>" + e(summary) + "</p><section><table><thead><tr>"
    page += "".join("<th>" + h + "</th>" for h in ("Case", "Point", "Title", "Configuration", "Status", "Claim", "Runner", "Evidence details"))
    page += "</tr></thead><tbody>" + "".join(html_rows) + "</tbody></table></section></main></html>"
    (out / "report.html").write_text(page, encoding="utf-8")
    (out / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
