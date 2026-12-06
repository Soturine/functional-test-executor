"""Approved publication with a durable operation journal and read-back reconciliation.

Azure POST operations are not idempotent. Every write is preceded by an intent record and a remote
read-back; a retry after an interruption or a lost response adopts what already exists instead of
writing again:

- The run name carries a token derived from the approved plan digest. Exactly one remote run with
  that token is adopted; more than one stops for manual reconciliation.
- Results are matched by Test Point id from GET results, never by response order. An existing
  result with a different outcome stops publication instead of overwriting history.
- Attachments carry `sha256:<digest>` in their comment; one already present is not uploaded again.
- The run is completed only if read-back shows it is not completed.

Mocked protocol tests cover this module; no live Azure write has been qualified.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RECEIPT_SCHEMA = "fte.publication-receipt.v2"


class ReconciliationRequired(RuntimeError):
    """Remote state is ambiguous or conflicts with the approved plan; a human must reconcile."""


def run_token(plan_sha256: str) -> str:
    return "fte:" + plan_sha256[:16]


class Journal:
    def __init__(self, path: Path, plan_sha256: str) -> None:
        self.path = path
        self.plan_sha256 = plan_sha256
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("schema") != RECEIPT_SCHEMA or data.get("plan_sha256") != plan_sha256:
                raise ReconciliationRequired("Existing receipt belongs to another plan or format; choose a new "
                                             "receipt path or reconcile it manually")
            self.data = data
            self.data["resumptions"] = int(self.data.get("resumptions", 0)) + 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.data = {"schema": RECEIPT_SCHEMA, "plan_sha256": plan_sha256, "run_token": run_token(plan_sha256),
                         "run_id": None, "operations": [], "confirmed_points": {}, "attachments": {},
                         "completed": False, "resumptions": 0}
            with path.open("x", encoding="utf-8") as handle:  # reserve before any remote effect
                json.dump(self.data, handle)
        self.save()

    def record(self, op: str, key: str, state: str, **extra: Any) -> None:
        self.data["operations"].append({"op": op, "key": key, "state": state,
                                        "at": datetime.now(timezone.utc).isoformat(), **extra})
        self.save()

    def save(self) -> None:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.path)


def _point(item: dict[str, Any]) -> int | None:
    try:
        return int((item.get("testPoint") or {}).get("id"))
    except (TypeError, ValueError):
        return None


def publish(client: Any, plan: dict[str, Any], plan_sha256: str, rows: list[dict[str, Any]],
            receipt_path: Path, safe_file: Any, evidence_root: Path) -> dict[str, Any]:
    """rows: [{"point": int, "body": azure result body, "artifacts": [{path, kind, sha256}]}]."""
    journal = Journal(receipt_path, plan_sha256)
    token = journal.data["run_token"]
    plan_id = int(plan["plan_id"])
    run_name = f"{plan['title']} [{token}]"

    # 1. Run: adopt the unique tokened run, or create one.
    runs = [r for r in client.list_runs(plan_id) if token in str(r.get("name") or "")]
    if len(runs) > 1:
        raise ReconciliationRequired(f"{len(runs)} remote runs carry {token}; reconcile manually")
    if runs:
        run_id = int(runs[0]["id"])
        if journal.data["run_id"] not in (None, run_id):
            raise ReconciliationRequired("Receipt run id differs from the remote tokened run")
        journal.record("create_run", token, "adopted", run_id=run_id)
    else:
        if journal.data["run_id"] is not None:
            raise ReconciliationRequired("Receipt names a run that read-back cannot find")
        journal.record("create_run", token, "intent")
        run_id = client.create_run(plan_id, run_name)
        journal.record("create_run", token, "done", run_id=run_id)
    journal.data["run_id"] = run_id
    journal.save()

    # 2. Results: read back by Test Point; post only the missing ones; never overwrite.
    existing = {}
    for item in client.list_run_results(run_id):
        point = _point(item)
        if point is None:
            continue
        if point in existing:
            raise ReconciliationRequired(f"Run {run_id} already has duplicate results for Test Point {point}")
        existing[point] = item
    planned = {row["point"]: row for row in rows}
    for point, item in existing.items():
        if point not in planned:
            raise ReconciliationRequired(f"Run {run_id} holds a result for unplanned Test Point {point}")
        if item.get("outcome") != planned[point]["body"]["outcome"]:
            raise ReconciliationRequired(f"Test Point {point} already has outcome {item.get('outcome')!r}; "
                                         "refusing to overwrite execution history")
    missing = [row for point, row in planned.items() if point not in existing]
    if missing:
        keys = ",".join(str(r["point"]) for r in missing)
        journal.record("add_results", keys, "intent")
        client.add_results(run_id, [r["body"] for r in missing])
        journal.record("add_results", keys, "done")
    confirmed = {}
    for item in client.list_run_results(run_id):
        point = _point(item)
        if point in planned:
            if point in confirmed:
                raise ReconciliationRequired(f"Duplicate results for Test Point {point} after posting")
            confirmed[point] = int(item["id"])
    absent = sorted(set(planned) - set(confirmed))
    if absent:
        raise ReconciliationRequired(f"Read-back did not confirm Test Points {absent}")
    journal.data["confirmed_points"] = {str(p): r for p, r in sorted(confirmed.items())}
    journal.save()

    # 3. Attachments: bound to the read-back result id of their own Test Point, deduplicated by digest.
    uploaded = 0
    for point, row in planned.items():
        result_id = confirmed[point]
        artifacts = row.get("artifacts") or []
        if not artifacts:
            continue
        present = " ".join(str(a.get("comment") or "") for a in client.list_result_attachments(run_id, result_id))
        for artifact in artifacts:
            path = safe_file(evidence_root, Path(artifact["path"]))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != artifact.get("sha256"):
                raise ValueError("Attachment digest changed after approval")
            key = f"{point}:{digest}"
            if f"sha256:{digest}" in present:
                journal.data["attachments"][key] = "adopted"
                continue
            journal.record("attach", key, "intent")
            client.attach_result_file(run_id, result_id, path,
                                      comment=f"FTE {artifact.get('kind', 'evidence')} sha256:{digest} {token}")
            journal.record("attach", key, "done")
            journal.data["attachments"][key] = "uploaded"
            uploaded += 1
    journal.save()

    # 4. Completion, only when read-back shows the run still open.
    if plan.get("complete_run", True):
        state = str(client.get_run(run_id).get("state") or "")
        if state != "Completed":
            journal.record("complete_run", str(run_id), "intent")
            client.complete_run(run_id)
            journal.record("complete_run", str(run_id), "done")
        journal.data["completed"] = True
        journal.save()
    return {"run_id": run_id, "run_token": token, "plan_sha256": plan_sha256,
            "confirmed_points": sorted(confirmed), "posted_results": len(missing),
            "uploaded_attachments": uploaded, "completed": journal.data["completed"],
            "resumptions": journal.data["resumptions"]}
