"""Consumer of FTD's optional execution handoff package (`ftd-execution-handoff/1`).

Protocol only. The package is untrusted input. It is checked structurally and its `package_digest` is
re-derived; nothing in it is executed or followed as an instruction. FTE never needs the handoff:
Azure Test Cases with FTD_METADATA_V1 remain sufficient, and legacy manual cases need neither.

What the runtime derives (the agent still interprets every case):
- identity: `export_key` + `definition_digest`, never the title;
- eligibility: READY/ELIGIBLE becomes NEEDS_AGENT_REVIEW (never "runnable" by itself). A blocking
  Question, a non-ELIGIBLE status or a retired lineage keeps the case from normative execution;
- `configuration_applicability: null` means no configuration stated: no fan-out, points come from Azure;
- when an Azure snapshot is given, each FTD-managed Azure case is joined by `ftd-key`. A step text
  difference is a DEFINITION_MISMATCH to review; neither side silently wins, and a discrepancy is
  reported against `export_key` + `definition_digest` for FTD to maintain.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "ftd-execution-handoff/1"
PLAN_SCHEMA = "fte.handoff-plan.v1"
ELIGIBILITY = ("ELIGIBLE", "EXPLORATORY_ONLY", "REVIEW_REQUIRED", "BLOCKED")
EXPORT_KEY = re.compile(r"^(canonical:TC-\d+|adr:TC-\d+|chaos:[^:\s]+:CH-\d+)$")
CASE_FIELDS = ("export_key", "case_id", "definition_digest", "status", "execution", "steps", "oracle_steps",
               "configuration_applicability", "lineage")


def package_digest(package: dict[str, Any]) -> str:
    """FTD's stable digest of the package without `producer` (sorted keys, compact separators, UTF-8)."""
    payload = {k: v for k, v in package.items() if k not in ("producer", "package_digest")}
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate(package: Any) -> dict[str, Any]:
    if not isinstance(package, dict):
        raise ValueError("Handoff must be a JSON object")
    schema = package.get("schema")
    if schema != SCHEMA:
        if isinstance(schema, str) and schema.startswith("ftd-execution-handoff/"):
            raise ValueError(f"Unsupported handoff version {schema}; this FTE reads {SCHEMA}")
        raise ValueError("Not an FTD execution handoff")
    if not isinstance(package.get("test_cases"), list) or not isinstance(package.get("source"), dict):
        raise ValueError("Handoff needs source and test_cases")
    if package.get("package_digest") != package_digest(package):
        raise ValueError("Handoff package_digest does not match its content")
    keys = set()
    for item in package["test_cases"]:
        missing = [f for f in CASE_FIELDS if f not in item]
        if missing:
            raise ValueError(f"Handoff case {item.get('export_key')}: missing {', '.join(missing)}")
        key = item["export_key"]
        if not isinstance(key, str) or not EXPORT_KEY.match(key):
            raise ValueError(f"Handoff case has an unrecognised export_key {key!r}")
        if key in keys:
            raise ValueError(f"Duplicate export_key {key}")
        keys.add(key)
        if not isinstance(item["definition_digest"], str) or not re.fullmatch(r"[0-9a-f]{64}", item["definition_digest"]):
            raise ValueError(f"{key}: definition_digest must be a SHA-256")
        execution = item["execution"]
        if not isinstance(execution, dict) or execution.get("eligibility") not in ELIGIBILITY:
            raise ValueError(f"{key}: unknown execution eligibility")
        if not isinstance(execution.get("blocking_questions", []), list):
            raise ValueError(f"{key}: blocking_questions must be a list")
        steps = item["steps"]
        if not isinstance(steps, list) or [s.get("step") for s in steps] != list(range(1, len(steps) + 1)):
            raise ValueError(f"{key}: steps must be numbered 1..n")
        if any(not isinstance(s.get("action"), str) for s in steps):
            raise ValueError(f"{key}: every step needs an action")
        if not isinstance(item["oracle_steps"], list) or not set(item["oracle_steps"]) <= set(range(1, len(steps) + 1)):
            raise ValueError(f"{key}: oracle_steps must name existing steps")
        if not isinstance(item["lineage"], dict):
            raise ValueError(f"{key}: lineage must be an object")
    return package


def load(path: Path) -> dict[str, Any]:
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split())


def classify(item: dict[str, Any]) -> tuple[str, list[str], list[str]]:
    """(classification, reasons, signals) in FTE's readiness vocabulary."""
    execution, lineage = item["execution"], item["lineage"]
    signals = [f"ORACLE_STEPS:{','.join(map(str, item['oracle_steps']))}"]
    if item.get("execution_variants"):
        signals.append(f"EXECUTION_VARIANTS:{len(item['execution_variants'])}")
    if item.get("configuration_applicability") is None:
        signals.append("NO_CONFIGURATION_STATED")
    if execution.get("readiness_blockers"):
        signals.append("READINESS_BLOCKERS:" + ",".join(map(str, execution["readiness_blockers"])))
    declared = lineage.get("declared") or {}
    if declared:
        signals.append("LINEAGE:" + json.dumps(declared, sort_keys=True, separators=(",", ":")))
    if execution.get("retired") or lineage.get("state", "ACTIVE") != "ACTIVE":
        return "RETIRED_DO_NOT_EXECUTE", [f"LINEAGE_{lineage.get('state')}"], signals
    eligibility = execution["eligibility"]
    if eligibility != "ELIGIBLE":
        return "NOT_RUNNABLE_PER_METADATA", [f"FTD_{eligibility}:{item['status']}"], signals
    if execution.get("blocking_questions"):
        return "BLOCKED_BY_TC_CONTRACT", ["BLOCKING_QUESTION:" + q for q in execution["blocking_questions"]], signals
    return "NEEDS_AGENT_REVIEW", [], signals


def plan(package: dict[str, Any], cases_doc: dict[str, Any] | None = None) -> dict[str, Any]:
    validate(package)
    azure = {}
    for case in (cases_doc or {}).get("test_cases", []):
        key = (case.get("ftd") or {}).get("ftd_key")
        if key:
            azure.setdefault(key, []).append(case)
    retired_aliases = {alias.get("export_key") for item in package["test_cases"]
                       for alias in item["lineage"].get("aliases") or [] if isinstance(alias, dict)}
    rows, discrepancies = [], []
    for item in package["test_cases"]:
        classification, reasons, signals = classify(item)
        if item["export_key"] in retired_aliases and classification != "RETIRED_DO_NOT_EXECUTE":
            classification, reasons = "RETIRED_DO_NOT_EXECUTE", reasons + ["RETIRED_ALIAS_OF_SURVIVOR"]
        row = {"export_key": item["export_key"], "definition_digest": item["definition_digest"],
               "ftd_status": item["status"], "eligibility": item["execution"]["eligibility"],
               "classification": classification, "reasons": reasons, "signals": signals,
               "requires_semantic_review": True}
        if cases_doc is not None:
            matches = azure.pop(item["export_key"], [])
            if not matches:
                row["azure"] = "NOT_IN_AZURE_SNAPSHOT"
            elif len(matches) > 1:
                row["azure"] = "AMBIGUOUS_FTD_KEY"
                row["azure_case_ids"] = sorted(c["id"] for c in matches)
            else:
                case = matches[0]
                written = [(_norm(s.get("action")), _norm(s.get("expected"))) for s in case.get("steps") or []]
                handed = [(_norm(s.get("action")), _norm(s.get("expected_result"))) for s in item["steps"]]
                differing = [i + 1 for i in range(max(len(written), len(handed)))
                             if i >= len(written) or i >= len(handed) or written[i] != handed[i]]
                row.update(azure_case_id=case["id"], azure_revision=case.get("revision"),
                           azure_points=[p.get("id") for p in case.get("point_assignments") or []],
                           azure="DEFINITION_MATCH" if not differing else "DEFINITION_MISMATCH")
                metadata_status = (case.get("ftd_metadata") or {}).get("status")
                if metadata_status and metadata_status != item["status"]:
                    row["reasons"].append(f"STATUS_DIFFERS:azure={metadata_status},handoff={item['status']}")
                if differing:
                    row["classification"] = "DEFINITION_REVIEW_REQUIRED"
                    discrepancies.append({"export_key": item["export_key"], "definition_digest": item["definition_digest"],
                                          "azure_case_id": case["id"], "azure_revision": case.get("revision"),
                                          "differing_steps": differing,
                                          "disposition": "Report to FTD; execute neither version until resolved"})
        rows.append(row)
    unmatched = [{"export_key": key, "azure_case_ids": sorted(c["id"] for c in cases)} for key, cases in azure.items()]
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["classification"]] = counts.get(row["classification"], 0) + 1
    return {"schema": PLAN_SCHEMA, "handoff_schema": SCHEMA, "package_digest": package["package_digest"],
            "source": package["source"], "counts": counts, "cases": rows, "discrepancies": discrepancies,
            "azure_cases_not_in_handoff": unmatched}
