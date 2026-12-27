"""Conservative lane planning over isolated environments (fte.lanes.v1)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import lanes  # noqa: E402


def case(number, ftd=None, predecessors=(), restoration=None, rows=None):
    item = {"id": number, "point_assignments": [{"id": number}], "iterations": [],
            "handoff": {"execution_order": {"mandatory_predecessors": list(predecessors)}, "restoration": restoration}}
    if ftd:
        item["ftd"] = {"case_id": ftd}
    if rows:
        item["variant_rows"] = rows
    return item


CASES = {"test_cases": [case(1, "TC-1"), case(2, "TC-2"), case(3, "TC-3", predecessors=["TC-1"]), case(4, "TC-4")]}
KEYS = ["1:1:-", "2:2:-", "3:3:-", "4:4:-"]


def resources(envs=2, uses=None, **extra):
    return {"schema": "fte.resources.v1",
            "environments": [{"id": f"env-{n}", "isolated": True, "startup_seconds": 1} for n in range(envs)],
            "instances": uses if uses is not None else {k: {"uses": [], "estimated_seconds": 10} for k in KEYS},
            **extra}


def lane_of(document, key):
    return next(n for n, lane in enumerate(document["lanes"]) if key in lane["instances"])


class LaneTests(unittest.TestCase):
    def test_without_declarations_everything_is_exclusive_and_sequential(self):
        document = lanes.plan(CASES)
        self.assertEqual("SEQUENTIAL", document["recommendation"])
        self.assertEqual([KEYS], [l["instances"] for l in document["lanes"]])
        self.assertTrue(all(i["exclusive"] for i in document["instances"].values()))

    def test_isolated_environments_with_declared_independence_run_in_parallel(self):
        document = lanes.plan(CASES, resources())
        self.assertEqual("PARALLEL_LANES", document["recommendation"])
        self.assertEqual(2, len(document["lanes"]))
        self.assertEqual(lane_of(document, "1:1:-"), lane_of(document, "3:3:-"))  # predecessor and dependant
        self.assertLess(document["estimate"]["parallel_seconds"], document["estimate"]["sequential_seconds"])

    def test_lanes_never_exceed_environments_or_the_limit(self):
        self.assertEqual(3, len(lanes.plan(CASES, resources(envs=5))["lanes"]))  # 3 independent groups
        self.assertEqual(1, len(lanes.plan(CASES, resources(envs=5, concurrency_limit=1))["lanes"]))

    def test_a_written_global_resource_keeps_its_users_in_one_lane(self):
        uses = {k: {"uses": [], "estimated_seconds": 10} for k in KEYS}
        uses["2:2:-"]["uses"] = [{"resource": "partner-inbox", "access": "write", "scope": "GLOBAL"}]
        uses["4:4:-"]["uses"] = [{"resource": "partner-inbox", "access": "read", "scope": "GLOBAL"}]
        document = lanes.plan(CASES, resources(envs=4, uses=uses))
        self.assertEqual(lane_of(document, "2:2:-"), lane_of(document, "4:4:-"))
        reads = {k: {"uses": [{"resource": "catalog", "access": "read", "scope": "GLOBAL"}], "estimated_seconds": 10}
                 for k in KEYS}
        self.assertEqual(3, len(lanes.plan(CASES, resources(envs=4, uses=reads))["lanes"]))

    def test_fixture_reset_or_missing_estimates_never_claim_a_benefit(self):
        no_estimates = {k: {"uses": []} for k in KEYS}
        document = lanes.plan(CASES, resources(uses=no_estimates))
        self.assertEqual("SEQUENTIAL", document["recommendation"])
        self.assertIn("estimates are missing", document["why"])
        reset = {"test_cases": [case(1, restoration="REQUIRES_FIXTURE_RESET")]}
        self.assertTrue(lanes.plan(reset, resources(uses={"1:1:-": {"uses": []}}))["instances"]["1:1:-"]["exclusive"])

    def test_a_saving_that_is_not_relevant_gives_sequential(self):
        quick = {k: {"uses": [], "estimated_seconds": 0.5} for k in KEYS}
        slow_envs = resources(uses=quick)
        for env in slow_envs["environments"]:
            env["startup_seconds"] = 10  # paid by both; the 1s saving is under 20% of 12s
        self.assertEqual("SEQUENTIAL", lanes.plan(CASES, slow_envs)["recommendation"])
        costly = resources(lane_overhead_seconds=30)  # e.g. one more agent session per lane
        self.assertEqual("SEQUENTIAL", lanes.plan(CASES, costly)["recommendation"])
        self.assertEqual("PARALLEL_LANES", lanes.plan(CASES, resources(lane_overhead_seconds=2))["recommendation"])

    def test_variant_rows_are_separate_instances_and_shared_environments_do_not_parallelize(self):
        rows = [{"matrix": "Channel", "values": ["A"]}, {"matrix": "Channel", "values": ["B"]}]
        doc = {"test_cases": [case(1, rows=rows)]}
        keys = [i["key"] for i in lanes.instances(doc)]
        self.assertEqual(["1:1:-|Channel: A", "1:1:-|Channel: B"], keys)
        shared = {"schema": "fte.resources.v1", "environments": [{"id": "one", "isolated": False}],
                  "instances": {"1:1:-": {"uses": [], "estimated_seconds": 9}}}
        self.assertEqual("SEQUENTIAL", lanes.plan(doc, shared)["recommendation"])

    def test_estimates_are_reused_from_earlier_results(self):
        earlier = {"results": [{"test_case_id": 1, "test_point_id": 1, "iteration": None,
                                "verification": {"iterations": [{"duration_ms": 4000}]}}]}
        self.assertEqual({"1:1:-": 4.0}, lanes.durations_from_results([earlier]))

    def test_malformed_resources_are_refused(self):
        bad = [{"schema": "x"}, resources(uses={"9:9:-": {}}),
               resources(uses={"1:1:-": {"uses": [{"resource": "r", "access": "delete"}]}}),
               resources(concurrency_limit=0), {"schema": "fte.resources.v1", "environments": [{"id": "a"}]}]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                lanes.plan(CASES, value)


if __name__ == "__main__":
    unittest.main()
