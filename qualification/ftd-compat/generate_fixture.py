"""Regenerate the FTD producer wire fixture from an FTD checkout (synthetic payloads only).

Usage: python -I qualification/ftd-compat/generate_fixture.py PATH_TO_FTD_SCRIPTS_DIR OUT.json COMMIT

The fixture records the exact producer function output so FTE consumer tests exercise the real
wire format (System.Description metadata block, tags, Steps XML) instead of a hand-written copy.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PAYLOADS = [
    ("canonical:TC-001", {
        "ftd_id": "TC-001", "title": "Librarian adds a book and it persists in the catalog",
        "status": "READY", "source_kind": "CANONICAL", "priority": "HIGH",
        "automation": {"suitability": "AUTOMATABLE", "readiness": "READY", "readiness_blockers": [],
                       "layer": "UI", "tool_hint": "playwright"},
        "question_refs": [], "trace_refs": {"requirements": ["REQ-CAT-01"], "related_test_cases": []},
        "preconditions": ["LIB_ADA is signed out.", "Catalog fixture CATALOG_BASE is loaded."],
        "test_data": [{"name": "LIB_ADA", "description": "librarian account"},
                      {"name": "BOOK_NEW", "description": "title 'Synthetic Tides', ISBN 9780000000017"}],
        "cleanup": ["Reset the catalog fixture."],
        "execution": {"state_contract": "REQUIRES_FIXTURE_RESET",
                      "variants": [{"kind": "UI_LAYOUT", "description": "standard and compact layouts"}],
                      "request_contract": {}},
        "steps": [{"action": "Sign in as LIB_ADA.", "expected_result": "The catalog page is shown for the librarian."},
                  {"action": "Add BOOK_NEW using the new book form.", "expected_result": "A confirmation names 'Synthetic Tides'."},
                  {"action": "Reload the catalog page.", "expected_result": "'Synthetic Tides' is listed with ISBN 9780000000017."}],
        "tags": ["catalog"],
    }),
    ("canonical:TC-002", {
        "ftd_id": "TC-002", "title": "Reservation policy for available books",
        "status": "NEEDS_REVIEW", "source_kind": "CANONICAL", "priority": "MEDIUM",
        "automation": {"suitability": "AUTOMATABLE", "readiness": "NOT_READY",
                       "readiness_blockers": ["OPEN_QUESTION"], "layer": "UI", "tool_hint": "playwright"},
        "question_refs": ["Q-007"], "trace_refs": {"requirements": ["REQ-RES-02"], "related_test_cases": []},
        "preconditions": ["MEM_BEN is signed in."], "test_data": [], "cleanup": [],
        "execution": {"variants": []},
        "steps": [{"action": "Open an available book.", "expected_result": "Policy pending question Q-007."}],
        "tags": [],
    }),
    ("canonical:TC-003", {
        "ftd_id": "TC-003", "title": "Handheld scanner checks out a book",
        "status": "BLOCKED_BY_RESOURCE", "source_kind": "CANONICAL", "priority": "LOW",
        "automation": {"suitability": "MANUAL_ONLY", "readiness": "BLOCKED",
                       "readiness_blockers": ["PHYSICAL_SCANNER"], "layer": "DEVICE", "tool_hint": None},
        "question_refs": [], "trace_refs": {"requirements": ["REQ-LOAN-05"], "related_test_cases": []},
        "preconditions": ["Handheld scanner SCANNER_A is paired."], "test_data": [], "cleanup": [],
        "execution": {"required_resources": ["SCANNER_A"],
                      "variants": [{"kind": "PHYSICAL_DEVICE", "description": "scan the barcode with SCANNER_A"}]},
        "steps": [{"action": "Scan the barcode of BOOK_A with SCANNER_A.", "expected_result": "BOOK_A shows ON_LOAN."}],
        "tags": [],
    }),
    ("chaos:run-7:CH-001", {
        "ftd_id": "CH-001", "title": "Exploratory concurrent loan attempt",
        "status": "EXPLORATORY", "source_kind": "CHAOS", "priority": "LOW",
        "automation": {"suitability": "EXPLORATORY", "readiness": "NOT_READY", "readiness_blockers": [],
                       "layer": "API", "tool_hint": None},
        "question_refs": [], "trace_refs": {},
        "preconditions": [], "test_data": [], "cleanup": [],
        "execution": {"request_contract": {"method": "POST", "endpoint": "/api/loans", "body": {"isbn": "9780000000024"}}},
        "steps": [{"action": "Send two loan requests concurrently.", "expected_result": "Observe behavior."}],
        "tags": [],
    }),
]


def main() -> int:
    scripts, out, commit = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    sys.path.insert(0, str(scripts))
    from integrations.azure_devops import work_item_fields  # type: ignore

    cases = [{"export_key": key, "payload": payload, "fields": work_item_fields(payload, key)}
             for key, payload in PAYLOADS]
    document = {"provenance": {"producer": "functional-test-designer", "version": "2.6.0", "commit": commit,
                               "function": "scripts/integrations/azure_devops.py:work_item_fields",
                               "note": "Synthetic payloads; regenerate with this script, never hand-edit."},
                "cases": cases}
    out.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
