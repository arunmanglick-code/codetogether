# D05: Embedding Provider Abstraction

**Date:** 2026-11-21
**Status:** Accepted

## Context

The platform needs to support multiple embedding providers (OpenAI, Voyage AI, BGE, Instructor XL) to allow users to choose based on cost, quality, and deployment constraints.

## Decision

Use the `config` module's `get_embeddings()` factory function to return the appropriate LangChain embedding wrapper based on `EMBEDDING_PROVIDER` and `EMBEDDING_MODEL` settings. No separate ABC — LangChain's `Embeddings` base class already provides the common interface (`embed_documents`, `embed_query`).

Dimension validation happens in `rag/embeddings.py` via `validate_dimensions()` before any Pinecone writes.

## Alternatives Considered

- **Custom ABC wrapping each provider** — unnecessary abstraction since LangChain already provides the common interface via `Embeddings`.
- **Hardcode OpenAI only** — too restrictive; users may want local models (BGE) or specialized providers (Voyage AI).

## Consequences

- Adding a new provider requires only a new `if` branch in `config/__init__.py:get_embeddings()`.
- BGE and Instructor XL remain optional extras (require large model downloads).
- Dimension validation catches mismatches before wasting API calls or corrupting the index.
