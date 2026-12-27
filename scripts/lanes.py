"""Adaptive, conservative distribution of execution instances over isolated environments (`fte.lanes.v1`).

The agent declares what it knows: the isolated environments it has (`fte.resources.v1`), and what each instance
touches (resources with read/write access, whether it resets its environment, resources outside any environment).
The runtime only applies the rules below and never guesses that two instances are independent:

- An instance without a declaration is exclusive: it runs alone in its environment (unknown is not isolated).
- FTD `restoration: REQUIRES_FIXTURE_RESET` resets the whole environment, so it is exclusive too.
- Inside one environment, two instances conflict when either is exclusive or they share a resource that one writes.
  Conflicting instances run one after the other in that environment. Different isolated environments do not share
  state, so instances there run in parallel.
- A GLOBAL resource (one outside every environment, such as a shared third-party inbox) that one instance writes
  keeps every instance using it in one lane.
- A mandatory predecessor and its dependants share a lane: the dependant needs the state the predecessor left.
- Lanes never exceed the isolated environments or the declared concurrency limit. There is no fixed agent count.
- Estimates: sequential = sum of instance durations + one environment start-up; parallel = the longest lane + the
  slowest start-up (environments start together) + `lane_overhead_seconds` for each extra lane (coordination,
  evidence merging, contention, an extra agent). SEQUENTIAL is recommended when an estimate is missing, or when
  the saving is below `min_saving_ratio` (default 0.2) of the sequential time or below `min_saving_seconds`.
  A plan is not an execution and carries no verdict.
"""
from __future__ import annotations

from typing import Any

SCHEMA = "fte.lanes.v1"
RESOURCES_SCHEMA = "fte.resources.v1"
ACCESS = ("read", "write")


def instance_key(case_id: int, point: Any, iteration: Any, row: dict[str, Any] | None = None) -> str:
    key = f"{case_id}:{'local' if point is None else point}:{'-' if iteration is None else iteration}"
    return key + (f"|{row['matrix']}: {' / '.join(row['values'])}" if row else "")


def instances(cases_doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Every selected execution instance: point x iteration x declared variant row; nothing is combined."""
    found = []
    for case in cases_doc.get("test_cases") or []:
        points = [p["id"] for p in case.get("point_assignments") or []] or [None]
        iterations = [i["iteration"] for i in case.get("iterations") or []] or [None]
        rows = case.get("variant_rows") or [None]
        for point in points:
            for iteration in iterations:
                for row in rows:
                    found.append({"key": instance_key(case["id"], point, iteration, row), "case_id": case["id"],
                                  "point": point, "iteration": iteration, "variant_row": row, "case": case})
    return found


def _validate(resources: dict[str, Any], keys: set[str]) -> None:
    if resources.get("schema") != RESOURCES_SCHEMA:
        raise ValueError(f"Resources must be {RESOURCES_SCHEMA}")
    environments = resources.get("environments")
    if not isinstance(environments, list) or not environments:
        raise ValueError("Declare at least one environment")
    ids = [e.get("id") for e in environments]
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
        raise ValueError("Environment ids must be distinct non-empty strings")
    for env in environments:
        if not isinstance(env.get("isolated"), bool):
            raise ValueError(f"Environment {env.get('id')}: isolated must be true or false")
    limit = resources.get("concurrency_limit")
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ValueError("concurrency_limit must be a positive integer")
    for key, spec in (resources.get("instances") or {}).items():
        if key not in keys and not any(k.split("|")[0] == key for k in keys):
            raise ValueError(f"Resources declare an unknown instance {key}")
        for use in spec.get("uses") or []:
            if use.get("access") not in ACCESS or not isinstance(use.get("resource"), str) or not use["resource"]:
                raise ValueError(f"{key}: each use needs a resource name and access read or write")
            if use.get("scope", "ENVIRONMENT") not in ("ENVIRONMENT", "GLOBAL"):
                raise ValueError(f"{key}: scope must be ENVIRONMENT or GLOBAL")


def _declaration(item: dict[str, Any], resources: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    declared = resources.get("instances") or {}
    spec = declared.get(item["key"]) or declared.get(item["key"].split("|")[0])
    reasons = []
    restoration = ((item["case"].get("handoff") or {}).get("restoration")) or item["case"].get("restoration")
    resets = restoration == "REQUIRES_FIXTURE_RESET"
    if resets:
        reasons.append("FTD restoration REQUIRES_FIXTURE_RESET: resets its environment")
    if spec is None:
        reasons.append("no resource declaration: treated as exclusive")
        return {"exclusive": True, "uses": []}, reasons
    exclusive = bool(spec.get("resets_environment") or spec.get("exclusive") or resets)
    if spec.get("resets_environment"):
        reasons.append("declared to reset its environment")
    return {"exclusive": exclusive, "uses": list(spec.get("uses") or []),
            "estimated_seconds": spec.get("estimated_seconds")}, reasons


def _conflict(a: dict[str, Any], b: dict[str, Any], scope: str) -> bool:
    if scope == "ENVIRONMENT" and (a["exclusive"] or b["exclusive"]):
        return True
    uses_a = {(u["resource"], u["access"]) for u in a["uses"] if u.get("scope", "ENVIRONMENT") == scope}
    uses_b = {(u["resource"], u["access"]) for u in b["uses"] if u.get("scope", "ENVIRONMENT") == scope}
    names = {r for r, _ in uses_a} & {r for r, _ in uses_b}
    return any((n, "write") in uses_a or (n, "write") in uses_b for n in names)


class _Groups:
    def __init__(self, keys):
        self.parent = {k: k for k in keys}

    def find(self, key):
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def plan(cases_doc: dict[str, Any], resources: dict[str, Any] | None = None,
         durations: dict[str, float] | None = None) -> dict[str, Any]:
    items = instances(cases_doc)
    keys = {i["key"] for i in items}
    resources = resources or {"schema": RESOURCES_SCHEMA, "environments": [{"id": "default", "isolated": False}]}
    _validate(resources, keys)
    durations = durations or {}
    facts, reasons = {}, {}
    for item in items:
        facts[item["key"]], reasons[item["key"]] = _declaration(item, resources)
        estimate = facts[item["key"]].get("estimated_seconds")
        if estimate is None:
            estimate = durations.get(item["key"], durations.get(item["key"].split("|")[0]))
        facts[item["key"]]["seconds"] = estimate
    groups = _Groups(keys)
    by_ftd_case = {}
    for item in items:
        ftd_case = ((item["case"].get("ftd") or {}).get("case_id"))
        if ftd_case:
            by_ftd_case.setdefault(ftd_case, []).append(item["key"])
    waits = []
    for item in items:
        order = ((item["case"].get("handoff") or {}).get("execution_order")) or {}
        for before in order.get("mandatory_predecessors") or []:
            targets = by_ftd_case.get(before)
            waits.append({"instance": item["key"], "requires_passed": before,
                          **({} if targets else {"predecessor": "NOT_IN_THIS_SELECTION"})})
            for target in targets or []:
                groups.join(item["key"], target)
                reasons[item["key"]].append(f"same lane as mandatory predecessor {before}")
    ordered = [i["key"] for i in items]
    for n, a in enumerate(ordered):
        for b in ordered[n + 1:]:
            if _conflict(facts[a], facts[b], "GLOBAL"):
                groups.join(a, b)
                reasons[a].append(f"shares a written GLOBAL resource with {b}: same lane")
    environments = [e for e in resources["environments"] if e["isolated"]]
    limit = resources.get("concurrency_limit")
    slots = len(environments) if environments else 1
    if limit:
        slots = min(slots, limit)
    members: dict[str, list[str]] = {}
    for key in ordered:
        members.setdefault(groups.find(key), []).append(key)
    group_list = list(members.values())
    slots = max(1, min(slots, len(group_list)))
    known = all(facts[k]["seconds"] is not None for k in ordered)

    def weight(group):
        return sum(facts[k]["seconds"] or 0 for k in group)

    lanes = [{"environment": (environments[n]["id"] if environments else resources["environments"][0]["id"]),
              "instances": [], "estimated_seconds": 0.0} for n in range(slots)]
    for group in sorted(group_list, key=weight, reverse=True) if known else group_list:
        lane = min(lanes, key=lambda l: (l["estimated_seconds"], len(l["instances"])))
        lane["instances"].extend(group)
        lane["estimated_seconds"] += weight(group)
    for lane in lanes:
        lane["instances"].sort(key=ordered.index)
        # inside one environment every pair that conflicts runs one after the other; the runtime does not
        # interleave anything within a lane
        lane["sequential_within_lane"] = True
    startup = max([float(e.get("startup_seconds") or 0) for e in environments] or [0.0])
    sequential = sum(facts[k]["seconds"] or 0 for k in ordered) + startup
    overhead = float(resources.get("lane_overhead_seconds") or 0)
    makespan = max(l["estimated_seconds"] for l in lanes) + startup + overhead * (len(lanes) - 1)
    saving = sequential - makespan
    threshold = max(float(resources.get("min_saving_seconds") or 0),
                    float(resources.get("min_saving_ratio", 0.2)) * sequential)
    if len(lanes) == 1:
        recommendation, why = "SEQUENTIAL", ("one lane: no isolated environment is declared, or everything shares "
                                             "state" if not environments or len(group_list) == 1 else "one lane")
    elif not known:
        recommendation, why = "SEQUENTIAL", "duration estimates are missing, so a parallel benefit is not shown"
    elif saving <= 0 or saving < threshold:
        recommendation, why = "SEQUENTIAL", (f"estimated saving {saving:.1f}s of {sequential:.1f}s is below the "
                                             f"relevance threshold {threshold:.1f}s for {len(lanes)} lanes")
    else:
        recommendation, why = "PARALLEL_LANES", f"estimated {makespan:.1f}s instead of {sequential:.1f}s"
    if recommendation == "SEQUENTIAL":
        lanes = [{"environment": lanes[0]["environment"], "instances": ordered,
                  "estimated_seconds": round(sequential - startup, 2),
                  "sequential_within_lane": True}]
    return {"schema": SCHEMA, "recommendation": recommendation, "why": why,
            "estimate": {"sequential_seconds": round(sequential, 2) if known else None,
                         "parallel_seconds": round(makespan, 2) if known else None,
                         "environment_startup_seconds": startup, "lane_overhead_seconds": overhead},
            "lanes": lanes, "waits": waits,
            "instances": {k: {"exclusive": facts[k]["exclusive"], "reasons": reasons[k],
                              "estimated_seconds": facts[k]["seconds"]} for k in ordered},
            "rules": ["A plan is not an execution and carries no verdict.",
                      "Unknown is not isolated: an undeclared instance runs alone in its environment.",
                      "Only isolated environments run lanes in parallel; nothing is interleaved inside a lane.",
                      "A mandatory predecessor and its dependants share a lane; a dependant whose predecessor did "
                      "not pass is BLOCKED, not FAIL."]}


def durations_from_results(documents: list[dict[str, Any]]) -> dict[str, float]:
    """Earlier measured durations (seconds) per instance, reused as estimates. The slowest observation wins."""
    found: dict[str, float] = {}
    for document in documents:
        for row in document.get("results") or []:
            key = instance_key(row["test_case_id"], row.get("test_point_id"), row.get("iteration"), row.get("variant_row"))
            for iteration in (row.get("verification") or {}).get("iterations") or []:
                if iteration.get("duration_ms") is not None:
                    found[key] = max(found.get(key, 0.0), iteration["duration_ms"] / 1000)
    return found
