"""Cost of the plan and of the knowledge index as the suite grows. Synthetic copies of one recorded run.

Usage, after qualification/interop/ferramentoteca/run_interop.py: python -X utf8 qualification/scale.py [OUT.json]
"""
from __future__ import annotations

import copy
import json
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import autoplan  # noqa: E402
import evidence  # noqa: E402
import knowledge  # noqa: E402

SOURCE = ROOT / ".fte" / "interop"


def grow(workspace: Path, size: int) -> dict:
    """`size` cases, bound in runs of at most 50 tests, as a suite split over several executions would be."""
    base = json.loads((SOURCE / "cases.json").read_text(encoding="utf-8"))
    run = SOURCE / "runs" / "correct"
    mapping = json.loads((run / "mapping.json").read_text(encoding="utf-8"))
    report = json.loads((run / "results.json").read_text(encoding="utf-8"))
    cases, bindings, results = [], [], []
    for n in range(size):
        case = copy.deepcopy(base["test_cases"][n % len(base["test_cases"])])
        old = case["id"]
        case["id"] = n + 1
        for point in case["point_assignments"]:
            point["id"] = n + 1
        binding = copy.deepcopy(next(b for b in mapping["bindings"] if b["test_case_id"] == old))
        result = copy.deepcopy(next(r for r in report["results"] if r["test_case_id"] == old))
        for row in (binding, result):
            row.update(test_case_id=n + 1, test_point_id=n + 1)
        binding.update(case_digest=evidence.case_digest(case), title=f"{binding['title']} {n}")
        cases.append(case)
        bindings.append(binding)
        results.append(result)
    for start in range(0, size, 50):
        folder = workspace / "runs" / f"r{start:05d}"
        folder.mkdir(parents=True)
        (folder / "mapping.json").write_text(json.dumps({**mapping, "bindings": bindings[start:start + 50]}), encoding="utf-8")
        (folder / "results.json").write_text(json.dumps({**report, "results": results[start:start + 50]}), encoding="utf-8")
        shutil.copy(run / "evidence.json", folder)
    shutil.copytree(SOURCE / "automation", workspace / "automation")
    document = {**base, "test_cases": cases}
    (workspace / "cases.json").write_text(json.dumps(document), encoding="utf-8")
    return document


def main() -> None:
    rows = []
    for size in (10, 100, 1000):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            document = grow(workspace, size)
            started = time.perf_counter()
            index = knowledge.write(knowledge.build(
                workspace / "cases.json", sorted((workspace / "runs").iterdir()), case_digest=evidence.case_digest,
                automation_roots={r.as_posix(): str(workspace / "automation") for r in (workspace / "runs").iterdir()}),
                workspace / "knowledge")
            built = time.perf_counter() - started
            started = time.perf_counter()
            brief = autoplan.plan(workspace, cases=workspace / "cases.json", probe_tools=False)
            planned = time.perf_counter() - started
            queries, answer = [], ""
            for case in document["test_cases"][:20]:
                started = time.perf_counter()
                answer = json.dumps(knowledge.query(index, document, case_id=case["id"], case_digest=evidence.case_digest))
                queries.append(time.perf_counter() - started)
            rows.append({"cases": size, "index_build_s": round(built, 3), "plan_s": round(planned, 3),
                         "query_ms_median": round(statistics.median(queries) * 1000, 1),
                         "index_kb": round((index / "knowledge.json").stat().st_size / 1024),
                         "brief_kb": round(len(json.dumps(brief, ensure_ascii=False).encode()) / 1024),
                         "one_case_answer_kb": round(len(answer.encode()) / 1024, 1),
                         "instances_planned": len(brief["instances"])})
    document = {"schema": "fte.qualification.v1", "what": "plan and knowledge index by suite size", "rows": rows,
                "limits": ["Copies of 19 recorded cases with new ids: size is synthetic, variety is not measured.",
                           "One machine, one run per size, warm file cache."]}
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
