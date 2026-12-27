"""Execution knowledge index (`fte.knowledge.v1`): what FTE learned while executing, retrievable without re-reading.

Not a second knowledge base. FTD's project context (`ftd-project-context/1`) stays the authority for requirements,
oracles, fixtures and flows. FTE reports back only through `ftd-execution-observation/1`. This index is a derived,
rebuildable view of FTE's own artifacts (cases, bindings, results, reviews, journals), keyed like FTD:

- Every entry is bound to the case's `case_digest` and, when the case comes from FTD, to its `export_key` and
  `definition_digest`. Automation entries are also bound to `automation_sha256`.
- `authority` keeps origins apart. SOURCE_OF_RECORD is a pointer to the approved case and is never a copy to edit.
  EXECUTION_OBSERVATION is what a run showed. AUTHOR_CLAIM is not verified. A result never changes an oracle.
- An automation is QUALIFIED for a definition only if an independently reviewed, ASSERTION_VERIFIED result exists
  for that `case_digest` and `automation_sha256`; anything else is a CANDIDATE to review.
- Retrieval re-derives staleness from the current cases: an entry whose digest no longer matches is STALE and is
  left out unless asked for.

Storage is one JSON file. Exact identity keys answer the execution questions, and a word search over the loaded
entries covers the rest; no database, embeddings or graph store.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

SCHEMA = "fte.knowledge.v1"
AUTHORITIES = ("SOURCE_OF_RECORD", "EXECUTION_OBSERVATION", "AUTHOR_CLAIM")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_binding(case: dict[str, Any], case_digest) -> dict[str, Any]:
    ftd = case.get("ftd") or {}
    return {"case_id": case["id"], "case_digest": case_digest(case),
            **({"export_key": ftd.get("ftd_key"), "definition_digest": ftd.get("definition_digest")}
               if ftd.get("definition_digest") else {})}


def _evidence_doc(run: Path) -> dict[str, Any]:
    path = run / "evidence.json"
    try:
        return _read(path) if path.is_file() else {}
    except ValueError:
        return {}


def build(cases_path: Path, runs: list[Path], journals: list[Path] | None = None, *, case_digest,
          automation_roots: dict[str, str] | None = None) -> dict[str, Any]:
    """Collect entries from a cases document and run folders (mapping.json, results.json, optional review.json)."""
    cases_doc = _read(cases_path)
    cases = {c["id"]: c for c in cases_doc.get("test_cases") or []}
    bindings = {cid: _case_binding(c, case_digest) for cid, c in cases.items()}
    entries: list[dict[str, Any]] = []
    cases_sha = _sha(cases_path)
    for cid, case in cases.items():
        steps = " | ".join(f"{s.get('index')}: {s.get('action')} -> {s.get('expected')}" for s in case.get("steps") or [])
        entries.append({"kind": "CASE", "authority": "SOURCE_OF_RECORD", "binding": bindings[cid],
                        "text": f"{case.get('title')} :: {steps}",
                        "data": {"title": case.get("title"), "fixtures": [d.get("name") for d in case.get("test_data") or []
                                                                         if isinstance(d, dict)],
                                 "variant_rows": case.get("variant_rows") or []},
                        "source": {"path": cases_path.as_posix(), "sha256": cases_sha}})
    for run in runs:
        mapping_path, results_path = run / "mapping.json", run / "results.json"
        if not (mapping_path.is_file() and results_path.is_file()):
            raise ValueError(f"{run}: a run folder needs mapping.json and results.json")
        mapping, results = _read(mapping_path), _read(results_path)
        review_path = run / "review.json"
        reviewer = (_read(review_path).get("reviewer") or {}) if review_path.is_file() else {}
        environment = mapping.get("environment") or {}
        # read once per run: a run holds many rows
        closures = _evidence_doc(run).get("dependencies") or {}
        mapping_sha, results_sha = _sha(mapping_path), _sha(results_path)
        by_key = {(b["test_case_id"], b["test_point_id"], json.dumps(b.get("variant_row"), sort_keys=True)): b
                  for b in mapping.get("bindings") or []}
        for row in results.get("results") or []:
            cid = row["test_case_id"]
            if cid not in bindings:
                continue
            binding = by_key.get((cid, row["test_point_id"], json.dumps(row.get("variant_row"), sort_keys=True))) or {}
            iteration = ((row.get("verification") or {}).get("iterations") or [{}])[0]
            # bind to what was actually run: a run of another definition (or another cases document reusing
            # the same ids) keeps its own digest and is then STALE against the current cases
            run_binding = dict(bindings[cid], case_digest=binding.get("case_digest") or bindings[cid]["case_digest"])
            verified = (row.get("verification") or {}).get("level") == "ASSERTION_VERIFIED"
            independent = bool(reviewer.get("independent_of_author"))
            source = {"path": results_path.as_posix(), "sha256": results_sha}
            context = iteration.get("execution_context") or {}
            entries.append({
                "kind": "RESULT", "authority": "EXECUTION_OBSERVATION" if verified else "AUTHOR_CLAIM",
                "binding": {**run_binding, "automation_sha256": binding.get("automation_sha256"),
                            "point": row["test_point_id"], **({"variant_row": row["variant_row"]}
                                                              if row.get("variant_row") else {})},
                "text": f"{cases[cid].get('title')} {row['status']} {iteration.get('reasons') or ''}",
                "data": {"status": row["status"], "level": (row.get("verification") or {}).get("level"),
                         "failed_step": row.get("failed_step"), "duration_ms": row.get("duration_ms"),
                         "attempt_statuses": row.get("attempt_statuses"),
                         "environment": {"origin": environment.get("base_url_origin"), "build": environment.get("build"),
                                         "browser_channel": context.get("browser_channel")},
                         "actor": (context.get("actor") or {}).get("observed")},
                "source": source})
            if binding:
                entries.append({
                    "kind": "AUTOMATION",
                    "authority": "EXECUTION_OBSERVATION" if verified and independent else "AUTHOR_CLAIM",
                    "binding": {**run_binding, "automation_sha256": binding.get("automation_sha256"),
                                **({"variant_row": row["variant_row"]} if row.get("variant_row") else {})},
                    "text": f"{binding.get('file')} {binding.get('title')} " + " ".join(
                        s.get("native_step", "") for s in binding.get("steps") or []),
                    "data": {"file": binding.get("file"), "title": binding.get("title"), "project": binding.get("project"),
                             "steps": [{"index": s["index"], "native_step": s["native_step"],
                                        "assertions": s.get("assertions"),
                                        "observed_actions": next((x.get("actions") for x in iteration.get("steps") or []
                                                                  if x.get("index") == s["index"]), None)}
                                       for s in binding.get("steps") or []],
                             "qualification": "QUALIFIED" if verified and independent else "CANDIDATE",
                             # the files whose bytes the automation's behaviour depends on (reporter closure)
                             **({"dependency_files": closure.get("files"), "dependencies_complete": bool(closure.get("complete"))}
                                if (closure := closures.get(binding.get("file")) or {})
                                else {}),
                             **({"automation_root": (automation_roots or {})[run.as_posix()]}
                                if (automation_roots or {}).get(run.as_posix()) else {})},
                    "source": {"path": mapping_path.as_posix(), "sha256": mapping_sha}})
            failure = iteration.get("earliest_failure")
            if row["status"] == "FAIL" and verified and failure:
                entries.append({"kind": "KNOWN_FAILURE", "authority": "EXECUTION_OBSERVATION",
                                "binding": {**run_binding, "build": environment.get("build"),
                                            **({"variant_row": row["variant_row"]} if row.get("variant_row") else {})},
                                "text": f"{cases[cid].get('title')} step {failure.get('step')} {failure.get('message')}",
                                "data": {"step": failure.get("step"), "assertion": failure.get("assertion"),
                                         "message": (failure.get("message") or "")[:400],
                                         "diagnosis": ((iteration.get("review") or {}).get("diagnosis")),
                                         "build": environment.get("build")},
                                "source": source})
    for journal_path in journals or []:
        for raw in journal_path.read_text(encoding="utf-8").splitlines():
            event = json.loads(raw)
            if event.get("event") not in ("external-effect", "reconcile"):
                continue
            cid = int(str(event["instance"]).split(":")[0])
            if cid not in bindings:
                continue
            kind = "EXTERNAL_EFFECT" if event["event"] == "external-effect" else "RECOVERY"
            entries.append({"kind": kind, "authority": "EXECUTION_OBSERVATION", "binding": bindings[cid],
                            "text": f"{event.get('description', '')} {event.get('finding', '')} {event.get('observed', '')}",
                            "data": {k: event.get(k) for k in ("instance", "attempt", "description", "certainty",
                                                               "finding", "observed", "at")},
                            "source": {"path": journal_path.as_posix(), "sha256": _sha(journal_path)}})
    entries = _dedupe_automation(entries)
    for n, entry in enumerate(entries):
        entry["id"] = f"K{n + 1:05d}"
    return {"schema": SCHEMA, "cases": {"path": cases_path.as_posix(), "sha256": _sha(cases_path)},
            "entries": entries,
            "rules": ["Derived from FTE artifacts and rebuildable; FTD's context stays the authority.",
                      "A result never edits a requirement or an oracle; report discrepancies as FTD observations.",
                      "Only QUALIFIED automation (independently reviewed, verified, same digests) is a reuse candidate "
                      "without review; a STALE entry is history, not guidance."]}


def _dedupe_automation(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One AUTOMATION entry per (case digest, automation digest, native title); QUALIFIED wins over CANDIDATE."""
    kept: dict[tuple, dict[str, Any]] = {}
    out = []
    for entry in entries:
        if entry["kind"] != "AUTOMATION":
            out.append(entry)
            continue
        key = (entry["binding"]["case_digest"], entry["binding"].get("automation_sha256"), entry["data"]["title"],
               json.dumps(entry["binding"].get("variant_row"), sort_keys=True))
        previous = kept.get(key)
        if previous is None:
            kept[key] = entry
            out.append(entry)
        elif previous["data"]["qualification"] != "QUALIFIED" and entry["data"]["qualification"] == "QUALIFIED":
            out[out.index(previous)] = entry
            kept[key] = entry
    return out


def write(index: dict[str, Any], out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "knowledge.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "knowledge.sqlite").unlink(missing_ok=True)  # written by versions that kept a second copy for search
    return out


def _words(text: str) -> str:
    """Words without case or accents, padded, so a word or a sequence of words is found whole."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " " + " ".join(re.findall(r"[^\W_]+", plain)) + " "


def load(out: Path, current_cases: dict[str, Any], *, case_digest) -> dict[str, Any]:
    index = _read(out / "knowledge.json")
    by_case: dict[Any, list[dict[str, Any]]] = {}
    for entry in index["entries"]:
        by_case.setdefault(entry["binding"].get("case_id"), []).append(entry)
    return {"index": index, "by_case": by_case, "hashes": {}, "current": {
        c["id"]: _case_binding(c, case_digest) for c in current_cases.get("test_cases") or []}}


def query(out: Path, current_cases: dict[str, Any], *, case_id: int | None = None, export_key: str | None = None,
          text: str | None = None, kinds: list[str] | None = None, include_stale: bool = False,
          automation_root: Path | None = None, case_digest, loaded: dict[str, Any] | None = None) -> dict[str, Any]:
    """Entries for a case (by id or FTD export key) and/or matching text, with staleness re-derived now.

    `loaded` (from `load`) lets a caller with many cases read the index, digest the current cases and hash each
    automation file once."""
    loaded = loaded or load(out, current_cases, case_digest=case_digest)
    current, hashes = loaded["current"], loaded["hashes"]
    entries = loaded["index"]["entries"] if case_id is None else loaded["by_case"].get(case_id, [])

    def now_sha(path: Path) -> str | None:
        if path not in hashes:
            hashes[path] = _sha(path) if path.is_file() else None
        return hashes[path]

    terms = [w for w in map(_words, (text or "").split()) if w.strip()]
    found, stale = [], 0
    for entry in entries:
        binding = entry["binding"]
        if export_key is not None and binding.get("export_key") != export_key:
            continue
        if kinds and entry["kind"] not in kinds:
            continue
        if terms:
            words = _words(f"{entry['kind']} {entry['authority']} {entry['text']}")
            if not all(term in words for term in terms):
                continue
        now = current.get(binding.get("case_id"))
        fresh = bool(now) and now["case_digest"] == binding["case_digest"] and \
            now.get("definition_digest") == binding.get("definition_digest")
        changed = [] if fresh else ["the case"]
        root = automation_root if automation_root is not None else entry["data"].get("automation_root") \
            if entry["kind"] == "AUTOMATION" else None
        if fresh and root is not None and entry["kind"] == "AUTOMATION":
            # the script and every file of its recorded closure are re-hashed now: an edited spec, helper, page
            # object or config makes the automation STALE even when the case is unchanged
            files = {**(entry["data"].get("dependency_files") or {}),
                     entry["data"]["file"]: binding.get("automation_sha256")}
            changed = [name for name, digest in sorted(files.items())
                       if now_sha(Path(root) / name) != digest or digest is None]
            fresh = not changed
        if not fresh:
            stale += 1
            if not include_stale:
                continue
        found.append({**entry, "standing": "CURRENT" if fresh else "STALE",
                      **({} if fresh else {"changed": changed})})
    return {"schema": SCHEMA + "#query", "matches": found, "stale_left_out": 0 if include_stale else stale,
            "bytes": len(json.dumps(found, ensure_ascii=False).encode("utf-8"))}
