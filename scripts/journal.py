"""Append-only execution journal for resumable, case-level restart decisions.

The agent records what actually happened; the runtime derives a conservative next action per
selected instance. Step-level resumption is never inferred: an interrupted attempt restarts at case
level, and only when no externally visible effect or fixture state may remain. Every attempt stays
in the journal; a later success never replaces an earlier failure.

An external effect may be recorded with certainty=UNCERTAIN (a request was sent but its response was lost, a
timeout, a crash mid-call). Such an effect needs a `reconcile` event even when the attempt ended: the agent reads the
system of record and states what it found. NO_EFFECT_FOUND or EFFECT_FOUND_COMPENSATED allow a retry.
EFFECT_FOUND_ADOPTED says the effect is the attempt's own intended one (one order, as requested): the attempt goes
on from the read-back and is never retried. A kept or undetermined effect needs a human decision. The runtime never decides what the system state is.

Each line is JSON with `prev` = SHA-256 of the previous line, so truncation or edits are detectable.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = "fte.journal.v1"
EVENTS = ("attempt-start", "setup-done", "external-effect", "evidence", "native-complete",
          "result-materialized", "cleanup", "attempt-end", "reconcile")
FINDINGS = ("NO_EFFECT_FOUND", "EFFECT_FOUND_COMPENSATED", "EFFECT_FOUND_ADOPTED", "EFFECT_FOUND_KEPT", "UNDETERMINED")
RETRY_FINDINGS = ("NO_EFFECT_FOUND", "EFFECT_FOUND_COMPENSATED")
OUTCOMES = ("PASS", "FAIL", "BLOCKED", "ERROR", "NOT_RUN", "SKIPPED", "MANUAL_REQUIRED", "INCONCLUSIVE", "ABORTED")


def instance_key(case_id: int, point: int | None, iteration: int | None) -> str:
    return f"{case_id}:{'local' if point is None else point}:{'-' if iteration is None else iteration}"


def _lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records, previous = [], None
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        record = json.loads(raw)
        if record.get("prev") != previous:
            raise ValueError(f"Journal chain broken at line {number}; the journal was edited or truncated")
        previous = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        records.append(record)
    return records


def _append(path: Path, record: dict[str, Any]) -> None:
    records = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    record["prev"] = hashlib.sha256(records[-1].encode("utf-8")).hexdigest() if records else None
    record["at"] = datetime.now(timezone.utc).isoformat()
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")


def init(path: Path, cases_doc: dict[str, Any], selection: list[tuple[int, int | None, int | None]],
         case_digest: Any) -> None:
    if path.exists():
        raise ValueError("Journal exists; resume it instead of starting another")
    cases = {int(c["id"]): c for c in cases_doc.get("test_cases", [])}
    instances = {}
    for case_id, point, iteration in selection:
        case = cases.get(case_id)
        if case is None:
            raise ValueError(f"Selected Test Case {case_id} is not in the snapshot")
        points = {p["id"] for p in case.get("point_assignments") or []}
        if (point is None) != (not points) or (point is not None and point not in points):
            raise ValueError(f"TC {case_id}: select an explicit assigned Test Point")
        iterations = {i["iteration"] for i in case.get("iterations") or []}
        if (iteration is None) != (not iterations) or (iteration is not None and iteration not in iterations):
            raise ValueError(f"TC {case_id}: select each parameter iteration explicitly")
        instances[instance_key(case_id, point, iteration)] = {"revision": case.get("revision"),
                                                              "case_digest": case_digest(case)}
    path.parent.mkdir(parents=True, exist_ok=True)
    _append(path, {"schema": SCHEMA, "event": "init", "instances": instances})


def record(journal_path: Path, key: str, event: str, /, *, root: Path | None = None, **data: Any) -> dict[str, Any]:
    path = journal_path
    records = _lines(path)
    if not records or records[0].get("event") != "init":
        raise ValueError("Journal not initialised")
    if key not in records[0]["instances"]:
        raise ValueError(f"{key} is outside the selected scope")
    if event not in EVENTS:
        raise ValueError(f"Unknown journal event {event}")
    state = status(path)["instances"][key]
    open_attempt = state["open_attempt"]
    if event == "attempt-start":
        if state["next_action"] == "RECONCILE_BEFORE_RETRY":
            raise ValueError(f"{key}: the previous attempt may have left external effects; read the system of record "
                             "and record a reconcile event with its finding first")
        if state["next_action"] == "CONTINUE_ATTEMPT":
            raise ValueError(f"{key}: the uncertain effect was adopted as this attempt's own; continue the open "
                             "attempt from the read-back and end it, never start another for the same effect")
        if state["next_action"] == "MANUAL_RECONCILIATION_REQUIRED":
            raise ValueError(f"{key}: the reconciliation found a kept or undetermined effect; a human must restore "
                             "the state and record a reconcile event with NO_EFFECT_FOUND or EFFECT_FOUND_COMPENSATED")
        if state["next_action"] == "REIMPORT_EVIDENCE" and not data.get("reconciled"):
            raise ValueError(f"{key}: native evidence exists; re-import it instead of executing again")
        data["attempt"] = state["attempts"] + 1
    elif event == "reconcile":
        if not state["attempts"]:
            raise ValueError(f"{key}: nothing to reconcile; no attempt was recorded")
        if data.get("finding") not in FINDINGS:
            raise ValueError("reconcile needs finding: " + ", ".join(FINDINGS))
        if not isinstance(data.get("observed"), str) or not data["observed"].strip():
            raise ValueError("reconcile needs observed: what was read from the system of record")
        data["attempt"] = state["attempts"]
    elif open_attempt is None and event in ("evidence", "cleanup") and state["attempts"]:
        data["attempt"] = state["attempts"]  # evidence and cleanup may land after the attempt ended
    elif open_attempt is None:
        raise ValueError(f"{key}: no open attempt; record attempt-start first (evidence and cleanup may follow "
                         "attempt-end; other events may not)")
    else:
        data["attempt"] = open_attempt
    if event == "evidence":
        if root is None or "path" not in data:
            raise ValueError("Evidence needs a path inside the evidence root")
        file = Path(data["path"]).resolve()
        if not file.is_relative_to(root.resolve()) or not file.is_file():
            raise ValueError("Evidence must be a regular file inside the evidence root; record one event per file")
        data["path"] = file.relative_to(root.resolve()).as_posix()
        data["sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    if event == "attempt-end" and data.get("outcome") not in OUTCOMES:
        raise ValueError("attempt-end needs a canonical outcome")
    if event == "external-effect" and data.get("certainty", "CONFIRMED") not in ("CONFIRMED", "UNCERTAIN"):
        raise ValueError("external-effect certainty must be CONFIRMED or UNCERTAIN")
    if event == "cleanup" and data.get("status") not in ("ok", "failed", "not_needed"):
        raise ValueError("cleanup status must be ok, failed or not_needed")
    entry = {"event": event, "instance": key, **data}
    _append(path, entry)
    return entry


def status(path: Path, cases_doc: dict[str, Any] | None = None, case_digest: Any = None) -> dict[str, Any]:
    records = _lines(path)
    if not records:
        raise ValueError("Empty journal")
    selected = records[0]["instances"]
    current = {}
    if cases_doc is not None:
        for case in cases_doc.get("test_cases", []):
            current[int(case["id"])] = case_digest(case)
    result = {}
    for key, identity in selected.items():
        events = [r for r in records[1:] if r.get("instance") == key]
        attempts: dict[int, dict[str, Any]] = {}
        for event in events:
            attempt = attempts.setdefault(event["attempt"], {"attempt": event["attempt"], "events": [], "outcome": None,
                                                             "external_effects": 0, "setup": False, "cleanup": None,
                                                             "evidence": [], "uncertain_effects": 0,
                                                             "reconciliation": None})
            attempt["events"].append(event["event"])
            if event["event"] == "external-effect":
                attempt["external_effects"] += 1
                attempt["uncertain_effects"] += event.get("certainty") == "UNCERTAIN"
                attempt["reconciliation"] = None  # an effect after a reconciliation needs another one
            elif event["event"] == "reconcile":
                attempt["reconciliation"] = event["finding"]
            elif event["event"] == "setup-done":
                attempt["setup"] = True
            elif event["event"] == "cleanup":
                attempt["cleanup"] = event.get("status")
            elif event["event"] == "evidence":
                attempt["evidence"].append({"path": event["path"], "sha256": event["sha256"]})
            elif event["event"] == "attempt-end":
                attempt["outcome"] = event["outcome"]
        ordered = [attempts[n] for n in sorted(attempts)]
        last = ordered[-1] if ordered else None
        open_attempt = last["attempt"] if last and last["outcome"] is None else None
        interrupted = open_attempt is not None and "native-complete" not in last["events"] and (
            last["external_effects"] or (last["setup"] and last["cleanup"] != "ok"))
        needs_reconcile = bool(last) and (interrupted or last["uncertain_effects"] > 0)
        if not ordered:
            action = "EXECUTE"
        elif needs_reconcile and last["reconciliation"] is None:
            action = "RECONCILE_BEFORE_RETRY"
        elif needs_reconcile and last["reconciliation"] == "EFFECT_FOUND_ADOPTED":
            action = "CONTINUE_ATTEMPT" if open_attempt is not None else (
                "CLEANUP_FAILED_REVIEW_RESIDUAL_STATE" if last["cleanup"] == "failed" else "DONE")
        elif needs_reconcile and last["reconciliation"] not in RETRY_FINDINGS:
            action = "MANUAL_RECONCILIATION_REQUIRED"
        elif needs_reconcile and open_attempt is not None:
            action = "SAFE_CASE_RESTART"
        elif open_attempt is None:
            action = "DONE"
            if last["cleanup"] == "failed":
                action = "CLEANUP_FAILED_REVIEW_RESIDUAL_STATE"
        elif "native-complete" in last["events"] and "result-materialized" not in last["events"]:
            action = "REIMPORT_EVIDENCE"
        else:
            action = "SAFE_CASE_RESTART"
        case_id = int(key.split(":")[0])
        stale = case_id in current and current[case_id] != identity["case_digest"]
        outcomes = [a["outcome"] for a in ordered if a["outcome"]]
        result[key] = {"identity": identity, "attempts": len(ordered), "open_attempt": open_attempt,
                       "next_action": "STALE_CASE_REVISION" if stale else action,
                       "outcomes": outcomes, "mixed_outcomes": len(set(outcomes)) > 1,
                       "first_attempt_outcome": outcomes[0] if outcomes else None,
                       "history": ordered}
    pending = [k for k, v in result.items() if v["next_action"] != "DONE"]
    return {"schema": SCHEMA, "selected": len(selected), "pending": pending, "instances": result}
