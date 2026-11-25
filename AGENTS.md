# Development instructions

Read SKILL.md and docs/agent-runtime-boundaries.md. Preserve agent semantic ownership; use official tools, not custom wrappers without demonstrated need. Do not hardcode project vocabulary, model names, tool routing or fixture behavior in the runtime. Maintain explicit schemas/identity/evidence/security checks. Test with synthetic data only. Never fabricate benchmarks or qualify mock execution as live. No remote Azure writes during development. Do not modify main, tag or release without user instruction. Record actual checks, limitations and remaining work.
