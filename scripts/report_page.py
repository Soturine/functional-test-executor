"""The HTML report: one offline file that a person without technical background can read.

Everything is escaped text rendered here in English; the only script is the bundled one, allowed by
its hash in the page's own policy, and it switches language, theme and filters. Without scripts the
page still shows every test. Same input, same bytes.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from collections import Counter
from html import escape
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).resolve().parent / "assets"
ORDER = ("FAIL", "ERROR", "BLOCKED", "ABORTED", "INCONCLUSIVE", "MANUAL_REQUIRED", "NOT_RUN", "SKIPPED", "PASS")
# What a reader can do about a reason; the exact code stays in the technical record.
GROUPS = (
    ("DISAGREE", ("REVIEW_DISAGREES",)),
    ("REVIEW", ("REVIEW_MISSING", "REVIEW_NOT_INDEPENDENT", "REVIEW_STEP", "REVIEW_ASSERTION", "REVIEW_DIAGNOSIS",
                "INTERCEPTION_UNREVIEWED", "REVIEW_REQUIRED")),
    ("STALE", ("REVIEW_STALE", "STALE_", "WRONG_BUILD", "BUILD_NOT", "AUTOMATION_CHANGED", "DEPENDENCIES_CHANGED")),
    ("FLAKY", ("FLAKY",)),
    ("SETUP", ("SETUP_FAILED", "RUNNER_SETUP")),
    ("CLEANUP", ("CLEANUP", "RUNNER_CLEANUP")),
    ("ENVIRONMENT", ("ENVIRONMENT", "NETWORK", "WRONG_TARGET", "BROWSER_CLOSED", "RUNNER_GLOBAL")),
    ("TEST_CASE", ("TEST_CASE_DEFECT",)),
    ("BLOCKED_BY_TEST", ("BLOCKING_QUESTION", "BLOCKED_BY_TC", "BLOCKED_PER_FTD", "NOT_NORMATIVE", "NOT_RUNNABLE",
                         "FTD_", "SHARED_STEPS")),
    ("PROOF", ("ASSERTION_", "EMPTY_STEP", "TAUTOLOGICAL", "STEP_", "UNMAPPED", "UNBOUND", "LITERAL", "SWALLOWED",
               "INCOMPLETE", "WRONG_ACTOR", "ACTOR_NOT", "NETWORK_INTERCEPTION")),
)
BY_STATUS = {"FAIL": "PRODUCT", "MANUAL_REQUIRED": "MANUAL", "NOT_RUN": "NOT_RUN", "BLOCKED": "ENVIRONMENT"}
ICONS = {
    "PASS": '<path d="M5 12.5l4.5 4.5L19 7.5"/>', "FAIL": '<path d="M7 7l10 10M17 7L7 17"/>',
    "ERROR": '<path d="M12 5v9M12 18.5v.01"/>', "BLOCKED": '<path d="M6 12h12"/>',
    "INCONCLUSIVE": '<path d="M9 9.2a3 3 0 1 1 4.4 2.7c-1 .5-1.4 1.1-1.4 2.1M12 17.8v.01"/>',
    "NOT_RUN": '<circle cx="12" cy="12" r="5"/>', "SKIPPED": '<path d="M7 7l5 5-5 5M13 7l5 5-5 5"/>',
    "MANUAL_REQUIRED": '<circle cx="12" cy="8" r="3"/><path d="M6 19c.6-3.6 3-5 6-5s5.4 1.4 6 5"/>',
    "ABORTED": '<path d="M9 7v10M15 7v10"/>',
}


def _strings() -> dict[str, list[str]]:
    return json.loads((ASSETS / "report-strings.json").read_text(encoding="utf-8"))


class _Text:
    """English text with the key and values the bundled script needs to show another language."""

    def __init__(self) -> None:
        self.strings = _strings()

    def raw(self, key: str, *args: Any) -> str:
        return escape(self.strings[key][0].format(*args), quote=True)

    def __call__(self, key: str, *args: Any, tag: str = "span", cls: str = "") -> str:
        data = f" data-a='{escape(json.dumps([str(a) for a in args], ensure_ascii=False), quote=True)}'" if args else ""
        return f'<{tag}{f" class={chr(34)}{cls}{chr(34)}" if cls else ""} data-t="{key}"{data}>{self.raw(key, *args)}</{tag}>'

    def count(self, key: str, number: int, **kw: Any) -> str:
        return self(key + "_one", **kw) if number == 1 else self(key, number, **kw)


def _e(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _known(status: str) -> str:
    return status if status in ICONS else "INCONCLUSIVE"


def _icon(status: str) -> str:
    return f'<svg viewBox="0 0 24 24" aria-hidden="true" class="ico">{ICONS[_known(status)]}</svg>'


def reason_groups(row: dict[str, Any]) -> list[str]:
    """Which kinds of follow-up an instance needs, in the reader's terms."""
    if row["status"] == "PASS" or row["status"] == "SKIPPED":
        return []
    codes = [str(r) for i in row["iterations"] for r in i.get("reasons") or []]
    if not codes and isinstance(row.get("observed"), str):
        codes = [c.strip() for c in row["observed"].split(",") if c.strip() and c.strip().upper() == c.strip()]
    found = []
    for code in codes:
        group = next((name for name, prefixes in GROUPS if code.startswith(prefixes)), None)
        if group and group not in found:
            found.append(group)
    if row["status"] == "FAIL":
        return ["PRODUCT"]
    return found or [BY_STATUS.get(row["status"]) or ("REVIEW" if row["claimed_status"] in ("PASS", "FAIL") else "DIAGNOSE")]


def _duration(ms: Any) -> str:
    if not isinstance(ms, (int, float)) or isinstance(ms, bool) or ms <= 0:
        return ""
    return f"{ms / 1000:.1f} s" if ms < 60000 else f"{int(ms // 60000)} min {int(ms % 60000 // 1000)} s"


def _step(t: _Text, step: dict[str, Any], done: dict[str, Any] | None, ran: bool) -> str:
    checks = (done or {}).get("assertions") or []
    run = [c for c in checks if c.get("executed")]
    bad = [c for c in run if c.get("passed") is False]
    if not ran:
        state, note = "none", ""
    elif not done or not done.get("executed", True):
        state, note = "off", t("stepno")
    elif bad or done.get("error"):
        state, note = "bad", t("bad", len(bad) or 1, max(len(checks), 1))
    elif len(run) < len(checks):
        state, note = "part", t("partial", len(run), len(checks))
    elif checks:
        state, note = "ok", t.count("ok", len(checks))
    elif step.get("expected"):
        state, note = "part", t("uncheck")
    else:
        state, note = "ok", t("nocheck")
    body = f'<p class="do">{_e(step.get("action"))}</p>'
    if step.get("expected"):
        body += f'<p class="want">{t("expected", cls="k")} {_e(step["expected"])}</p>'
    return f'<li class="st {state}">{body}{f"<p class=note>{note}</p>" if note else ""}</li>'


def _happened(t: _Text, text: Any) -> str:
    """What was observed, in a sentence when the runner's message says it; the whole message stays below."""
    text = str(text if text is not None else "").strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return _e(text)
    check = re.sub(r"^Error:\s*|\[A[\w.]+\]\s*", "", lines[0])
    values = {}
    for line in lines[1:]:
        match = re.match(r"(Expected|Received)(?: \w+)?:\s+(.+)", line)
        if match and match[1] not in values:
            values[match[1]] = match[2].strip("\"")
    plain = t("unseen", check, tag="p")
    if "Expected" in values:
        plain += t("sought", values["Expected"], tag="p")
    if "Received" in values:
        plain += t("found", values["Received"], tag="p")
    return f'{plain}<details class="raw"><summary>{t("message")}</summary><pre tabindex="0">{_e(text)}</pre></details>'


def _instance(t: _Text, number: int, row: dict[str, Any]) -> str:
    status = _known(row["status"])
    groups = reason_groups(row)
    ran = bool(row["reported_steps"])
    reported = {s.get("index"): s for s in row["reported_steps"]}
    where = " / ".join(str(v) for v in (row["configuration"], row["variant_row"]) if v)
    facts = []
    if row["claimed_status"] != row["status"]:
        facts.append(t("claimed", row["claimed_status"]))
    reviews = [i.get("review") or {} for i in row["iterations"]]
    if reviews:
        facts.append(t("review_ok" if all(r.get("present") and r.get("independent") for r in reviews) else "review_no"))
    if row["retried"]:
        facts.append(t("tried", len(row["attempt_statuses"])))
    if row["artifact_count"]:
        facts.append(t.count("evidence", row["artifact_count"]))
    got = ""
    if row.get("actual") or (row.get("expected") and row["status"] in ("FAIL", "BLOCKED", "ERROR")):
        got = (f'<dl class="vs"><div><dt>{t("expected_got")}</dt><dd>{_e(row.get("expected"))}</dd></div>'
               f'<div><dt>{t("got")}</dt><dd>{_happened(t, row.get("actual"))}</dd></div></dl>')
    steps = "".join(_step(t, s, reported.get(s.get("index")), ran) for s in row["expected_steps"])
    title = row["title"] or f"TC {row['case_id']}"
    return (
        f'<li class="t" id="t{number}" data-s="{status}" data-g="{" ".join(groups)}">'
        f'<details><summary><span class="badge {status}">{_icon(status)}</span>'
        f'<span class="name"><strong>{_e(title)}</strong><span class="sub">{t("s_" + status)}'
        f'{f"<span class=where>{_e(where)}</span>" if where else ""}</span></span>'
        f'<span class="dur">{_duration(row["duration_ms"])}</span><span class="chev" aria-hidden="true"></span></summary>'
        f'<div class="body"><p class="mean">{t("m_" + status)}</p>{got}'
        + (f'<ul class="facts">{"".join(f"<li>{f}</li>" for f in facts)}</ul>' if facts else "")
        + (f'<h3>{t("steps")}</h3><ol class="steps">{steps}</ol>' if steps else "")
        + f'<details class="raw"><summary>{t("raw")}</summary><pre tabindex="0">{_e(json.dumps(row, ensure_ascii=False, indent=2))}'
        "</pre></details></div></details></li>")


def _headline(t: _Text, doc: dict[str, Any], counts: Counter) -> str:
    total, confirmed = doc["selected_instances"], doc["verified_instances"]
    if counts["FAIL"]:
        verdict = t.count("head_fail", counts["FAIL"])
    elif total and confirmed == total:
        verdict = t("head_all")
    elif confirmed:
        verdict = t("head_some", confirmed)
    else:
        verdict = t("head_none")
    return f'<h1>{t("ran", doc["attempted_instances"], total)} {verdict}</h1>'


def render(doc: dict[str, Any], version: str) -> str:
    t = _Text()
    rows = doc["instances"]
    counts = Counter(_known(r["status"]) for r in rows)
    present = [s for s in ORDER if counts[s]]
    grouped = Counter(g for r in rows for g in reason_groups(r))
    urgency = ["PRODUCT", "DISAGREE", "DIAGNOSE", "SETUP", "CLEANUP", "FLAKY", "STALE", "PROOF", "ENVIRONMENT", "TEST_CASE",
               "BLOCKED_BY_TEST", "REVIEW", "MANUAL", "NOT_RUN"]
    blocks = "".join(
        f'<a class="{_known(r["status"])}" href="#t{n}" title="{_e(r["title"] or r["case_id"])}: '
        f'{t.raw("s_" + _known(r["status"]))}">{_icon(r["status"])}<span class="sr">{_e(r["title"] or r["case_id"])}</span></a>'
        for n, r in enumerate(rows))
    legend = "".join(
        f'<li><button type="button" data-f="{s}" aria-pressed="false"><span class="badge {s}">{_icon(s)}</span>'
        f'<b>{counts[s]}</b> {t("s_" + s)}</button></li>' for s in present)
    todo = "".join(
        f'<li><h3>{t("r_" + g)}</h3><p>{t("n_" + g)}</p>'
        f'<button type="button" class="link" data-g="{g}">{t.count("tests", grouped[g])}: {t("show")}</button></li>'
        for g in urgency if grouped[g]) or f'<li class="calm"><p>{t("attention_none")}</p></li>'
    css = (ASSETS / "report.css").read_text(encoding="utf-8").replace("\r\n", "\n")
    js = (ASSETS / "report.js").read_text(encoding="utf-8").replace("\r\n", "\n")
    pin = lambda text: "sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()  # noqa: E731
    policy = f"default-src 'none'; script-src '{pin(js)}'; style-src '{pin(css)}'; img-src data:; base-uri 'none'; form-action 'none'"
    strings = json.dumps(t.strings, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    started = (doc.get("native_tools") or {}).get("run_started_at") or ""
    how = "".join(f'<li><h3>{t(f"how{n}")}</h3><p>{t(f"how{n}t")}</p></li>' for n in (1, 2, 3))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="color-scheme" content="light dark">
<title>{t.raw("title")}</title>
<style>{css}</style>
</head>
<body>
<a class="skip" href="#results">{t("skip")}</a>
<header class="bar"><span class="mark" aria-hidden="true"><i></i><i></i><i></i></span>
<p><strong>{t("title")}</strong>{f'<time datetime="{_e(started)}">{_e(started[:16].replace("T", " "))}</time>' if started else ""}</p>
<div class="tools" hidden>
<label><span class="sr">{t("language")}</span><select id="lang"><option value="0">English</option><option value="1">Português</option><option value="2">Español</option></select></label>
<label><span class="sr">{t("theme")}</span><select id="theme"><option value="" data-t="theme_auto">{t.raw("theme_auto")}</option><option value="light" data-t="theme_light">{t.raw("theme_light")}</option><option value="dark" data-t="theme_dark">{t.raw("theme_dark")}</option></select></label>
</div></header>
<main>
<section class="hero">{_headline(t, doc, counts)}
<p class="lead">{t("lead")}</p>
<nav class="track" aria-labelledby="track-note">{blocks}</nav>
<p class="hint" id="track-note">{t("track")}</p>
<ul class="legend">{legend}</ul></section>
<section class="next"><h2>{t("attention")}</h2><ul>{todo}</ul></section>
<section id="results" tabindex="-1"><div class="rhead"><h2>{t("results")}</h2>
<div class="find" hidden><label><span class="sr">{t("search")}</span><input id="q" type="search" autocomplete="off" placeholder="{t.raw("search")}" data-tp="search"></label>
<span id="shown" role="status"></span><button type="button" id="clear" class="link" hidden>{t("clear")}</button></div></div>
<ul class="tests">{"".join(_instance(t, n, r) for n, r in enumerate(rows))}</ul>
<p id="empty" hidden>{t("empty")}</p></section>
<section class="how"><h2>{t("how")}</h2><ol>{how}</ol></section>
</main>
<footer><p>{t("local")} {t("share")}</p><p>{t("made", version)}</p></footer>
<script type="application/json" id="strings">{strings}</script>
<script>{js}</script>
</body>
</html>
"""
