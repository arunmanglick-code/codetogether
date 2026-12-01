# D07: Grounding Module as Pure Functions

**Date:** 2026-11-21
**Status:** Accepted

## Context

Answer generators need citation validation, confidence scoring, and unsupported-claim detection. These could live inside each generator or in a shared module.

## Decision

Create `agents/grounding.py` with three pure functions:

1. `validate_citations()` - Regex-based citation extraction + lookup against source list
2. `calculate_confidence()` - Weighted formula: grade (40%) + citation ratio (30%) + coverage (30%)
3. `check_unsupported_claims()` - Sentence-level scan for uncited long claims

## Rationale

- **Pure functions, no LLM**: Testable without mocks, deterministic, fast
- **Shared across KB and web generators**: DRY, consistent grounding logic
- **Confidence formula is transparent**: Weighted components are interpretable, not a black box
- **Sentence-level claim detection**: Simple heuristic that catches obvious hallucinations without needing NLI models

## Alternatives Considered

- LLM-as-judge for grounding: Too expensive for every answer, adds latency
- NLI model for entailment checking: Adds heavy dependency, overkill for v1
- Inline in each generator: Duplicates logic, harder to test
