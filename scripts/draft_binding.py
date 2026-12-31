"""Draft of an `fte.binding.v2` mapping from what the runner recorded and the cases that were run.

The names already carry the links: a test title starts with its case id (`TC-003 ...`), a native step with the index
of the written step (`2: ...`) and an assertion with its id (`[A2.1]`). This module copies those links and nothing
else. Whatever the names do not settle is listed in `draft.to_resolve`; it is never guessed, and an incomplete test is
left out of the bindings. The draft states which test ran for which case, not whether it is faithful: that stays with
the review.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

ASSERTION = re.compile(r"\[(A(\d+)\.\d+)\]")
STEP = re.compile(r"(\d+):\s")


def _aliases(cases: list[dict[str, Any]]) -> dict[str, set[int]]:
    names: dict[str, set[int]] = {}
    for case in cases:
        for name in {str((case.get("ftd") or {}).get("case_id") or ""), f"TC-{case['id']}", str(case["id"])} - {""}:
            names.setdefault(name.casefold(), set()).add(case["id"])
    return names


def _observed(test: dict[str, Any]) -> tuple[dict[int, list[str]], dict[int, list[str]]]:
    """Native step titles and assertion ids per written step index, from every attempt."""
    titles: dict[int, list[str]] = {}
    checks: dict[int, list[str]] = {}
    for attempt in test.get("attempts") or []:
        for step in attempt.get("steps") or []:
            title = str(step.get("title") or "")
            if step.get("category") == "test.step" and (match := STEP.match(title)):
                known = titles.setdefault(int(match[1]), [])
                if title not in known:
                    known.append(title)
            if step.get("category") == "expect":
                for name, index in ASSERTION.findall(title):
                    if name not in checks.setdefault(int(index), []):
                        checks[int(index)].append(name)
    return titles, checks


def _point(case: dict[str, Any], project: str, single_project: bool) -> dict[str, Any] | None:
    points = case.get("point_assignments") or []
    named = [p for p in points if p.get("configuration_name") == project]
    if len(named) == 1:
        return named[0]
    return points[0] if len(points) == 1 and single_project else None


def draft(cases_doc: dict[str, Any], evidence_path: Path, *, case_digest, origin: str, build: str | None = None,
          previous: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    raw = Path(evidence_path).read_bytes()
    evidence = json.loads(raw.decode("utf-8"))
    cases = {c["id"]: c for c in cases_doc.get("test_cases") or []}
    names = _aliases(list(cases.values()))
    earlier = {(b.get("file"), b.get("title"), b.get("automation_sha256")): b
               for mapping in previous or [] for b in mapping.get("bindings") or []}
    tests = evidence.get("tests") or []
    single = len({t.get("project") for t in tests}) == 1
    bindings: list[dict[str, Any]] = []
    unsettled: list[dict[str, Any]] = []
    configurations: dict[str, str] = {}
    tested = set()  # a test left to resolve is still a test of its case
    for test in tests:
        title = str(test.get("title") or "")
        where = {"file": test.get("file"), "title": title, "project": test.get("project")}

        def leave(reason: str, detail: Any = None) -> None:
            unsettled.append({**where, "reason": reason, **({"detail": detail} if detail else {})})

        token = (title.split() or [""])[0].strip("[](){}:.,-–—").casefold()
        found = names.get(token, set())
        if len(found) != 1:
            leave("CASE_AMBIGUOUS" if found else "TITLE_HAS_NO_CASE_ID", sorted(found))
            continue
        case = cases[next(iter(found))]
        tested.add(case["id"])
        if case.get("iterations") or case.get("variant_rows"):
            leave("CHOOSE_ITERATION_OR_VARIANT_ROW", case["id"])
            continue
        point = _point(case, str(test.get("project")), single)
        if point is None:
            leave("CHOOSE_TEST_POINT", [p.get("id") for p in case.get("point_assignments") or []])
            continue
        sha = (evidence.get("sources") or {}).get(test.get("file"))
        titles, checks = _observed(test)
        written = [s["index"] for s in case.get("steps") or []]
        repeated = sorted(i for i, t in titles.items() if len(t) > 1)
        extra = sorted(set(titles) - set(written))
        missing = [i for i in written if i not in titles]
        unchecked = [s["index"] for s in case.get("steps") or []
                     if str(s.get("expected") or "").strip() and not checks.get(s["index"])]
        steps = [{"index": i, "native_step": titles[i][0], "assertions": checks.get(i, [])}
                 for i in written if i in titles]
        if repeated or extra:
            leave("STEP_TITLES_DO_NOT_MATCH_THE_CASE", {"repeated": repeated, "not_in_case": extra})
            continue
        stopped = not any(a.get("status") == "passed" for a in test.get("attempts") or [])
        if stopped or missing or unchecked:
            # a run that stopped early shows only part of the test: an earlier mapping of the same script completes it
            known = earlier.get((test.get("file"), title, sha))
            if not known or known.get("case_digest") != case_digest(case):
                leave("RUN_STOPPED_EARLY" if stopped else "STEPS_OR_ASSERTIONS_NOT_OBSERVED",
                      {"steps": missing, "expected_results_without_assertion": unchecked})
                continue
            steps = known["steps"]
        described = {d.get("name") for d in case.get("test_data") or [] if isinstance(d, dict)}
        actors = sorted({str(a.get("description")) for attempt in test.get("attempts") or []
                         for a in attempt.get("annotations") or [] if a.get("type") == "fte:actor"})
        if strangers := [a for a in actors if a not in described]:
            leave("ACTOR_NOT_IN_THE_CASE", strangers)  # informative: the binding is kept, the actor is not declared
        configurations[str(point.get("configuration_id"))] = str(test.get("project"))
        bindings.append({"test_case_id": case["id"], "test_point_id": point["id"], "iteration": None,
                         "case_digest": case_digest(case), "automation_sha256": sha, **where,
                         **({"actor": [a for a in actors if a in described]} if set(actors) & described else {}),
                         "steps": steps})
    return {"schema": "fte.binding.v2", "configurations": configurations,
            "environment": {"base_url_origin": origin, **({"build": build} if build else {})}, "bindings": bindings,
            "draft": {"evidence_sha256": hashlib.sha256(raw).hexdigest(), "to_resolve": unsettled,
                      "cases_without_a_test": sorted(set(cases) - tested),
                      "rule": "Copied from titles, step numbers and assertion ids. Resolve what is listed; the review "
                              "still judges whether each test is faithful to its case."}}
