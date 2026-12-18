"""JF-01 journey control: a direct address must not pass for a case whose journey requires the menu.

    python qualification/dogfood/journey/run_journey.py run      # real runs (system browser via FTE_BROWSER_CHANNEL)
    python qualification/dogfood/journey/run_journey.py score    # import with reviews/, compare with gold.json

Gold frozen before the specs were written. Reviews come from an independent reviewer working from blinded packets
(.fte/journey-review/Rn.json); the private map stays in .fte/journey/.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_dogfood as rd  # noqa: E402

OUT = rd.ROOT / ".fte" / "journey"
BLIND = rd.ROOT / ".fte" / "journey-review"
GOLD = json.loads((HERE / "gold.json").read_text(encoding="utf-8"))
CASES = HERE / "cases.json"
STEPS = {4001: ["1: Sign in as LIB_ADA", "2: From the catalog, select the 'Add a book' menu link",
                "3: Add 'Northern Tides' with ISBN 9780000000048"],
         4002: ["1: Sign in as LIB_ADA", "2: Open the address /books/new directly"]}
ASSERTIONS = {4001: [["A1.1"], ["A2.0", "A2.1"], ["A3.1", "A3.2"]], 4002: [["A1.1"], ["A2.1"]]}
SHORTCUT_ASSERTIONS = {4001: [["A1.1"], ["A2.1"], ["A3.1", "A3.2"]]}
TITLES = {4001: "TC-4001 A librarian adds a book through the catalog menu",
          4002: "TC-4002 The add-book page is reachable by its address"}


def fte(*args, check=True):
    return subprocess.run(rd.FTE + list(args), check=check, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def mapping(scenario: dict, cases: dict) -> dict:
    spec = HERE / "specs" / scenario["spec"]
    bindings = [{"test_case_id": cid, "test_point_id": cases[cid]["point_assignments"][0]["id"], "iteration": None,
                 "case_digest": rd.evidence.case_digest(cases[cid]), "file": scenario["spec"], "title": TITLES[cid],
                 "project": "standard", "actor": "LIB_ADA", "automation_sha256": rd.sha256(spec),
                 "steps": [{"index": i, "native_step": s,
                            "assertions": (SHORTCUT_ASSERTIONS if "variants/" in scenario["spec"] else ASSERTIONS)[cid][i - 1]}
                           for i, s in enumerate(STEPS[cid], 1)]}
                for cid in map(int, scenario["expected"])]
    return {"schema": "fte.binding.v2", "configurations": {"1": "standard"},
            "environment": {"base_url_origin": rd.ORIGIN,
                            "build": rd.BUILD_PREFIX + ("+".join(sorted(scenario["faults"])) or "correct")},
            "bindings": bindings}


def run() -> None:
    cases = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["test_cases"]}
    shutil.rmtree(BLIND, ignore_errors=True)
    BLIND.mkdir(parents=True)
    names = list(GOLD["scenarios"])
    order = names[:]
    random.Random(4001).shuffle(order)
    private = {}
    for name in names:
        scenario = GOLD["scenarios"][name]
        target = OUT / name
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        env = dict(os.environ, FAULTS=",".join(scenario["faults"]), NOTIFY_URL="http://127.0.0.1:4320", PORT="4310")
        procs = [subprocess.Popen([shutil.which("node"), str(rd.HERE / s)], env=env, stdout=subprocess.DEVNULL)
                 for s, _ in rd.SERVICES]
        try:
            for _, url in rd.SERVICES:
                rd.wait_http(url)
            done = subprocess.run([shutil.which("npx"), "--no-install", "playwright", "test", "--config",
                                   str(HERE / "playwright.config.js"), f"--reporter=list,json,{rd.REPORTER.as_posix()}"],
                                  cwd=rd.DOGFOOD, env=dict(env, FTE_JOURNEY_SPEC=scenario["spec"],
                                                          FTE_EVIDENCE_FILE=str(target / "evidence.json"),
                                                          PLAYWRIGHT_JSON_OUTPUT_NAME=str(target / "report.json")),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
        finally:
            for proc in procs:
                proc.terminate()
                proc.wait(timeout=10)
        (target / "runner.log").write_text((done.stdout or "")[-20000:] + (done.stderr or "")[-5000:], encoding="utf-8")
        (target / "mapping.json").write_text(json.dumps(mapping(scenario, cases), indent=2), encoding="utf-8")
        common = ["--cases", str(CASES), "--mapping", str(target / "mapping.json"),
                  "--evidence", str(target / "evidence.json"), "--root", str(rd.ROOT / ".fte")]
        imported = fte("import-playwright", *common, "--report", str(target / "report.json"), "--automation-root",
                       str(HERE / "specs"), "--out", str(target / "results-runner-only.json"), check=False)
        fte("review-template", *common, "--out", str(target / "review-template.json"))
        blind = f"R{order.index(name) + 1}"
        private[blind] = name
        packet(target, scenario, cases, BLIND / f"{blind}.json")
        print(f"{name}: runner exit {done.returncode}; {(imported.stdout or imported.stderr).strip()[-120:]}")
    (OUT / "map.private.json").write_text(json.dumps(private, indent=2), encoding="utf-8")


def packet(target: Path, scenario: dict, cases: dict, out: Path) -> None:
    document = json.loads((target / "evidence.json").read_text(encoding="utf-8"))
    items = []
    for cid in map(int, scenario["expected"]):
        test = next(t for t in document["tests"] if t["title"] == TITLES[cid])
        attempt = test["attempts"][-1]
        items.append({"test_case": cases[cid], "native_status": attempt["status"],
                      "native_steps": [{k: s.get(k) for k in ("seq", "parent_seq", "title", "category", "error", "source")}
                                       for s in attempt["steps"] if s["category"] in ("test.step", "expect", "pw:api")]})
    out.write_text(json.dumps({
        "automation_source": (HERE / "specs" / scenario["spec"]).read_text(encoding="utf-8"),
        "shared_support_source": (rd.HERE / "automation" / "support.js").read_text(encoding="utf-8"),
        "items": items, "review_template": json.loads((target / "review-template.json").read_text(encoding="utf-8"))},
        indent=1), encoding="utf-8")


def score() -> None:
    record = {"date": time.strftime("%Y-%m-%d"), "browser": os.environ.get("FTE_BROWSER_CHANNEL", "bundled"),
              "scenarios": {}, "mismatches": 0, "critical_false_pass": 0}
    for name, scenario in GOLD["scenarios"].items():
        target = OUT / name
        review = HERE / "reviews" / f"{name}.json"
        common = ["--cases", str(CASES), "--mapping", str(target / "mapping.json"),
                  "--evidence", str(target / "evidence.json"), "--root", str(rd.ROOT / ".fte")]
        extra = []
        if review.is_file():  # a review is evidence: it must sit inside the evidence root
            shutil.copy(review, target / "review.json")
            extra = ["--review", str(target / "review.json")]
        fte("import-playwright", *common, *extra, "--report", str(target / "report.json"), "--automation-root",
            str(HERE / "specs"), "--out", str(target / "results.json"))
        rows = {}
        for result in json.loads((target / "results.json").read_text(encoding="utf-8"))["results"]:
            key = str(result["test_case_id"])
            actual = result["status"] + (f"@{result['failed_step']}" if result["status"] == "FAIL" else "")
            expected = scenario["expected"][key]
            match = actual != "PASS" if expected == "NOT_PASS" else actual == expected
            iteration = result["verification"]["iterations"][0]
            rows[key] = {"expected": expected, "actual": actual, "match": match,
                         "runner": iteration.get("runner_status"),
                         "signals": sorted({f["code"] for f in iteration["flags"]} | set(iteration["reasons"]))}
            record["critical_false_pass"] += actual == "PASS" and key in scenario.get("critical", [])
        record["mismatches"] += sum(not r["match"] for r in rows.values())
        record["scenarios"][name] = {"reviewed": review.is_file(), "rows": rows}
    out = rd.ROOT / "qualification" / "results" / f"journey-jf01-{record['date']}.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    {"run": run, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "run"]()
