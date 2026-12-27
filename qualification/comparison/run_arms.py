"""Comparative arms C (v0.1.0 main), D (develop 8e15eab) and E (this candidate) on the dogfood corpus.

Inputs are the real Shelfwise dogfood runs under .fte/dogfood/ (native Playwright report, mapping,
inspected cases) and the recorded candidate outcome. Each baseline's own scripts are extracted with
`git archive` into .fte/comparison/<rev>/ and run unmodified in a subprocess.

Arm C: the v0.1.0 contract was "the agent writes results.json; FTE validates and publishes". The
agent's claim is modelled as the native runner outcome per Test Case (v0.1.0 has no Test Point
identity, so one row per case). The arm records whether `fte.py validate` accepts it.
Arm D: develop's `import-playwright` on the same report with a v1 binding (step_titles) derived
from the candidate's v2 binding.
Arm E: the candidate's recorded statuses (qualification/results/dogfood-2026-12-06.json).

Hybrid/manual rows (no runner execution) are excluded from C and D and reported separately.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tarfile
import io
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOGFOOD = ROOT / ".fte" / "dogfood"
WORK = ROOT / ".fte" / "comparison"
RECORD = ROOT / "qualification" / "results" / "dogfood-2026-12-06.json"
REVS = {"C": "33ce895", "D": "8e15eab"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def extract(rev):
    target = WORK / rev
    if not (target / "scripts" / "fte.py").exists():
        blob = subprocess.run(["git", "archive", "--format=tar", rev, "scripts"], cwd=ROOT,
                              capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
            tar.extractall(target, filter="data")
    return target / "scripts" / "fte.py"


def specs(suites):
    for suite in suites:
        yield from suite.get("specs", [])
        yield from specs(suite.get("suites", []))


def runner_outcome(report, binding):
    for spec in specs(report["suites"]):
        if spec.get("file") == binding["file"] and spec.get("title") == binding["title"]:
            for test in spec["tests"]:
                if test.get("projectName") == binding["project"]:
                    last = test["results"][-1]
                    failed = None
                    titles = [s["native_step"] for s in binding["steps"]]
                    for step in last.get("steps", []):
                        if step.get("error") and step.get("title") in titles:
                            failed = titles.index(step["title"]) + 1
                            break
                    return last["status"], failed
    raise LookupError(binding["title"])


def arm_c(fte, scenario, cases, mapping, report):
    rows, by_case = [], {}
    for binding in mapping["bindings"]:
        status, failed = runner_outcome(report, binding)
        claim = "PASS" if status == "passed" else "FAIL"
        current = by_case.get(binding["test_case_id"])
        if current is None or claim == "FAIL":
            by_case[binding["test_case_id"]] = (claim, failed or 1)
    for case_id, (claim, failed) in by_case.items():
        row = {"test_case_id": case_id, "status": claim, "summary": "native runner outcome"}
        if claim == "FAIL":
            row.update(failed_step=failed, observed="native runner failed")
        rows.append(row)
    path = WORK / "arm-c" / scenario / "results.json"
    save(path, {"results": rows})
    proc = subprocess.run([sys.executable, str(fte), "validate", "--cases", str(cases), "--results", str(path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    accepted = proc.returncode == 0
    return {(b["test_case_id"], b["test_point_id"]): (by_case[b["test_case_id"]][0] if accepted else "REJECTED")
            for b in mapping["bindings"]}, accepted


def arm_d(fte, scenario, cases, mapping, report):
    v1 = {"bindings": [{k: b[k] for k in ("test_case_id", "test_point_id", "case_digest", "file", "title", "project")}
                       | {"step_titles": [s["native_step"] for s in b["steps"]]} for b in mapping["bindings"]]}
    root = WORK / "arm-d" / scenario
    save(root / "mapping.json", v1)
    (root / "report.json").write_bytes(Path(report).read_bytes())
    out = root / "results.json"
    proc = subprocess.run([sys.executable, str(fte), "import-playwright", "--cases", str(cases), "--mapping",
                           str(root / "mapping.json"), "--report", str(root / "report.json"), "--root", str(root),
                           "--out", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return {(b["test_case_id"], b["test_point_id"]): "REJECTED" for b in mapping["bindings"]}, proc.stderr.strip()[-200:]
    return {(r["test_case_id"], r["test_point_id"]): r["status"] for r in load(out)["results"]}, ""


def matches(status, gold):
    return any(status != g[4:] if g.startswith("not ") else status == g for g in gold)


def passes_allowed(gold):
    return any(matches("PASS", [g]) for g in gold)


def score(rows):
    n = len(rows)
    return {"instances": n,
            "matches": sum(matches(r["status"], r["gold"]) for r in rows),
            "critical_false_pass": sum(r["status"] == "PASS" and not passes_allowed(r["gold"]) for r in rows),
            "false_fail": sum(r["status"] == "FAIL" and not matches("FAIL", r["gold"]) for r in rows),
            "verified_true_pass": sum(r["status"] == "PASS" and passes_allowed(r["gold"]) for r in rows),
            "detected_product_fail": sum(r["status"] == "FAIL" and "FAIL" in r["gold"] for r in rows),
            "statuses": dict(Counter(r["status"] for r in rows))}


def main():
    record = load(RECORD)
    cases = DOGFOOD / "inspection" / "cases.json"
    fte = {arm: extract(rev) for arm, rev in REVS.items()}
    gold = {(i["scenario"], i["case"], i["point"]): i for i in record["instances"]}
    arms = {"C": [], "D": [], "E": []}
    notes = {}
    for scenario in sorted({i["scenario"] for i in record["instances"]}):
        directory = DOGFOOD / scenario
        mapping, report = load(directory / "mapping.json"), directory / "report.json"
        c, accepted = arm_c(fte["C"], scenario, cases, mapping, load(report))
        d, error = arm_d(fte["D"], scenario, cases, mapping, report)
        notes[scenario] = {"C_validate_accepted": accepted, "D_error": error}
        for key, inst in gold.items():
            if key[0] != scenario:
                continue
            base = {"scenario": scenario, "case": key[1], "point": key[2], "gold": inst["gold"]}
            arms["E"].append(base | {"status": inst["status"]})
            if inst.get("source") == "manual-rows.json":
                continue
            arms["C"].append(base | {"status": c.get(key[1:], "NOT_RUN")})
            arms["D"].append(base | {"status": d.get(key[1:], "NOT_RUN")})
    result = {"schema": "fte.comparison.v1", "corpus": "Shelfwise dogfood 2026-12-06 (real Playwright runs)",
              "arms": {"C": {"name": "v0.1.0 main 33ce895: agent-claimed runner outcome + validate", **score(arms["C"])},
                       "D": {"name": "develop 8e15eab: native import-playwright", **score(arms["D"])},
                       "E": {"name": "candidate: native evidence + independent review", **score(arms["E"])}},
              "not_run": {"A": "Unassisted agent without FTE: needs a separate blind agent session per scenario; not executed.",
                          "B": "Runner-only CI gate: equivalent to arm C's claims without validation; not separately executed.",
                          "F": "Human expert review: no human reviewer was available in this session."},
              "scenario_notes": notes, "instances": arms}
    save(WORK / "comparison.json", result)
    for arm, data in result["arms"].items():
        print(arm, {k: v for k, v in data.items() if k != "name"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
