"""Credential redaction in the Playwright evidence reporter (pattern redaction, not complete secret detection)."""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

REPORTER = Path(__file__).resolve().parents[1] / "scripts" / "playwright" / "fte-evidence-reporter.cjs"
NODE = shutil.which("node")


def node_call(function: str, *args):
    script = (f"process.stdout.write(JSON.stringify(require({json.dumps(str(REPORTER))}).{function}"
              f"(...{json.dumps(list(args))})))")
    return json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8",
                                     check=True).stdout)


def redact(text: str) -> str:
    return node_call("redact", text)



@unittest.skipUnless(NODE, "node is not installed")
class RedactionTests(unittest.TestCase):
    def test_call_log_headers_with_credential_names_are_redacted(self):
        log = ("Call log:\n  - → POST http://127.0.0.1:4330/api/orders\n    - Authorization: Bearer fake-abc\n"
               "    - X-API-Key: fake-key-123\n    - Cookie: sid=fake-session\n    - x-auth-token: fake-t\n"
               "    - content-type: application/json")
        out = redact(log)
        for secret in ("fake-abc", "fake-key-123", "fake-session", "fake-t"):
            self.assertNotIn(secret, out)
        self.assertIn("content-type: application/json", out)
        self.assertIn("POST http://127.0.0.1:4330/api/orders", out)

    def test_json_fields_query_strings_and_ansi_are_redacted(self):
        out = redact('\u001b[2mbody {"password": "fake-pw", "api_key": "fake-k", "total": 3750} /x?token=fake-q&a=1')
        for secret in ("fake-pw", "fake-k", "fake-q", "\u001b"):
            self.assertNotIn(secret, out)
        self.assertIn('"total": 3750', out)

    def test_ordinary_assertion_messages_are_kept(self):
        for message in ("Error: [A3.1] stock is 7\n\nExpected: 7\nReceived: 4",
                        "3: Session timeout: the user is signed out", "Author: shelf clerk"):
            self.assertEqual(message, redact(message))

    def test_source_destinations_keep_only_the_origin(self):
        found = node_call("destinations", "await page.goto('https://user:fake-pw@Partner.Example:8443/a?b=c'); "
                                          "fetch(`http://127.0.0.1:4330/api`)", 9)
        self.assertEqual([{"kind": "ABSOLUTE_DESTINATION", "line": 9, "origin": "https://partner.example:8443"},
                          {"kind": "URL_CREDENTIALS", "line": 9},
                          {"kind": "ABSOLUTE_DESTINATION", "line": 9, "origin": "http://127.0.0.1:4330"}], found)
        self.assertNotIn("fake-pw", json.dumps(found))


if __name__ == "__main__":
    unittest.main()
