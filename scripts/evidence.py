"""Native runner readback, explicit identity and confined evidence. No semantic inference."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from ado import resolve_point_assignments
import native_evidence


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


def import_playwright(cases_path: Path, mapping_path: Path, report_path: Path | None, root: Path,
                      evidence_path: Path | None = None, review_path: Path | None = None,
                      automation_root: Path | None = None, attestation_paths: list[Path] | None = None) -> dict:
    mapping_path = safe_file(root, mapping_path)
    cases = {c["id"]: c for c in read(cases_path)["test_cases"]}
    mapping = read(mapping_path)
    if isinstance(mapping, dict) and mapping.get("schema") == native_evidence.BINDING_SCHEMA:
        if evidence_path is None:
            raise ValueError("fte.binding.v2 requires --evidence from the FTE evidence reporter")
        return native_evidence.import_v2(
            cases, mapping_path, mapping, safe_file(root, evidence_path),
            safe_file(root, review_path) if review_path else None,
            safe_file(root, report_path) if report_path else None, root, automation_root,
            case_digest, unique_point, [safe_file(root, p) for p in attestation_paths or []])
    if report_path is None:
        raise ValueError("Legacy bindings require the native JSON --report")
    report_path = safe_file(root, report_path)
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


def verified_instances(cases_path: Path, results: dict, root: Path) -> dict:
    """Rows whose PASS/FAIL is reproduced from the bound v2 native evidence, keyed by (case, point).

    Empty when there is no v2 receipt or regeneration fails: nothing is verified by assertion.
    """
    receipt = results.get("native_receipt") or {}
    if receipt.get("schema") != native_evidence.BINDING_SCHEMA:
        return {}
    at = lambda key: (root / receipt[key]) if receipt.get(key) else None  # noqa: E731
    try:
        regenerated = import_playwright(cases_path, at("mapping"), at("report"), root,
                                        evidence_path=at("evidence"), review_path=at("review"),
                                        attestation_paths=[root / a["review"] for a in receipt.get("attestations") or []])
    except (ValueError, OSError, KeyError, TypeError):
        return {}
    if regenerated["native_receipt"] != receipt:
        return {}
    claimed = {native_evidence.instance_key(r): r for r in results.get("results") or []}
    verified = {}
    for row in regenerated["results"]:
        key = native_evidence.instance_key(row)
        mine = claimed.get(key)
        if (row["status"] in ("PASS", "FAIL") and row["verification"]["level"] == "ASSERTION_VERIFIED" and mine
                and all(mine.get(k) == row.get(k) for k in row if k != "artifacts")):
            verified[key] = row
    return verified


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
        if receipt.get("schema") == native_evidence.BINDING_SCHEMA:
            at = lambda key: (root / receipt[key]) if receipt.get(key) else None  # noqa: E731
            regenerated = import_playwright(cases_path, at("mapping"), at("report"), root,
                                            evidence_path=at("evidence"), review_path=at("review"),
                                        attestation_paths=[root / a["review"] for a in receipt.get("attestations") or []])
        else:
            regenerated = import_playwright(cases_path, Path(receipt["mapping"]), Path(receipt["report"]), root)
        if regenerated["native_receipt"] != receipt:
            raise ValueError("Native evidence changed")
        native = {(r["test_case_id"], r["test_point_id"]): r for r in regenerated["results"]}
    seen = set()
    for result in results["results"]:
        if result.get("variant_row"):
            raise ValueError("A variant-row result is not an Azure Test Point outcome; it is reported locally only")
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
        if baseline and receipt and receipt.get("schema") == native_evidence.BINDING_SCHEMA:
            if any(result.get(k) != baseline.get(k) for k in baseline if k != "artifacts"):
                raise ValueError("Native result was changed")
        if status in ("PASS", "FAIL") and baseline and baseline.get("verification", {}).get("level") == "ASSERTION_VERIFIED":
            if not native_evidence.NORMATIVE_PUBLICATION_ENABLED:
                raise ValueError("Assertion-verified PASS/FAIL is available locally; normative publication "
                                 "is disabled in this candidate pending separate release approval")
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
