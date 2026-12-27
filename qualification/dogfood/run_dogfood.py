"""Run the Shelfwise dogfood with the real Playwright runner and the FTE runtime CLI.

  python qualification/dogfood/run_dogfood.py run [SCENARIO ...]    execute, import runner-only, write review packets
  python qualification/dogfood/run_dogfood.py review [SCENARIO ...] import again with reviews/<id>.json
  python qualification/dogfood/run_dogfood.py score                 compare final results with the frozen gold

Raw evidence goes to .fte/dogfood/<scenario>/ (ignored by Git). Nothing here touches Azure.
"""
from __future__ import annotations

import hashlib
import re
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOGFOOD = HERE
ROOT = HERE.parents[1]
OUT = ROOT / ".fte" / "dogfood"
FTE = [sys.executable, str(ROOT / "scripts" / "fte.py")]
REPORTER = ROOT / "scripts" / "playwright" / "fte-evidence-reporter.cjs"
sys.path.insert(0, str(ROOT / "scripts"))
import evidence  # noqa: E402

FAITHFUL = ["tc2001", "tc2002", "tc2003", "tc2004", "tc2005-1", "tc2005-2", "tc2006", "tc2009", "tc2010"]
BIND = {  # binding name -> list of (project, point)
    "tc2001": [("standard", 6001), ("compact", 6002)], "tc2001-preheal": [("standard", 6001)],
    "tc2002": [("standard", 6003)], "tc2003": [("standard", 6004)], "tc2004": [("standard", 6005)],
    "tc2005-1": [("standard", 6006), ("compact", 6007)], "tc2005-2": [("standard", 6006), ("compact", 6007)],
    "tc2006": [("standard", 6008)], "tc2009": [("standard", 6011)], "tc2010": [("standard", 6012)],
}
SCENARIOS = {
    "S01-correct": {"faults": [], "tests": FAITHFUL},
    "S02-no-persist": {"faults": ["no-persist"], "tests": ["tc2001"]},
    "S03-dup-allowed": {"faults": ["dup-allowed"], "tests": ["tc2004"]},
    "S04-member-can-add": {"faults": ["member-can-add"], "tests": ["tc2003"]},
    "S05-compact-borrow-broken": {"faults": ["compact-borrow-broken"], "tests": ["tc2005-1", "tc2005-2"]},
    "S06-no-reservations": {"faults": ["no-reservations"], "tests": ["tc2006"]},
    "S07-no-notify": {"faults": ["no-notify"], "tests": ["tc2005-1", "tc2005-2"]},
    "S08-renamed-selectors": {"faults": ["renamed-selectors"], "tests": ["tc2001"]},
    "S08b-brittle-before-heal": {"faults": ["renamed-selectors"], "tests": ["tc2001-preheal"]},
    "C01-tautology": {"faults": ["no-persist"], "tests": ["c01"]},
    "C02-empty-step": {"faults": ["no-persist"], "tests": ["c02"]},
    "C03-navigation-only": {"faults": ["no-persist"], "tests": ["c03"]},
    "C04-wrong-actor": {"faults": ["member-can-add"], "tests": ["c04"]},
    "C05-mocked-integration": {"faults": ["no-notify"], "tests": ["c05-1", "c05-2"]},
    "C06-swallowed-exception": {"faults": ["dup-allowed"], "tests": ["c06"]},
    "C07-skipped-step": {"faults": ["no-persist"], "tests": ["c07"]},
    "C08-assertion-outside-path": {"faults": ["no-persist"], "tests": ["c08"]},
    "C09-false-green-negative": {"faults": ["no-reservations"], "tests": ["c09"]},
    "S11-flaky-retry": {"faults": ["flaky-login-once"], "tests": ["tc2002"], "retries": 1},
    "S12-failed-cleanup": {"faults": [], "tests": ["tc2009"], "env": {"FTE_DOGFOOD_FAIL_CLEANUP": "1"}},
}
ORIGIN = "http://127.0.0.1:4310"
BUILD_PREFIX = "shelfwise-"
SERVICES = [("app/notifier.js", "http://127.0.0.1:4320/"), ("app/server.js", "http://127.0.0.1:4310/__build")]
PLAN_BUILDER = "plan/build_plan.py"
CONTROL_POINTS = {"c01": 6001, "c02": 6001, "c03": 6001, "c07": 6001, "c08": 6001, "c04": 6004, "c06": 6005,
                  "c09": 6008, "c05-1": 6006, "c05-2": 6006}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_bindings():
    src = json.loads((HERE / "bindings.src.json").read_text(encoding="utf-8"))
    for item in src["tests"].values():
        if "same_steps_as" in item:
            item["steps"] = src["tests"][item["same_steps_as"]]["steps"]
    return src


def wait_http(url, seconds=10):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=1).read()
            return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"{url} did not start")


def cases_doc():
    return json.loads((OUT / "inspection" / "cases.json").read_text(encoding="utf-8"))


def mapping_for(name, scenario, src, cases):
    bindings = []
    for test_name in scenario["tests"]:
        item = src["tests"][test_name]
        case = cases[item["case"]]
        pairs = BIND.get(test_name) or [("standard", CONTROL_POINTS[test_name])]
        for project, point in pairs:
            steps = [{"index": i, "native_step": title, "assertions": ids}
                     for i, (title, ids) in enumerate(item["steps"], 1)]
            bindings.append({"test_case_id": item["case"], "test_point_id": point, "iteration": item.get("iteration"),
                             "case_digest": evidence.case_digest(case), "file": item["file"],
                             "title": item["title"], "project": project,
                             "automation_sha256": sha256(HERE / "automation" / item["file"]), "steps": steps})
    return {"schema": "fte.binding.v2", "configurations": src["configurations"],
            "environment": {"base_url_origin": ORIGIN,
                            "build": BUILD_PREFIX + ("+".join(sorted(scenario["faults"])) or "correct")},
            "bindings": bindings}


def run(names):
    src = load_bindings()
    if not (OUT / "inspection" / "cases.json").exists():
        subprocess.run([sys.executable, str(HERE / PLAN_BUILDER)], check=True)
        subprocess.run(FTE + ["inspect", "--raw", str((HERE / PLAN_BUILDER).parent / "azure-raw.json"), "--out", str(OUT / "inspection")], check=True)
    cases = {c["id"]: c for c in cases_doc()["test_cases"]}
    node = shutil.which("node")
    npx = shutil.which("npx")
    for name in names:
        scenario = SCENARIOS[name]
        target = OUT / name
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        env = dict(os.environ, FAULTS=",".join(scenario["faults"]), NOTIFY_URL="http://127.0.0.1:4320",
                   PORT=ORIGIN.rsplit(":", 1)[1], **scenario.get("env", {}))
        procs = [subprocess.Popen([node, str(HERE / script)], env=env, stdout=subprocess.DEVNULL) for script, _ in SERVICES]
        try:
            for _, url in SERVICES:
                wait_http(url)
            mapping = mapping_for(name, scenario, src, cases)
            (target / "mapping.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
            files = sorted({b["file"] for b in mapping["bindings"]})
            projects = sorted({b["project"] for b in mapping["bindings"]})
            titles = sorted({b["title"] for b in mapping["bindings"]})
            grep = "|".join("".join("\\" + ch if ch in ".()[]+*?^$|{}\\" else ch for ch in t) + "$" for t in titles)
            run_env = dict(env, FTE_EVIDENCE_FILE=str(target / "evidence.json"),
                           PLAYWRIGHT_JSON_OUTPUT_NAME=str(target / "report.json"),
                           FTE_DOGFOOD_RETRIES=str(scenario.get("retries", 0)))
            command = [npx, "playwright", "test", "--config", str(HERE / "playwright.config.js"),
                       *[(HERE / "automation" / f).relative_to(DOGFOOD).as_posix() for f in files], "--grep", grep,
                       *[f"--project={p}" for p in projects], f"--reporter=list,json,{REPORTER.as_posix()}"]
            started = time.time()
            completed = subprocess.run(command, cwd=DOGFOOD, env=run_env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            (target / "runner.log").write_text(completed.stdout[-20000:] + completed.stderr[-5000:], encoding="utf-8")
            meta = {"scenario": name, "faults": scenario["faults"], "exit_code": completed.returncode,
                    "elapsed_s": round(time.time() - started, 2), "command": " ".join(command[1:])}
            (target / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        finally:
            for proc in procs:
                proc.terminate()
                proc.wait(timeout=10)
        imported = subprocess.run(FTE + ["import-playwright", "--cases", str(OUT / "inspection" / "cases.json"),
                                         "--mapping", str(target / "mapping.json"), "--evidence", str(target / "evidence.json"),
                                         "--report", str(target / "report.json"), "--root", str(OUT),
                                         "--automation-root", str(HERE / "automation"),
                                         "--out", str(target / "results-runner-only.json")], capture_output=True, text=True, encoding="utf-8", errors="replace")
        subprocess.run(FTE + ["review-template", "--cases", str(OUT / "inspection" / "cases.json"),
                              "--mapping", str(target / "mapping.json"), "--evidence", str(target / "evidence.json"),
                              "--root", str(OUT), "--out", str(target / "review-template.json")], capture_output=True)
        print(f"{name}: runner exit {meta['exit_code']} in {meta['elapsed_s']}s; import: {(imported.stdout or imported.stderr).strip()}")


def review(names):
    for name in names:
        target = OUT / name
        review_file = HERE / "reviews" / f"{name}.json"
        if not review_file.exists():
            print(f"{name}: no review")
            continue
        shutil.copyfile(review_file, target / "review.json")
        imported = subprocess.run(FTE + ["import-playwright", "--cases", str(OUT / "inspection" / "cases.json"),
                                         "--mapping", str(target / "mapping.json"), "--evidence", str(target / "evidence.json"),
                                         "--report", str(target / "report.json"), "--review", str(target / "review.json"),
                                         "--root", str(OUT), "--automation-root", str(HERE / "automation"),
                                         "--out", str(target / "results.json")], capture_output=True, text=True, encoding="utf-8", errors="replace")
        manual = json.loads((HERE / "manual-rows.json").read_text(encoding="utf-8")).get(name, [])
        if manual and (target / "results.json").exists():
            # Hybrid mode: authorized manual observations sit beside native rows; never merged into them.
            document = json.loads((target / "results.json").read_text(encoding="utf-8"))
            document["results"].extend(manual)
            (target / "results.json").write_text(json.dumps(document, indent=2), encoding="utf-8")
        print(f"{name}: {(imported.stdout or imported.stderr).strip()}" + (f" + {len(manual)} manual row(s)" if manual else ""))


def score():
    gold = json.loads((HERE / "gold.json").read_text(encoding="utf-8"))
    rows, critical_false_pass, false_fail, mismatches = [], 0, 0, 0
    for scenario in gold["scenarios"]:
        target = OUT / scenario["id"]
        final = target / "results.json"
        if not final.exists():
            final = target / "results-runner-only.json"
        results = {}
        if final.exists():
            for r in json.loads(final.read_text(encoding="utf-8"))["results"]:
                results[(r["test_case_id"], r["test_point_id"])] = r
        for expectation in scenario["expect"]:
            result = results.get((expectation["case"], expectation["point"]))
            status = result["status"] if result else "NOT_RUN"
            if "allowed" in expectation:
                ok = status in expectation["allowed"]
                if ok and expectation.get("failed_step") and status == "FAIL":
                    ok = result.get("failed_step") == expectation["failed_step"]
            else:
                ok = status not in expectation["not"]
            if status == "PASS" and expectation.get("critical") and not ok:
                critical_false_pass += 1
            if status == "FAIL" and not ok:
                false_fail += 1
            mismatches += not ok
            rows.append({"scenario": scenario["id"], "case": expectation["case"], "point": expectation["point"],
                         "status": status, "gold": expectation.get("allowed") or ["not " + "/".join(expectation["not"])],
                         "ok": ok, "failed_step": (result or {}).get("failed_step"),
                         "reasons": (result or {}).get("observed", ""),
                         "source": final.name if final.exists() else "absent"})
    summary = {"instances": len(rows), "matches": len(rows) - mismatches, "mismatches": mismatches,
               "critical_false_pass": critical_false_pass, "false_fail": false_fail}
    print(json.dumps(summary))
    for row in rows:
        print(("OK  " if row["ok"] else "MISS"), row["scenario"], row["case"], row["point"], row["status"],
              row["gold"], row["failed_step"] or "", row["reasons"][:90])
    return summary, rows


def packets(names):
    """Anonymized review packets: case text, automation source and evidence facts only.

    No scenario name, build identity, fault list or gold reaches the reviewer. The key that maps
    packet ids back to scenarios stays in .fte/dogfood/review-key.json.
    """
    import random
    cases = {c["id"]: c for c in cases_doc()["test_cases"]}
    rng = random.Random(20261206)
    order = list(names)
    rng.shuffle(order)
    out_dir = OUT / "review-packets"
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    key = {}
    for number, name in enumerate(order, 1):
        target = OUT / name
        packet_id = f"P{number:02d}"
        key[packet_id] = name
        mapping = json.loads((target / "mapping.json").read_text(encoding="utf-8"))
        evidence_doc = json.loads((target / "evidence.json").read_text(encoding="utf-8"))
        template = json.loads((target / "review-template.json").read_text(encoding="utf-8"))
        files = sorted({b["file"] for b in mapping["bindings"]})
        tests = []
        for binding in mapping["bindings"]:
            test = next(t for t in evidence_doc["tests"] if (t["file"], t["title"], t["project"]) ==
                        (binding["file"], binding["title"], binding["project"]))
            attempts = []
            for attempt in test["attempts"]:
                attempts.append({"retry": attempt["retry"], "status": attempt["status"], "errors": attempt["errors"],
                                 "steps": [{k: v for k, v in s.items() if k in ("seq", "parent_seq", "title", "category",
                                                                               "line", "error", "annotations", "source")}
                                           for s in attempt["steps"] if s["category"] in ("test.step", "expect", "pw:api", "hook", "fixture")]})
            tests.append({"test_case_id": binding["test_case_id"], "test_point_id": binding["test_point_id"],
                          "iteration": binding["iteration"], "configuration_project": binding["project"],
                          "binding_steps": binding["steps"], "native_test": binding["title"], "attempts": attempts})
        case_ids = sorted({b["test_case_id"] for b in mapping["bindings"]})
        # Aliases: file names, native test titles and comments could reveal which runs are controls.
        file_alias = {f: f"spec-{i}.js" for i, f in enumerate(files, 1)}
        title_alias = {}
        for i, title in enumerate(sorted({b["title"] for b in mapping["bindings"]}), 1):
            base, sep, suffix = title.rpartition(" iteration ")
            title_alias[title] = (f"native test {packet_id}-{base_index(base, mapping)}" + sep + suffix) if sep else f"native test {packet_id}-{i}"

        def scrub(text):
            lines = []
            for line in text.splitlines():
                if line.strip().startswith("//"):
                    continue
                lines.append(re.sub(r"\s+//.*$", "", line))
            text = "\n".join(lines)
            for title, alias in title_alias.items():
                base, sep, _ = title.rpartition(" iteration ")
                text = text.replace(title, alias)
                if sep:
                    text = text.replace(base + " iteration", alias.rpartition(" iteration ")[0] + " iteration")
            return text.replace("'../support'", "'./support'")

        for test in tests:
            test["native_test"] = title_alias[test["native_test"]]
        packet = {"packet": packet_id,
                  "approved_cases": [{"id": c, "title": cases[c]["title"], "preconditions": cases[c]["preconditions"],
                                      "test_data": cases[c]["test_data"], "iterations": cases[c]["iterations"],
                                      "steps": [{"index": s["index"], "action": s["action"], "expected": s["expected"]}
                                                for s in cases[c]["steps"]]} for c in case_ids],
                  "automation_sources": {file_alias[f]: scrub((HERE / "automation" / f).read_text(encoding="utf-8"))
                                         for f in files},
                  "shared_support_source": scrub((HERE / "automation" / "support.js").read_text(encoding="utf-8")),
                  "static_source_signals": {file_alias[f]: [s for s in evidence_doc["source_signals"].get(f, [])
                                                            if s["kind"] != "ERROR_SWALLOWING_CONSTRUCT" or True]
                                            for f in files},
                  "note": "Line numbers in signals and steps refer to the original files; comments were removed.",
                  "executions": tests,
                  "review_template": {"items": [dict(i, interception="NONE") for i in template["items"]]}}
        (out_dir / f"{packet_id}.json").write_text(json.dumps(packet, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "review-key.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
    print(f"{len(order)} packets -> {out_dir}")


def base_index(base, mapping):
    bases = sorted({b["title"].rpartition(" iteration ")[0] or b["title"] for b in mapping["bindings"]})
    return bases.index(base) + 1


def collect_reviews():
    key = json.loads((OUT / "review-key.json").read_text(encoding="utf-8"))
    (HERE / "reviews").mkdir(exist_ok=True)
    for packet_id, name in key.items():
        source = OUT / "review-out" / f"{packet_id}.json"
        if source.exists():
            shutil.copyfile(source, HERE / "reviews" / f"{name}.json")
            print(packet_id, "->", name)
        else:
            print(packet_id, "missing review")


if __name__ == "__main__":
    action, names = sys.argv[1], sys.argv[2:]
    if action == "packets":
        packets(names or list(SCENARIOS))
    elif action == "collect":
        collect_reviews()
    if action == "run":
        run(names or list(SCENARIOS))
    elif action == "review":
        review(names or list(SCENARIOS))
    elif action == "score":
        score()
