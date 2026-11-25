"""Native runner readback, explicit identity and confined evidence. No semantic inference."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ado import resolve_point_assignments


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def case_digest(case: dict) -> str:
    # Bind all normalized and raw case fields; order of suite/point enumeration is not semantic.
    content = dict(case)
    for key in ("suites", "point_assignments"):
        if key in content:
            content[key] = sorted(content[key], key=lambda item: json.dumps(item, sort_keys=True))
    return digest(content)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def safe_file(root: Path, path: Path) -> Path:
    root = root.resolve()
    path = path.resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Evidence is not a regular file within evidence root: {path.name}")
    if path.stat().st_size > 25 * 1024 * 1024:
        raise ValueError("Evidence exceeds 25 MiB local policy")
    return path


def unique_point(case, result):
    points = resolve_point_assignments(case, result)
    if len(points) != 1:
        raise ValueError(f"TC {case['id']}: no matching unique test point")
    return points[0]["id"]


def _specs(suites):
    for suite in suites:
        yield from suite.get("specs", [])
        yield from _specs(suite.get("suites", []))


def import_playwright(cases_path: Path, mapping_path: Path, report_path: Path, root: Path) -> dict:
    mapping_path = safe_file(root, mapping_path)
    report_path = safe_file(root, report_path)
    cases = {c["id"]: c for c in read(cases_path)["test_cases"]}
    mapping = read(mapping_path)
    report = read(report_path)
    if not isinstance(report.get("suites"), list) or not isinstance(report.get("stats"), dict):
        raise ValueError("Not a native Playwright JSON report")
    tests = {}
    for spec in _specs(report["suites"]):
        for test in spec.get("tests", []):
            key = (spec.get("file"), spec.get("title"), test.get("projectName"))
            tests.setdefault(key, []).append(test)
    rows = []
    seen = set()
    selected = set()
    for binding in mapping["bindings"]:
        key = (binding["file"], binding["title"], binding["project"])
        matches = tests.get(key, [])
        if len(matches) != 1 or key in selected:
            raise ValueError(f"Ambiguous, absent or reused native test: {key}")
        selected.add(key)
        case = cases[binding["test_case_id"]]
        point = unique_point(case, binding)
        identity = (case["id"], point)
        if identity in seen:
            raise ValueError("Multiple bindings to one Test Point; aggregate variants explicitly before publication")
        seen.add(identity)
        if case.get("revision") is None or binding["case_digest"] != case_digest(case):
            raise ValueError("Missing revision or stale case binding")
        test = matches[0]
        attempts = test.get("results") or []
        status = "NOT_RUN"
        failed_step = None
        observed = ""
        step_records = []
        # Exact step titles are an explicit mapping, not generated assertions.
        expected_steps = binding["step_titles"]
        if (not expected_steps or len(expected_steps) != len(case["steps"])
                or len(set(expected_steps)) != len(expected_steps)
                or any(not isinstance(s, str) or not s.strip() for s in expected_steps)):
            raise ValueError("Binding must map each ordered TC step to a distinct native test.step")
        unresolved = (any(s.get("kind") == "shared_steps" for s in case["steps"])
                      or bool(case.get("parameters") or case.get("parameter_values")
                              or (case.get("execution") or {}).get("variants")))
        if attempts:
            last = attempts[-1]
            actual_steps = last.get("steps") or []
            actual_titles = [s.get("title") for s in actual_steps]
            step_records = [{"index": i + 1, "title": s.get("title"),
                             "error": bool(s.get("error"))} for i, s in enumerate(actual_steps)]
            if last.get("status") == "passed" and test.get("expectedStatus") == "passed":
                if (not unresolved and actual_titles == expected_steps and not any(s["error"] for s in step_records)
                        and not report.get("errors") and len(attempts) == 1 and test.get("status") == "expected"):
                    status = "INCONCLUSIVE"
                    observed = "Runner passed; JSON step titles alone do not verify actions or assertions"
                else:
                    status = "INCONCLUSIVE"
            elif last.get("status") in ("failed", "timedOut"):
                # A runner failure alone does not prove a product defect.
                status = "INCONCLUSIVE"
                observed = "Native runner failed; agent must diagnose product versus harness"
                for i, step in enumerate(actual_steps):
                    if i < len(expected_steps) and step.get("title") == expected_steps[i] and step.get("error"):
                        failed_step = i + 1
                        break
            elif last.get("status") == "skipped":
                status = "SKIPPED"
            else:
                status = "ABORTED"
        row = {"test_case_id": case["id"], "test_point_id": point, "test_case_revision": case["revision"],
               "configuration_id": next(p["configuration_id"] for p in case["point_assignments"] if p["id"] == point),
               "engine": "playwright", "status": status, "observed": observed,
               "runner_status": attempts[-1].get("status") if attempts else None,
               "steps": step_records, "attempt_statuses": [a.get("status") for a in attempts],
               "duration_ms": sum(a.get("duration", 0) for a in attempts), "artifacts": []}
        if failed_step is not None:
            row["failed_step"] = failed_step
        rows.append(row)
    if not rows:
        raise ValueError("No native test bindings")
    return {"schema_version": "0.2", "results": rows,
            "native_receipt": {"engine": "playwright", "mapping": str(mapping_path),
                               "report": str(report_path), "mapping_sha256": hashlib.sha256(mapping_path.read_bytes()).hexdigest(),
                               "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest()}}


def verify_for_publication(cases_path: Path, results: dict, root: Path) -> None:
    """Fail closed on unbound outcomes. A receipt verifies native report consistency, not oracle quality."""
    cases = {c["id"]: c for c in read(cases_path)["test_cases"]}
    if not results.get("results"):
        raise ValueError("No results selected")
    receipt = results.get("native_receipt")
    native = {}
    if receipt:
        if receipt.get("engine") != "playwright":
            raise ValueError("Unsupported native receipt engine")
        regenerated = import_playwright(cases_path, Path(receipt["mapping"]), Path(receipt["report"]), root)
        if regenerated["native_receipt"] != receipt:
            raise ValueError("Native evidence changed")
        native = {(r["test_case_id"], r["test_point_id"]): r for r in regenerated["results"]}
    seen = set()
    for result in results["results"]:
        case = cases[int(result["test_case_id"])]
        point = unique_point(case, result)
        key = (case["id"], point)
        if key in seen:
            raise ValueError("Duplicate Test Point outcome")
        seen.add(key)
        if result.get("test_case_revision") != case.get("revision") or case.get("revision") is None:
            raise ValueError("Result revision missing or stale")
        status = result.get("status")
        if status not in {"PASS", "FAIL", "BLOCKED", "ERROR", "MANUAL_REQUIRED", "NOT_RUN", "SKIPPED", "INCONCLUSIVE", "ABORTED"}:
            raise ValueError("Expected exact canonical outcome")
        baseline = native.get(key)
        if status in ("PASS", "FAIL"):
            # No qualified assertion/diagnosis receipt yet. Never promote a native JSON pass.
            if not baseline or baseline["status"] != status:
                raise ValueError("PASS/FAIL needs verified native runner evidence; FAIL diagnosis publication not yet supported")
            if any(result.get(k) != baseline.get(k) for k in ("steps", "engine", "attempt_statuses", "duration_ms", "configuration_id")):
                raise ValueError("Native result was changed")
            metadata = case.get("ftd_metadata") or {}
            if case.get("ftd_metadata_issues") or (metadata and metadata.get("status") != "READY"):
                raise ValueError("FTD metadata requires review before a normative verdict")
        for artifact in result.get("artifacts") or []:
            if not isinstance(artifact, dict) or artifact.get("reviewed_for_secrets") is not True:
                raise ValueError("Each attachment needs explicit privacy review")
            path = safe_file(root, Path(artifact["path"]))
            if hashlib.sha256(path.read_bytes()).hexdigest() != artifact.get("sha256"):
                raise ValueError("Attachment digest mismatch")
