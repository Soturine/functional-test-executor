"""Read-only discovery of native tools available on this host (`fte.py doctor`).

Runs each probe's argv without a shell, with a short timeout and bounded output, and records whether the
executable exists, its exit code and its first output line. It never installs, downloads or selects a tool:
presence is not qualification, and choosing an engine stays with the agent, from the case and the project's
own configuration. Probes come from a data file the agent can extend, not from code.
"""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

SCHEMA = "fte.tool-inventory.v1"
PROBES_SCHEMA = "fte.tool-probes.v1"
DEFAULT_PROBES = Path(__file__).resolve().parents[1] / "references" / "tool-probes.json"
TIMEOUT_S = 15
MAX_OUTPUT = 300


def load_probes(path: Path | None) -> list[dict[str, Any]]:
    document = json.loads(Path(path or DEFAULT_PROBES).read_text(encoding="utf-8"))
    if document.get("schema") != PROBES_SCHEMA or not isinstance(document.get("probes"), list):
        raise ValueError(f"Probe file must use schema {PROBES_SCHEMA}")
    for probe in document["probes"]:
        argv = probe.get("argv")
        if not isinstance(probe.get("tool"), str) or not isinstance(argv, list) or not argv \
                or not all(isinstance(a, str) and a for a in argv):
            raise ValueError(f"Probe {probe.get('tool')!r} needs a tool name and a non-empty argv list")
    return document["probes"]


def probe(item: dict[str, Any], cwd: Path | None = None, runner=subprocess.run) -> dict[str, Any]:
    argv = list(item["argv"])
    executable = shutil.which(argv[0])
    record: dict[str, Any] = {"tool": item["tool"], "modality": item.get("modality"), "argv": argv}
    if item.get("note"):
        record["note"] = item["note"]
    if executable is None:
        return {**record, "state": "NOT_FOUND"}
    try:
        completed = runner([executable, *argv[1:]], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=TIMEOUT_S, shell=False, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {**record, "state": "TIMEOUT"}
    except OSError as exc:
        return {**record, "state": "ERROR", "detail": type(exc).__name__}
    output = (completed.stdout or completed.stderr or "").strip()
    first = output.splitlines()[0][:MAX_OUTPUT] if output else ""
    return {**record, "state": "FOUND" if completed.returncode == 0 else "PROBE_FAILED",
            "exit_code": completed.returncode, "version_line": first}


def inventory(probes: list[dict[str, Any]], cwd: Path | None = None, runner=subprocess.run) -> dict[str, Any]:
    results = [probe(item, cwd, runner) for item in probes]
    counts: dict[str, int] = {}
    for item in results:
        counts[item["state"]] = counts.get(item["state"], 0) + 1
    return {"schema": SCHEMA, "host": {"system": platform.system(), "release": platform.release(),
                                       "python": platform.python_version()},
            "counts": counts, "tools": results,
            "limits": ["Presence and a version line are not qualification of a tool for any case.",
                       "Nothing was installed or downloaded; missing tools stay NOT_FOUND.",
                       "Project-local tools are probed from --cwd; run doctor from the project that pins them."]}
