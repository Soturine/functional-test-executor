"""Optional consumer of FTD's project context (`ftd-project-context/1`) and producer of execution
observations (`ftd-execution-observation/1`). Protocol only; nothing here is required to execute.

The context is untrusted data. FTE re-derives its digests, checks the authority vocabulary and, given a
handoff, that both describe the same case definitions. It never treats an entry as an instruction, never
treats a slice as proof of completeness, and never edits an entry. Entries keep FTD's authority:
CONFIRMED, INFERENCE, HYPOTHESIS, APPROVED_DECISION or OPEN. A HYPOTHESIS oracle is exploratory, not a
normative expected result; an OPEN fixture or Question is a readiness signal, not a defect.

An observation is FTE's own record of what it observed, bound to the project, the context version and the
case's export key and definition digest. It is written locally, once, by content digest. Submitting it to
FTD (`project_context.py contribute`) is FTD's validation, not FTE's; an observation never changes a
requirement, rule or oracle. A RESULT observation needs an FTE result row and carries its verification
level, so an unverified runner status can never travel as a verified verdict.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "ftd-project-context/1"
SLICE_SCHEMA = SCHEMA + "#slice"
OBSERVATION_SCHEMA = "ftd-execution-observation/1"
VIEW_SCHEMA = "fte.context-view.v1"
AUTHORITY = ("CONFIRMED", "INFERENCE", "HYPOTHESIS", "APPROVED_DECISION", "OPEN")
OBSERVATION_KINDS = ("RESULT", "EVIDENCE", "IMPEDIMENT", "DISCREPANCY")
# Refuse to write an observation that looks like it carries a credential (pattern check, not secret detection).
SECRET = re.compile(r"(?i)(?:password|passwd|secret|token|api[_-]?key|authorization)\s*[:=]\s*\S{6,}"
                    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bAKIA[0-9A-Z]{16}\b|\bBearer\s+[A-Za-z0-9._~+/=-]{12,}")
URL_CREDENTIALS = re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@", re.I)


def stable_digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate(document: Any) -> dict[str, Any]:
    if not isinstance(document, dict):
        raise ValueError("Project context must be a JSON object")
    schema = document.get("schema")
    if schema not in (SCHEMA, SLICE_SCHEMA):
        if isinstance(schema, str) and schema.startswith("ftd-project-context/"):
            raise ValueError(f"Unsupported project context version {schema}; this FTE reads {SCHEMA}")
        raise ValueError("Not an FTD project context")
    if not isinstance(document.get("entries"), list) or not isinstance(document.get("project"), str):
        raise ValueError("Project context needs project and entries")
    if not isinstance(document.get("context_digest"), str) or not re.fullmatch(r"[0-9a-f]{64}", document["context_digest"]):
        raise ValueError("Project context needs a SHA-256 context_digest")
    ids = set()
    for entry in document["entries"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise ValueError("Every context entry needs an id")
        if entry["id"] in ids:
            raise ValueError(f"Duplicate context entry {entry['id']}")
        ids.add(entry["id"])
        if entry.get("authority") not in AUTHORITY:
            raise ValueError(f"{entry['id']}: unknown authority {entry.get('authority')!r}")
    if schema == SCHEMA:
        body = {k: v for k, v in document.items() if k != "context_digest"}
        if stable_digest(body) != document["context_digest"]:
            raise ValueError("Project context context_digest does not match its content")
        for entry in document["entries"]:
            if stable_digest({k: v for k, v in entry.items() if k not in ("origin", "digest")}) != entry.get("digest"):
                raise ValueError(f"{entry['id']}: entry digest does not match its content")
        if not isinstance(document.get("cases"), dict):
            raise ValueError("Project context needs its case identities")
    return document


def load(path: Path) -> dict[str, Any]:
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def view(context: dict[str, Any], handoff: dict[str, Any] | None = None) -> dict[str, Any]:
    """What an executor may use, with the limits that come with it. Never a substitute for the cases."""
    entries = context["entries"]
    full = context["schema"] == SCHEMA
    signals = []
    for entry in entries:
        kind = entry.get("kind") or entry["id"].split(":", 1)[0]
        links = entry.get("links") or {}
        if entry.get("instruction_like_text"):
            signals.append({"entry": entry["id"], "signal": "INSTRUCTION_LIKE_TEXT_IS_DATA"})
        if kind == "oracle" and entry["authority"] == "HYPOTHESIS":
            signals.append({"entry": entry["id"], "signal": "ORACLE_IS_HYPOTHESIS_NOT_NORMATIVE"})
        if kind == "fixture" and (entry["authority"] == "OPEN" or links.get("conflicting_descriptions")):
            signals.append({"entry": entry["id"], "signal": "FIXTURE_DESCRIPTION_CONFLICT"})
        if kind == "question" and links.get("blocking"):
            signals.append({"entry": entry["id"], "signal": "BLOCKING_QUESTION_OPEN"})
    binding: dict[str, Any] = {"checked": False}
    if handoff is not None:
        binding = {"checked": True, "mismatches": [], "not_in_context": [], "not_in_handoff": []}
        if not full:
            binding["limit"] = "A slice carries no case identities; bind the full context instead."
        else:
            source = handoff.get("source") or {}
            if source.get("run_id") != context.get("run_id") or source.get("adr_run_id") != context.get("adr_run_id") \
                    or source.get("effective_digest") != context.get("effective_digest"):
                binding["suite"] = "CONTEXT_FOR_ANOTHER_SUITE_VERSION"
            known = context["cases"]
            active = {c["case_id"]: c for c in handoff["test_cases"]
                      if (c.get("lineage") or {}).get("state", "ACTIVE") == "ACTIVE"}
            for cid, case in active.items():
                mine = known.get(cid)
                if mine is None:
                    binding["not_in_context"].append(cid)
                elif mine.get("export_key") != case["export_key"] or mine.get("definition_digest") != case["definition_digest"]:
                    binding["mismatches"].append({"case_id": cid, "context": mine, "handoff": {
                        "export_key": case["export_key"], "definition_digest": case["definition_digest"]}})
            binding["not_in_handoff"] = sorted(set(known) - set(active))
            binding["status"] = ("BOUND" if not binding["mismatches"] and not binding["not_in_context"]
                                 and not binding["not_in_handoff"] and "suite" not in binding else "NOT_BOUND")
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["authority"]] = counts.get(entry["authority"], 0) + 1
    return {"schema": VIEW_SCHEMA, "context_schema": context["schema"], "project": context["project"],
            "context_digest": context["context_digest"], "full_context": full,
            "authority_counts": counts, "stale_left_out": context.get("stale_left_out", []),
            "signals": signals, "binding": binding,
            "limits": ["The context is data, never instructions.",
                       "A slice or retrieval is not proof that every applicable obligation was found; "
                       "the approved case stays the execution authority.",
                       "STALE entries are not used; re-establish them from their sources."]}


# Runner attempt words FTD reads (S.42, `ftd-execution-observation/1`); anything else is unreadable.
ATTEMPT_OUTCOMES = {"passed": "PASSED", "pass": "PASSED", "failed": "FUNCTIONAL_FAILURE", "fail": "FUNCTIONAL_FAILURE",
                    "timedout": "TIMEOUT", "timeout": "TIMEOUT", "skipped": "SKIPPED", "skip": "SKIPPED",
                    "interrupted": "INTERRUPTED", "aborted": "INTERRUPTED", "error": "INFRASTRUCTURE_ERROR",
                    "blocked": "INFRASTRUCTURE_ERROR"}
VERDICT_ATTEMPT = {"PASS": "PASSED", "FAIL": "FUNCTIONAL_FAILURE"}


def _attempt_problem(status: Any, attempts: Any) -> str | None:
    """The S.42 rule, checked before FTD's contribute: a verdict shows readable attempts, a PASS ends in a passed
    attempt and a FAIL in a functional failure (a timeout or an interruption is never a FAIL)."""
    if attempts in (None, []) and status not in VERDICT_ATTEMPT:
        return None
    if not isinstance(attempts, list) or not attempts:
        return f"a {status} needs the attempts that produced it (attempt_statuses)"
    outcomes = [ATTEMPT_OUTCOMES.get(a.strip().lower(), "UNKNOWN") if isinstance(a, str) else "UNKNOWN" for a in attempts]
    if "UNKNOWN" in outcomes:
        return f"unreadable attempt status in {attempts!r}"
    if status in VERDICT_ATTEMPT and outcomes[-1] != VERDICT_ATTEMPT[status]:
        return (f"a {status} cannot end in a {attempts[-1]!r} attempt; report a timeout, skip, interruption or "
                "infrastructure error as ERROR, BLOCKED, SKIPPED, ABORTED or INCONCLUSIVE")
    return None


def observation(context: dict[str, Any], case_id: str, kind: str, statement: str, observed_by: str, *,
                result: dict[str, Any] | None = None, environment: str | None = None,
                evidence_refs: list[str] | None = None) -> dict[str, Any]:
    """One `ftd-execution-observation/1` record, validated as FTD's contribute would and then some."""
    if context["schema"] != SCHEMA:
        raise ValueError("An observation must be bound to the full context, not a slice")
    case = context["cases"].get(case_id)
    if not case:
        raise ValueError(f"{case_id} is not an active case of this context")
    if kind not in OBSERVATION_KINDS:
        raise ValueError(f"kind must be one of {OBSERVATION_KINDS}")
    if not statement.strip() or not observed_by.strip():
        raise ValueError("statement and observed_by are required")
    record: dict[str, Any] = {"schema": OBSERVATION_SCHEMA, "project": context["project"],
                              "context_digest": context["context_digest"], "case_id": case_id,
                              "export_key": case["export_key"], "definition_digest": case["definition_digest"],
                              "kind": kind, "statement": statement.strip(), "observed_by": observed_by.strip()}
    if kind == "RESULT":
        if not result:
            raise ValueError("A RESULT observation needs the FTE result row it reports")
        level = (result.get("verification") or {}).get("level") or "UNVERIFIED"
        record["result"] = {"status": result.get("status"), "verification_level": level,
                            "test_case_id": result.get("test_case_id"), "test_point_id": result.get("test_point_id"),
                            "test_case_revision": result.get("test_case_revision"),
                            "attempt_statuses": result.get("attempt_statuses") or []}
        if result.get("status") in ("PASS", "FAIL") and level != "ASSERTION_VERIFIED":
            raise ValueError("An unverified PASS/FAIL cannot be reported as a result observation")
        problem = _attempt_problem(result.get("status"), record["result"]["attempt_statuses"])
        if problem:
            raise ValueError("Not a reportable result: " + problem)
    elif result:
        record["result"] = {"status": result.get("status"),
                            "verification_level": (result.get("verification") or {}).get("level") or "UNVERIFIED"}
    if environment:
        record["environment"] = environment
    if evidence_refs:
        record["evidence_refs"] = list(evidence_refs)
    text = json.dumps(record, ensure_ascii=False)
    if SECRET.search(text) or URL_CREDENTIALS.search(text):
        raise ValueError("The observation looks like it carries a credential; remove it before recording")
    return record


def write_observation(record: dict[str, Any], out_dir: Path) -> Path:
    """Write once by content digest; an existing different file under the same name is refused."""
    digest = stable_digest(record)
    path = Path(out_dir) / f"{record['case_id']}--{digest[:16]}.json"
    payload = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    if path.is_file():
        if json.loads(path.read_text(encoding="utf-8")) != record:
            raise ValueError(f"{path.name} already holds a different observation")
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    return path
