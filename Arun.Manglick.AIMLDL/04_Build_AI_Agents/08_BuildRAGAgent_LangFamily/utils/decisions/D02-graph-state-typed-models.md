# D02: Graph State — Typed Pydantic Models

**Date:** 2026-11-21
**Status:** Accepted

## Context

Choosing how to represent structured data flowing through the LangGraph state. Project 07 uses `dict | None` fields in the TypedDict, which is simple but loses compile-time type safety and forces manual key access.

## Decision

Use Pydantic `BaseModel` subclasses for all structured outputs (`RouteDecision`, `GradeResult`, `AnswerResult`, `RetrievedDocument`, `WebResult`, `Citation`, `ErrorRecord`). The `AgentState` TypedDict holds these models as typed fields.

## Alternatives Considered

- **`dict | None` (project 07 pattern)** — simpler, but no validation at construction time and no IDE autocompletion on fields.
- **dataclasses** — lighter than Pydantic but lack built-in validation, serialization, and `with_structured_output()` compatibility.

## Consequences

- All data entering the graph is validated at construction (bad values fail fast with `ValidationError`).
- `llm.with_structured_output(PydanticModel)` works directly for router and grader agents.
- May need `.model_dump()` at graph serialization boundaries — tested and confirmed in Phase 1.
- Slight overhead vs. plain dicts, but negligible for a RAG Q&A system.
