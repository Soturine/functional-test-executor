"""Build a review packet from any FTE workspace: automation sources, the cases, native steps and the review template.

    python qualification/agentic/packet.py --cases C --evidence E --template T --automation-root DIR --out PACKET
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("cases", "evidence", "template", "automation-root", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    cases = {c["id"]: c for c in json.loads(args.cases.read_text(encoding="utf-8"))["test_cases"]}
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    template = json.loads(args.template.read_text(encoding="utf-8"))
    sources = {p.relative_to(args.automation_root).as_posix(): p.read_text(encoding="utf-8")
               for p in sorted(args.automation_root.rglob("*")) if p.is_file() and p.suffix in (".js", ".ts", ".cjs", ".mjs")}
    items = []
    for test in evidence["tests"]:
        attempt = test["attempts"][-1]
        items.append({"native_title": test["title"], "native_status": attempt["status"],
                      # test annotations carry what the automation recorded (actor, build, observed values)
                      "annotations": attempt.get("annotations") or test.get("annotations") or [],
                      "native_steps": [{k: s.get(k) for k in ("seq", "parent_seq", "title", "category", "error", "source")}
                                       for s in attempt["steps"] if s["category"] in ("test.step", "expect", "pw:api", "hook")]})
    args.out.write_text(json.dumps({"automation_sources": sources,
                                    "test_cases": [cases[i["test_case_id"]] for i in template["items"]],
                                    "executions": items, "review_template": template}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
