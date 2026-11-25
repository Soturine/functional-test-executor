# Agent/runtime boundary audit — 2026-11-25

Principles: agent-led, native-first, tool-native, adaptive, evidence-grounded, local-first, minimal dependencies, progressive disclosure. Inspired by the PBD boundary audit and FTD native-first branch. A schema or digest does not establish semantic truth.

| Responsibility | Owner | Decision |
|---|---|---|
| Read selected case documents, images and instructions | Host agent | Delegate; no custom PDF/OCR pipeline |
| Azure REST, XML/JSON and exact metadata | Runtime | Keep protocol parsing |
| Interpret intent, readiness, action and oracle | Agent | Remove regex semantic classifier |
| Find tools, choose engine and modes | Agent | No fixed dispatch or model |
| Discover selectors and generate real automation | Agent using official tools | Delegate; do not replace with templates |
| Execute actions/assertions | Native tool/runner or authorized human | Delegate |
| Collect native results, map exact point/revision | Runtime | Keep thin importer |
| Determine product vs harness failure | Agent + evidence | Native failure alone inconclusive |
| Scope, identity, digest, path and destination checks | Runtime | Keep |
| Privacy review | Agent/human + runtime path checks | Keep explicit approval; not automatic secret detection |
| Render report and metrics | Runtime | Add when justified |
| Publish and reconcile | Runtime | Exact destination, approval, revision, receipt; partial recovery pending |

No mandatory agent orchestrator, no fixed subagent count, no SDK for model calls, no custom browser. Existing automation is not a second oracle. A native runner PASS is necessary for the narrow automated publication path but not sufficient to prove that the generated assertions are meaningful: review the mapping and code against the source case.
