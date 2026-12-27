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
SELECTION_MODES = ("full", "critical", "smoke", "impacted")
FIXTURE_DETAILS = ("entity", "eligibility", "how_to_obtain", "differs_from")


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
        _validate_additive(item, key, len(steps))
    _validate_plan(package)
    _validate_selection(package)
    return package


def _validate_additive(item: dict[str, Any], key: str, step_count: int) -> None:
    """Fields FTD added within /1 (v2.8–v2.9). Absent is fine; present and malformed fails closed."""
    if "checks" in item:
        checks = item["checks"]
        if not isinstance(checks, list) or not checks:
            raise ValueError(f"{key}: checks must be a non-empty list")
        used: set[int] = set()
        for check in checks:
            refs = check.get("step_refs") if isinstance(check, dict) else None
            if not isinstance(check, dict) or not isinstance(check.get("claim_id"), str) or not isinstance(refs, list) \
                    or not refs or not set(refs) <= set(range(1, step_count + 1)):
                raise ValueError(f"{key}: every check needs a claim_id and step_refs naming existing steps")
            if used & set(refs):
                raise ValueError(f"{key}: two checks are judged on the same step")
            used.update(refs)
        if not isinstance(item.get("continue_after_failure"), bool):
            raise ValueError(f"{key}: a consolidated case must state continue_after_failure")
    for row in item.get("variant_rows", []) or []:
        if not isinstance(row, dict) or not isinstance(row.get("matrix"), str) or not isinstance(row.get("values"), list) \
                or not isinstance(row.get("judged_with"), list):
            raise ValueError(f"{key}: variant_rows entries need matrix, values and judged_with")
    if "variant_rows" in item and not isinstance(item["variant_rows"], list):
        raise ValueError(f"{key}: variant_rows must be a list")
    order = item.get("execution_order")
    if order is not None:
        if not isinstance(order, dict) or not isinstance(order.get("phase_number"), int) \
                or not isinstance(order.get("parallel"), bool) \
                or not isinstance(order.get("mandatory_predecessors"), list) \
                or not isinstance(order.get("retired_predecessors", []), list):
            raise ValueError(f"{key}: malformed execution_order")
    if not isinstance(item.get("test_data", []), list):
        raise ValueError(f"{key}: test_data must be a list")


def _validate_plan(package: dict[str, Any]) -> None:
    plan = package.get("execution_plan")
    if plan is None:
        return
    if not isinstance(plan, dict) or not isinstance(plan.get("phases"), list) \
            or not isinstance(plan.get("dependencies"), list):
        raise ValueError("execution_plan needs phases and dependencies")
    edges: dict[str, set[str]] = {}
    for dependency in plan["dependencies"]:
        if not isinstance(dependency, dict) or not dependency.get("before") or not dependency.get("after"):
            raise ValueError("execution_plan dependencies need before and after")
        edges.setdefault(dependency["before"], set()).add(dependency["after"])
    state: dict[str, int] = {}

    def visit(node: str) -> None:  # a cycle would make every member wait forever
        if state.get(node) == 1:
            raise ValueError(f"execution_plan dependencies form a cycle through {node}")
        if state.get(node) == 2:
            return
        state[node] = 1
        for nxt in edges.get(node, ()):
            visit(nxt)
        state[node] = 2
    for node in list(edges):
        visit(node)


def _validate_selection(package: dict[str, Any]) -> None:
    selection = package.get("execution_selection")
    if selection is None:
        return
    if not isinstance(selection, dict) or selection.get("mode") not in SELECTION_MODES:
        raise ValueError("execution_selection has an unknown mode")
    if not isinstance(selection.get("full_package_digest"), str) \
            or not re.fullmatch(r"[0-9a-f]{64}", selection["full_package_digest"]):
        raise ValueError("execution_selection must name the full package digest")
    included = [i.get("case_id") for i in selection.get("included") or [] if isinstance(i, dict)]
    excluded = [i.get("case_id") for i in selection.get("excluded") or [] if isinstance(i, dict)]
    listed = [c["case_id"] for c in package["test_cases"]]
    if sorted(included) != sorted(listed) or set(included) & set(excluded) \
            or len(set(included) | set(excluded)) != len(included) + len(excluded):
        raise ValueError("execution_selection inventory does not match the listed cases")
    counts = selection.get("counts") or {}
    if counts.get("total") != len(included) + len(excluded):
        raise ValueError("execution_selection counts do not add up")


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
    listed = {item["case_id"] for item in package["test_cases"]}
    retired_aliases = {alias.get("export_key") for item in package["test_cases"]
                       for alias in item["lineage"].get("aliases") or [] if isinstance(alias, dict)}
    rows, discrepancies = [], []
    for item in package["test_cases"]:
        classification, reasons, signals = classify(item)
        if item["export_key"] in retired_aliases and classification != "RETIRED_DO_NOT_EXECUTE":
            classification, reasons = "RETIRED_DO_NOT_EXECUTE", reasons + ["RETIRED_ALIAS_OF_SURVIVOR"]
        row = {"export_key": item["export_key"], "case_id": item["case_id"],
               "definition_digest": item["definition_digest"],
               "ftd_status": item["status"], "eligibility": item["execution"]["eligibility"],
               "classification": classification, "reasons": reasons, "signals": signals,
               "requires_semantic_review": True, **_execution_facets(item, listed)}
        if row.get("restoration") not in (None, "SELF_CLEANING"):
            row["signals"].append("RESET_REQUIRED:" + str(row["restoration"]))
        if row.get("checks"):
            row["signals"].append(f"CONSOLIDATED_CHECKS:{len(row['checks'])}")
        if cases_doc is not None:
            matches = azure.pop(item["export_key"], [])
            if not matches:
                row["azure"] = "NOT_IN_AZURE_SNAPSHOT"
            elif len(matches) > 1:
                row["azure"] = "AMBIGUOUS_FTD_KEY"
                row["azure_case_ids"] = sorted(c["id"] for c in matches)
            else:
                case = matches[0]
                # FTD's runner-only setup/cleanup steps are not part of the definition (PM-32)
                written = [(_norm(s.get("action")), _norm(s.get("expected"))) for s in case.get("steps") or []
                           if s.get("runner_role") in (None, "CANONICAL")]
                handed = [(_norm(s.get("action")), _norm(s.get("expected_result"))) for s in item["steps"]]
                differing = [i + 1 for i in range(max(len(written), len(handed)))
                             if i >= len(written) or i >= len(handed) or written[i] != handed[i]]
                offset = (case.get("runner_steps") or {}).get("offset", 0)
                if case.get("runner_steps"):
                    row["runner_steps"] = case["runner_steps"]
                    row["azure_oracle_steps"] = [n + offset for n in item["oracle_steps"]]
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
            "producer": {k: (package.get("producer") or {}).get(k) for k in ("release", "skill_commit")},
            "source": package["source"], "scope": _scope(package), "schedule": _schedule(package, rows),
            "counts": counts, "cases": rows, "discrepancies": discrepancies,
            "azure_cases_not_in_handoff": unmatched}


def _execution_facets(item: dict[str, Any], listed: set[str]) -> dict[str, Any]:
    """What the executor must honour beyond the steps, copied as declared (never expanded or inferred)."""
    facets: dict[str, Any] = {"priority": item.get("priority")}
    if item.get("checks"):
        # one execution judged as several checks, each on its own steps and with its own verdict
        facets["checks"] = [{"claim_id": c["claim_id"], "step_refs": list(c["step_refs"]),
                             "failure_domain": c.get("failure_domain"), "expected": c.get("expected")}
                            for c in item["checks"]]
        facets["continue_after_failure"] = item["continue_after_failure"]
    rows = item.get("variant_rows") or []
    # a declared row is one execution instance with its own verdict; no row means one instance, and nothing
    # is ever fanned out to combinations FTD did not list
    facets["execution_instances"] = [
        {"instance": f"{r['matrix']}: {' / '.join(map(str, r['values']))}", "matrix": r["matrix"],
         "values": list(r["values"]), "judged_with": list(r["judged_with"]),
         **({"judged_with_not_listed": sorted(set(r["judged_with"]) - listed)}
            if set(r["judged_with"]) - listed else {})} for r in rows] or [{"instance": "single"}]
    restoration = item.get("restoration") or item.get("state_contract")
    if restoration:
        facets["restoration"] = restoration
    if item.get("cleanup"):
        facets["cleanup"] = list(item["cleanup"])
    fixtures = []
    for data in item.get("test_data") or []:
        if isinstance(data, dict) and data.get("name"):
            fixtures.append({k: data[k] for k in ("name", "description", *FIXTURE_DETAILS) if data.get(k)})
    if fixtures:
        # human guidance for preparing data; never a value, never a credential
        facets["fixtures"] = fixtures
    if item.get("execution_order"):
        facets["execution_order"] = item["execution_order"]
    return facets


def _scope(package: dict[str, Any]) -> dict[str, Any]:
    selection = package.get("execution_selection")
    if not selection:
        return {"kind": "FULL_PACKAGE", "cases": len(package["test_cases"])}
    return {"kind": "SELECTION", "mode": selection["mode"], "adr_run_id": selection.get("adr_run_id"),
            "full_package_digest": selection["full_package_digest"], "counts": selection["counts"],
            "excluded": selection.get("excluded") or [],
            "rule": "A selection is never a full-suite result; excluded cases stay unexecuted, not passed."}


def _schedule(package: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Phases are a recommended order; mandatory predecessors must pass first. Nothing here executes."""
    plan = package.get("execution_plan")
    if not plan:
        return None
    runnable = {r["case_id"] for r in rows if r["classification"] not in ("RETIRED_DO_NOT_EXECUTE",)}
    listed = {r["case_id"] for r in rows}
    waits = []
    for row in rows:
        order = row.get("execution_order") or {}
        for before in order.get("mandatory_predecessors") or []:
            waits.append({"case_id": row["case_id"], "requires_passed": before,
                          **({"predecessor": "NOT_IN_THIS_PACKAGE"} if before not in listed else {})})
        for before in order.get("retired_predecessors") or []:
            waits.append({"case_id": row["case_id"], "requires_state_of": before,
                          "predecessor": "RETIRED_RESTORE_STATE_EXPLICITLY"})
    return {"phases": [{"name": p.get("name"), "parallel": bool(p.get("parallel")),
                        "cases": [c for c in p.get("cases") or [] if c in runnable]} for p in plan["phases"]],
            "unplanned": [c for c in plan.get("unplanned") or [] if c in listed],
            "retired_in_plan": list(plan.get("retired_in_plan") or []),
            "waits": waits,
            "rule": ("Phase order is a recommendation. A case whose mandatory predecessor has not passed is "
                     "BLOCKED, not FAIL. Parallel only within a parallel phase and only for isolated cases. "
                     "An unplanned case has no assumed position or predecessor.")}


LOCAL_CASES_SCHEMA = "fte.local-cases.v1"


def local_cases(package: dict[str, Any]) -> dict[str, Any]:
    """FTE's local case document for a run without Azure (JF-03): one case per active handoff case, bound to its
    `export_key` and `definition_digest`. A run's results then report back to the exact FTD definition. There is one
    local point per case and no configuration fan-out; declared variant rows are the case's instances. Retired cases
    are listed apart and never become cases. Eligibility is not readiness: every case still needs agent review."""
    rows = {r["export_key"]: r for r in plan(package)["cases"]}
    cases, retired = [], []
    for item in package["test_cases"]:
        row = rows[item["export_key"]]
        if row["classification"] == "RETIRED_DO_NOT_EXECUTE":
            retired.append({"export_key": item["export_key"], "definition_digest": item["definition_digest"]})
            continue
        number = len(cases) + 1
        cases.append({
            "id": number, "revision": "ftd:" + item["definition_digest"][:16], "title": item.get("title"),
            "ftd": {"ftd_key": item["export_key"], "managed": True, "definition_digest": item["definition_digest"],
                    "case_id": item["case_id"]},
            "ftd_metadata": None, "ftd_metadata_issues": [],
            "handoff": {k: row.get(k) for k in ("classification", "reasons", "signals", "eligibility", "checks",
                                                 "continue_after_failure", "execution_order", "restoration")
                        if row.get(k) is not None} | {"oracle_steps": list(item["oracle_steps"])},
            "preconditions": list(item.get("preconditions") or []), "test_data": list(item.get("test_data") or []),
            "cleanup": list(item.get("cleanup") or []),
            "steps": [{"index": s["step"], "kind": "step", "action": s.get("action"), "expected": s.get("expected_result")}
                      for s in item["steps"]],
            "iterations": [],
            **({"variant_rows": [{"matrix": r["matrix"], "values": list(r["values"])} for r in item["variant_rows"]]}
               if item.get("variant_rows") else {}),
            "point_assignments": [{"id": number, "configuration_id": 0, "configuration_name": "local", "suite_id": None}],
            "suites": [],
        })
    return {"schema": LOCAL_CASES_SCHEMA, "source": {"handoff_schema": SCHEMA, "package_digest": package["package_digest"],
                                                       **package["source"]},
            "scope": _scope(package), "test_cases": cases, "retired_not_included": retired,
            "rule": "Local points are execution slots, not Azure Test Points; these results are never published."}


CHECK_NOT_EVALUATED = "NOT_EVALUATED_DEPENDENCY"


def check_verdicts(row: dict[str, Any], result: dict[str, Any], offset: int = 0) -> list[dict[str, Any]]:
    """Per-check verdicts of one consolidated execution, derived only from the verified result.

    A verified PASS passes every check. A verified FAIL fails the checks on the failed step and passes the
    checks whose steps all completed before it with executed, passing assertions. A check after the failure
    is NOT_EVALUATED_DEPENDENCY when FTD says not to continue or nothing verified it; it is never PASS or
    FAIL by inference, and the action is never re-run only to separate results. Any other result status
    applies to every check unchanged. `offset` is FTD's runner_step_offset when the result's step numbers are
    Azure runner steps (setup step first); check step_refs stay canonical in the output."""
    status = result.get("status")
    verified = (result.get("verification") or {}).get("level") == "ASSERTION_VERIFIED"
    steps = {s.get("index"): s for s in result.get("steps") or []}
    failed = result.get("failed_step")
    verdicts = []
    for check in row.get("checks") or []:
        refs = [r + offset for r in check["step_refs"]]
        if status == "PASS" and verified:
            verdict, why = "PASS", "case verified PASS"
        elif status == "FAIL" and verified and isinstance(failed, int):
            if failed in refs:
                verdict, why = "FAIL", f"verified failure at step {failed}"
            elif max(refs) < failed and all(_step_passed(steps.get(r)) for r in refs):
                verdict, why = "PASS", f"its steps completed with passing assertions before step {failed} failed"
            elif min(refs) > failed and not row.get("continue_after_failure"):
                verdict, why = CHECK_NOT_EVALUATED, f"FTD declares no continuation after a failed check (step {failed})"
            elif min(refs) > failed:
                verdict, why = _later_check(check, refs, result, steps, failed)
            else:
                verdict, why = CHECK_NOT_EVALUATED, f"its steps straddle the failure at step {failed}"
        elif status in ("PASS", "FAIL"):  # a PASS/FAIL without assertion-level verification decides nothing
            verdict, why = "INCONCLUSIVE", f"unverified {status} ({(result.get('verification') or {}).get('level')})"
        else:
            verdict, why = status or "NOT_RUN", "the case result is not a verified PASS or FAIL"
        verdicts.append({"claim_id": check["claim_id"], "step_refs": check["step_refs"],
                         **({"runner_steps": refs} if offset else {}), "verdict": verdict, "basis": why})
    return verdicts


def _later_check(check: dict[str, Any], refs: list[int], result: dict[str, Any], steps: dict, failed: int) -> tuple[str, str]:
    """A check after an earlier failed check, when FTD allows continuing: its own independent oracle decides, but only
    from executed evidence with no blocking flag or review objection on its steps. A second FAIL also needs the
    reviewer's per-check diagnosis; otherwise it is not evaluated."""
    iterations = (result.get("verification") or {}).get("iterations") or []
    if len(iterations) != 1:
        return CHECK_NOT_EVALUATED, "per-check evidence needs exactly one bound execution"
    iteration = iterations[0]
    objections = [f for f in iteration.get("blocking_flags") or [] if f.get("step") in refs
                  or (f.get("step") is None and f["code"].startswith("REVIEW_"))]
    if objections:
        return CHECK_NOT_EVALUATED, "blocking evidence or review objection on its steps: " + \
            ",".join(sorted({f["code"] for f in objections}))
    if all(_step_passed(steps.get(r)) for r in refs):
        return "PASS", f"its own oracle was executed and passed after the failure at step {failed}"
    executed = all(steps.get(r) and steps[r].get("executed") and all(a.get("executed") for a in steps[r].get("assertions") or [])
                   for r in refs)
    judged = ((iteration.get("review") or {}).get("checks") or {}).get(check["claim_id"]) or {}
    if executed and judged.get("verdict") == "FAIL" and judged.get("diagnosis") == "PRODUCT_DEFECT":
        return "FAIL", f"its own oracle failed after the failure at step {failed}; reviewer diagnosed a product defect"
    return CHECK_NOT_EVALUATED, f"not verified after the failure at step {failed}"


def _step_passed(step: dict[str, Any] | None) -> bool:
    if not step or not step.get("executed") or step.get("error"):
        return False
    assertions = step.get("assertions") or []
    return bool(assertions) and all(a.get("executed") and a.get("passed") and not a.get("literal") for a in assertions)
