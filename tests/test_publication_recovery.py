"""Publication recovery against a stateful mocked Azure with failure injection. No live Azure."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence  # noqa: E402
import publication  # noqa: E402


class LostResponse(RuntimeError):
    pass


class FakeAzure:
    """Applies the remote effect, then optionally loses the response (raises)."""

    def __init__(self):
        self.runs: dict[int, dict] = {}
        self.results: dict[int, list[dict]] = {}
        self.attachments: dict[int, list[dict]] = {}
        self.next_id = 100
        self.lose_after: set[str] = set()
        self.writes: list[str] = []
        self.reverse_post_response = False

    def _id(self):
        self.next_id += 1
        return self.next_id

    def _maybe_lose(self, op):
        self.writes.append(op)
        if op in self.lose_after:
            self.lose_after.discard(op)
            raise LostResponse(op)

    def list_runs(self, plan_id):
        return [dict(r) for r in self.runs.values() if r["plan"] == plan_id]

    def get_run(self, run_id):
        return dict(self.runs[run_id])

    def create_run(self, plan_id, name):
        run_id = self._id()
        self.runs[run_id] = {"id": run_id, "name": name, "plan": plan_id, "state": "InProgress"}
        self.results[run_id] = []
        self._maybe_lose("create_run")
        return run_id

    def list_run_results(self, run_id):
        return [dict(r) for r in self.results[run_id]]

    def add_results(self, run_id, bodies):
        created = []
        for body in bodies:
            item = {"id": self._id(), "testPoint": {"id": int(body["testPoint"]["id"])}, "outcome": body["outcome"]}
            self.results[run_id].append(item)
            self.attachments[item["id"]] = []
            created.append(item)
        self._maybe_lose("add_results")
        return list(reversed(created)) if self.reverse_post_response else created

    def list_result_attachments(self, run_id, result_id):
        return list(self.attachments[result_id])

    def attach_result_file(self, run_id, result_id, path, comment=None):
        self.attachments[result_id].append({"fileName": path.name, "comment": comment})
        self._maybe_lose("attach")
        return {}

    def complete_run(self, run_id):
        self.runs[run_id]["state"] = "Completed"
        self._maybe_lose("complete_run")
        return {}


class PublicationRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        files = []
        for name in ("a.log", "b.log"):
            path = self.root / name
            path.write_text("synthetic " + name, encoding="utf-8")
            files.append({"path": str(path), "kind": "log", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        self.rows = [{"point": 11, "body": {"testPoint": {"id": "11"}, "outcome": "Blocked"}, "artifacts": [files[0]]},
                     {"point": 12, "body": {"testPoint": {"id": "12"}, "outcome": "NotExecuted"}, "artifacts": [files[1]]}]
        self.plan = {"plan_id": 7, "title": "FTE", "complete_run": True}
        self.sha = "f" * 64
        self.receipt = self.root / "receipt.json"
        self.azure = FakeAzure()

    def publish(self):
        return publication.publish(self.azure, self.plan, self.sha, self.rows, self.receipt, evidence.safe_file, self.root)

    def assert_single_clean_state(self):
        self.assertEqual(1, len(self.azure.runs))
        run_id = next(iter(self.azure.runs))
        points = [r["testPoint"]["id"] for r in self.azure.results[run_id]]
        self.assertEqual([11, 12], sorted(points))
        for result in self.azure.results[run_id]:
            self.assertEqual(1, len(self.azure.attachments[result["id"]]))
        self.assertEqual("Completed", self.azure.runs[run_id]["state"])

    def test_clean_publish_then_repeat_is_a_no_op(self):
        first = self.publish()
        self.assertEqual((2, 2), (first["posted_results"], first["uploaded_attachments"]))
        writes = len(self.azure.writes)
        second = self.publish()
        self.assertEqual(writes, len(self.azure.writes), "a repeated publish must not write")
        self.assertEqual((0, 0, 1), (second["posted_results"], second["uploaded_attachments"], second["resumptions"]))
        self.assert_single_clean_state()

    def test_lost_response_at_each_write_is_reconciled_without_duplicates(self):
        for op in ("create_run", "add_results", "attach", "complete_run"):
            with self.subTest(op=op):
                self.azure = FakeAzure()
                self.receipt.unlink(missing_ok=True)
                self.azure.lose_after = {op}
                with self.assertRaises(LostResponse):
                    self.publish()
                self.publish()
                self.assert_single_clean_state()

    def test_local_receipt_loss_adopts_the_tokened_run(self):
        self.azure.lose_after = {"add_results"}
        with self.assertRaises(LostResponse):
            self.publish()
        self.receipt.unlink()
        summary = self.publish()
        self.assertEqual(0, summary["posted_results"])
        self.assert_single_clean_state()

    def test_attachments_follow_read_back_not_response_order(self):
        self.azure.reverse_post_response = True
        self.publish()
        run_id = next(iter(self.azure.runs))
        for result in self.azure.results[run_id]:
            expected = "a.log" if result["testPoint"]["id"] == 11 else "b.log"
            self.assertEqual(expected, self.azure.attachments[result["id"]][0]["fileName"])

    def test_ambiguous_or_conflicting_remote_state_stops(self):
        token = publication.run_token(self.sha)
        for run_id in (1, 2):
            self.azure.runs[run_id] = {"id": run_id, "name": f"x [{token}]", "plan": 7, "state": "InProgress"}
            self.azure.results[run_id] = []
        with self.assertRaisesRegex(publication.ReconciliationRequired, "2 remote runs"):
            self.publish()

    def test_existing_history_is_never_overwritten(self):
        token = publication.run_token(self.sha)
        self.azure.runs[1] = {"id": 1, "name": f"x [{token}]", "plan": 7, "state": "InProgress"}
        self.azure.results[1] = [{"id": 5, "testPoint": {"id": 11}, "outcome": "Passed"}]
        with self.assertRaisesRegex(publication.ReconciliationRequired, "refusing to overwrite"):
            self.publish()
        self.azure.results[1] = [{"id": 5, "testPoint": {"id": 99}, "outcome": "Blocked"}]
        with self.assertRaisesRegex(publication.ReconciliationRequired, "unplanned Test Point"):
            self.publish()

    def test_receipt_of_another_plan_is_refused(self):
        self.receipt.write_text(json.dumps({"schema": publication.RECEIPT_SCHEMA, "plan_sha256": "0" * 64}))
        with self.assertRaises(publication.ReconciliationRequired):
            self.publish()
        self.assertEqual([], self.azure.writes)

    def test_attachment_changed_after_approval_is_refused(self):
        Path(self.rows[0]["artifacts"][0]["path"]).write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "digest changed"):
            self.publish()


if __name__ == "__main__":
    unittest.main()
