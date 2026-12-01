# D04: Human-in-the-Loop Excluded

**Date:** 2026-11-21
**Status:** Accepted

## Context

Deciding whether to include human-in-the-loop (HIL) review in the RAG workflow. Project 07 uses LangGraph's `interrupt()` / `Command(resume=)` pattern for human review of travel plans before execution.

## Decision

Exclude HIL from this RAG system. The workflow processes atomic questions — there is no multi-step plan to review or modify before execution.

## Rationale

- **Atomic Q&A**: Each question enters, routes through evidence gathering, and produces an answer. There is no intermediate "plan" a human would inspect.
- **Confidence signals instead**: The system communicates uncertainty via confidence scores, source types, limitations text, and fallback responses — the user evaluates the answer itself, not an intermediate step.
- **Complexity vs. value**: HIL adds state management, checkpointing, and UI complexity with no clear user benefit for a Q&A system.

## Consequences

- No `interrupt()` or `Command(resume=)` in the graph.
- No checkpointer required for HIL (may still be used for other purposes like replay).
- If the system evolves toward multi-step research tasks, this decision should be revisited.
