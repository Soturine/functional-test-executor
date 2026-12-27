"""`fte.py doctor`: read-only probes, no shell, bounded, never a selection or installation."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import tool_inventory  # noqa: E402


class ToolInventoryTests(unittest.TestCase):
    def test_default_probes_are_valid_and_never_install(self):
        probes = tool_inventory.load_probes(None)
        self.assertTrue(probes)
        npx = [p for p in probes if p["argv"][0] == "npx"]
        self.assertTrue(npx and all("--no-install" in p["argv"] for p in npx))

    def test_malformed_probe_files_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "p.json"
            for document in ({"schema": "x", "probes": []},
                             {"schema": tool_inventory.PROBES_SCHEMA, "probes": [{"tool": "t", "argv": "t --version"}]},
                             {"schema": tool_inventory.PROBES_SCHEMA, "probes": [{"tool": "t", "argv": []}]}):
                path.write_text(json.dumps(document), encoding="utf-8")
                with self.subTest(document=document), self.assertRaises(ValueError):
                    tool_inventory.load_probes(path)

    def test_missing_tool_is_not_found_and_not_run(self):
        runner = mock.Mock()
        with mock.patch.object(tool_inventory.shutil, "which", return_value=None):
            result = tool_inventory.probe({"tool": "x", "argv": ["x", "--version"]}, runner=runner)
        self.assertEqual("NOT_FOUND", result["state"])
        runner.assert_not_called()

    def test_probe_runs_argv_without_shell_and_bounds_output(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append((argv, kwargs))
            return subprocess.CompletedProcess(argv, 0, stdout="tool 1.2.3 " + "x" * 1000 + "\nmore", stderr="")
        with mock.patch.object(tool_inventory.shutil, "which", return_value="/bin/tool"):
            result = tool_inventory.probe({"tool": "tool", "argv": ["tool", "--version"]}, runner=runner)
        self.assertEqual("FOUND", result["state"])
        self.assertLessEqual(len(result["version_line"]), tool_inventory.MAX_OUTPUT)
        argv, kwargs = calls[0]
        self.assertEqual(["/bin/tool", "--version"], argv)
        self.assertIs(False, kwargs["shell"])
        self.assertEqual(tool_inventory.TIMEOUT_S, kwargs["timeout"])

    def test_timeout_and_failure_are_reported_not_hidden(self):
        def slow(argv, **kwargs):
            raise subprocess.TimeoutExpired(argv, 1)

        def failing(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 2, stdout="", stderr="unknown flag")
        with mock.patch.object(tool_inventory.shutil, "which", return_value="/bin/t"):
            self.assertEqual("TIMEOUT", tool_inventory.probe({"tool": "t", "argv": ["t"]}, runner=slow)["state"])
            self.assertEqual("PROBE_FAILED", tool_inventory.probe({"tool": "t", "argv": ["t"]}, runner=failing)["state"])

    def test_inventory_states_its_limits(self):
        with mock.patch.object(tool_inventory.shutil, "which", return_value=None):
            document = tool_inventory.inventory([{"tool": "x", "argv": ["x"]}])
        self.assertEqual({"NOT_FOUND": 1}, document["counts"])
        self.assertTrue(any("not qualification" in limit for limit in document["limits"]))


if __name__ == "__main__":
    unittest.main()
