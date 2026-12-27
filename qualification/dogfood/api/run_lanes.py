"""Parallelism qualification: sequential vs unsafe shared-environment workers vs planned isolated lanes.

Real runs on the correct Tallyhouse build with the Q-FTD local cases (4 instances; every test resets the service
in beforeEach, so each instance owns its whole environment). Arms:

- sequential:  one service, one worker;
- unsafe:      one service, 4 workers, fully parallel (what a runner flag alone would do);
- lanes:       `fte.py lanes` with two isolated services; each lane is its own service + runner process.

Every arm is imported runner-only (no review: the question is interference and wall time, not functional
verdicts). Requires `run_qftd.py run B0-correct` first (local cases).

    python qualification/dogfood/api/run_lanes.py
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

LATENCY = int(sys.argv[1]) if len(sys.argv) > 1 else 0  # ms per response; 0 = the plain local service
OUT = base.REPO / ".fte" / ("lanes" if not LATENCY else f"lanes-latency-{LATENCY}")
CASES = base.REPO / ".fte" / "qftd" / "cases.json"
TITLE = {"1:1:-": "TC-101 ", "3:3:-": "TC-103 ", "2:2:-|Cancel channel: Single cancel": r"TC-102 .*\[Single cancel\]",
         "2:2:-|Cancel channel: Bulk cancel": r"TC-102 .*\[Bulk cancel\]"}


def serve(port: int):
    proc = subprocess.Popen([shutil.which("node"), str(HERE / "app" / "server.js")],
                            env=dict(os.environ, PORT=str(port), FAULTS="", LATENCY_MS=str(LATENCY)), stdout=subprocess.DEVNULL)
    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/build", timeout=1).read()
            return proc
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("service did not start")


def runner(target: Path, port: int, extra: list[str]):
    target.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen([shutil.which("npx"), "--no-install", "playwright", "test", "--config",
                             str(HERE / "playwright.config.js"), f"--reporter=json,{base.REPORTER}", *extra],
                            cwd=base.DOGFOOD, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=dict(os.environ, FTE_SPEC="handoff.spec.js", BASE_URL=f"http://127.0.0.1:{port}",
                                     FTE_EVIDENCE_FILE=str(target / "evidence.json"),
                                     PLAYWRIGHT_JSON_OUTPUT_NAME=str(target / "report.json")))


def import_runner_only(target: Path, port: int, keys: list[str] | None = None) -> list[dict]:
    cases = json.loads(CASES.read_text(encoding="utf-8"))["test_cases"]
    mapping = qftd.mapping(cases, [])
    mapping["environment"]["base_url_origin"] = f"http://127.0.0.1:{port}"
    if keys is not None:
        wanted = set(keys)
        mapping["bindings"] = [b for b in mapping["bindings"]
                               if qftd.base.evidence.native_evidence.instance_key({
                                   "test_case_id": b["test_case_id"], "test_point_id": b["test_point_id"],
                                   "iteration": None, "variant_row": b.get("variant_row")}) is not None
                               and _key(b) in wanted]
    (target / "mapping.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    qftd.fte("import-playwright", "--cases", str(CASES), "--mapping", str(target / "mapping.json"),
             "--evidence", str(target / "evidence.json"), "--root", str(base.REPO / ".fte"),
             "--report", str(target / "report.json"), "--automation-root", str(HERE / "automation"),
             "--out", str(target / "results.json"))
    rows = json.loads((target / "results.json").read_text(encoding="utf-8"))["results"]
    return [{"instance": _key(r), "runner": r["verification"]["iterations"][0].get("runner_status"),
             "earliest_failure": (r["verification"]["iterations"][0].get("earliest_failure") or {}).get("message",
                                                                                                       "")[:120] or None}
            for r in rows]


def _key(row: dict) -> str:
    import lanes  # noqa: PLC0415
    return lanes.instance_key(row["test_case_id"], row["test_point_id"], row.get("iteration"), row.get("variant_row"))


def arm_single(name: str, extra: list[str]) -> dict:
    target = OUT / name
    shutil.rmtree(target, ignore_errors=True)
    started = time.time()
    server = serve(4340)
    try:
        runner(target, 4340, extra).wait()
    finally:
        server.terminate()
        server.wait(timeout=10)
    wall = round(time.time() - started, 2)
    return {"wall_seconds": wall, "instances": import_runner_only(target, 4340)}


def arm_lanes(plan: dict) -> dict:
    started = time.time()
    procs, servers = [], []
    for n, lane in enumerate(plan["lanes"]):
        port = 4341 + n
        servers.append(serve(port))
        grep = "|".join(f"({TITLE[k]})" for k in lane["instances"])
        target = OUT / f"lane-{n}"
        shutil.rmtree(target, ignore_errors=True)
        procs.append((runner(target, port, ["--grep", grep]), target, port, lane["instances"]))
    for proc, *_ in procs:
        proc.wait()
    for server in servers:
        server.terminate()
        server.wait(timeout=10)
    wall = round(time.time() - started, 2)
    rows = []
    for _, target, port, keys in procs:
        rows += import_runner_only(target, port, keys)
    return {"wall_seconds": wall, "lanes": [l["instances"] for l in plan["lanes"]], "instances": rows}


def main() -> None:
    if not CASES.is_file():
        raise SystemExit("run `run_qftd.py run B0-correct` first")
    OUT.mkdir(parents=True, exist_ok=True)
    record = {"date": time.strftime("%Y-%m-%d"), "build": "correct", "cases": "Q-FTD local cases (4 instances)",
              "latency_ms_per_response": LATENCY,
              "rounds": [], "note": "runner-only imports; interference and wall time, not functional verdicts"}
    warm = arm_single("warm-up", ["--workers", "1"])  # npx/node caches; not counted
    record["warm_up_wall_seconds"] = warm["wall_seconds"]
    durations = {}
    for row in json.loads((OUT / "warm-up" / "results.json").read_text(encoding="utf-8"))["results"]:
        durations[_key(row)] = row["verification"]["iterations"][0]["duration_ms"] / 1000
    single_lane_resources = {"schema": "fte.resources.v1", "environments": [{"id": "t", "isolated": True}],
                             "instances": {k: {"resets_environment": True, "uses": [], "estimated_seconds": v}
                                           for k, v in durations.items()}}
    for n in range(3):
        rnd = {}
        order = ["sequential", "unsafe", "lanes"] if n % 2 == 0 else ["lanes", "unsafe", "sequential"]
        for arm in order:
            if arm == "sequential":
                rnd[arm] = arm_single("sequential", ["--workers", "1"])
            elif arm == "unsafe":
                rnd[arm] = arm_single("unsafe", ["--workers", "4", "--fully-parallel"])
            else:
                two = dict(single_lane_resources, environments=[{"id": f"t{m}", "isolated": True} for m in range(2)],
                           min_saving_ratio=0)
                (OUT / "resources-two.json").write_text(json.dumps(two, indent=2), encoding="utf-8")
                qftd.fte("lanes", "--cases", str(CASES), "--resources", str(OUT / "resources-two.json"), "--out",
                         str(OUT / "plan-two.json"))
                rnd[arm] = arm_lanes(json.loads((OUT / "plan-two.json").read_text(encoding="utf-8")))
        record["rounds"].append({k: {"wall_seconds": v["wall_seconds"],
                                     "runner_failed": sorted(i["instance"] for i in v["instances"] if i["runner"] != "passed"),
                                     **({"lanes": v["lanes"]} if "lanes" in v else {})} for k, v in rnd.items()})
        record.setdefault("unsafe_failures_example", rnd["unsafe"]["instances"])
    walls = {arm: sorted(r[arm]["wall_seconds"] for r in record["rounds"]) for arm in ("sequential", "unsafe", "lanes")}
    record["median_wall_seconds"] = {arm: v[1] for arm, v in walls.items()}
    # the planner, fed with what was measured: per-instance durations and the start-up of one environment
    startup = max(0.0, record["median_wall_seconds"]["sequential"] - sum(durations.values()))
    measured = dict(single_lane_resources,
                    environments=[{"id": f"t{m}", "isolated": True, "startup_seconds": round(startup, 2)} for m in range(2)])
    (OUT / "resources-measured.json").write_text(json.dumps(measured, indent=2), encoding="utf-8")
    qftd.fte("lanes", "--cases", str(CASES), "--resources", str(OUT / "resources-measured.json"), "--out",
             str(OUT / "plan-measured.json"))
    plan = json.loads((OUT / "plan-measured.json").read_text(encoding="utf-8"))
    record["planner_on_measurements"] = {"recommendation": plan["recommendation"], "why": plan["why"],
                                         "estimate": plan["estimate"]}
    calibrate(record, measured)
    out = base.REPO / "qualification" / "results" / (f"lanes-{record['date']}.json" if not LATENCY else f"lanes-latency{LATENCY}-{record['date']}.json")
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("warm_up_wall_seconds", "rounds", "median_wall_seconds",
                                             "planner_on_measurements")}, indent=1))


def calibrate(record: dict, measured: dict) -> None:
    """Feed the measured parallel run back: the overhead per extra lane is what the lanes cost beyond the estimate."""
    estimate = record["planner_on_measurements"]["estimate"]["parallel_seconds"]
    overhead = round(max(0.0, record["median_wall_seconds"]["lanes"] - estimate), 2)
    calibrated = dict(measured, lane_overhead_seconds=overhead)
    (OUT / "resources-calibrated.json").write_text(json.dumps(calibrated, indent=2), encoding="utf-8")
    qftd.fte("lanes", "--cases", str(CASES), "--resources", str(OUT / "resources-calibrated.json"), "--out",
             str(OUT / "plan-calibrated.json"))
    plan = json.loads((OUT / "plan-calibrated.json").read_text(encoding="utf-8"))
    record["planner_calibrated"] = {"lane_overhead_seconds": overhead, "recommendation": plan["recommendation"],
                                    "why": plan["why"], "estimate": plan["estimate"]}


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "calibrate":  # re-plan from an existing record without re-running
        path = base.REPO / "qualification" / "results" / sys.argv[3]
        existing = json.loads(path.read_text(encoding="utf-8"))
        calibrate(existing, json.loads((OUT / "resources-measured.json").read_text(encoding="utf-8")))
        path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
        print(existing["planner_calibrated"])
    else:
        main()
