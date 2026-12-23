"""The native evidence never records what a test typed (a login step types a password)."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPORTER = Path(__file__).resolve().parents[1] / "scripts" / "playwright" / "fte-evidence-reporter.cjs"
DRIVER = r"""
const Reporter = require(process.argv[1]);
const r = new Reporter({ outputFile: process.argv[2] });
const project = { name: 'p', use: {}, retries: 0, repeatEach: 1 };
const test = { id: 't', title: 'signs in', location: null, titlePath: () => ['signs in'], parent: { project: () => project },
               expectedStatus: 'passed', outcome: () => 'expected', annotations: [] };
const result = { retry: 0, status: 'passed', duration: 1, errors: [], annotations: [], attachments: [] };
r.onBegin({ rootDir: '/synthetic', projects: [project], version: 'x' }, { allTests: () => [test] });
r.onTestBegin(test, result);
const step = (title, error) => { const s = { title, category: 'pw:api', duration: 1, error }; r.onStepBegin(test, result, s); r.onStepEnd(test, result, s); };
step('Fill "s3cret "quoted" value"');
step('Click getByRole(\'button\', { name: "Fill in" })');
step('Fill "x"', { message: 'locator.fill: Timeout\nCall log:\n  - fill("s3cret value")\n  - waiting for getByLabel("Password")' });
step('Fill "x"', { message: 'locator.fill: Timeout\nCall log:\n    - fill("first\ns3cret "q") line\nlast")\n  - attempting fill action\n  - waiting for getByLabel("Notes")' });
r.onEnd({ status: 'passed' });
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TypedValues(unittest.TestCase):
    def test_typed_values_are_dropped_and_the_rest_of_the_step_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "evidence.json"
            subprocess.run(["node", "-e", DRIVER, str(REPORTER), str(out)], check=True)
            text = out.read_text(encoding="utf-8")
            steps = json.loads(text)["tests"][0]["attempts"][0]["steps"]
        self.assertNotIn("s3cret", text)
        self.assertEqual(steps[0]["title"], 'Fill "<redacted>"')
        self.assertIn('name: "Fill in"', steps[1]["title"])  # control: a locator is not a typed value
        self.assertIn('getByLabel("Password")', steps[2]["error"]["message"])  # control: the diagnosis stays
        multiline = steps[3]["error"]["message"]
        self.assertIn('fill("<redacted>")\n  - attempting fill action', multiline)
        self.assertIn('getByLabel("Notes")', multiline)


if __name__ == "__main__":
    unittest.main()
