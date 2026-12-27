"""Dependency-aware automation fingerprint (reporter closure). Synthetic files; executed with node."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPORTER = Path(__file__).resolve().parents[1] / "scripts" / "playwright" / "fte-evidence-reporter.cjs"
NODE = shutil.which("node")


def closure(root: Path, *entries: str) -> dict:
    script = (f"const r=require({json.dumps(str(REPORTER))});const path=require('path');const root={json.dumps(str(root))};"
              f"process.stdout.write(JSON.stringify(r.dependencyClosure({json.dumps([str(root / e) for e in entries])},"
              "f=>path.relative(root,f).split(path.sep).join('/'),{playwright:'1.64.0'})))")
    return json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8",
                                     check=True).stdout)


@unittest.skipUnless(NODE, "node is not installed")
class DependencyClosureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        files = {
            "a.spec.js": "const { test } = require('@playwright/test');\nconst h = require('./lib/helpers');\n"
                         "import { Page } from './pages/page';\nconst fs = require('node:fs');",
            "b.spec.js": "const { test } = require('@playwright/test');\nconst o = require('./lib/other.js');",
            "lib/helpers.js": "module.exports = require('./assert');",
            "lib/assert.js": "module.exports = require('./helpers'); // a cycle",
            "lib/other.js": "module.exports = 1;",
            "pages/page.ts": "export class Page {}",
            "playwright.config.js": "module.exports = { reporter: [['./reporter.cjs']] };",
            "node_modules/@playwright/test/package.json": json.dumps({"version": "1.64.0"}),
        }
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")

    def test_transitive_imports_cycles_packages_and_builtins(self):
        result = closure(self.root, "a.spec.js", "playwright.config.js")
        self.assertTrue(result["complete"])
        self.assertEqual({"a.spec.js", "lib/helpers.js", "lib/assert.js", "pages/page.ts", "playwright.config.js"},
                         set(result["files"]))
        self.assertEqual({"@playwright/test": "1.64.0"}, result["packages"])

    def test_selective_invalidation(self):
        a, b = closure(self.root, "a.spec.js"), closure(self.root, "b.spec.js")
        (self.root / "lib/other.js").write_text("module.exports = 2;", encoding="utf-8")  # only b depends on it
        self.assertEqual(a["fingerprint"], closure(self.root, "a.spec.js")["fingerprint"])
        self.assertNotEqual(b["fingerprint"], closure(self.root, "b.spec.js")["fingerprint"])
        (self.root / "lib/assert.js").write_text("module.exports = 3;", encoding="utf-8")  # shared, transitive
        self.assertNotEqual(a["fingerprint"], closure(self.root, "a.spec.js")["fingerprint"])

    def test_a_package_found_through_node_path_is_resolved(self):
        shared = self.root / "shared" / "tool-kit"
        shared.mkdir(parents=True)
        (shared / "package.json").write_text(json.dumps({"version": "2.0.0"}), encoding="utf-8")
        (self.root / "np.spec.js").write_text("require('tool-kit');", encoding="utf-8")
        self.assertFalse(closure(self.root, "np.spec.js")["complete"])
        with mock.patch.dict(os.environ, {"NODE_PATH": str(shared.parent)}):
            result = closure(self.root, "np.spec.js")
        self.assertEqual((True, {"tool-kit": "2.0.0"}), (result["complete"], result["packages"]))

    def test_dynamic_missing_and_unknown_packages_make_it_incomplete(self):
        cases = {"dyn.spec.js": "const name = 'x'; require(name);",
                 "missing.spec.js": "require('./nowhere');",
                 "pkg.spec.js": "require('not-installed-package');"}
        for name, text in cases.items():
            (self.root / name).write_text(text, encoding="utf-8")
            result = closure(self.root, name)
            self.assertFalse(result["complete"], name)
            self.assertTrue(result["unresolved"], name)


if __name__ == "__main__":
    unittest.main()
