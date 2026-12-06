"""Re-execution planning after Test Case maintenance. Structural facts only; the agent decides.

Old results stay bound to the definition revision they executed. A corrected, consolidated or
superseding case never inherits an older PASS, and a retired alias is not executed twice.
FTD lineage is read from optional FTD_METADATA_V1 keys (`maintenance.supersedes`,
`maintenance.retired_aliases`, `maintenance.consolidated_into`, `maintenance.change_kind`) when a
producer supplies them; FTD v2.6.0 does not yet, so lineage absent means "no lineage claimed".
"""
from __future__ import annotations

from typing import Any

from evidence import digest

DEFINITION_FACETS = {
    "oracle": lambda c: [s.get("expected") for s in c.get("steps") or []],
    "actions": lambda c: [(s.get("action"), s.get("kind"), s.get("shared_steps_id")) for s in c.get("steps") or []],
    "shared_steps": lambda c: c.get("shared_steps") or [],
    "preconditions_and_data": lambda c: [c.get("preconditions"), c.get("test_data"), c.get("postconditions")],
    "fixture_and_execution": lambda c: [c.get("execution"), c.get("cleanup")],
    "parameters": lambda c: [c.get("parameters"), c.get("iterations"), c.get("parameter_values")],
    "readiness_metadata": lambda c: [c.get("ftd_metadata"), c.get("ftd_metadata_issues")],
    "title": lambda c: c.get("title"),
}


def _changed_facets(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    return [name for name, read in DEFINITION_FACETS.items() if digest(read(before)) != digest(read(after))]


def _lineage(case: dict[str, Any]) -> dict[str, Any]:
    metadata = case.get("ftd_metadata") or {}
    value = metadata.get("maintenance") if isinstance(metadata, dict) else None
    return value if isinstance(value, dict) else {}


def plan(before_doc: dict[str, Any], after_doc: dict[str, Any], results_doc: dict[str, Any] | None = None) -> dict[str, Any]:
    before = {int(c["id"]): c for c in before_doc.get("test_cases", [])}
    after = {int(c["id"]): c for c in after_doc.get("test_cases", [])}
    by_key: dict[str, list[int]] = {}
    for case_id, case in after.items():
        key = (case.get("ftd") or {}).get("ftd_key")
        if key:
            by_key.setdefault(key, []).append(case_id)
    retired: dict[str, str] = {}
    for case in after.values():
        lineage = _lineage(case)
        canonical = (case.get("ftd") or {}).get("ftd_key")
        for alias in list(lineage.get("retired_aliases") or []) + list(lineage.get("supersedes") or []):
            retired[str(alias)] = str(canonical)
    decisions = []
    for case_id in sorted(set(before) | set(after)):
        old, new = before.get(case_id), after.get(case_id)
        key = ((new or old).get("ftd") or {}).get("ftd_key")
        entry: dict[str, Any] = {"test_case_id": case_id, "ftd_key": key,
                                 "revision_before": (old or {}).get("revision"), "revision_after": (new or {}).get("revision")}
        lineage = _lineage(new or {})
        if lineage.get("change_kind"):
            entry["declared_change_kind"] = lineage["change_kind"]
        if new is None:
            entry.update(decision="REMOVED_KEEP_HISTORY", points=[])
        elif key and key in retired and retired[key] != key:
            entry.update(decision="RETIRED_ALIAS_DO_NOT_EXECUTE", canonical=retired[key], points=[])
        elif lineage.get("consolidated_into"):
            entry.update(decision="CONSOLIDATED_DO_NOT_EXECUTE", canonical=lineage["consolidated_into"], points=[])
        elif key and len(by_key.get(key, [])) > 1:
            entry.update(decision="DUPLICATE_IDENTITY_REVIEW", duplicates=by_key[key], points=[])
        elif old is None:
            entry.update(decision="NEW_EXECUTE", points=[p["id"] for p in new.get("point_assignments") or []])
        else:
            facets = _changed_facets(old, new)
            old_points = {p["id"]: p for p in old.get("point_assignments") or []}
            new_points = {p["id"]: p for p in new.get("point_assignments") or []}
            added = sorted(set(new_points) - set(old_points))
            changed_config = sorted(p for p in set(new_points) & set(old_points)
                                    if new_points[p].get("configuration_id") != old_points[p].get("configuration_id"))
            if facets or old.get("revision") != new.get("revision"):
                entry.update(decision="REVISED_REEXECUTE", changed_facets=facets or ["revision_only"],
                             points=sorted(new_points))
                if facets == ["readiness_metadata"]:
                    entry["note"] = "Readiness/metadata only: re-execute to bind a result to the new revision"
            elif added or changed_config:
                entry.update(decision="POINTS_CHANGED_EXECUTE_NEW", points=added + changed_config)
            else:
                entry.update(decision="UNCHANGED", points=[])
            entry["removed_points"] = sorted(set(old_points) - set(new_points))
        decisions.append(entry)
    historical = []
    for result in (results_doc or {}).get("results", []):
        case = after.get(int(result.get("test_case_id")))
        if case is None or result.get("test_case_revision") != case.get("revision"):
            historical.append({"test_case_id": result.get("test_case_id"), "test_point_id": result.get("test_point_id"),
                               "executed_revision": result.get("test_case_revision"),
                               "status": result.get("status"), "use": "HISTORICAL_ONLY_NOT_INHERITED"})
    execute = [{"test_case_id": d["test_case_id"], "test_point_id": p} for d in decisions for p in d.get("points", [])]
    return {"schema": "fte.reexecution-plan.v1", "decisions": decisions, "execute": execute,
            "historical_results": historical,
            "purpose": "structural impact; the agent confirms scope, readiness and configurations before execution"}
