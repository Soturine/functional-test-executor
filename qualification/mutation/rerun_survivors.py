"""Re-run the surviving mutants of a Cosmic Ray session against the current test suite.

Valid only when the mutated module is byte-identical to the one the session mutated: the script checks
the module's SHA-256 against --module-sha256 and refuses otherwise. Killed mutants of the original
session stay killed when the suite only gained tests, so only survivors are re-run.

Each mutant's stored unified diff is applied to a disposable `git archive` copy of HEAD; the repository
working tree is never modified.

  python qualification/mutation/rerun_survivors.py SESSION.sqlite OUT.json --module scripts/native_evidence.py \
      --module-sha256 <sha> [--workers 4]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import io
import json
import re
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def apply_diff(original: str, diff: str) -> str:
    lines = original.splitlines(keepends=True)
    hunks = re.split(r"^@@ -(\d+),?\d* \+\d+,?\d* @@.*\n", diff.split("+++", 1)[1].split("\n", 1)[1], flags=re.M)
    out, cursor = [], 0
    for start, body in zip(hunks[1::2], hunks[2::2]):
        start = int(start) - 1
        out.extend(lines[cursor:start])
        cursor = start
        for row in body.splitlines(keepends=True):
            tag, text = row[:1], row[1:]
            if tag == "\\" or (tag == " " and cursor >= len(lines) and not text.strip()):
                continue
            if not text.endswith("\n"):
                text += "\n"
            if tag == " ":
                if lines[cursor].rstrip("\r\n") != text.rstrip("\r\n"):
                    raise ValueError("context mismatch")
                out.append(lines[cursor]); cursor += 1
            elif tag == "-":
                if lines[cursor].rstrip("\r\n") != text.rstrip("\r\n"):
                    raise ValueError("removed line mismatch")
                cursor += 1
            elif tag == "+":
                out.append(text)
    out.extend(lines[cursor:])
    return "".join(out)


def worker(args):
    workdir, module, jobs, original = args
    results = []
    for job_id, diff in jobs:
        target = workdir / module
        try:
            target.write_text(apply_diff(original, diff), encoding="utf-8")
        except (ValueError, IndexError) as exc:
            results.append({"job_id": job_id, "outcome": "NOT_APPLIED", "detail": str(exc)})
            continue
        try:
            proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
                                  cwd=workdir, capture_output=True, text=True, timeout=120)
            outcome = "SURVIVED" if proc.returncode == 0 else "KILLED"
        except subprocess.TimeoutExpired:
            outcome = "KILLED"  # same convention as Cosmic Ray: a timeout is a detected change
        results.append({"job_id": job_id, "outcome": outcome})
    target.write_text(original, encoding="utf-8")
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("session")
    parser.add_argument("out")
    parser.add_argument("--module", required=True)
    parser.add_argument("--module-sha256", required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    # The committed blob, not the working tree (line-ending conversion would change the digest).
    original_bytes = subprocess.run(["git", "show", f"HEAD:{args.module}"], cwd=ROOT, capture_output=True,
                                    check=True).stdout
    if hashlib.sha256(original_bytes).hexdigest() != args.module_sha256:
        raise SystemExit("module changed since the session: results cannot be reused")
    original = original_bytes.decode("utf-8")
    db = sqlite3.connect(args.session)
    rows = db.execute("""select s.job_id, s.definition_name, s.start_pos_row, s.operator_name, r.diff
                         from mutation_specs s join work_results r on s.job_id = r.job_id
                         where r.test_outcome = 'SURVIVED' order by s.start_pos_row""").fetchall()
    meta = {r[0]: {"function": r[1], "line": r[2], "operator": r[3].split("/")[-1],
                   "mutated": next((l[1:].strip() for l in r[4].splitlines() if l.startswith("+") and not l.startswith("+++")), "")}
            for r in rows}
    blob = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        dirs = []
        for i in range(args.workers):
            d = Path(tmp) / f"w{i}"
            with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
                tar.extractall(d, filter="data")
            dirs.append(d)
        chunks = [[(r[0], r[4]) for r in rows[i::args.workers]] for i in range(args.workers)]
        with cf.ThreadPoolExecutor(args.workers) as pool:
            results = [x for part in pool.map(worker, [(d, args.module, c, original) for d, c in zip(dirs, chunks)])
                       for x in part]
    for r in results:
        r.update(meta[r["job_id"]])
    results.sort(key=lambda r: r["line"])
    counts = {}
    for r in results:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"suite_commit": head, "module": args.module,
                                          "module_sha256": args.module_sha256, "rerun_survivors": len(rows),
                                          "counts": counts, "results": results}, indent=1), encoding="utf-8")
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
