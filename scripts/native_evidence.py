"""Assertion-level verification of native Playwright evidence (binding schema fte.binding.v2).

Division of labour:
- The FTE evidence reporter (scripts/playwright/fte-evidence-reporter.cjs) records what the native
  runner executed: attempts, steps, expect events, locations, errors, sources and their digests.
- This module enforces objective identity and completeness: every written step mapped to exactly
  one executed native step, every expected result bound to executed assertions inside that step,
  no tautological, skipped, swallowed, out-of-path or setup-failed evidence, exact configuration,
  target, build, automation revision and case digest. It reports the earliest supported failure
  cause; it never invents a root cause.
- An independent semantic review (schema fte.review.v1) decides oracle fidelity and diagnosis.
  The runtime only checks that the review exists, is bound to the exact digests, is independent
  and covers every step and assertion.

PASS or FAIL results only from objective evidence plus a covering, bound, independent review.
Everything else stays INCONCLUSIVE, ERROR, BLOCKED, SKIPPED or ABORTED. Normative publication
of PASS/FAIL remains disabled by NORMATIVE_PUBLICATION_ENABLED until separately approved.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

BINDING_SCHEMA = "fte.binding.v2"
EVIDENCE_SCHEMA = "fte.native-evidence.v1"
REVIEW_SCHEMA = "fte.review.v1"
NORMATIVE_PUBLICATION_ENABLED = False

ASSERTION_ID = re.compile(r"^\[(A[\w.\-]+)\]")
LITERAL_SUBJECT = re.compile(
    r"expect(?:\.soft)?\(\s*(?:true|false|null|undefined|-?\d+(?:\.\d+)?|'[^']*'|\"[^\"]*\"|`[^`$]*`)\s*[,)]")
SAME_ARGUMENT = re.compile(r"expect(?:\.soft)?\(\s*([\w.$]+)\s*\)\s*\.\s*(?:not\s*\.\s*)?\w+\(\s*\1\s*\)")
TARGET_NOT_FOUND = re.compile(r"element\(s\) not found", re.I)
WAITING_FOR_TARGET = re.compile(r"waiting for (?:locator|getBy|selector)", re.I)
BROWSER_CLOSED = re.compile(r"Target (?:page, context or browser|closed)|browser has disconnected|Browser closed|crash", re.I)
NETWORK = re.compile(r"net::ERR_|ECONNREFUSED|ECONNRESET|ENOTFOUND|EAI_AGAIN")
ACTION_TIMEOUT = re.compile(r"Timeout \d+ms exceeded", re.I)
# Playwright's own titles for a page navigation (1.64: "Navigate"; earlier releases: "page.goto(...)").
# Tool vocabulary, not project vocabulary: it marks where a step opened a URL directly instead of acting
# through the interface. Whether the case allows that is the reviewer's judgment, never this runtime's.
NAVIGATION = re.compile(r"^(?:Navigate\b|page\.goto\()")
MAX_ACTIONS = 40
UNKNOWN = "UNKNOWN"

FAITHFUL = "FAITHFUL"
DIAGNOSES = ("PRODUCT_DEFECT", "HARNESS_DEFECT", "ENVIRONMENT", "TEST_CASE_DEFECT", "UNKNOWN")
SEVERITY = ("FAIL", "ERROR", "ABORTED", "BLOCKED", "INCONCLUSIVE", "MANUAL_REQUIRED", "SKIPPED", "NOT_RUN", "PASS")


def variant_label(row: dict[str, Any] | None) -> str | None:
    """Identity of a declared FTD variant-matrix row (T04): matrix name and values, never a combination."""
    if not row:
        return None
    return f"{row.get('matrix')}: {' / '.join(map(str, row.get('values') or []))}"


def instance_key(result: dict[str, Any]) -> tuple:
    """(case, point, variant row) of a result. A declared row is its own instance with its own verdict."""
    return (int(result["test_case_id"]), result.get("test_point_id"), variant_label(result.get("variant_row")))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _destination_flags(environment: dict[str, Any], signals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Destinations written in the executed spec must be declared by the binding environment: `allowed_origins`
    (list of origins) plus `base_url_origin`. An undeclared destination or credentials in a URL block the result.
    Only literal URLs in the spec file are seen; helper modules and URLs built at run time are not (a limitation)."""
    allowed = environment.get("allowed_origins") or []
    if not isinstance(allowed, list) or not all(isinstance(o, str) for o in allowed):
        raise ValueError("environment.allowed_origins must be a list of origins")
    declared = {o.rstrip("/").lower() for o in allowed + [environment.get("base_url_origin") or ""] if o}
    flags = []
    undeclared = sorted({s["origin"] for s in signals if s.get("kind") == "ABSOLUTE_DESTINATION"
                         and str(s.get("origin", "")).lower() not in declared})
    if undeclared:
        flags.append(_flag("UNDECLARED_DESTINATION", detail=undeclared))
    if any(s.get("kind") == "URL_CREDENTIALS" for s in signals):
        flags.append(_flag("URL_CREDENTIALS_IN_SOURCE"))
    return flags


def _flag(code: str, *, step: int | None = None, detail: Any = None, blocking: bool = True) -> dict[str, Any]:
    item: dict[str, Any] = {"code": code, "blocking": blocking}
    if step is not None:
        item["step"] = step
    if detail is not None:
        item["detail"] = detail
    return item


def is_literal_assertion(source: str | None) -> bool:
    text = source or ""
    return bool(LITERAL_SUBJECT.search(text) or SAME_ARGUMENT.search(text))


def validate_binding(binding: dict[str, Any], case: dict[str, Any]) -> list[dict[str, Any]]:
    """Objective binding completeness against the exact case steps. Returns flags."""
    flags = []
    steps = binding.get("steps")
    if not isinstance(steps, list):
        raise ValueError(f"TC {case['id']}: binding steps must be a list")
    if [s.get("index") for s in steps] != [s["index"] for s in case.get("steps") or []]:
        raise ValueError(f"TC {case['id']}: binding must map every ordered case step exactly once")
    titles = [s.get("native_step") for s in steps]
    if any(not isinstance(t, str) or not t.strip() for t in titles) or len(set(titles)) != len(titles):
        raise ValueError(f"TC {case['id']}: each case step needs a distinct native test.step title")
    seen_ids: set[str] = set()
    for bound, written in zip(steps, case["steps"]):
        if written.get("kind") == "shared_steps":
            flags.append(_flag("SHARED_STEPS_UNRESOLVED", step=written["index"]))
        ids = bound.get("assertions") or []
        if not isinstance(ids, list) or any(not isinstance(i, str) or not re.fullmatch(r"A[\w.\-]+", i) for i in ids):
            raise ValueError(f"TC {case['id']}: assertion ids must look like A1.1")
        if seen_ids & set(ids) or len(set(ids)) != len(ids):
            raise ValueError(f"TC {case['id']}: assertion ids must be unique within a binding")
        seen_ids.update(ids)
        if str(written.get("expected") or "").strip() and not ids:
            flags.append(_flag("ASSERTION_MISSING_FOR_EXPECTED_RESULT", step=written["index"]))
    return flags


def _ancestors(step: dict[str, Any], by_seq: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    chain = []
    parent = step.get("parent_seq")
    while parent is not None and parent in by_seq:
        chain.append(by_seq[parent])
        parent = by_seq[parent].get("parent_seq")
    return chain


def _top(step: dict[str, Any], by_seq: dict[int, dict[str, Any]]) -> dict[str, Any]:
    chain = _ancestors(step, by_seq)
    return chain[-1] if chain else step


def classify_failure(step: dict[str, Any] | None, attempt: dict[str, Any],
                     by_seq: dict[int, dict[str, Any]]) -> str:
    """Earliest supported failure category from native facts only."""
    if step is None:
        return "TEST_TIMEOUT" if attempt.get("status") == "timedOut" else "UNCLASSIFIED_ERROR"
    categories = {step.get("category")} | {a.get("category") for a in _ancestors(step, by_seq)}
    message = (step.get("error") or {}).get("message") or ""
    if categories & {"hook", "fixture"}:
        titles = {step.get("title")} | {a.get("title") for a in _ancestors(step, by_seq)}
        return "CLEANUP_FAILED" if "After Hooks" in titles else "SETUP_FAILED"
    if BROWSER_CLOSED.search(message):
        return "BROWSER_CLOSED"
    if NETWORK.search(message):
        return "NETWORK_ERROR"
    if step.get("category") == "expect":
        return "ASSERTION_TARGET_NOT_FOUND" if TARGET_NOT_FOUND.search(message) else "ASSERTION_FAILED"
    if step.get("category") == "pw:api":
        return "LOCATOR_TIMEOUT" if ACTION_TIMEOUT.search(message) and WAITING_FOR_TARGET.search(message) else "ACTION_ERROR"
    return "UNCLASSIFIED_ERROR"


def analyze_attempt(attempt: dict[str, Any], binding: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    steps = attempt.get("steps") or []
    by_seq = {s["seq"]: s for s in steps}
    children: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for item in steps:
        children[item.get("parent_seq")].append(item)
    flags: list[dict[str, Any]] = []
    top_steps = [s for s in steps if s.get("category") == "test.step" and s.get("parent_seq") is None]
    bound_steps = binding["steps"]
    title_to_index = {b["native_step"]: b["index"] for b in bound_steps}
    executed_order = []
    step_records = []
    for bound in bound_steps:
        index = bound["index"]
        occurrences = [s for s in top_steps if s.get("title") == bound["native_step"]]
        record = {"index": index, "native_step": bound["native_step"], "executed": False, "error": None,
                  "assertions": [], "actions": []}
        if not occurrences:
            flags.append(_flag("STEP_NOT_EXECUTED", step=index))
        elif len(occurrences) > 1:
            flags.append(_flag("STEP_DUPLICATED", step=index))
        else:
            native = occurrences[0]
            executed_order.append((native["seq"], index))
            record["executed"] = "skip" not in (native.get("annotations") or [])
            record["error"] = (native.get("error") or {}).get("message")
            if "skip" in (native.get("annotations") or []):
                flags.append(_flag("STEP_SKIPPED", step=index))
            subtree = _subtree(native["seq"], children)
            if not any(s.get("category") in ("pw:api", "expect") for s in subtree):
                flags.append(_flag("EMPTY_STEP", step=index))
            # The native actions inside the step, in order, for the reviewer (JF-01). Objective facts only.
            actions = [s.get("title") for s in sorted(subtree, key=lambda s: s["seq"]) if s.get("category") == "pw:api"]
            record["actions"] = actions[:MAX_ACTIONS] + (["..."] if len(actions) > MAX_ACTIONS else [])
            if any(NAVIGATION.match(a or "") for a in actions):
                flags.append(_flag("STEP_NAVIGATES", step=index, blocking=False))
        step_records.append(record)
    if [i for _, i in sorted(executed_order)] != sorted(i for _, i in executed_order):
        flags.append(_flag("STEP_ORDER_MISMATCH"))
    for native in top_steps:
        if native.get("title") not in title_to_index:
            flags.append(_flag("UNMAPPED_NATIVE_STEP", detail=native.get("title")))
    for item in steps:
        if item.get("parent_seq") is None and item.get("category") == "pw:api":
            flags.append(_flag("UNMAPPED_ACTION", detail=item.get("title"), blocking=False))

    expects = [s for s in steps if s.get("category") == "expect"]
    by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in expects:
        match = ASSERTION_ID.match(item.get("title") or "")
        if match:
            by_id[match.group(1)].append(item)
        elif is_literal_assertion(item.get("source")):
            flags.append(_flag("LITERAL_ASSERTION_UNBOUND", detail=item.get("line"), blocking=False))
    bound_ids = set()
    for bound, record in zip(bound_steps, step_records):
        for aid in bound.get("assertions") or []:
            bound_ids.add(aid)
            occurrences = by_id.get(aid, [])
            entry = {"id": aid, "executed": bool(occurrences), "passed": None, "literal": False}
            if not occurrences:
                if record["executed"]:
                    flags.append(_flag("ASSERTION_NOT_EXECUTED", step=bound["index"], detail=aid))
            for occ in occurrences:
                top = _top(occ, by_seq)
                in_setup = any(a.get("category") in ("hook", "fixture") for a in _ancestors(occ, by_seq))
                if top.get("title") != bound["native_step"] or top.get("category") != "test.step" or in_setup:
                    flags.append(_flag("ASSERTION_OUTSIDE_STEP", step=bound["index"], detail=aid))
                if is_literal_assertion(occ.get("source")):
                    entry["literal"] = True
                    flags.append(_flag("TAUTOLOGICAL_ASSERTION", step=bound["index"], detail=aid))
            if occurrences:
                entry["passed"] = not any(o.get("error") for o in occurrences)
            record["assertions"].append(entry)
    for aid in sorted(set(by_id) - bound_ids):
        flags.append(_flag("UNBOUND_ASSERTION_ID", detail=aid, blocking=False))

    for item in steps:
        if item.get("error") and item.get("category") in ("hook", "fixture"):
            phase = {item.get("title")} | {a.get("title") for a in _ancestors(item, by_seq)}
            flags.append(_flag("CLEANUP_FAILED" if "After Hooks" in phase else "SETUP_FAILED", detail=item.get("title")))
    earliest = None
    if attempt.get("status") == "passed":
        for item in steps:
            if item.get("error"):
                flags.append(_flag("SWALLOWED_ERROR", step=title_to_index.get(_top(item, by_seq).get("title")),
                                   detail=item.get("title")))
    else:
        failing = [s for s in steps if s.get("error")]
        leaves = [s for s in failing if not any(c.get("error") for c in children.get(s["seq"], []))]
        leaf = min(leaves, key=lambda s: s["seq"]) if leaves else None
        category = classify_failure(leaf, attempt, by_seq)
        top = _top(leaf, by_seq) if leaf else None
        match = ASSERTION_ID.match((leaf or {}).get("title") or "")
        earliest = {"category": category, "native_step": (top or {}).get("title"),
                    "step": title_to_index.get((top or {}).get("title")) if top and top.get("category") == "test.step" else None,
                    "assertion": match.group(1) if match else None,
                    "message": ((leaf or {}).get("error") or {}).get("message") or "; ".join(attempt.get("errors") or [])}
    return {"flags": flags, "steps": step_records, "earliest_failure": earliest}


def _subtree(seq: int, children: dict[Any, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    result, pending = [], list(children.get(seq, []))
    while pending:
        item = pending.pop()
        result.append(item)
        pending.extend(children.get(item["seq"], []))
    return result


def load_review(path: Path | None) -> tuple[dict[tuple[int, int, Any], dict[str, Any]], dict[str, Any] | None]:
    if path is None:
        return {}, None
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema") != REVIEW_SCHEMA:
        raise ValueError("Review must use schema fte.review.v1")
    reviewer = document.get("reviewer")
    if not isinstance(reviewer, dict) or not reviewer.get("identity") or not isinstance(reviewer.get("independent_of_author"), bool):
        raise ValueError("Review needs reviewer identity and an explicit independent_of_author boolean")
    items = {}
    for item in document.get("items") or []:
        key = (int(item["test_case_id"]), int(item["test_point_id"]), item.get("iteration"),
               variant_label(item.get("variant_row")))
        if key in items:
            raise ValueError(f"Duplicate review item {key}")
        items[key] = item
    return items, reviewer


def load_attestations(paths: list[Path], root: Path) -> tuple[dict[tuple, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Earlier independent reviews, reused as attestations of the automation's fidelity.

    What a reviewer judges per step and assertion (does this automation faithfully perform and check the
    written case?) depends on the case revision and the automation's bytes, not on one run. An attestation is
    reused only when it is independent, bound to the evidence of its own run, not refused by the reviewer
    (`attest_automation: false`), and, at evaluation time, for the same case digest and automation hash. It never
    carries a verdict or a diagnosis: a failure still needs its own review.
    """
    found: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    receipts = []
    for path in sorted(paths, key=lambda p: p.as_posix()):
        items, reviewer = load_review(path)
        receipts.append({"review": _relative(path, root), "review_sha256": sha256_bytes(path.read_bytes())})
        if not (reviewer or {}).get("independent_of_author"):
            continue
        evidence_file = path.parent / "evidence.json"
        own_bytes = evidence_file.read_bytes() if evidence_file.is_file() else None
        own = sha256_bytes(own_bytes) if own_bytes is not None else None
        # the reviewed run's dependency closures, taken from its evidence (never from the review document)
        try:
            dependencies = (json.loads(own_bytes.decode("utf-8")).get("dependencies") or {}) if own_bytes else {}
        except ValueError:
            dependencies = {}
        for key, item in items.items():
            if item.get("evidence_sha256") == own and item.get("attest_automation") is not False:
                found[key].append({"item": item, "reviewer": reviewer, "source": receipts[-1]["review"],
                                   "dependencies": dependencies})
    return found, receipts


def _diagnosis(item: dict[str, Any] | None) -> Any:
    """Classification of a review item's diagnosis, or None when absent or not an object (flagged elsewhere)."""
    diagnosis = (item or {}).get("diagnosis")
    return diagnosis.get("classification") if isinstance(diagnosis, dict) else None


def review_flags(item: dict[str, Any] | None, reviewer: dict[str, Any] | None, binding: dict[str, Any],
                 digests: dict[str, str], analysis: dict[str, Any], interception: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Check that a semantic review is present, bound, independent and covering. Never judges it."""
    summary = {"present": item is not None, "independent": bool(reviewer and reviewer.get("independent_of_author")),
               "reviewer": (reviewer or {}).get("identity"), "verdict": (item or {}).get("verdict"),
               "diagnosis": _diagnosis(item)}
    if isinstance((item or {}).get("checks"), dict):
        # optional per-check judgement of a consolidated FTD case (one verdict per independent oracle)
        summary["checks"] = {str(k): {"verdict": (v or {}).get("verdict"), "diagnosis": _diagnosis(v)}
                             for k, v in item["checks"].items()}
    if item is None:
        return [_flag("REVIEW_MISSING")], summary
    flags = []
    for key in ("case_digest", "automation_sha256", "evidence_sha256"):
        if item.get(key) != digests[key]:
            flags.append(_flag("REVIEW_STALE", detail=key))
    if not summary["independent"]:
        flags.append(_flag("REVIEW_NOT_INDEPENDENT"))
    assertions = item.get("assertions") or {}
    steps = item.get("steps") or {}
    for bound in binding["steps"]:
        if (steps.get(str(bound["index"])) or {}).get("verdict") != FAITHFUL:
            flags.append(_flag("REVIEW_STEP_NOT_FAITHFUL", step=bound["index"],
                               detail=(steps.get(str(bound["index"])) or {}).get("verdict", "UNREVIEWED")))
        for aid in bound.get("assertions") or []:
            if (assertions.get(aid) or {}).get("verdict") != FAITHFUL:
                flags.append(_flag("REVIEW_ASSERTION_NOT_FAITHFUL", step=bound["index"],
                                   detail=f"{aid}:{(assertions.get(aid) or {}).get('verdict', 'UNREVIEWED')}"))
    if interception and item.get("interception") != "ACCEPTED":
        flags.append(_flag("INTERCEPTION_UNREVIEWED"))
    diagnosis = item.get("diagnosis")
    if diagnosis is not None and (not isinstance(diagnosis, dict) or diagnosis.get("classification") not in DIAGNOSES):
        flags.append(_flag("REVIEW_DIAGNOSIS_INVALID"))
    return flags, summary


def decide(objective: str, analysis: dict[str, Any], flags: list[dict[str, Any]], review: list[dict[str, Any]],
           item: dict[str, Any] | None, attested: bool = False) -> tuple[str, str, list[str]]:
    """(status, verification level, reasons). Conservative: any doubt stays non-normative."""
    blocking = [f for f in flags if f["blocking"]]
    review_blocking = [f for f in review if f["blocking"]]
    verdict = (item or {}).get("verdict")
    diagnosis = _diagnosis(item)
    reasons = [f["code"] for f in blocking]
    if objective == "SKIPPED":
        return "SKIPPED", "RUNNER_ONLY", reasons
    if objective == "INTERRUPTED":
        return "ABORTED", "RUNNER_ONLY", reasons
    if objective == "COMPLETE":
        # An attested automation that ran completely, with every bound assertion executed and passed and no
        # blocking flag, needs no second semantic reading of a clean run.
        if not review_blocking and (verdict == "PASS" or (attested and verdict is None)):
            return "PASS", "ASSERTION_VERIFIED", []
        reasons += [f["code"] for f in review_blocking]
        if verdict and verdict != "PASS":
            reasons.append("REVIEW_DISAGREES_WITH_RUNNER:" + str(verdict))
        return "INCONCLUSIVE", "RUNNER_ONLY", reasons or ["REVIEW_MISSING"]
    if objective == "INCOMPLETE":
        return "INCONCLUSIVE", "RUNNER_ONLY", reasons
    earliest = analysis["earliest_failure"] or {}
    category = earliest.get("category")
    usable = item and not [f for f in review_blocking if f["code"] in ("REVIEW_STALE", "REVIEW_NOT_INDEPENDENT")]
    if usable and diagnosis == "TEST_CASE_DEFECT" and category != "CLEANUP_FAILED":
        # the case no longer describes this build: neither a product failure nor a broken harness
        return "INCONCLUSIVE", "RUNNER_ONLY", ["TEST_CASE_DEFECT"]
    failed_step = earliest.get("step")
    if category in ("ASSERTION_FAILED", "ASSERTION_TARGET_NOT_FOUND") and earliest.get("assertion") and failed_step:
        # Flags that can hide the contradiction are those up to the failing step, except: steps after it
        # naturally did not run; a setup failure would itself have been the earliest failure; a cleanup
        # failure comes after the contradiction (still reported in flags); and assertions after the failing
        # one inside the same step could not run either.
        relevant = [f for f in blocking
                    if (f.get("step") is None or f["step"] <= failed_step)
                    and f["code"] not in ("SETUP_FAILED", "CLEANUP_FAILED")
                    and not (f["code"] == "ASSERTION_NOT_EXECUTED" and f.get("step") == failed_step)]
        bound = earliest["assertion"] in {a for s in analysis["steps"] for a in [x["id"] for x in s["assertions"]]}
        step_review = [f for f in review_blocking if f.get("step") is None or f["step"] <= failed_step]
        if bound and not relevant and not step_review and verdict == "FAIL" and diagnosis == "PRODUCT_DEFECT":
            return "FAIL", "ASSERTION_VERIFIED", []
        if usable:
            if diagnosis == "HARNESS_DEFECT":
                return "ERROR", "RUNNER_ONLY", ["HARNESS_DEFECT"]
            if diagnosis == "ENVIRONMENT":
                return "BLOCKED", "RUNNER_ONLY", ["ENVIRONMENT"]
        return "INCONCLUSIVE", "RUNNER_ONLY", ([f["code"] for f in relevant + step_review] or
                                               ["FAILURE_NOT_DIAGNOSED" if bound else "UNBOUND_ASSERTION_FAILED"])
    # BLOCKED means a dependency prevented execution. A cleanup failure happens after execution, so it
    # stays ERROR whatever the diagnosis; residual state is reported separately.
    if usable and diagnosis == "ENVIRONMENT" and category != "CLEANUP_FAILED":
        return "BLOCKED", "RUNNER_ONLY", [category or "UNCLASSIFIED_ERROR"]
    return "ERROR", "RUNNER_ONLY", [category or "UNCLASSIFIED_ERROR"]


def evaluate_binding(binding: dict[str, Any], case: dict[str, Any], test: dict[str, Any], evidence: dict[str, Any],
                     mapping: dict[str, Any], review_items: dict, reviewer: dict | None, digests: dict[str, str],
                     current_sources: dict[str, str] | None,
                     attestations: dict[tuple, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    flags = validate_binding(binding, case)
    attempts = test.get("attempts") or []
    if not attempts:
        raise ValueError(f"Native test {binding['title']} has no attempts")
    final = attempts[-1]
    analysis = analyze_attempt(final, binding, case)
    flags += analysis["flags"]
    automation = (evidence.get("sources") or {}).get(binding["file"])
    if not binding.get("automation_sha256") or binding["automation_sha256"] != automation:
        flags.append(_flag("STALE_AUTOMATION", detail="binding automation_sha256 differs from executed source"))
    if current_sources is not None and current_sources.get(binding["file"]) != automation:
        flags.append(_flag("AUTOMATION_CHANGED_AFTER_RUN"))
    if evidence.get("global_errors"):
        flags.append(_flag("RUNNER_GLOBAL_ERROR", detail=len(evidence["global_errors"])))
    environment = mapping.get("environment") or {}
    project = next((p for p in evidence.get("projects") or [] if p.get("name") == binding["project"]), {})
    if environment.get("base_url_origin") and project.get("base_url_origin") != environment["base_url_origin"]:
        flags.append(_flag("WRONG_TARGET", detail=project.get("base_url_origin")))
    flags.extend(_destination_flags(environment, (evidence.get("source_signals") or {}).get(binding["file"]) or []))
    if environment.get("build"):
        observed = [a.get("description") for a in final.get("annotations") or [] if a.get("type") == "fte:build"]
        if not observed:
            flags.append(_flag("BUILD_NOT_OBSERVED"))
        elif any(value != environment["build"] for value in observed):
            flags.append(_flag("WRONG_BUILD", detail=observed))
    # JF-02: a declared actor (a role or fixture alias, never a credential) must be observed by the run itself,
    # through an `fte:actor` annotation the automation adds after it has established who is acting.
    actors = [a.get("description") for a in final.get("annotations") or [] if a.get("type") == "fte:actor"]
    declared = binding.get("actor")
    if declared:
        # one actor, or every actor a multi-actor case involves (each observed, nothing else)
        # An actor the binding does not declare is always wrong. A declared actor that never acted blocks only a
        # completed run: a run that failed earlier may legitimately stop before a later actor's step.
        expected = {declared} if isinstance(declared, str) else set(declared)
        if set(actors) - expected:
            flags.append(_flag("WRONG_ACTOR", detail=sorted(set(actors))))
        missing = sorted(expected - set(actors))
        if missing:
            flags.append(_flag("ACTOR_NOT_OBSERVED", detail=missing, blocking=final.get("status") == "passed"))
    signals = (evidence.get("source_signals") or {}).get(binding["file"]) or []
    interception = any(s.get("kind") == "NETWORK_INTERCEPTION" for s in signals)
    statuses = [a.get("status") for a in attempts]
    if final.get("status") == "passed" and any(s != "passed" for s in statuses[:-1]):
        flags.append(_flag("FLAKY_RETRY_PASS", detail=statuses))
    if final.get("status") == "skipped":
        objective = "SKIPPED"
    elif final.get("status") == "interrupted":
        objective = "INTERRUPTED"
    elif final.get("status") == "passed":
        objective = "COMPLETE" if not any(f["blocking"] for f in flags) else "INCOMPLETE"
    else:
        objective = "FAILED"
    key = (case["id"], binding["test_point_id"], binding.get("iteration"), variant_label(binding.get("variant_row")))
    item = review_items.get(key)
    item_digests = dict(digests, automation_sha256=automation or "")
    attested = None
    if item is None:
        current = ((evidence.get("dependencies") or {}).get(binding["file"]) or {})
        for entry in (attestations or {}).get(key, []):
            if entry["item"].get("case_digest") != digests["case_digest"] or not automation \
                    or entry["item"].get("automation_sha256") != automation:
                continue
            prior = (entry["dependencies"] or {}).get(binding["file"]) or {}
            # The spec alone is not the automation: helpers, page objects, fixtures and the runner config it
            # loads must be unchanged too, and both closures must be complete. Otherwise the review is not inherited.
            why = ("NO_DEPENDENCY_CLOSURE" if not prior.get("fingerprint") or not current.get("fingerprint") else
                   "DEPENDENCIES_INCOMPLETE" if not (prior.get("complete") and current.get("complete")) else
                   "DEPENDENCIES_CHANGED" if prior["fingerprint"] != current["fingerprint"] else None)
            if why is None:
                attested = entry
                break
            flags.append(_flag("ATTESTATION_REFUSED", detail=f"{why}:{entry['source']}", blocking=False))
    if attested:
        prior = attested["item"]
        item = {"case_digest": digests["case_digest"], "automation_sha256": automation,
                "evidence_sha256": digests["evidence_sha256"], "verdict": None, "diagnosis": None,
                "steps": prior.get("steps"), "assertions": prior.get("assertions"),
                "interception": prior.get("interception")}
        reviewer = attested["reviewer"]
    review, review_summary = review_flags(item, reviewer, binding, item_digests, analysis, interception)
    review_summary["basis"] = ("ATTESTED_AUTOMATION" if attested else "RUN_REVIEW") if item else None
    if attested:
        review_summary["attested_by"] = attested["source"]
    status, level, reasons = decide(objective, analysis, flags, review, item, attested=bool(attested))
    status, level, reasons, runner_note = _runner_step_rules(case, analysis, flags, review, item, status, level, reasons)
    earliest = analysis["earliest_failure"]
    row: dict[str, Any] = {
        "iteration": binding.get("iteration"), "status": status, "objective": objective,
        "runner_status": final.get("status"), "attempt_statuses": statuses,
        "duration_ms": sum(int(a.get("duration_ms") or 0) for a in attempts),
        "steps": analysis["steps"], "flags": flags, "review": review_summary,
        "review_flags": [f["code"] for f in review], "level": level, "reasons": reasons,
        "blocking_flags": [{"code": f["code"], "step": f.get("step")} for f in flags + review if f["blocking"]],
        "earliest_failure": earliest, "native_test": {"file": binding["file"], "title": binding["title"],
                                                      "project": binding["project"]},
        "automation_sha256": automation,
        **({"runner_step": runner_note} if runner_note else {}),
        "execution_context": _execution_context(binding, final, evidence, environment, project, attempts),
    }
    if earliest and earliest.get("step"):
        written = next((s for s in case["steps"] if s["index"] == earliest["step"]), {})
        row.update(failed_step=earliest["step"], expected=written.get("expected"), actual=earliest.get("message"))
    return row


def _runner_step_rules(case: dict[str, Any], analysis: dict[str, Any], flags: list[dict[str, Any]],
                       review: list[dict[str, Any]], item: dict[str, Any] | None, status: str, level: str,
                       reasons: list[str]) -> tuple[str, str, list[str], dict[str, Any] | None]:
    """FTD runner-only steps (PM-32). A setup step that fails means a precondition or fixture is missing: the
    case is blocked, never failed. A cleanup step that fails is recorded apart and does not change the verdict
    of the canonical steps; the residual state must be reviewed before the next case."""
    roles = {s["index"]: s.get("runner_role") for s in case.get("steps") or []}
    if not any(roles.values()):
        return status, level, reasons, None
    earliest = analysis.get("earliest_failure") or {}
    failed = earliest.get("step")
    bound_review = item is not None and not [f for f in review if f["blocking"] and f["code"] in
                                              ("REVIEW_STALE", "REVIEW_NOT_INDEPENDENT")]
    if failed and roles.get(failed) == "SETUP":
        diagnosis = _diagnosis(item)
        if bound_review and diagnosis == "ENVIRONMENT":
            return "BLOCKED", "RUNNER_ONLY", ["RUNNER_SETUP_STEP_NOT_MET"], {"role": "SETUP", "step": failed}
        return "INCONCLUSIVE", "RUNNER_ONLY", ["RUNNER_SETUP_STEP_NOT_MET"] + [r for r in reasons if r != "FAIL"], \
            {"role": "SETUP", "step": failed}
    if failed and roles.get(failed) == "CLEANUP":
        canonical = {i for i, r in roles.items() if r in ("CANONICAL", "SETUP")}
        steps_ok = all(s["executed"] and not s["error"] and all(a["executed"] and a["passed"] for a in s["assertions"])
                       for s in analysis["steps"] if s["index"] in canonical)
        hidden = [f for f in flags if f["blocking"] and (f.get("step") is None or f["step"] in canonical)
                  and f["code"] not in ("SETUP_FAILED", "CLEANUP_FAILED")]
        review_hidden = [f for f in review if f["blocking"] and (f.get("step") is None or f["step"] in canonical)]
        note = {"role": "CLEANUP", "step": failed, "status": "FAILED",
                "residual_state": "REVIEW_BEFORE_NEXT_CASE", "message": earliest.get("message")}
        if steps_ok and not hidden and not review_hidden and (item or {}).get("verdict") == "PASS":
            flags.append(_flag("RUNNER_CLEANUP_STEP_FAILED", step=failed, blocking=False))
            return "PASS", "ASSERTION_VERIFIED", [], note
        return status, level, reasons, note
    return status, level, reasons, None


def _execution_context(binding: dict[str, Any], final: dict[str, Any], evidence: dict[str, Any],
                       environment: dict[str, Any], project: dict[str, Any], attempts: list) -> dict[str, Any]:
    """Who, where and on what this instance ran (JF-02). A value the run did not observe is UNKNOWN,
    never copied from the declaration."""
    def observed(kind: str) -> Any:
        values = sorted({a.get("description") for a in final.get("annotations") or [] if a.get("type") == kind})
        return values[0] if len(values) == 1 else (values or UNKNOWN)
    declared = binding.get("actor")
    return {"actor": {"declared": (declared if isinstance(declared, str) else sorted(declared)) if declared else UNKNOWN,
                      "observed": observed("fte:actor")},
            "build": {"declared": environment.get("build") or UNKNOWN, "observed": observed("fte:build")},
            "target_origin": {"declared": environment.get("base_url_origin") or UNKNOWN,
                              "observed": project.get("base_url_origin") or UNKNOWN},
            "native_project": binding.get("project"), "browser": project.get("browser_name") or UNKNOWN,
            "browser_channel": project.get("channel") or UNKNOWN,
            "runner": {"playwright": evidence.get("playwright_version") or UNKNOWN,
                       "reporter": evidence.get("reporter_version") or UNKNOWN, "run_nonce": evidence.get("run_nonce")},
            "attempts": len(attempts)}


def aggregate(case: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[str, list[str]]:
    expected = [i["iteration"] for i in case.get("iterations") or []] or [None]
    present = [r["iteration"] for r in rows]
    reasons = []
    if sorted(present, key=str) != sorted(expected, key=str):
        reasons.append("INCOMPLETE_ITERATIONS:" + ",".join(str(i) for i in expected if i not in present))
    statuses = [r["status"] for r in rows]
    if "FAIL" in statuses:
        return "FAIL", reasons
    if reasons:
        return "INCONCLUSIVE", reasons
    worst = min(statuses, key=SEVERITY.index)
    return worst, []


def import_v2(cases: dict[int, dict[str, Any]], mapping_path: Path, mapping: dict[str, Any], evidence_path: Path,
              review_path: Path | None, report_path: Path | None, root: Path, automation_root: Path | None,
              case_digest, unique_point, attestation_paths: list[Path] | None = None) -> dict[str, Any]:
    evidence_bytes = evidence_path.read_bytes()
    evidence = json.loads(evidence_bytes.decode("utf-8"))
    if not isinstance(evidence, dict) or evidence.get("schema") != EVIDENCE_SCHEMA:
        raise ValueError("Not an FTE native evidence document (fte.native-evidence.v1)")
    tests: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for test in evidence.get("tests") or []:
        tests[(test.get("file"), test.get("title"), test.get("project"))].append(test)
    report_status = _native_report_index(report_path) if report_path else None
    review_items, reviewer = load_review(review_path)
    attestations, attestation_receipts = load_attestations(
        [p for p in attestation_paths or [] if review_path is None or p.resolve() != review_path.resolve()], root)
    current_sources = None
    if automation_root is not None:
        current_sources = {}
        for file in evidence.get("sources") or {}:
            candidate = (automation_root / file)
            current_sources[file] = sha256_bytes(candidate.read_bytes()) if candidate.is_file() else None
    configurations = {str(k): v for k, v in (mapping.get("configurations") or {}).items()}
    grouped: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    used = set()
    for binding in mapping.get("bindings") or []:
        native_key = (binding.get("file"), binding.get("title"), binding.get("project"))
        matches = tests.get(native_key, [])
        if len(matches) != 1 or native_key in used:
            raise ValueError(f"Ambiguous, absent or reused native test: {native_key}")
        used.add(native_key)
        case = cases.get(binding.get("test_case_id"))
        if case is None:
            raise ValueError(f"Binding references unknown Test Case {binding.get('test_case_id')}")
        point = unique_point(case, binding)
        point_record = next(p for p in case.get("point_assignments") or [] if p["id"] == point)
        if configurations.get(str(point_record.get("configuration_id"))) != binding["project"]:
            raise ValueError(f"TC {case['id']} point {point}: configuration {point_record.get('configuration_id')} "
                             f"is not mapped to native project {binding['project']!r}")
        if case.get("revision") is None or binding.get("case_digest") != case_digest(case):
            raise ValueError("Missing revision or stale case binding")
        row_bound = binding.get("variant_row")
        declared_rows = {variant_label(r) for r in case.get("variant_rows") or []}
        if row_bound is not None and (not isinstance(row_bound, dict) or variant_label(row_bound) not in declared_rows):
            raise ValueError(f"TC {case['id']}: variant_row is not one of the case's declared rows")
        if row_bound is None and declared_rows:
            raise ValueError(f"TC {case['id']}: the case declares variant rows; bind each run to one declared row")
        label = variant_label(row_bound)
        iteration = binding.get("iteration")
        declared = [i["iteration"] for i in case.get("iterations") or []]
        if (iteration is None) != (not declared) or (iteration is not None and iteration not in declared):
            raise ValueError(f"TC {case['id']}: iteration {iteration!r} does not match the case iterations")
        if report_status is not None:
            attempts = [a.get("status") for a in matches[0].get("attempts") or []]
            if report_status.get(native_key) != attempts:
                raise ValueError(f"Native JSON report disagrees with evidence for {native_key}")
        digests = {"case_digest": binding["case_digest"], "evidence_sha256": sha256_bytes(evidence_bytes)}
        row = evaluate_binding(binding, case, matches[0], evidence, mapping, review_items, reviewer, digests,
                               current_sources, attestations)
        if label:
            row["variant_row"] = {"matrix": row_bound["matrix"], "values": list(row_bound["values"])}
        grouped[(case["id"], point, label)].append(row)
    if not grouped:
        raise ValueError("No native test bindings")
    results = []
    for (case_id, point, label), rows in grouped.items():
        case = cases[case_id]
        iterations = [r["iteration"] for r in rows]
        if len(set(map(str, iterations))) != len(iterations):
            raise ValueError(f"TC {case_id} point {point}: duplicate iteration binding")
        rows.sort(key=lambda r: (r["iteration"] is not None, r["iteration"] or 0))
        status, reasons = aggregate(case, rows)
        head = rows[0] if len(rows) == 1 else next((r for r in rows if r["status"] == status), rows[0])
        point_record = next(p for p in case["point_assignments"] if p["id"] == point)
        result = {"test_case_id": case_id, "test_point_id": point, "test_case_revision": case["revision"],
                  "configuration_id": point_record.get("configuration_id"), "engine": "playwright",
                  "status": status, "runner_status": head["runner_status"],
                  "attempt_statuses": head["attempt_statuses"], "duration_ms": sum(r["duration_ms"] for r in rows),
                  "steps": head["steps"], "observed": "; ".join(reasons + head["reasons"]),
                  "verification": {"level": "ASSERTION_VERIFIED" if all(r["level"] == "ASSERTION_VERIFIED" for r in rows)
                                   and not reasons else "RUNNER_ONLY",
                                   "aggregate_reasons": reasons, "iterations": rows},
                  "artifacts": []}
        for key in ("failed_step", "expected", "actual"):
            if key in head:
                result[key] = head[key]
        if label:
            result["variant_row"] = head["variant_row"]
        ftd = case.get("ftd") or {}
        if ftd.get("ftd_key") and ftd.get("definition_digest"):
            # JF-03: a run of a handoff-derived case reports back to the exact FTD definition
            result["ftd"] = {"export_key": ftd["ftd_key"], "definition_digest": ftd["definition_digest"]}
        results.append(result)
    receipt = {"engine": "playwright", "schema": BINDING_SCHEMA,
               "mapping": _relative(mapping_path, root), "mapping_sha256": sha256_bytes(mapping_path.read_bytes()),
               "evidence": _relative(evidence_path, root), "evidence_sha256": sha256_bytes(evidence_bytes),
               "report": _relative(report_path, root) if report_path else None,
               "report_sha256": sha256_bytes(report_path.read_bytes()) if report_path else None,
               "review": _relative(review_path, root) if review_path else None,
               "review_sha256": sha256_bytes(review_path.read_bytes()) if review_path else None,
               **({"attestations": attestation_receipts} if attestation_receipts else {}),
               "playwright_version": evidence.get("playwright_version"),
               "reporter_version": evidence.get("reporter_version"), "run_nonce": evidence.get("run_nonce"),
               "run_started_at": evidence.get("started_at")}
    return {"schema_version": "0.3", "results": results, "native_receipt": receipt}


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _native_report_index(path: Path) -> dict[tuple, list[str]]:
    report = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(report.get("suites"), list):
        raise ValueError("Not a native Playwright JSON report")
    index: dict[tuple, list[str]] = {}

    def walk(suites):
        for suite in suites:
            for spec in suite.get("specs", []):
                for test in spec.get("tests", []):
                    index[(spec.get("file"), spec.get("title"), test.get("projectName"))] = [
                        r.get("status") for r in test.get("results") or []]
            walk(suite.get("suites", []))
    walk(report["suites"])
    return index


def review_template(cases: dict[int, dict[str, Any]], mapping: dict[str, Any], evidence_path: Path,
                    case_digest, only: set[tuple] | None = None) -> dict[str, Any]:
    """A skeleton for the independent reviewer: digests filled, every verdict UNREVIEWED.

    `only` limits it to the instances that still need judgement (instance keys), so a review is spent on
    failures, changes and ambiguity rather than on clean replays of attested automation."""
    evidence_bytes = evidence_path.read_bytes()
    evidence = json.loads(evidence_bytes.decode("utf-8"))
    items = []
    tests = {(t.get("file"), t.get("title"), t.get("project")): t for t in evidence.get("tests") or []}
    for binding in mapping.get("bindings") or []:
        case = cases[binding["test_case_id"]]
        if only is not None and (case["id"], binding["test_point_id"], binding.get("iteration"),
                                 variant_label(binding.get("variant_row"))) not in only:
            continue
        # The native actions per step, so the reviewer sees whether a step acted through the interface or
        # opened a URL directly (JF-01). Informational: the reviewer judges fidelity against the case.
        test = tests.get((binding.get("file"), binding.get("title"), binding.get("project")))
        actions: dict[int, list] = {}
        if test and test.get("attempts"):
            try:
                analysis = analyze_attempt(test["attempts"][-1], binding, case)
                actions = {s["index"]: s.get("actions", []) for s in analysis["steps"]}
            except (KeyError, TypeError, ValueError):
                actions = {}
        items.append({"test_case_id": case["id"], "test_point_id": binding["test_point_id"],
                      "iteration": binding.get("iteration"),
                      **({"variant_row": binding["variant_row"]} if binding.get("variant_row") else {}),
                      "case_digest": case_digest(case),
                      "automation_sha256": (evidence.get("sources") or {}).get(binding["file"]),
                      "evidence_sha256": sha256_bytes(evidence_bytes), "verdict": "UNREVIEWED",
                      "steps": {str(s["index"]): {"verdict": "UNREVIEWED", "rationale": "",
                                                  "observed_actions": actions.get(s["index"], [])}
                                for s in binding["steps"]},
                      "assertions": {a: {"verdict": "UNREVIEWED", "rationale": ""}
                                     for s in binding["steps"] for a in s.get("assertions") or []},
                      "interception": "NONE", "diagnosis": None,
                      # what the automation itself recorded (actor, build, observed values): evidence for the
                      # reviewer, redacted by the reporter; informational, never read back as a verdict
                      "recorded_annotations": [{"type": x.get("type"), "description": x.get("description")}
                                               for x in ((test or {}).get("attempts") or [{}])[-1].get("annotations")
                                               or []][:MAX_ACTIONS]})
    return {"schema": REVIEW_SCHEMA, "reviewer": {"kind": "agent|human", "identity": "", "independent_of_author": False,
                                                 "limitations": ""}, "items": items}
