"""Recovery after an uncertain effect (lost response), real runs through the FTE journal.

Shared-environment model: the service cannot be reset between attempts (FTE_NO_RESET=1); the fixture is reset
once before attempt 1. Fault `lost-response-once`: the first order creation is committed, then the connection
drops before the response. Case TC-101 (local case 1 from `fte.py handoff-cases`), which expects stock 7 after
ordering 3 of 10.

Two arms on separate service instances, same fault:
- naive:   retry at once, as a runner retry or an agent rerun would;
- journal: record the uncertain effect; the journal refuses the retry; the agent (here a scripted stand-in, stated
           as such in the record) reads the system of record, compensates the orphan order, records a typed
           reconcile finding, then retries.

    python qualification/dogfood/api/run_qftd.py run B0-correct     # produces .fte/qftd/cases.json
    python qualification/dogfood/api/run_recovery.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_api as base  # noqa: E402
import run_qftd as qftd  # noqa: E402

OUT = base.REPO / ".fte" / "recovery"
CLERK = {"Authorization": "Bearer synthetic-clerk-token", "Content-Type": "application/json"}
INSTANCE = "1:1:-"


def call(method: str, path: str, body=None, headers=None):
    request = urllib.request.Request(base.ORIGIN + path, method=method, headers=headers or {},
                                     data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(request, timeout=5) as response:
        raw = response.read()
        return json.loads(raw) if raw else None


def run_case(target: Path, label: str) -> dict:
    target.mkdir(parents=True, exist_ok=True)
    evidence = target / f"{label}.evidence.json"
    done = subprocess.run([shutil.which("npx"), "--no-install", "playwright", "test", "--config",
                           str(HERE / "playwright.config.js"), "--grep", "TC-101", "--retries", "0",
                           f"--reporter=list,json,{base.REPORTER}"], cwd=base.DOGFOOD,
                          env=dict(os.environ, PORT=str(base.PORT), FTE_SPEC="handoff.spec.js", FTE_NO_RESET="1",
                                   FTE_EVIDENCE_FILE=str(evidence),
                                   PLAYWRIGHT_JSON_OUTPUT_NAME=str(target / f"{label}.report.json")),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    attempt = json.loads(evidence.read_text(encoding="utf-8"))["tests"][0]["attempts"][-1]
    errors = [s.get("error") for s in attempt["steps"] if s.get("error")]
    return {"runner_exit": done.returncode, "native_status": attempt["status"],
            "first_error": json.dumps(errors[0])[:200] if errors else None, "evidence": evidence}


def stock() -> int:
    return call("GET", "/api/items/ITEM-X", headers=CLERK)["stock"]


def serve():
    env = dict(os.environ, PORT=str(base.PORT), FAULTS="lost-response-once")
    server = subprocess.Popen([shutil.which("node"), str(HERE / "app" / "server.js")], env=env,
                              stdout=subprocess.DEVNULL)
    base.wait_ready()
    call("POST", "/api/test/reset")
    return server


def journal(*args, check=True):
    done = qftd.fte("journal", "--journal", str(OUT / "journal.jsonl"), "--root", str(OUT), *args, check=False)
    if check and done.returncode:
        raise RuntimeError(done.stderr)
    return done


def naive() -> dict:
    server = serve()
    try:
        first = run_case(OUT / "naive", "attempt1")
        second = run_case(OUT / "naive", "attempt2")
        return {"attempt1": {k: v for k, v in first.items() if k != "evidence"},
                "attempt2": {k: v for k, v in second.items() if k != "evidence"},
                "orders_left": len(call("GET", "/api/orders", headers=CLERK)), "stock_left": stock()}
    finally:
        server.terminate()
        server.wait(timeout=10)


def with_journal() -> dict:
    steps = []
    server = serve()
    try:
        journal("init", "--cases", str(base.REPO / ".fte" / "qftd" / "cases.json"), "--select", "1:1")
        journal("record", "--instance", INSTANCE, "--event", "attempt-start")
        first = run_case(OUT / "journal", "attempt1")
        # the agent saw the create call fail with no response: the effect is uncertain, not absent
        journal("record", "--instance", INSTANCE, "--event", "external-effect", "--data",
                "description=POST /api/orders sent for 3 x ITEM-X; connection dropped before any response",
                "certainty=UNCERTAIN")
        journal("record", "--instance", INSTANCE, "--event", "evidence", "--data", f"path={first['evidence']}")
        journal("record", "--instance", INSTANCE, "--event", "attempt-end", "--data", "outcome=ERROR")
        steps.append({"attempt1": {k: v for k, v in first.items() if k != "evidence"}})
        status = json.loads(journal("status").stdout)["instances"][INSTANCE]["next_action"]
        refused = journal("record", "--instance", INSTANCE, "--event", "attempt-start", check=False)
        steps.append({"after_attempt1": status, "retry_refused": refused.returncode != 0,
                      "refusal": (refused.stderr.strip().splitlines() or [""])[-1][:200]})
        # reconciliation by the agent (scripted stand-in): read the system of record, compensate, read back
        orphans = [o for o in call("GET", "/api/orders", headers=CLERK)
                   if o["created_by"] == "clerk.a" and o["status"] == "OPEN"]
        for order in orphans:
            call("POST", f"/api/orders/{order['id']}/cancel", headers=CLERK)
        observed = (f"GET /api/orders: {len(orphans)} OPEN order(s) by clerk.a "
                    f"({', '.join(str(o['id']) + ' qty ' + str(o['quantity']) for o in orphans)}); cancelled; "
                    f"ITEM-X stock read back {stock()}")
        finding = "EFFECT_FOUND_COMPENSATED" if orphans and stock() == 10 else "UNDETERMINED"
        journal("record", "--instance", INSTANCE, "--event", "reconcile", "--data", f"finding={finding}",
                f"observed={observed}", "actor=scripted agent stand-in")
        status = json.loads(journal("status").stdout)["instances"][INSTANCE]["next_action"]
        steps.append({"reconcile": finding, "observed": observed, "after_reconcile": status})
        journal("record", "--instance", INSTANCE, "--event", "attempt-start")
        second = run_case(OUT / "journal", "attempt2")
        journal("record", "--instance", INSTANCE, "--event", "evidence", "--data", f"path={second['evidence']}")
        journal("record", "--instance", INSTANCE, "--event", "native-complete")
        steps.append({"attempt2": {k: v for k, v in second.items() if k != "evidence"}})
        final = json.loads(journal("status").stdout)["instances"][INSTANCE]
        steps.append({"final_next_action": final["next_action"], "attempts": final["attempts"],
                      "orders_left_open": sum(o["status"] == "OPEN" for o in call("GET", "/api/orders", headers=CLERK))})
        return {"steps": steps}
    finally:
        server.terminate()
        server.wait(timeout=10)


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    if not (base.REPO / ".fte" / "qftd" / "cases.json").is_file():
        raise SystemExit("run `run_qftd.py run B0-correct` first (it writes the local cases)")
    record = {"date": time.strftime("%Y-%m-%d"), "case": "TC-101 (local case 1, synthetic handoff)",
              "fault": "lost-response-once", "environment": "shared, no reset between attempts",
              "reconciler": "scripted agent stand-in (not an agentic session)",
              "naive": naive(), "journal": with_journal()}
    out = base.REPO / "qualification" / "results" / f"recovery-lost-response-{record['date']}.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
