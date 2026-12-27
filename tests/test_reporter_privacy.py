"""What the native evidence may say. The messages below were captured from Playwright 1.64 with a synthetic marker."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from native_evidence import is_literal_assertion  # noqa: E402

PLAYWRIGHT = ROOT / "scripts" / "playwright"
NODE = shutil.which("node")
M = "zq-marker-91"
MESSAGES = {
    "locator": f"""Error: [A1.1] shows

expect(locator).toHaveText(expected) failed

Locator:  locator('p')
Expected: "other {M}"
Received: "{M} text
second {M} line"
Timeout:  700ms

Call log:
  - [A1.1] shows locator('p') with timeout 700ms
  - waiting for locator('p')
    7 × locator resolved to <p data-x="{M}">{M} text</p>
      - unexpected value "{M} text\"""",
    "strict": f"""Error: strict mode violation: locator('p') resolved to 2 elements:
    1) <p title="{M}">{M}</p> aka getByText('{M}')
    2) <p>b</p> aka getByText('b')
""",
    "typed": f"""TimeoutError: locator.fill: Timeout 500ms exceeded.
Call log:
  - waiting for locator('textarea')
    - fill("{M} "q")
  - waiting {M}")
  - attempting fill action
      - element is not enabled""",
    "object": f"""Error: expect(received).toEqual(expected) // deep equality

- Expected  - 3
+ Received  + 5

  Object {{
-   "a": "x{M}",
-   "l": Array [],
-   "n": 2,
+   "a": "{M}",
+   "n": 1,
  }}""",
    "lines": f"Error: expect(received).toBe(expected)\r\n\r\n- Expected  - 1\r\n+ Received  + 1\r\n\r\n  one\r\n- 2{M}\r\n+ {M}",
    "regex": f'Error: x\n\nExpected pattern: /no-{M}/\nReceived string:  "{M}"',
    "list": f'Error: x\n\nExpected value: "x{M}"\nReceived array: ["{M}", "b"]',
    "request": f"""Error: apiRequestContext.post: connect ECONNREFUSED 127.0.0.1:9
Call log:
  - → POST http://u:{M}@127.0.0.1:9/x?token={M}#id_token={M}
    - authorization: {M}
    - x-custom: {M}
    - content-type: application/json""",
    "body": 'Error: x {"password": "a\\"' + M + '", \'api_key\': \'' + M + '\', "pin_token": 91, nested: {secret: "' + M + '"}} password=' + M,
    "response": f"Error: expect(response).toBeOK() failed\n\nCall log:\n  - ← 500 Error\n\nResponse text:\nç {M}",
    "long": 'Error: x\n\nExpected: "' + "a" * 1995 + M + '"\nReceived: "b"',
}


def node(script: str, *args: str, env: dict | None = None) -> str:
    return subprocess.run([NODE, "-e", script, *args], capture_output=True, text=True, encoding="utf-8", check=True,
                          env={**os.environ, **(env or {})}).stdout


@unittest.skipUnless(NODE, "node is not installed")
class Messages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "in.json"
            data.write_text(json.dumps(MESSAGES), encoding="utf-8")
            cls.out = json.loads(node(
                "const {Redactor}=require(process.argv[1]);const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));"
                "const r=new Redactor({environment:{}});process.stdout.write(JSON.stringify(Object.fromEntries("
                "Object.entries(d).map(([k,v])=>[k,r.message(v)]))))", str(PLAYWRIGHT / "redaction.cjs"), str(data)))

    def test_the_marker_is_gone_from_every_real_message(self):
        for name, text in self.out.items():
            if name != "typed":  # what follows a typed value that looks like a log line needs the typed value: see Document
                self.assertNotIn(M, text, name)

    def test_the_diagnosis_stays(self):
        self.assertIn("Locator:  locator('p')", self.out["locator"])
        self.assertIn("7 × locator resolved to <p data-x>", self.out["locator"])
        self.assertIn('Expected: "<text: 18 chars>"', self.out["locator"])
        self.assertIn('-   "n": 2,', self.out["object"])
        self.assertIn('+   "n": 1,', self.out["object"])
        self.assertIn("element is not enabled", self.out["typed"])
        self.assertIn("ECONNREFUSED 127.0.0.1:9", self.out["request"])
        self.assertIn("- x-custom: <redacted>", self.out["request"])
        self.assertIn("content-type: application/json", self.out["request"])

    def test_the_tautology_check_reads_the_reduced_source_line_the_same_way(self):
        lines = ["expect(true).toBe(true)", "expect('a').toBe('a')", "expect(\"\").toBe('x')", "expect(`a`, '[A1.1] x').toBe('b')",
                 "expect(total).toBe(total)", "await expect(page.getByRole('row', { name: 'It\\'s' })).toHaveText('a b')",
                 "expect(await page.title()).toBe('Orders')", "expect(1).toBe(1)", "expect(total).toBe('total')",
                 "await expect(page.locator('p')).toHaveText(/a|b/)", "expect('unclosed"]
        reduced = json.loads(node("const {sourceShape}=require(process.argv[1]);"
                                  "process.stdout.write(JSON.stringify(JSON.parse(process.argv[2]).map(sourceShape)))",
                                  str(PLAYWRIGHT / "redaction.cjs"), json.dumps(lines)))
        for before, after in zip(lines, reduced):
            self.assertEqual(is_literal_assertion(before), is_literal_assertion(after), f"{before} -> {after}")
        self.assertNotIn("Orders", reduced[6])
        self.assertIn("getByRole('row'", reduced[5])


DRIVER = r"""
const Reporter = require(process.argv[1]); const M = process.argv[3]; const S = process.env.APP_PASSWORD;
const r = new Reporter({ outputFile: process.argv[2] });
const project = { name: 'p ' + S, use: { baseURL: 'http://u:' + M + '@127.0.0.1:1/x' }, retries: 0, repeatEach: 1 };
const loc = { file: '/synthetic/a.spec.js', line: 1 };
const test = { id: 't', title: 'signs in as ' + S, location: loc, titlePath: () => ['signs in as ' + S], parent: { project: () => project },
               expectedStatus: 'passed', outcome: () => 'unexpected', annotations: [{ type: 'fte:actor', description: 'clerk' }] };
const result = { retry: 0, status: 'failed', duration: 1, errors: [{ message: 'login failed for ' + M }], annotations: [],
                 attachments: [{ name: 'shot ' + S, contentType: 'image/png', path: '/synthetic/out/' + S + '.png' }] };
r.onBegin({ rootDir: '/synthetic', projects: [project], version: 'x' }, { allTests: () => [test] });
r.onTestBegin(test, result);
const step = (title, category, message) => { const s = { title, category, duration: 1, location: loc, error: message ? { message } : undefined };
  r.onStepBegin(test, result, s); r.onStepEnd(test, result, s); };
step('1: before typing', 'test.step', 'saw ' + M + ' early');
step('Fill "' + M + '"', 'pw:api'); step('Fill "clerk"', 'pw:api'); step('Fill "10"', 'pw:api');
step('2: opens the clerk page', 'test.step', 'Expected: 10\nReceived: 4');
step('3: long', 'test.step', 'x'.repeat(1990) + ' ' + M);
r.onError({ message: 'late ' + encodeURIComponent(M) });
r.onEnd({ status: 'failed' });
"""


@unittest.skipUnless(NODE, "node is not installed")
class Document(unittest.TestCase):
    def test_known_values_leave_every_field_and_names_stay_bindable(self):
        typed, stored = 'pä"ss/word 77', "stored-credential-55"
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "evidence.json"
            node(DRIVER, str(PLAYWRIGHT / "fte-evidence-reporter.cjs"), str(out), typed, env={"APP_PASSWORD": stored})
            text = out.read_text(encoding="utf-8")
        for value in (typed, json.dumps(typed)[1:-1], json.dumps(typed, ensure_ascii=False)[1:-1], stored, "ss/word", "word%2077"):
            self.assertNotIn(value, text)
        found = json.loads(text)
        steps = found["tests"][0]["attempts"][0]["steps"]
        self.assertEqual(steps[4]["title"], "2: opens the clerk page")
        self.assertEqual(steps[4]["error"]["message"], "Expected: 10\nReceived: 4")
        self.assertEqual(found["tests"][0]["annotations"][0]["description"], "clerk")
        self.assertEqual(found["privacy"], {"assertion_values": "SHAPE_ONLY", "attachments_not_scanned": 1,
                                            "typed_values_in_titles": [{"file": "a.spec.js", "line": 1}]})


if __name__ == "__main__":
    unittest.main()
