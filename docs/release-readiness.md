# Release readiness: v0.3.0

**Recommendation: release v0.3.0 for local execution on synthetic applications.** Publishing functional PASS or FAIL to
Azure stays blocked (`NORMATIVE_PUBLICATION_ENABLED = False`). The limitations below are part of the release. The gates
of v0.2.0 are kept in [history](history/release-readiness-0.2.0.md).

## Release gates

| Gate (do not promote if...) | Result | Evidence |
|---|---|---|
| Critical false PASS in qualification | None | API corpora 13/13 and 18/18 against frozen gold ([record](../qualification/results/api-q1-2026-12-18.json), [record](../qualification/results/api-qftd-2026-12-18.json)); journey control ([record](../qualification/results/journey-jf01-2026-12-18.json)) |
| Broken behaviour that passes unseen | None on one small app | 6 broken rules in 3 rounds, 18/18 detected by the runner, 0 failures outside them ([record](../qualification/results/interop-ferramentoteca-2026-12-27.json)). No formal verdict: no independent reviewer |
| Unauthorized remote operations | None | No Azure write; publication tested against a local double |
| Incompatible FTD contract | None | Fixture generated at tag v2.9.0. Output of the 2.10.0 release branch compared field by field: only release identity and digests differ, and the observation round trip gives the same answers |
| Credentials in evidence | Removed in new evidence | `scripts/playwright/redaction.cjs` and its tests. Older evidence must be checked by its owner |
| Unresolved destructive retry | None | Lost-response run ([record](../qualification/results/recovery-lost-response-2026-12-18.json)) |
| Regression in existing tests | None | 343 tests, 1 skip on Windows (symlink privilege), Python 3.11 and 3.12; CI on Linux, Python 3.11 |
| Unqualified engine advertised as supported | None | Only Playwright, web and API. The rest is documented as procedures |

## Not proven

- Live Azure DevOps, a reviewer of another model family or a person, and network isolation.
- An agent without the skill against an FTE replay on equal cases.
- The web corpora of v0.2.0 (Shelfwise, Appointly) were not run again; their evidence was verified again.

## Before promoting normative publication (future)

An authorized live Azure qualification with read-back, an independent reviewer outside the author's model family or a
person, and a fresh-session activation run.
