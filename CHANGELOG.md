# Changelog

All notable changes to this project are documented here.

## [1.1.0]

- Score reliability by observed task success. Report consistency separately and version the scoring method.
- Reject invalid cases and assertions up front. Fail missing trace and judge assertions, distinguish evaluator errors, and match tool calls against explicit argument values and ordering.
- Validate report integrity and comparison compatibility. Gate overall and per-case success and report per-case net failure changes.
- Keep legacy reports readable in history. Regenerate v1.0.x baselines with v1.1.0 to compare them.
- Add a deterministic order-support workflow covering JSON, tool traces, baseline comparisons, and dashboard history. Verify the installed wheel on Python 3.10–3.14 in CI.
- Render dashboard report text as data and report incompatible comparisons without a server error.

## [1.0.1] - 2026-09-11

### Fixed
- Classify regex mismatches and invalid regular expressions as `OUTPUT_MISMATCH` failures instead of falling through to `UNKNOWN`.
- Added regression tests for regex failure classification.

### Improved
- Strengthened README conversion and search discoverability with clearer positioning, common use cases, and the dashboard screenshot.
- Added package discovery metadata, project URLs, keywords, and Python package classifiers.
- Added pull request guidance, issue routing to Discussions, and a security policy.
- Refined the public GitHub release notes and repository topics for easier discovery.

### Release focus
- Post-v1.0 polish, repository hygiene, and a small reliability-classification bug fix.
- No new major product surface or infrastructure.

## [1.0.0] - 2026-09-07

### Added
- Production-ready open-source release focused on local-first AI agent reliability evaluation.
- Repeated evaluation of agent tasks with transparent reliability metrics.
- Text, regex, structured-output, and LLM-as-a-judge evaluation.
- Tool-call and MCP-style trace evaluation.
- Failure classification with actionable categories.
- Regression testing and CI quality gates.
- Optional OpenTelemetry instrumentation.
- SQLite evaluation history and historical comparison.
- Local web dashboard for trends, failures, runs, and comparisons.
- LangChain and LangGraph adapters without framework dependencies in the core package.
- Deterministic unreliable-agent demo for quick validation.

### Release focus
- Developer experience and onboarding.
- Clear 30-second demonstration.
- Stable public API and CLI.
- Repository and contribution hygiene.
- No hosted service, authentication, billing, or cloud infrastructure in the open-source release.

## [0.9.0]

- Local web dashboard.
- Historical evaluation comparison.
- JSON API endpoints for dashboard data.

## [0.8.0]

- SQLite evaluation history.
- Save/list/show/delete history commands.
- Python history API.
- Agent and version metadata.

## [0.7.0]

- Optional OpenTelemetry tracing and evaluation attributes.

## [0.6.0]

- MCP-style trace normalization and evaluation.

## [0.5.1]

- Unreliable-agent demo.
- CI regression quality gate.
- LangChain and LangGraph adapters.

## [0.5.0]

- Regex evaluation.
- Provider-agnostic LLM-as-a-judge evaluation.

## [0.4.0]

- Regression comparison and threshold-based quality gates.
- Failure classification improvements.

## [0.3.0]

- Tool-call recording and evaluation.
- Tool selection, argument, and execution diagnostics.

## [0.2.0]

- Structured-output evaluation.

## [0.1.0]

- Initial repeated-run evaluation engine.
