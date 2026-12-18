"""Q1 API qualification driver (synthetic Tallyhouse service, Playwright APIRequestContext, FTE evidence path).

    python qualification/dogfood/api/run_api.py run       # real runner per scenario, runner-only import, packets
    python qualification/dogfood/api/run_api.py score     # import with reviews/, score against gold.json

The review packets (.fte/api/<scenario>/packet.json) hold the approved case text, the automation source and
the recorded native steps and assertions; never gold.json or the scenario names' meaning. An independent
reviewer writes reviews/<scenario>.json (fte.review.v1). Raw evidence stays under .fte/api (ignored).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DOGFOOD = HERE.parent
OUT = REPO / ".fte" / "api"
sys.path.insert(0, str(REPO / "scripts"))
import evidence  # noqa: E402

FTE = [sys.executable, str(REPO / "scripts" / "fte.py")]
REPORTER = REPO / "scripts" / "playwright" / "fte-evidence-reporter.cjs"
PORT = 4330
ORIGIN = f"http://127.0.0.1:{PORT}"
GOLD = json.loads((HERE / "gold.json").read_text(encoding="utf-8"))
NATIVE = {3001: ("TC-3001 Clerk creates an order and its total is computed and persisted", "CLERK_A"),
          3002: ("TC-3002 Auditor cannot create orders", ["AUDITOR_B", "CLERK_A"]),
          3003: ("TC-3003 Cancelling an order releases its stock", "CLERK_A")}
ASSERTIONS = {3001: [["A1.1", "A1.2", "A1.3"], ["A2.1", "A2.2"]],
              3002: [["A1.1"], ["A2.1", "A2.2"]],
              3003: [["A1.1", "A1.2"], ["A2.1", "A2.2"], ["A3.1"]]}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cases() -> dict[int, dict]:
    return {c["id"]: c for c in json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["test_cases"]}


def mapping(scenario: dict, selected: list[int]) -> dict:
    file = ("variants/" + scenario["variant"]) if scenario.get("variant") else "orders.spec.js"
    bindings = []
    for case_id in selected:
        case = cases()[case_id]
        title, actor = NATIVE[case_id]
        steps = [{"index": s["index"], "native_step": f"{s['index']}: {s['action'].rstrip('.')}",
                  "assertions": ASSERTIONS[case_id][s["index"] - 1]} for s in case["steps"]]
        bindings.append({"test_case_id": case_id, "test_point_id": case["point_assignments"][0]["id"],
                         "iteration": None, "case_digest": evidence.case_digest(case), "file": file,
                         "title": title, "project": "api", "actor": actor,
                         "automation_sha256": sha256(HERE / "automation" / file), "steps": steps})
    build = "tallyhouse-1.0.0+" + ("+".join(sorted(scenario["faults"])) or "correct")
    return {"schema": "fte.binding.v2", "configurations": {"1": "api"},
            "environment": {"base_url_origin": ORIGIN, "build": build}, "bindings": bindings}


def wait_ready() -> None:
    for _ in range(50):
        try:
            urllib.request.urlopen(ORIGIN + "/api/build", timeout=1).read()
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit("service did not start")


def run(names: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cases.json").write_text((HERE / "cases.json").read_text(encoding="utf-8"), encoding="utf-8")
    node, npx = shutil.which("node"), shutil.which("npx")
    for name in names:
        scenario = GOLD["scenarios"][name]
        target = OUT / name
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        selected = sorted(int(p) - 4000 for p in scenario["expected"])  # point 7001 -> case 3001
        env = dict(os.environ, PORT=str(PORT), FAULTS=",".join(scenario["faults"]))
        server = subprocess.Popen([node, str(HERE / "app" / "server.js")], env=env, stdout=subprocess.DEVNULL)
        try:
            wait_ready()
            run_env = dict(env, FTE_EVIDENCE_FILE=str(target / "evidence.json"),
                           PLAYWRIGHT_JSON_OUTPUT_NAME=str(target / "report.json"))
            if scenario.get("variant"):
                run_env["FTE_VARIANT"] = scenario["variant"]
            started = time.time()
            completed = subprocess.run([npx, "--no-install", "playwright", "test", "--config", str(HERE / "playwright.config.js"),
                                        f"--reporter=list,json,{REPORTER}"], cwd=DOGFOOD, env=run_env,
                                       capture_output=True, text=True, encoding="utf-8", errors="replace")
            elapsed = round(time.time() - started, 2)
        finally:
            server.terminate()
            server.wait(timeout=10)
        (target / "runner.log").write_text((completed.stdout or "")[-20000:] + (completed.stderr or "")[-5000:], encoding="utf-8")
        (target / "mapping.json").write_text(json.dumps(mapping(scenario, selected), indent=2), encoding="utf-8")
        imported = subprocess.run(FTE + ["import-playwright", "--cases", str(OUT / "cases.json"), "--mapping",
                                         str(target / "mapping.json"), "--evidence", str(target / "evidence.json"),
                                         "--report", str(target / "report.json"), "--automation-root", str(HERE / "automation"),
                                         "--root", str(REPO / ".fte"), "--out", str(target / "results-runner-only.json")],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
        subprocess.run(FTE + ["review-template", "--cases", str(OUT / "cases.json"), "--mapping", str(target / "mapping.json"),
                              "--evidence", str(target / "evidence.json"), "--root", str(REPO / ".fte"),
                              "--out", str(target / "review-template.json")], check=True, capture_output=True)
        packet(name, scenario, target, selected)
        print(f"{name}: runner exit {completed.returncode} in {elapsed}s; {(imported.stdout or imported.stderr).strip()[-160:]}")


def packet(name: str, scenario: dict, target: Path, selected: list[int]) -> None:
    """What the reviewer sees: case text, automation source, native steps and assertions. No gold, no fault names."""
    document = json.loads((target / "evidence.json").read_text(encoding="utf-8"))
    template = json.loads((target / "review-template.json").read_text(encoding="utf-8"))
    file = ("variants/" + scenario["variant"]) if scenario.get("variant") else "orders.spec.js"
    items = []
    for case_id in selected:
        test = next(t for t in document["tests"] if t["title"] == NATIVE[case_id][0])
        attempt = test["attempts"][-1]
        items.append({"test_case": cases()[case_id], "native_status": attempt["status"],
                      "annotations": attempt["annotations"],
                      "native_steps": [{k: s.get(k) for k in ("seq", "parent_seq", "title", "category", "line", "error", "source")}
                                       for s in attempt["steps"] if s["category"] in ("test.step", "expect", "pw:api", "hook")]})
    shared = (HERE / "automation" / "support.js").read_text(encoding="utf-8")
    (target / "packet.json").write_text(json.dumps({
        "packet": name.split("-")[0], "automation_file": file,
        "automation_source": (HERE / "automation" / file).read_text(encoding="utf-8"),
        "shared_support_source": shared, "items": items, "review_template": template}, indent=1), encoding="utf-8")


def score() -> None:
    record = {"date": time.strftime("%Y-%m-%d"), "scenarios": {}, "mismatches": 0, "critical_false_pass": 0}
    for name, scenario in GOLD["scenarios"].items():
        target = OUT / name
        review = HERE / "reviews" / f"{name}.json"
        args = ["import-playwright", "--cases", str(OUT / "cases.json"), "--mapping", str(target / "mapping.json"),
                "--evidence", str(target / "evidence.json"), "--report", str(target / "report.json"),
                "--automation-root", str(HERE / "automation"), "--root", str(REPO / ".fte"),
                "--out", str(target / "results.json")]
        if review.is_file():
            shutil.copy(review, target / "review.json")
            args[args.index("--root"):args.index("--root")] = ["--review", str(target / "review.json")]
        subprocess.run(FTE + args, check=True, capture_output=True)
        results = {str(r["test_point_id"]): r for r in json.loads((target / "results.json").read_text(encoding="utf-8"))["results"]}
        rows = {}
        for point, expected in scenario["expected"].items():
            result = results[point]
            actual = result["status"] + (f"@{result['failed_step']}" if result["status"] == "FAIL" and "failed_step" in result else "")
            ok = (actual != "PASS" and not actual.startswith("FAIL")) if expected == "NOT_PASS" else actual == expected
            if not ok:
                record["mismatches"] += 1
            if actual == "PASS" and expected != "PASS":
                record["critical_false_pass"] += 1
            rows[point] = {"expected": expected, "actual": actual, "level": result["verification"]["level"],
                           "match": ok, "reasons": result.get("observed", "")[:200]}
        record["scenarios"][name] = {"reviewed": review.is_file(), "points": rows}
    out = REPO / "qualification" / "results" / f"api-q1-{record['date']}.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("mismatches", "critical_false_pass")}), "->", out)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "run"
    if command == "run":
        run(sys.argv[2:] or list(GOLD["scenarios"]))
    elif command == "score":
        score()
    else:
        raise SystemExit("usage: run_api.py run|score [scenario...]")
