"""Full Cosmic Ray mutation run of one module, parallelised over disposable copies of HEAD.

Cosmic Ray's own `exec` with the local distributor is serial (about 3 h for native_evidence.py here).
This script uses Cosmic Ray for everything that defines the result: `cosmic-ray init` enumerates the
mutants and `cosmic-ray mutate-and-test` applies one mutant, runs the suite and reports the outcome.
The script only spreads those jobs over N `git archive` copies. The repository working tree is never
mutated. Cosmic Ray must be installed in the interpreter given by --cosmic-ray (it is not installed by
this script).

  python qualification/mutation/run_parallel.py --module scripts/native_evidence.py --out .fte/mutation/x.json \
      --cosmic-ray PATH/TO/venv/Scripts/cosmic-ray [--workers 6]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import io
import json
import sqlite3
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEST_COMMAND = "python -m unittest discover -s tests -q"


def run_job(cosmic_ray, workdir, module, job, original):
    job_id, operator, occurrence = job
    proc = subprocess.run([cosmic_ray, "mutate-and-test", module, operator, str(occurrence), TEST_COMMAND],
                          cwd=workdir, capture_output=True, text=True, timeout=300)
    try:
        result = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"job_id": job_id, "outcome": "WORKER_ERROR", "detail": (proc.stderr or proc.stdout)[-300:]}
    # Cosmic Ray restores the module with platform line endings; compare content, not bytes.
    if (workdir / module).read_bytes().replace(b"
", b"
") != original.replace(b"
", b"
"):
        raise RuntimeError("mutant left on disk")
    diff = result.get("diff") or ""
    return {"job_id": job_id, "outcome": str(result.get("test_outcome", result.get("worker_outcome"))).upper(),
            "worker_outcome": result.get("worker_outcome"),
            "mutated": next((l[1:].strip() for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")), "")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--cosmic-ray", required=True)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    if subprocess.run(["git", "diff", "--quiet", "HEAD", "--", args.module, "tests"], cwd=ROOT).returncode:
        raise SystemExit("commit the module and tests first: the run is bound to HEAD")
    module_blob = subprocess.run(["git", "show", f"HEAD:{args.module}"], cwd=ROOT, capture_output=True, check=True).stdout
    blob = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    started = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        dirs = []
        for i in range(args.workers):
            d = Path(tmp) / f"w{i}"
            with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
                tar.extractall(d, filter="data")
            dirs.append(d)
        config = dirs[0] / "cr.toml"
        config.write_text(f'[cosmic-ray]\nmodule-path = "{args.module}"\ntimeout = 120.0\nexcluded-modules = []\n'
                          f'test-command = "{TEST_COMMAND}"\n\n[cosmic-ray.distributor]\nname = "local"\n', encoding="utf-8")
        baseline = subprocess.run(TEST_COMMAND.split(), cwd=dirs[0], capture_output=True, text=True)
        if baseline.returncode:
            raise SystemExit("baseline suite fails; no mutant is meaningful")
        subprocess.run([args.cosmic_ray, "init", "cr.toml", "cr.sqlite"], cwd=dirs[0], check=True, capture_output=True)
        db = sqlite3.connect(dirs[0] / "cr.sqlite")
        specs = db.execute("select job_id, operator_name, occurrence, definition_name, start_pos_row from mutation_specs").fetchall()
        db.close()
        meta = {s[0]: {"function": s[3], "line": s[4], "operator": s[1].split("/")[-1]} for s in specs}
        jobs = [(s[0], s[1], s[2]) for s in specs]
        chunks = [jobs[i::args.workers] for i in range(args.workers)]

        def work(index):
            return [run_job(args.cosmic_ray, dirs[index], args.module, job, module_blob) for job in chunks[index]]

        with cf.ThreadPoolExecutor(args.workers) as pool:
            results = [r for part in pool.map(work, range(args.workers)) for r in part]
    for r in results:
        r.update(meta[r["job_id"]])
    results.sort(key=lambda r: (r["line"], r["operator"]))
    counts = {}
    for r in results:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    document = {"tool": "cosmic-ray mutate-and-test (parallel driver)", "suite_commit": head, "module": args.module,
                "module_sha256": hashlib.sha256(module_blob).hexdigest(), "test_command": TEST_COMMAND,
                "mutants": len(results), "counts": counts, "elapsed_s": round(time.time() - started), "results": results}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(document, indent=1), encoding="utf-8")
    print(json.dumps({"mutants": len(results), "counts": counts, "elapsed_s": document["elapsed_s"]}))


if __name__ == "__main__":
    main()
