"""Synthetic `ftd-execution-handoff/1` package for the Tallyhouse consolidated/variant dogfood (Q-FTD).

NOT FTD producer output: a contract-conformant package written for FTE qualification, so that a real service can
run consolidated checks and declared variant rows end to end. FTD producer conformance is covered separately by
the fixtures generated from FTD's own code (tests/fixtures/ftd_v2_9_0_candidate.json). Deterministic output.

    python qualification/dogfood/api/build_handoff.py   -> qualification/dogfood/api/handoff.json
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def case(number, title, steps, oracle_steps, **extra):
    body = {"title": title, "steps": [{"step": i, "action": a, "expected_result": e} for i, (a, e) in enumerate(steps, 1)],
            **{k: v for k, v in extra.items() if k in ("checks", "continue_after_failure", "test_data", "cleanup")}}
    return {"export_key": f"canonical:TC-{number}", "case_id": f"TC-{number}", "definition_digest": digest(body),
            "title": title, "objective": title, "priority": "HIGH", "test_basis": "ACCEPTANCE",
            "primary_type": "FUNCTIONAL", "status": "READY",
            "execution": {"eligibility": "ELIGIBLE", "blocking_questions": [], "readiness": "READY",
                          "readiness_blockers": [], "automation_suitability": "HIGH", "automation_layer": "API"},
            "preconditions": ["The Tallyhouse service is reset: ITEM_X has unit price 1250 cents and stock 10."],
            "test_data": [{"name": "CLERK_A", "description": "synthetic clerk role allowed to create and cancel orders",
                           "how_to_obtain": "use the synthetic clerk token of the test service"},
                          {"name": "ITEM_X", "description": "catalog item with stock 10 after reset"}],
            "steps": body["steps"], "oracle_steps": oracle_steps, "postconditions": [], "cleanup": [],
            "state_contract": "REQUIRES_FIXTURE_RESET", "restoration": "REQUIRES_FIXTURE_RESET",
            "request_contract": None, "execution_variants": [], "configuration_applicability": None,
            "questions": [], "trace": {"requirement_refs": ["REQ-ORD"], "source_identifiers": [], "source_refs": []},
            "lineage": {"origin": "CANONICAL", "state": "ACTIVE", "aliases": [], "superseded_by": None,
                        "consolidated_into": None, "declared": {}, "maintenance": []},
            **{k: v for k, v in extra.items() if k in ("checks", "continue_after_failure", "variant_rows")}}


CREATE = ("As CLERK_A, create an order for 3 units of ITEM_X.", "The order is created with status OPEN.")
TOTAL = ("Read the created order back by its id.", "The persisted total is 3 times the ITEM_X unit price.")
STOCK = ("Read ITEM_X.", "The ITEM_X stock is 7.")
CHECKS = [{"claim_id": "CLAIM-TOTAL", "step_refs": [2], "failure_domain": "order pricing",
           "expected": TOTAL[1]},
          {"claim_id": "CLAIM-STOCK", "step_refs": [3], "failure_domain": "stock reservation",
           "expected": STOCK[1]}]
ROWS = [{"matrix": "Cancel channel", "axes": ["Channel"], "values": ["Single cancel"], "judged_with": [],
         "evidence": {"source": "docs/orders.md", "reference": "cancel"}},
        {"matrix": "Cancel channel", "axes": ["Channel"], "values": ["Bulk cancel"], "judged_with": [],
         "evidence": {"source": "docs/orders.md", "reference": "bulk cancel"}}]


def main() -> None:
    cases = [
        case(101, "Order creation persists its total and reserves stock", [CREATE, TOTAL, STOCK], [2, 3],
             checks=CHECKS, continue_after_failure=True),
        case(102, "Cancelling an order releases its stock",
             [("As CLERK_A, create an order for 2 units of ITEM_X.", "The order is created and ITEM_X stock is 8."),
              ("Cancel the order through the channel of the variant row.", "Reading the order back shows CANCELLED."),
              ("Read ITEM_X.", "The ITEM_X stock is back to 10.")], [2, 3], variant_rows=ROWS),
        case(103, "Order creation persists its total and reserves stock, stopping at the first failed check",
             [CREATE, TOTAL, STOCK], [2, 3], checks=CHECKS, continue_after_failure=False),
    ]
    package = {"schema": "ftd-execution-handoff/1",
               "producer": {"release": "synthetic, not FTD output",
                            "generator": "qualification/dogfood/api/build_handoff.py"},
               "source": {"run_id": "tallyhouse-synthetic", "canonical_digest": digest(cases), "adr_run_id": None,
                          "effective_digest": digest(cases)},
               "output_locale": "en", "rules": ["identity is export_key + definition_digest, never the title"],
               "variant_matrices": [{"name": "Cancel channel", "axes": ["Channel"], "rows": [
                   {"values": r["values"], "cases": ["TC-102"], "evidence": r["evidence"]} for r in ROWS]}],
               "test_cases": cases}
    package["package_digest"] = digest({k: v for k, v in package.items() if k != "producer"})
    (HERE / "handoff.json").write_text(json.dumps(package, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
