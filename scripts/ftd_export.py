"""Local cases from an FTD Azure export package (pre-handoff FTD, e.g. v2.8 `azure-export-package.json`).

Older FTD runs have no execution handoff. Their export package still carries each case's FTD identity
(`export_key`), status, preconditions, test data, steps with expected results and cleanup. This builds FTE's
local cases from it, offline, preserving every step and expected result verbatim.

The package carries no FTD `definition_digest`, so the revision is FTE-derived from the exported definition
(`fte-derived:`): it changes whenever the exported case changes, and it is never presented as FTD's digest.
FTD's status decides readiness; nothing here makes a blocked or review case executable.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

LOCAL_CASES_SCHEMA = "fte.local-cases.v1"
_STATUS = {"READY": "NEEDS_AGENT_REVIEW", "EXPLORATORY": "NOT_RUNNABLE_PER_METADATA"}


def is_export_package(document: Any) -> bool:
    cases = document.get("test_cases") if isinstance(document, dict) else None
    return (isinstance(cases, list) and bool(cases) and "suites" in document and "schema" not in document
            and all(isinstance(c, dict) and c.get("export_key") and isinstance(c.get("steps"), list) for c in cases))


def _digest(item: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def classify(item: dict[str, Any]) -> tuple[str, list[str]]:
    status = item.get("status")
    if status in _STATUS:
        return _STATUS[status], []
    blockers = [str(b) for b in item.get("readiness_blockers") or []]
    questions = [str(q) for q in item.get("question_refs") or []]
    if isinstance(status, str) and status.startswith("BLOCKED"):
        return "BLOCKED_PER_FTD", [f"FTD_{status}"] + blockers + ["QUESTION:" + q for q in questions]
    if status == "NEEDS_REVIEW":
        return "REVIEW_REQUIRED_PER_FTD", ["FTD_NEEDS_REVIEW"] + ["QUESTION:" + q for q in questions]
    return "NOT_RUNNABLE_PER_METADATA", [f"FTD_STATUS:{status}"]  # unknown statuses fail closed


def local_cases(package: dict[str, Any]) -> dict[str, Any]:
    if not is_export_package(package):
        raise ValueError("Not an FTD export package (test_cases with export_key and steps, suites)")
    keys = [c["export_key"] for c in package["test_cases"]]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate export_key in the FTD export package")
    cases = []
    for number, item in enumerate(package["test_cases"], start=1):
        for step in item["steps"]:
            if not isinstance(step, dict) or not step.get("action"):
                raise ValueError(f"{item['export_key']}: a step without an action")
        classification, reasons = classify(item)
        digest = _digest(item)
        cases.append({
            "id": number, "revision": "fte-derived:" + digest[:16], "title": item.get("title"),
            "ftd": {"ftd_key": item["export_key"], "managed": True, "definition_digest": None,
                    "derived_definition_digest": digest, "case_id": item.get("local_id")},
            "ftd_metadata": None, "ftd_metadata_issues": [],
            "handoff": {"classification": classification, "reasons": reasons, "ftd_status": item.get("status"),
                        "signals": [f"EXECUTION_VARIANTS:{len(item['execution_variants'])}"]
                        if item.get("execution_variants") else []},
            "preconditions": list(item.get("preconditions") or []), "test_data": list(item.get("test_data") or []),
            "cleanup": list(item.get("cleanup") or []),
            "steps": [{"index": i, "kind": "step", "action": s.get("action"), "expected": s.get("expected_result")}
                      for i, s in enumerate(item["steps"], start=1)],
            "iterations": [],
            "point_assignments": [{"id": number, "configuration_id": 0, "configuration_name": "local", "suite_id": None}],
            "suites": [],
        })
    return {"schema": LOCAL_CASES_SCHEMA,
            "source": {"kind": "FTD_EXPORT_PACKAGE", "schema_version": package.get("schema_version"),
                       "source_run": package.get("source_run")},
            "scope": {"kind": "FULL_PACKAGE"}, "test_cases": cases, "retired_not_included": [],
            "rule": "Local points are execution slots, not Azure Test Points; these results are never published."}
