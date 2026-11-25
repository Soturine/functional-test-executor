# Tool composition (research catalog, not a dispatch table)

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
