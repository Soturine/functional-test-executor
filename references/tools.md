# Tool composition (research catalog, not a dispatch table)

ADOPT/ADAPT/EXPERIMENT/REJECT decisions, licenses and what was actually exercised: [external research](../docs/external-research.md). Exercised in this candidate: Playwright Test 1.64.0 with the FTE evidence reporter (`scripts/playwright/fte-evidence-reporter.cjs`), and Assertiva 0.10.1 as an auditor of FTE's own tests.

Use available host tools natively. No tool in this catalog is mandatory, automatically installed or presumed qualified. Inspect current official docs and local versions; record actual tool use. Prefer the existing project harness.

| Tool | Potential use | Boundary |
|---|---|---|
| [Playwright Test](https://playwright.dev/docs/intro) | Browser/API regression and assertions | Native runner, do not reproduce |
| [Playwright CLI](https://github.com/microsoft/playwright-cli) | Browser discovery, snapshots, locators | Use official skill directly |
| [Playwright Test Agents](https://playwright.dev/docs/test-agents) | Generate and maintain code | No planner rewriting an approved TC; healer cannot alter oracle |
| [Agent Browser](https://github.com/vercel-labs/agent-browser) | Native agent browser alternative | Evidence and privacy review |
| [e2e](https://github.com/e2e-inc/e2e) | Semantic actions plus assertions and replay | Evaluate actual version; no mandatory model |
| [Midscene](https://github.com/web-infra-dev/midscene) | Visual automation | Disclose uncertainty; deterministic checks where possible |
| [Hercules](https://github.com/test-zeus-ai/testzeus-hercules) | Multi-surface agent execution | Evaluate licensing and runtime complexity |
| [TestSprite](https://github.com/TestSprite/testsprite-cli) | Optional managed execution | Explicit consent before external transfer; never regenerate normative plan |
| [Azure DevOps MCP](https://github.com/microsoft/azure-devops-mcp) | Tracker reads | No unauthorized writes |
| [Playwright Azure Reporter](https://github.com/alexneo2003/playwright-azure-reporter) | Point and step publishing reference | One publisher per run; no duplicate writes |
| [Maestro](https://github.com/mobile-dev-inc/maestro), [Appium](https://github.com/appium/appium) | Native mobile | Device capability required |
| [Robot Framework](https://github.com/robotframework/robotframework) | Existing keyword suites | Use actual project conventions |
| [k6](https://github.com/grafana/k6) | Load | Explicit workload and environment authorization |
| [Schemathesis](https://github.com/schemathesis/schemathesis) | API contract exploration | New generated scenarios are not approved TC outcomes |

Other tools are allowed if justified and authorized. Use HTTP, MQTT, SQL read-only, shell, native device/vision tools where appropriate. Do not invent a framework wrapper just to call a CLI. Thin result normalization is warranted when needed. No paid/cloud dependencies by default; no source or evidence leaves the workspace without permission.

Integration references: [PBD](https://github.com/Soturine/product-backlog-designer), [FTD](https://github.com/Soturine/functional-test-designer), [Assertiva](https://github.com/Soturine/Assertiva), [QE Engineering](https://github.com/Soturine/qe-engineering-skill), [Derivanta](https://github.com/Soturine/derivanta).

## Additional upstream candidates (not qualified)

| Reference | Evaluate for |
|---|---|
| [Stagehand](https://github.com/browserbase/stagehand) | Semantic browser actions |
| [AIDLC TestAgent](https://github.com/aidlc-io/aidlc-testagent) | Approval, budget and stability |
| [Anthropic webapp testing](https://github.com/anthropics/skills/tree/main/skills/webapp-testing) | Native skill composition |
| [Cypress](https://github.com/cypress-io/cypress), [Selenium](https://github.com/SeleniumHQ/selenium), [pytest](https://github.com/pytest-dev/pytest) | Reuse existing test harnesses |
| [Bruno](https://github.com/usebruno/bruno), [Pact](https://docs.pact.io/) | API and integration contracts |
| [Testcontainers](https://testcontainers.com/), [WireMock](https://github.com/wiremock/wiremock) | Disposable environments and explicitly labelled mocks |
| [Allure](https://github.com/allure-framework/allure2), [OpenTelemetry](https://opentelemetry.io/) | Native reports and correlation |
| [Playwright Reporter API](https://playwright.dev/docs/api/class-reporter) | Actual step events, not just JSON titles |
| [Agent Skills specification](https://agentskills.io/specification) | Portable skill packaging |
| [Azure REST](https://learn.microsoft.com/en-us/rest/api/azure/devops/) | Authoritative wire contracts |

No automatic installation, license claim or compatibility claim follows from inclusion. Investigate current versions and capabilities at use time; record evidence and limits.
