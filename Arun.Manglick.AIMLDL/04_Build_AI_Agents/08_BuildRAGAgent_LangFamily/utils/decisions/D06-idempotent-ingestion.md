# D06: Idempotent Ingestion via Stable Chunk IDs

**Date:** 2026-11-21
**Status:** Accepted

## Context

Re-ingesting the same documents should not create duplicate vectors in Pinecone. Need a strategy for deterministic vector IDs.

## Decision

Generate chunk IDs as `MD5(source + "::" + content + "::" + chunk_index)`. Use this hash as the Pinecone vector ID. Pinecone's upsert operation is inherently idempotent — upserting with the same ID overwrites the existing vector.

## Alternatives Considered

- **UUID per chunk** — simple but creates duplicates on re-ingestion, requiring manual dedup.
- **Content-only hash** — would collide if the same text appears in different documents.
- **SHA-256** — stronger but unnecessarily long for a non-security application; MD5 is sufficient for collision avoidance in this domain.

## Consequences

- Same input always produces the same chunk ID — running ingestion twice is safe.
- If document content changes, the old chunk remains (different hash = different ID). Use `delete_by_source()` before re-ingesting to handle updates.
- The hash is deterministic across machines and runs, enabling reproducible testing.
