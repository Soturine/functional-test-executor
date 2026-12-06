"""Identity and integrity controls replayed against the real S01 evidence (no new browser run).

Each control mutates one input (mapping, cases, report, evidence, review) in a scratch copy under
.fte/dogfood/identity/ and records whether FTE rejected the import or kept the instance off PASS.
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import evidence  # noqa: E402
import maintenance  # noqa: E402

SOURCE = ROOT / ".fte" / "dogfood" / "S01-correct"
CASES = ROOT / ".fte" / "dogfood" / "inspection" / "cases.json"
WORK = ROOT / ".fte" / "dogfood" / "identity"


def scratch(name):
    target = WORK / name
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(SOURCE, target)
    shutil.copyfile(CASES, target / "cases.json")
    return target


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def run_import(target, review=True):
    return evidence.import_playwright(target / "cases.json", target / "mapping.json", target / "report.json", WORK,
                                      evidence_path=target / "evidence.json",
                                      review_path=(target / "review.json") if review else None)


def status_of(document, case, point):
    return next(r["status"] for r in document["results"] if (r["test_case_id"], r["test_point_id"]) == (case, point))


def outcome(name, expect, action):
    try:
        observed = action()
    except ValueError as exc:
        observed = "REJECTED: " + str(exc)[:110]
    ok = observed.startswith("REJECTED") if expect == "import rejected" else (
        observed.startswith("REJECTED") or "PASS" not in observed.split(":")[0])
    return {"id": name, "expect": expect, "observed": observed, "ok": ok}


def main():
    results = []
    baseline = run_import(scratch("I00-baseline"))
    results.append({"id": "I00-baseline", "expect": "PASS", "observed": status_of(baseline, 2001, 6001),
                    "ok": status_of(baseline, 2001, 6001) == "PASS"})

    def wrong_configuration():
        t = scratch("I01-wrong-configuration")
        m = load(t / "mapping.json")
        b = next(b for b in m["bindings"] if b["test_point_id"] == 6002)
        b["test_point_id"] = 6001
        n = next(b for b in m["bindings"] if b["test_point_id"] == 6001 and b["project"] == "standard")
        n["test_point_id"] = 6002
        save(t / "mapping.json", m)
        return status_of(run_import(t), 2001, 6001)
    results.append(outcome("I01-wrong-configuration", "import rejected", wrong_configuration))

    def stale_case():
        t = scratch("I02-stale-case-digest")
        c = load(t / "cases.json")
        next(x for x in c["test_cases"] if x["id"] == 2001)["revision"] = 4
        save(t / "cases.json", c)
        return status_of(run_import(t), 2001, 6001)
    results.append(outcome("I02-stale-case-digest", "import rejected", stale_case))

    def forged_report():
        t = scratch("I03-forged-report")
        r = load(t / "report.json")

        def walk(suites):
            for suite in suites:
                for spec in suite.get("specs", []):
                    if spec["title"].startswith("TC-2010"):
                        for test in spec["tests"]:
                            for res in test["results"]:
                                res["status"] = "passed"
                walk(suite.get("suites", []))
        walk(r["suites"])
        save(t / "report.json", r)
        return status_of(run_import(t), 2010, 6012)
    results.append(outcome("I03-forged-report", "import rejected", forged_report))

    def stale_automation():
        t = scratch("I04-stale-automation")
        m = load(t / "mapping.json")
        for b in m["bindings"]:
            if b["test_case_id"] == 2001:
                b["automation_sha256"] = "0" * 64
        save(t / "mapping.json", m)
        return status_of(run_import(t), 2001, 6001)
    results.append(outcome("I04-stale-automation", "not PASS", stale_automation))

    def wrong_target():
        t = scratch("I05-wrong-target")
        m = load(t / "mapping.json")
        m["environment"]["base_url_origin"] = "http://127.0.0.1:4999"
        save(t / "mapping.json", m)
        return status_of(run_import(t), 2001, 6001)
    results.append(outcome("I05-wrong-target", "not PASS", wrong_target))

    def not_independent():
        t = scratch("I06-review-not-independent")
        r = load(t / "review.json")
        r["reviewer"]["independent_of_author"] = False
        save(t / "review.json", r)
        return status_of(run_import(t), 2001, 6001)
    results.append(outcome("I06-review-not-independent", "not PASS", not_independent))

    def revision_changed():
        t = scratch("I07-revision-changed-after-execution")
        before = load(t / "cases.json")
        document = run_import(t)
        document["results"] = [r for r in document["results"] if r["status"] not in ("PASS", "FAIL")]
        after = copy.deepcopy(before)
        case = next(x for x in after["test_cases"] if x["id"] == 2010)
        case["revision"] += 1
        case["steps"][1]["expected"] = "Both seeded books show ON_LOAN with an overdue badge."
        save(t / "cases.json", after)
        try:
            evidence.verify_for_publication(t / "cases.json", document, WORK)
            publication = "publication verification passed"
        except ValueError as exc:
            publication = "REJECTED: " + str(exc)[:80]
        plan = maintenance.plan(before, after, document)
        decision = next(d for d in plan["decisions"] if d["test_case_id"] == 2010)
        return f"{publication}; re-execution: {decision['decision']} {decision.get('changed_facets')}"
    item = outcome("I07-revision-changed-after-execution", "import rejected", revision_changed)
    item["ok"] = item["observed"].startswith("REJECTED") and "REVISED_REEXECUTE" in item["observed"]
    results.append(item)

    def publication_block():
        t = scratch("I08-verified-pass-publication")
        document = run_import(t)
        evidence.verify_for_publication(t / "cases.json", document, WORK)
        return "publication verification passed"
    results.append(outcome("I08-verified-pass-publication-block", "import rejected", publication_block))

    WORK.mkdir(parents=True, exist_ok=True)
    save(WORK / "identity-controls.json", results)
    for r in results:
        print("OK  " if r["ok"] else "MISS", r["id"], "|", r["observed"])
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
