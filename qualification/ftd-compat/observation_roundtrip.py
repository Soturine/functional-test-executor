"""Round trip: execution observations built by FTE's code, validated by FTD's own `contribute`.

Reads the committed v2.9.0 candidate fixture, writes its project context to a temporary folder, builds
observations with `scripts/ftd_context.py` and submits them to FTD's `project_context.contribute` from an
FTD checkout (synthetic data; no install, no network). Records what FTD accepted or refused and checks
that the context file is unchanged afterwards.

Usage: python -I qualification/ftd-compat/observation_roundtrip.py FTD_CHECKOUT OUT.json
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    checkout, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    sys.path[:0] = [str(ROOT / "scripts"), str(checkout / "scripts")]
    import ftd_context  # FTE
    import project_context as pc  # type: ignore  # FTD

    fixture = json.loads((ROOT / "tests" / "fixtures" / "ftd_v2_9_0_candidate.json").read_text(encoding="utf-8"))
    context = fixture["plan_matrix"]["context"]
    verified = {"status": "FAIL", "verification": {"level": "ASSERTION_VERIFIED"}, "test_case_id": 1001,
                "test_point_id": 5001, "test_case_revision": 2, "attempt_statuses": ["failed"]}
    built = {
        "discrepancy": ftd_context.observation(context, "TC-001", "DISCREPANCY",
                                               "The invitation row showed no pending label after sending.",
                                               "fte-roundtrip", environment="synthetic-local",
                                               evidence_refs=["evidence.json#TC-001/step-3"]),
        "impediment": ftd_context.observation(context, "TC-003", "IMPEDIMENT",
                                              "Shared seed accounts were not reset before the case.", "fte-roundtrip"),
        "verified_result": ftd_context.observation(context, "TC-002", "RESULT",
                                                   "Verified failure on the oracle step.", "fte-roundtrip",
                                                   result=verified),
    }
    adr_context = fixture["plan_matrix"]["adr_context"]
    stale = ftd_context.observation(adr_context, "TC-001", "EVIDENCE", "Observed against the ADR round.", "fte-roundtrip")
    record = {"ftd_commit": fixture["producer_commit"], "fte_module": "scripts/ftd_context.py", "cases": {}}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "context.json"
        path.write_text(json.dumps(context, ensure_ascii=False), encoding="utf-8")
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        for name, observation in [*built.items(), ("adr_bound_to_canonical_context", stale)]:
            try:
                written = pc.contribute(path, observation)
                stored = json.loads(written.read_text(encoding="utf-8"))
                again = pc.contribute(path, observation)
                record["cases"][name] = {"accepted": True, "authority": stored["authority"],
                                         "requires_review": stored["requires_review"],
                                         "idempotent": again == written,
                                         "fields_preserved": all(stored.get(k) == v for k, v in observation.items())}
            except pc.ContextError as exc:
                record["cases"][name] = {"accepted": False, "refusal": str(exc)}
        record["context_unchanged"] = hashlib.sha256(path.read_bytes()).hexdigest() == before
    expected = {"discrepancy": True, "impediment": True, "verified_result": True, "adr_bound_to_canonical_context": False}
    record["matches_expectation"] = all(record["cases"][k]["accepted"] is v for k, v in expected.items()) \
        and record["context_unchanged"] and all(c.get("idempotent", True) and c.get("fields_preserved", True)
                                                for c in record["cases"].values())
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"matches_expectation": record["matches_expectation"], "out": str(out)}))
    return 0 if record["matches_expectation"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
