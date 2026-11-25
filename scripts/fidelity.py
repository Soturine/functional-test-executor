#!/usr/bin/env python3
"""Compare an Azure readback (cases.json) with a local FTD azure-export-package.

Development/audit aid only: it measures what survives FTD -> Azure -> FTE.
Normal FTE execution never needs the FTD package.

Labels are report labels, not gates:
  EXACT        same information, same representation (or absent in both)
  TRANSFORMED  same information in a different representation
  PARTIAL      some information present in Azure, some lost or different
  MISSING      FTD had information; nothing recoverable from Azure
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

LABELS = ("EXACT", "TRANSFORMED", "PARTIAL", "MISSING")
PRIORITY_NUMBER = {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 4}
FTD_TAGS = ("ftd-managed", "ftd-key:")
AUTOMATION_FIELDS = {
    "automation.suitability": "automation_suitability",
    "automation.readiness": "automation_readiness",
    "automation.readiness_blockers": "readiness_blockers",
    "automation.layer": "automation_layer",
    "automation.tool_hint": "automation_tool_hint",
}


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "")).strip()


def _empty(value: Any) -> bool:
    return value in (None, "", [], {})


def _result(label: str, note: str = "", ftd: Any = None, azure: Any = None) -> dict[str, Any]:
    item: dict[str, Any] = {"label": label}
    if note:
        item["note"] = note
    if label != "EXACT":
        item["ftd"] = ftd
        item["azure"] = azure
    return item


def compare_text(ftd: Any, azure: Any) -> dict[str, Any]:
    if _empty(ftd) and _empty(azure):
        return _result("EXACT", "absent in both")
    if _empty(azure):
        return _result("MISSING", ftd=ftd, azure=azure)
    if str(ftd) == str(azure):
        return _result("EXACT")
    if _norm(ftd) == _norm(azure):
        return _result("TRANSFORMED", "whitespace/markup normalized", ftd, azure)
    return _result("PARTIAL", "text differs", ftd, azure)


def compare_list(ftd: list[Any] | None, azure: list[Any] | None) -> dict[str, Any]:
    ftd, azure = list(ftd or []), list(azure or [])
    if not ftd and not azure:
        return _result("EXACT", "absent in both")
    if not azure:
        return _result("MISSING", ftd=ftd, azure=azure)
    if not ftd:
        return _result("PARTIAL", "present in Azure only", ftd, azure)
    if [str(i) for i in ftd] == [str(i) for i in azure]:
        return _result("EXACT")
    if [_norm(i) for i in ftd] == [_norm(i) for i in azure]:
        return _result("TRANSFORMED", "whitespace/markup normalized", ftd, azure)
    kept = len({_norm(i) for i in ftd} & {_norm(i) for i in azure})
    return _result("PARTIAL", f"{kept}/{len(ftd)} item(s) recovered", ftd, azure)


def compare_priority(ftd: Any, azure: Any) -> dict[str, Any]:
    if azure is None:
        return _result("MISSING", ftd=ftd, azure=azure)
    expected = PRIORITY_NUMBER.get(str(ftd))
    if expected is None:
        return _result("PARTIAL", "FTD priority has no Azure number", ftd, azure)
    if expected == azure:
        return _result("TRANSFORMED", "enum -> Azure priority number", ftd, azure)
    return _result("PARTIAL", "priority differs", ftd, azure)


def compare_request_contract(ftd: dict[str, Any] | None, azure: dict[str, str] | None) -> dict[str, Any]:
    if ftd == azure:
        return _result("EXACT")
    if isinstance(azure, dict) and any(not isinstance(v, str) for v in azure.values()):
        return _result("PARTIAL", "structured request contract differs", ftd, azure)
    published = {k: v for k, v in (ftd or {}).items() if v}
    if not published and not azure:
        return _result("EXACT", "absent in both")
    if not azure:
        return _result("MISSING", ftd=ftd, azure=azure)
    # FTD writes each truthy entry as "key: str(value)".
    lost = [k for k, v in published.items() if _norm(azure.get(k)) != _norm(v)]
    if lost:
        return _result("PARTIAL", f"lost or changed: {', '.join(lost)}", ftd, azure)
    flattened = [k for k, v in published.items() if not isinstance(v, str)]
    if flattened:
        return _result("TRANSFORMED", f"structured values flattened to text: {', '.join(flattened)}", ftd, azure)
    if all(azure[k] == v for k, v in published.items()):
        return _result("EXACT")
    return _result("TRANSFORMED", "whitespace/markup normalized", ftd, azure)


def compare_state_contract(ftd_case: dict[str, Any], azure: str | None) -> dict[str, Any]:
    explicit = ftd_case.get("state_contract")
    if explicit:
        return compare_text(explicit, azure)
    derived = "SELF_CLEANING" if ftd_case.get("cleanup") else "REQUIRES_FIXTURE_RESET"
    if azure == derived:
        return _result("TRANSFORMED", "publisher filled the default state contract", explicit, azure)
    return compare_text(derived, azure)


def compare_in_tags(values: list[str], tags: list[str], carrier: str) -> dict[str, Any]:
    values = [str(v) for v in values or [] if not _empty(v)]
    if not values:
        return _result("EXACT", "absent in both")
    folded = {t.casefold() for t in tags}
    found = [v for v in values if v.casefold() in folded]
    if not found:
        return _result("MISSING", ftd=values, azure=None)
    if len(found) < len(values):
        return _result("PARTIAL", f"{len(found)}/{len(values)} recovered from {carrier}", values, found)
    return _result("TRANSFORMED", f"recovered from {carrier}, not as structured data", values, found)


def azure_automation(case: dict[str, Any]) -> dict[str, str]:
    """Automation metadata, if Azure carries it anywhere FTE could read it.

    Looked for in an "Automation" Description section or in tags shaped like
    `automation.<field>:<value>` / `automation-<field>:<value>`.
    """
    found: dict[str, str] = {}
    metadata = case.get("ftd_metadata") or {}
    for key, value in (metadata.get("automation") or {}).items():
        if value is not None:
            found[key] = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
    for heading, items in (case.get("other_description_sections") or {}).items():
        if "automation" in heading.casefold():
            for item in items:
                key, sep, value = item.partition(":")
                if sep:
                    found[key.strip().casefold().replace(" ", "_")] = value.strip()
    for tag in case.get("tags") or []:
        match = re.match(r"automation[.\-_](\w+)\s*:\s*(.+)$", tag, re.I)
        if match:
            found[match.group(1).casefold()] = match.group(2).strip()
    return found


def compare_automation(ftd_case: dict[str, Any], case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    available = azure_automation(case)
    results = {}
    for field, ftd_name in AUTOMATION_FIELDS.items():
        value = ftd_case.get(ftd_name)
        azure = available.get(field.split(".", 1)[1])
        if isinstance(value, list):
            azure_list = [v.strip() for v in azure.split(",")] if azure else None
            results[field] = compare_list(value, azure_list)
        else:
            results[field] = compare_text(value, azure)
    return results


def compare_case(ftd_case: dict[str, Any], case: dict[str, Any], ftd_suites: list[str]) -> dict[str, dict[str, Any]]:
    execution = case.get("execution") or {}
    steps = [s for s in case.get("steps") or [] if s.get("kind", "step") == "step"]
    ftd_steps = ftd_case.get("steps") or []
    ftd_ident = case.get("ftd") or {}
    tags = case.get("tags") or []
    plain_tags = [t for t in tags if not t.casefold().startswith(FTD_TAGS) and not t.startswith(("FTD_STATUS:", "FTD_READINESS:", "FTD_SUITABILITY:", "FTD_LAYER:", "FTD_TOOL:"))]
    metadata = case.get("ftd_metadata") or {}

    identity_ok = (
        ftd_ident.get("ftd_id") == ftd_case.get("local_id")
        and ftd_ident.get("source_kind") == ftd_case.get("source_kind")
        and ftd_ident.get("chaos_run_id") == ftd_case.get("chaos_run_id")
    )
    fields: dict[str, dict[str, Any]] = {
        "identity": _result("EXACT") if identity_ok else _result(
            "PARTIAL", "ftd-key matched but id/source kind differ",
            [ftd_case.get("local_id"), ftd_case.get("source_kind")],
            [ftd_ident.get("ftd_id"), ftd_ident.get("source_kind")]),
        "title": compare_text(ftd_case.get("title"), case.get("title")),
        "priority": compare_priority(ftd_case.get("priority"), case.get("priority")),
        "status": compare_text(ftd_case.get("status"), metadata["status"]) if "status" in metadata else compare_in_tags([ftd_case.get("status")], tags, "tags"),
        "preconditions": compare_list(ftd_case.get("preconditions"), case.get("preconditions")),
        "test_data": compare_list(
            [f"{r.get('name')}: {r.get('description')}" for r in ftd_case.get("test_data") or []],
            [f"{r['name']}: {r['description']}" if r.get("name") else r.get("description")
             for r in case.get("test_data") or []]),
        "steps": compare_list([s.get("action") for s in ftd_steps], [s.get("action") for s in steps]),
        "expected_results": compare_list(
            [s.get("expected_result") or "" for s in ftd_steps], [s.get("expected") for s in steps]),
        "postconditions": compare_list(ftd_case.get("postconditions"), case.get("postconditions")),
        "cleanup": compare_list(ftd_case.get("cleanup"), case.get("cleanup")),
        "state_contract": compare_state_contract(ftd_case, execution.get("state_contract")),
        "request_contract": compare_request_contract(ftd_case.get("request_contract"), execution.get("request_contract")),
        "execution_variants": compare_list(
            [f"{v.get('kind')}: {v.get('description')}" for v in ftd_case.get("execution_variants") or []],
            [f"{v['kind']}: {v['description']}" if v.get("kind") else v.get("description")
             for v in execution.get("variants") or []]),
        "required_resources": compare_list(ftd_case.get("required_resources"), execution.get("required_resources")),
        "environment": compare_list(ftd_case.get("environment_requirements"), execution.get("environment_requirements")),
        **compare_automation(ftd_case, case),
        "traceability.requirements": compare_list(ftd_case.get("requirement_refs"), metadata["requirement_refs"]) if "requirement_refs" in metadata else compare_in_tags(ftd_case.get("requirement_refs"), plain_tags, "tags"),
        "traceability.related_test_cases": compare_list(ftd_case.get("related_test_cases"), metadata["related_test_cases"]) if "related_test_cases" in metadata else compare_in_tags(ftd_case.get("related_test_cases"), plain_tags, "tags"),
        "execution_tags": _compare_tags(ftd_case.get("execution_tags"), plain_tags),
        "suite_memberships": _compare_suites(ftd_suites, [m.get("suite_name") for m in case.get("suites") or []]),
    }
    return fields


def _compare_tags(ftd: list[str] | None, azure: list[str]) -> dict[str, Any]:
    ftd = list(ftd or [])
    if not ftd and not azure:
        return _result("EXACT", "absent in both")
    if not azure:
        return _result("MISSING", ftd=ftd, azure=azure)
    if set(ftd) == set(azure):
        return _result("EXACT")
    if {t.casefold() for t in ftd} == {t.casefold() for t in azure}:
        return _result("TRANSFORMED", "tag casing differs", ftd, azure)
    return _result("PARTIAL", "tag sets differ", ftd, azure)


def _compare_suites(ftd: list[str], azure: list[str]) -> dict[str, Any]:
    if not ftd and not azure:
        return _result("EXACT", "absent in both")
    if not azure:
        return _result("MISSING", ftd=sorted(ftd), azure=[])
    if sorted(ftd) == sorted(azure):
        return _result("EXACT")
    kept = len(set(ftd) & set(azure))
    return _result("PARTIAL", f"{kept}/{len(set(ftd))} suite(s) matched", sorted(ftd), sorted(azure))


def compare(cases_doc: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    by_key: dict[str, list[dict[str, Any]]] = {}
    unmatched_azure = []
    for case in cases_doc.get("test_cases", []):
        key = (case.get("ftd") or {}).get("ftd_key")
        if key:
            by_key.setdefault(key, []).append(case)
        else:
            unmatched_azure.append({
                "work_item_id": case["id"], "title": case.get("title"),
                "diagnostics": (case.get("ftd") or {}).get("diagnostics", []),
            })

    suites_of: dict[str, list[str]] = {}
    for suite in package.get("suites", []):
        for key in suite.get("test_case_refs", []):
            suites_of.setdefault(key, []).append(suite["suite_name"])

    compared, unmatched_ftd, duplicates = [], [], []
    package_keys = set()
    by_field: dict[str, Counter] = {}
    for ftd_case in package.get("test_cases", []):
        key = ftd_case["export_key"]
        package_keys.add(key)
        matches = by_key.get(key, [])
        if not matches:
            unmatched_ftd.append({"ftd_key": key, "title": ftd_case.get("title"), "status": ftd_case.get("status")})
            continue
        if len(matches) > 1:
            duplicates.append({"ftd_key": key, "work_item_ids": [c["id"] for c in matches]})
        case = matches[0]
        fields = compare_case(ftd_case, case, suites_of.get(key, []))
        for name, item in fields.items():
            by_field.setdefault(name, Counter())[item["label"]] += 1
        compared.append({"ftd_key": key, "work_item_id": case["id"], "fields": fields})

    for key, cases in by_key.items():
        if key not in package_keys:
            unmatched_azure += [{"work_item_id": c["id"], "title": c.get("title"),
                                 "diagnostics": ["FTD_KEY_NOT_IN_PACKAGE"]} for c in cases]

    totals = Counter()
    for counter in by_field.values():
        totals.update(counter)
    return {
        "schema_version": "0.1",
        "purpose": "development/audit comparison; not required for FTE execution",
        "summary": {
            "ftd_cases": len(package.get("test_cases", [])),
            "azure_cases": len(cases_doc.get("test_cases", [])),
            "compared": len(compared),
            "unmatched_ftd": len(unmatched_ftd),
            "unmatched_azure": len(unmatched_azure),
            "duplicate_keys": len(duplicates),
            "labels": {label: totals.get(label, 0) for label in LABELS},
            "by_field": {name: {label: c.get(label, 0) for label in LABELS} for name, c in by_field.items()},
        },
        "unmatched_ftd": unmatched_ftd,
        "unmatched_azure": unmatched_azure,
        "duplicate_keys": duplicates,
        "cases": compared,
    }


def render_markdown(report: dict[str, Any], examples: int = 2) -> str:
    summary = report["summary"]
    labels = summary["labels"]
    lines = [
        "# FTD -> Azure fidelity",
        "",
        "Development/audit comparison of the Azure readback against the local FTD",
        "export package. Labels describe information survival; they are not gates.",
        "",
        f"- FTD cases: {summary['ftd_cases']}",
        f"- Azure cases: {summary['azure_cases']}",
        f"- Compared by ftd-key: {summary['compared']}",
        f"- FTD cases not found in Azure: {summary['unmatched_ftd']}",
        f"- Azure cases without a matching ftd-key: {summary['unmatched_azure']}",
        f"- Duplicate ftd-keys in Azure: {summary['duplicate_keys']}",
        "",
        "Field comparisons: " + " / ".join(f"{k} {v}" for k, v in labels.items()),
        "",
        "| Field | EXACT | TRANSFORMED | PARTIAL | MISSING |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, counts in summary["by_field"].items():
        lines.append(f"| {name} | " + " | ".join(str(counts[label]) for label in LABELS) + " |")

    losses = [(n, c) for n, c in summary["by_field"].items() if c["MISSING"] or c["PARTIAL"]]
    lines += ["", "## Information lost or altered", ""]
    if not losses:
        lines.append("None.")
    for name, counts in sorted(losses, key=lambda item: -(item[1]["MISSING"] + item[1]["PARTIAL"])):
        lines.append(f"### {name} — MISSING {counts['MISSING']}, PARTIAL {counts['PARTIAL']}")
        shown = 0
        for case in report["cases"]:
            item = case["fields"][name]
            if item["label"] in {"MISSING", "PARTIAL"} and shown < examples:
                note = f" ({item['note']})" if item.get("note") else ""
                lines.append(f"- `{case['ftd_key']}` / WI {case['work_item_id']}: {item['label']}{note}")
                lines.append(f"  - FTD: `{_short(item.get('ftd'))}`")
                lines.append(f"  - Azure: `{_short(item.get('azure'))}`")
                shown += 1
        lines.append("")

    if report["unmatched_ftd"]:
        lines += ["## FTD cases not found in Azure", ""]
        lines += [f"- `{c['ftd_key']}` ({c['status']}): {c['title']}" for c in report["unmatched_ftd"]]
        lines.append("")
    if report["unmatched_azure"]:
        lines += ["## Azure cases without a matching ftd-key", ""]
        lines += [f"- WI {c['work_item_id']} {c['diagnostics']}: {c['title']}" for c in report["unmatched_azure"]]
        lines.append("")
    if report.get("readiness_vs_ftd"):
        lines += _render_crosstab(report["readiness_vs_ftd"])
    return "\n".join(lines) + "\n"


def readiness_crosstab(readiness: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    """FTE's Azure-only readiness diagnostic next to FTD's own automation labels."""
    ftd = {c["export_key"]: c for c in package.get("test_cases", [])}
    table: dict[str, dict[str, Counter]] = {}
    for item in readiness.get("cases", []):
        ftd_case = ftd.get(item.get("ftd_key") or "")
        if not ftd_case:
            continue
        row = table.setdefault(item["classification"], {"layer": Counter(), "suitability": Counter()})
        row["layer"][str(ftd_case.get("automation_layer"))] += 1
        row["suitability"][str(ftd_case.get("automation_suitability"))] += 1
    return {k: {axis: dict(c) for axis, c in v.items()} for k, v in table.items()}


def _render_crosstab(table: dict[str, Any]) -> list[str]:
    lines = [
        "## FTE readiness diagnostic vs FTD automation labels",
        "",
        "FTE classifies from the Azure case only; FTD labels are shown for audit.",
        "",
        "| FTE diagnostic | FTD automation_layer | FTD automation_suitability |",
        "|---|---|---|",
    ]
    for name, axes in sorted(table.items()):
        layer = ", ".join(f"{k} {v}" for k, v in sorted(axes["layer"].items()))
        suit = ", ".join(f"{k} {v}" for k, v in sorted(axes["suitability"].items()))
        lines.append(f"| {name} | {layer} | {suit} |")
    return lines + [""]


def _short(value: Any, limit: int = 160) -> str:
    text = _norm(value).replace("`", "'")
    return text if len(text) <= limit else text[: limit - 1] + "…"
