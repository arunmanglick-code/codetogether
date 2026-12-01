# D03: Testing Framework — pytest

**Date:** 2026-11-21
**Status:** Accepted

## Context

Choosing a test framework. Project 07 uses a custom `check(name, condition)` function with manual pass/fail counters (not a standard test runner).

## Decision

Use `pytest` with custom markers for credential-gated tests (`requires_credentials`, `requires_pinecone`, `requires_tavily`, `requires_langsmith`, `evaluation`). `conftest.py` auto-detects available credentials and skips appropriately.

## Alternatives Considered

- **Custom check() framework (project 07)** — no test isolation, no fixtures, no parametrize, no IDE integration, no CI marker support.
- **unittest** — verbose, class-heavy boilerplate for simple assertion tests.

## Consequences

- `pytest tests/` runs all offline tests with zero configuration.
- Credential-gated tests skip gracefully with clear reason messages.
- Developers can run individual tests, use fixtures, parametrize, and get clear failure diffs.
- Dev dependency added: `pytest>=8.0.0`, `pytest-asyncio>=0.23.0`.
