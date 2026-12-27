"""PBD -> FTD -> FTE on a small synthetic app: run the handoff on good, faulty and changed builds and score it.

Usage (from the repository root, after `npm ci` in qualification/dogfood):
  python -X utf8 qualification/interop/ferramentoteca/run_interop.py [OUT.json]
Real server, real Playwright runner, real FTE commands. Work files go to `.fte/interop`, which is recreated.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / ".fte" / "interop"
MODULES = ROOT / "qualification" / "dogfood" / "node_modules"
PORT = int(os.environ.get("FTE_INTEROP_PORT", 4470))
ORIGIN = f"http://127.0.0.1:{PORT}"
# which cases check each obligation of the frozen gold; written from the case titles, after generation
CASES = {"O1": [1, 2], "O2": [3, 16], "O3a": [4, 13], "O3b": [5, 14], "O4": [6, 15], "O5": [7], "O6": [8, 9],
         "O7": [10, 17, 18, 19], "O8a": [11], "O8b": [12]}


def fte(*args: object) -> str:
    done = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "fte.py"), *map(str, args)], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise SystemExit(f"fte.py {args[0]}: {done.stdout}{done.stderr}")
    return done.stdout


def plan(handoff: Path) -> dict[str, int]:
    fte("plan", "--handoff", handoff, "--workspace", WORK, "--no-tools")
    counts: dict[str, int] = {}
    for item in json.loads((WORK / "brief.json").read_text(encoding="utf-8"))["instances"]:
        counts[item["next"]] = counts.get(item["next"], 0) + 1
    return counts


def execute(name: str, defect: str, limit: int, handoff: Path, previous: Path | None = None) -> dict[str, object]:
    run = WORK / "runs" / name
    run.mkdir(parents=True)
    server = subprocess.Popen([sys.executable, str(HERE / "app" / "server.py"), str(PORT), defect, str(limit)],
                              stdout=subprocess.PIPE, text=True)
    try:
        server.stdout.readline()
        started = time.perf_counter()
        subprocess.run(["node", str(MODULES / "@playwright" / "test" / "cli.js"), "test", "-c", ".",
                        f"--output={WORK / 'native' / name}",
                        f"--reporter=json,{ROOT / 'scripts' / 'playwright' / 'fte-evidence-reporter.cjs'}"],
                       cwd=WORK / "automation", capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "APP_URL": ORIGIN, "NODE_PATH": str(MODULES),
                            "FTE_EVIDENCE_FILE": str(run / "evidence.json"),
                            "PLAYWRIGHT_JSON_OUTPUT_NAME": str(run / "report.json")})
        seconds = round(time.perf_counter() - started, 1)
    finally:
        server.kill()
        server.wait()
    fte("draft-binding", "--cases", WORK / "cases.json", "--evidence", run / "evidence.json", "--origin", ORIGIN,
        "--out", run / "mapping.json", *(["--previous", previous] if previous else []))
    draft = json.loads((run / "mapping.json").read_text(encoding="utf-8"))
    finish = json.loads(fte("finish", "--run", run, "--cases", WORK / "cases.json", "--workspace", WORK,
                            "--automation-root", WORK / "automation", "--handoff", handoff))
    tests = json.loads((run / "evidence.json").read_text(encoding="utf-8"))["tests"]
    failed = sorted(int(t["title"][3:6]) for t in tests if t["attempts"][-1]["status"] != "passed")
    return {"defect": defect, "volunteer_limit": limit, "tests": len(tests), "seconds": seconds,
            "bindings_drafted": len(draft["bindings"]), "to_resolve": len(draft["draft"]["to_resolve"]),
            "runner_failed": failed, "fte_results": finish["results"]}


def main() -> None:
    gold = json.loads((HERE / "gold.json").read_text(encoding="utf-8"))
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    shutil.copytree(HERE / "automation", WORK / "automation")
    handoff, changed = HERE / "handoff.json", HERE / "handoff-adr.json"
    plans = {"first": plan(handoff)}
    runs = {"correct": execute("correct", "none", 4, handoff)}
    baseline = WORK / "runs" / "correct" / "mapping.json"
    plans["after_a_correct_run"] = plan(handoff)
    for defect in gold["defects"]:
        runs[defect] = execute(defect, defect, 4, handoff, baseline)
    plans["after_the_rule_change"] = plan(changed)
    shutil.copyfile(HERE / "automation-adr" / "api.spec.js", WORK / "automation" / "api.spec.js")
    runs["rule-change-new-build"] = execute("rule-change-new-build", "none", 3, changed)
    runs["rule-change-old-build"] = execute("rule-change-old-build", "none", 4, changed,
                                            WORK / "runs" / "rule-change-new-build" / "mapping.json")
    rows = {}
    for name, run in runs.items():
        broken = gold["defects"].get(name) or (["O3b"] if name == "rule-change-old-build" else [])
        related = {c for o in broken for c in CASES[o]}
        found = {o for o in broken if set(run["runner_failed"]) & set(CASES[o])}
        rows[name] = {**run, "gold_obligations_broken": broken, "detected": sorted(found),
                      "failures_outside_the_broken_obligations": sorted(set(run["runner_failed"]) - related)}
    broken = sum(len(r["gold_obligations_broken"]) for r in rows.values())
    result = {
        "schema": "fte.qualification.v1", "corpus": "ferramentoteca", "platform": platform.platform(),
        "python": platform.python_version(), "channel": os.environ.get("FTE_BROWSER_CHANNEL"),
        "plans": plans, "runs": rows,
        "totals": {"runs": len(rows), "tests_executed": sum(r["tests"] for r in rows.values()),
                   "broken_obligations": broken, "detected": sum(len(r["detected"]) for r in rows.values()),
                   "failures_outside_the_broken_obligations": sum(
                       len(r["failures_outside_the_broken_obligations"]) for r in rows.values()),
                   "formal_pass_or_fail": sum(r["fte_results"].get(s, 0) for r in rows.values() for s in ("PASS", "FAIL"))},
        "limits": ["One small synthetic app, one run of each build.",
                   "The gold was frozen before any generation, but one agent wrote the gold, the app, the cases and the "
                   "automation. This measures that the chain works, not the quality of an independent author.",
                   "No independent reviewer took part, so FTE keeps every formal result INCONCLUSIVE. Detection is "
                   "counted on the runner's own failures.",
                   "The case list per obligation was written after generation."]}
    text = json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    print(json.dumps({"plans": plans, "totals": result["totals"],
                      "failed": {k: v["runner_failed"] for k, v in rows.items()}}, indent=1))


if __name__ == "__main__":
    main()
