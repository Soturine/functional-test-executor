import base64
import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import report_page
import reporting

HOSTILE = "</script><script>alert(1)</script>\"'<img src=x onerror=alert(1)>"


def _doc(statuses, title="Borrow a book"):
    cases = {"test_cases": [{"id": n, "title": title, "steps": [{"index": 1, "action": title, "expected": "Shown"}]}
                            for n in range(1, len(statuses) + 1)]}
    results = {"results": [{"test_case_id": n, "status": s, "observed": code, "engine": "playwright",
                            "steps": [{"index": 1, "executed": True, "assertions": [{"id": "A", "executed": True, "passed": s != "FAIL"}]}]}
                           for n, (s, code) in enumerate(statuses, 1) if s != "NOT_RUN"]}
    verified = {(n, None): {} for n, (s, _) in enumerate(statuses, 1) if s in ("PASS", "FAIL")}
    return reporting.build_report(cases, results, verified)


class ReportPageTests(unittest.TestCase):
    def test_every_text_exists_in_three_languages_with_the_same_values(self):
        strings = json.loads((ROOT / "scripts/assets/report-strings.json").read_text(encoding="utf-8"))
        for key, texts in strings.items():
            self.assertEqual(3, len(texts), key)
            self.assertTrue(all(t.strip() for t in texts), key)
            self.assertEqual(1, len({tuple(sorted(re.findall(r"\{\d\}", t))) for t in texts}), key)
        for name in [g for g, _ in report_page.GROUPS] + list(report_page.BY_STATUS.values()) + ["DIAGNOSE"]:
            self.assertIn("r_" + name, strings)
            self.assertIn("n_" + name, strings)
        for status in report_page.ORDER:
            self.assertIn("s_" + status, strings)
            self.assertIn("m_" + status, strings)

    def test_policy_allows_only_the_bundled_script_and_style(self):
        page = report_page.render(_doc([("PASS", None)]), "1")
        policy = re.search(r'Content-Security-Policy" content="([^"]+)"', page)[1]
        self.assertNotIn("unsafe", policy)
        for tag, name in (("script", "script-src"), ("style", "style-src")):
            body = re.search(rf"<{tag}>(.*?)</{tag}>", page, re.S)[1]
            digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            self.assertIn(f"{name} 'sha256-{digest}'", policy)
        self.assertNotRegex(page, r"\son\w+=|https?://|\sstyle=")

    def test_source_text_stays_text(self):
        page = report_page.render(_doc([("FAIL", None)], HOSTILE), HOSTILE)
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img", page)
        self.assertEqual(2, page.count("</script>"))

    def test_a_runner_message_becomes_a_sentence_and_stays_whole(self):
        message = ('Error: [A4.2] its status becomes ON_LOAN\n\nexpect(locator).toContainText(expected) failed\n\n'
                   'Expected substring: "ON_LOAN"\nReceived string:    "Tides AVAILABLE"\nTimeout: 2000ms\n')
        page = report_page._happened(report_page._Text(), message)
        self.assertIn("This was not confirmed: its status becomes ON_LOAN", page)
        self.assertIn("Looked for: ON_LOAN", page)
        self.assertIn("Found: Tides AVAILABLE", page)
        self.assertIn("Timeout: 2000ms", page.split("<pre", 1)[1])
        self.assertEqual("Refused &lt;b&gt;", report_page._happened(report_page._Text(), "Refused <b>"))
        self.assertNotIn("<script>", report_page._happened(report_page._Text(), HOSTILE + "\nReceived: " + HOSTILE))

    def test_same_input_gives_the_same_bytes(self):
        doc = _doc([("PASS", None), ("NOT_RUN", None)])
        self.assertEqual(report_page.render(doc, "1"), report_page.render(doc, "1"))

    def test_the_verdict_never_says_more_than_the_evidence(self):
        def headline(*statuses):
            return re.sub("<[^>]+>", "", re.search("<h1>(.*?)</h1>", report_page.render(_doc(statuses), "1"))[1])
        self.assertEqual("1 of 1 tests ran. Every one is a confirmed pass.", headline(("PASS", None)))
        self.assertEqual("1 of 2 tests ran. 1 confirmed as passed so far.", headline(("PASS", None), ("NOT_RUN", None)))
        self.assertEqual("1 of 1 tests ran. No result is confirmed yet.", headline(("INCONCLUSIVE", "REVIEW_MISSING")))
        self.assertEqual("2 of 2 tests ran. 1 confirmed problem in the product.", headline(("PASS", None), ("FAIL", None)))
        self.assertEqual("0 of 0 tests ran. No result is confirmed yet.", headline())

    def test_reasons_become_follow_ups(self):
        doc = _doc([("INCONCLUSIVE", "REVIEW_MISSING"), ("ERROR", "SETUP_FAILED"), ("ERROR", "UNCLASSIFIED_ERROR"),
                    ("INCONCLUSIVE", "REVIEW_STALE,FLAKY_RETRY_PASS"), ("FAIL", None), ("NOT_RUN", None), ("PASS", None)])
        self.assertEqual([["REVIEW"], ["SETUP"], ["DIAGNOSE"], ["STALE", "FLAKY"], ["PRODUCT"], ["NOT_RUN"], []],
                         [report_page.reason_groups(r) for r in doc["instances"]])


if __name__ == "__main__":
    unittest.main()
