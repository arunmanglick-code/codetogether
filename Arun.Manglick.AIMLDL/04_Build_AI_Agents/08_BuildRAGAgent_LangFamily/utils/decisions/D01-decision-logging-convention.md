# D01: Decision Logging Convention

**Date:** 2026-11-21
**Status:** Accepted

## Context

Starting the `08_BuildRAGAgent_LangFamily` project. Need a standard way to capture architectural and design decisions so the rationale is preserved and reviewable.

## Decision

All decisions are logged as numbered markdown files (`D01-short-title.md`, `D02-...`, etc.) in `utils/decisions/`. Each record includes date, status, context, decision, alternatives considered (when applicable), and consequences.

## Alternatives Considered

- **Inline code comments** — doesn't capture high-level rationale or rejected alternatives.
- **Single decisions.md file** — becomes unwieldy as the project grows; harder to reference individual decisions.

## Consequences

- Every meaningful choice (framework, state design, tool selection, architecture) gets its own file.
- Follows the same pattern as project 07 (which has D01–D28).
- Future contributors can understand *why* things are built the way they are.
