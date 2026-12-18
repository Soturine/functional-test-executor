"""Q-FTD dogfood: consolidated checks, continue_after_failure and declared variant rows, end to end without Azure.

    python qualification/dogfood/api/build_handoff.py
    python qualification/dogfood/api/run_qftd.py run     # handoff-cases, real runner per scenario, packets
    python qualification/dogfood/api/run_qftd.py score   # import with reviews-ftd/, per-check verdicts, gold-ftd.json

The handoff is synthetic (contract-conformant, not FTD output); see build_handoff.py.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_api as base  # noqa: E402

OUT = base.REPO / ".fte" / "qftd"
GOLD = json.loads((HERE / "gold-ftd.json").read_text(encoding="utf-8"))
HANDOFF = HERE / "handoff.json"
TITLES = {"canonical:TC-101": "TC-101 Order creation persists its total and reserves stock",
          "canonical:TC-103": "TC-103 Order creation persists its total and reserves stock, stopping at the first failed check"}
ASSERTIONS = [["A1.1", "A1.2"], ["A2.1"], ["A3.1"]]
ASSERTIONS_102 = [["A1.1", "A1.2"], ["A2.1", "A2.2"], ["A3.1"]]


def fte(*args, check=True):
    return subprocess.run(base.FTE + list(args), check=check, capture_output=True, text=True, encoding="utf-8", errors="replace")


def mapping(cases: list[dict], faults: list[str]) -> dict:
    bindings = []
    for case in cases:
        key = case["ftd"]["ftd_key"]
        rows = case.get("variant_rows") or [None]
        for row in rows:
            title = TITLES.get(key) or f"TC-102 Cancelling an order releases its stock [{row['values'][0]}]"
            ids = ASSERTIONS_102 if key == "canonical:TC-102" else ASSERTIONS
            native = {1: "1: As CLERK_A, create an order for {} units of ITEM_X".format(2 if key == "canonical:TC-102" else 3),
                      2: "2: Cancel the order through the channel of the variant row" if key == "canonical:TC-102"
                      else "2: Read the created order back by its id", 3: "3: Read ITEM_X"}
            bindings.append({"test_case_id": case["id"], "test_point_id": case["point_assignments"][0]["id"],
                             "iteration": None, "case_digest": base.evidence.case_digest(case), "file": "handoff.spec.js",
                             "title": title, "project": "api", "actor": "CLERK_A",
                             **({"variant_row": row} if row else {}),
                             "automation_sha256": base.sha256(HERE / "automation" / "handoff.spec.js"),
                             "steps": [{"index": s["index"], "native_step": native[s["index"]],
                                        "assertions": ids[s["index"] - 1]} for s in case["steps"]]})
    return {"schema": "fte.binding.v2", "configurations": {"0": "api"},
            "environment": {"base_url_origin": base.ORIGIN, "build": "tallyhouse-1.0.0+" + ("+".join(sorted(faults)) or "correct")},
            "bindings": bindings}


def run(names):
    OUT.mkdir(parents=True, exist_ok=True)
    fte("handoff-cases", "--handoff", str(HANDOFF), "--out", str(OUT / "cases.json"))
    cases = json.loads((OUT / "cases.json").read_text(encoding="utf-8"))["test_cases"]
    node, npx = shutil.which("node"), shutil.which("npx")
    for name in names:
        scenario = GOLD["scenarios"][name]
        target = OUT / name
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        env = dict(os.environ, PORT=str(base.PORT), FAULTS=",".join(scenario["faults"]))
        server = subprocess.Popen([node, str(HERE / "app" / "server.js")], env=env, stdout=subprocess.DEVNULL)
        try:
            base.wait_ready()
            started = time.time()
            done = subprocess.run([npx, "--no-install", "playwright", "test", "--config", str(HERE / "playwright.config.js"),
                                   f"--reporter=list,json,{base.REPORTER}"], cwd=base.DOGFOOD,
                                  env=dict(env, FTE_SPEC="handoff.spec.js", FTE_EVIDENCE_FILE=str(target / "evidence.json"),
                                           PLAYWRIGHT_JSON_OUTPUT_NAME=str(target / "report.json")),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            elapsed = round(time.time() - started, 2)
        finally:
            server.terminate()
            server.wait(timeout=10)
        (target / "runner.log").write_text((done.stdout or "")[-20000:] + (done.stderr or "")[-5000:], encoding="utf-8")
        (target / "mapping.json").write_text(json.dumps(mapping(cases, scenario["faults"]), indent=2), encoding="utf-8")
        common = ["--cases", str(OUT / "cases.json"), "--mapping", str(target / "mapping.json"),
                  "--evidence", str(target / "evidence.json"), "--root", str(base.REPO / ".fte")]
        imported = fte("import-playwright", *common, "--report", str(target / "report.json"),
                       "--automation-root", str(HERE / "automation"), "--out", str(target / "results-runner-only.json"), check=False)
        fte("review-template", *common, "--out", str(target / "review-template.json"))
        packet(target, cases)
        print(f"{name}: runner exit {done.returncode} in {elapsed}s; {(imported.stdout or imported.stderr).strip()[-140:]}")


def packet(target: Path, cases: list[dict]) -> None:
    document = json.loads((target / "evidence.json").read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in cases}
    items = []
    for binding in json.loads((target / "mapping.json").read_text(encoding="utf-8"))["bindings"]:
        test = next(t for t in document["tests"] if t["title"] == binding["title"])
        attempt = test["attempts"][-1]
        case = by_id[binding["test_case_id"]]
        items.append({"test_case": {k: case.get(k) for k in ("id", "title", "steps", "preconditions", "test_data")},
                      "consolidated_checks": case["handoff"].get("checks"),
                      "continue_after_failure": case["handoff"].get("continue_after_failure"),
                      "variant_row": binding.get("variant_row"), "native_status": attempt["status"],
                      "native_steps": [{k: s.get(k) for k in ("seq", "parent_seq", "title", "category", "error", "source")}
                                       for s in attempt["steps"] if s["category"] in ("test.step", "expect", "pw:api", "hook")]})
    template = json.loads((target / "review-template.json").read_text(encoding="utf-8"))
    (target / "packet.json").write_text(json.dumps({
        "automation_source": (HERE / "automation" / "handoff.spec.js").read_text(encoding="utf-8"),
        "shared_support_source": (HERE / "automation" / "support.js").read_text(encoding="utf-8"),
        "items": items, "review_template": template}, indent=1), encoding="utf-8")


def score():
    record = {"date": time.strftime("%Y-%m-%d"), "handoff": "synthetic, not FTD output", "scenarios": {},
              "mismatches": 0, "critical_false_pass": 0}
    for name, scenario in GOLD["scenarios"].items():
        target = OUT / name
        review = HERE / "reviews-ftd" / f"{name}.json"
        common = ["--cases", str(OUT / "cases.json"), "--mapping", str(target / "mapping.json"),
                  "--evidence", str(target / "evidence.json"), "--root", str(base.REPO / ".fte")]
        extra = []
        if review.is_file():
            shutil.copy(review, target / "review.json")
            extra = ["--review", str(target / "review.json")]
        fte("import-playwright", *common, *extra, "--report", str(target / "report.json"),
            "--automation-root", str(HERE / "automation"), "--out", str(target / "results.json"))
        fte("checks", "--handoff", str(HANDOFF), "--cases", str(OUT / "cases.json"), "--results",
            str(target / "results.json"), "--out", str(target / "checks.json"))
        results = json.loads((target / "results.json").read_text(encoding="utf-8"))["results"]
        checks = {str(i["test_case_id"]): {c["claim_id"]: c["verdict"] for c in i["checks"]}
                  for i in json.loads((target / "checks.json").read_text(encoding="utf-8"))["items"]}
        rows = {}
        for result in results:
            label = base.evidence.native_evidence.variant_label(result.get("variant_row"))
            key = str(result["test_point_id"]) + (f"|{label}" if label else "")
            actual = result["status"] + (f"@{result['failed_step']}" if result["status"] == "FAIL" else "")
            expected = scenario["expected"][key]
            rows[key] = {"expected": expected, "actual": actual, "match": actual == expected}
            record["critical_false_pass"] += actual == "PASS" and expected != "PASS"
        for case_id, expected in scenario["checks"].items():
            rows[f"checks:{case_id}"] = {"expected": expected, "actual": checks.get(case_id),
                                         "match": checks.get(case_id) == expected}
        record["mismatches"] += sum(not r["match"] for r in rows.values())
        record["scenarios"][name] = {"reviewed": review.is_file(), "rows": rows}
    out = base.REPO / "qualification" / "results" / f"api-qftd-{record['date']}.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("mismatches", "critical_false_pass")}), "->", out)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "run"
    {"run": lambda: run(sys.argv[2:] or list(GOLD["scenarios"])), "score": score}[command]()
