# D10: Embedding Batching and Rate-Limit Handling

**Date:** 2026-11-29
**Status:** Accepted

## Context

`ingest()` embedded every chunk in a single `embed_documents()` call. This held
up against test fixtures but failed on the first real corpus: a 27-document
employee handbook producing 500 chunks (~104K estimated tokens).

Embedding providers cap both tokens per request and requests per minute. The
Voyage free tier allows **3 RPM / 10K TPM**, so a 104K-token request is rejected
outright — not throttled, not partially served. OpenAI's limits are higher but
the same class of failure applies.

The failure was also opaque: a single call either succeeded or raised, with no
progress and nothing written, so a long ingestion that died near the end left
no partial result.

## Decision

Batch inside `ingest()`, sized by an estimated token budget, with bounded retry
on rate-limit errors. Three settings control it:

| Setting | Default | Purpose |
|---------|---------|---------|
| `EMBEDDING_BATCH_TOKENS` | 8000 | Max estimated tokens per request |
| `EMBEDDING_BATCH_DELAY` | 0 | Seconds between batches |
| `EMBEDDING_MAX_RETRIES` | 6 | Attempts before abandoning a batch |

Specifics:

- **Token estimate is `len(text) // 4 + 1`** — deliberately crude. Overshooting
  the true count keeps batches safely under the cap; a real tokenizer would add
  a dependency and per-chunk cost to buy precision that does not matter here.
- **An oversized chunk gets its own batch** rather than being dropped. It may
  still be rejected by the provider, but silently discarding content is worse.
- **Only rate-limit errors retry**, with linear backoff (60s, 120s, …). A bad
  API key or dimension mismatch fails immediately — retrying those wastes
  minutes to reach the same error.
- **Dimension is validated against the first batch's live response**, not
  against config alone, so a provider/index mismatch aborts before any write.
- **Default delay is 0.** Paid tiers need no spacing; free tiers set it
  explicitly (Voyage: 62).

## Alternatives Considered

- **Keep the single call, document the limit.** Rejected: it makes the headline
  command unusable on a free tier, and the runbook would carry a workaround
  script instead of working code.
- **Fixed chunk-count batches (e.g. 100 at a time).** Rejected: chunk sizes vary
  enough that a fixed count either wastes budget or overruns it. Token budget
  tracks the actual constraint.
- **A separate throttled ingestion script.** This is what was used to get the
  first corpus in, but it duplicates pipeline logic and drifts from `ingest()`.
  Folding it in keeps one code path.
- **Exponential backoff with jitter.** Overkill for a single-client batch job;
  linear backoff against a per-minute window is sufficient and easier to reason
  about when reading logs.

## Consequences

- `uv run python -m rag.ingestion <dir>` now works on free tiers without a
  wrapper script.
- Progress is logged per batch, so a long run is observable and a failure
  halfway through leaves a known-good partial state. Stable chunk IDs (see
  [D06](D06-idempotent-ingestion.md)) make re-running safe — completed work is
  overwritten, not duplicated.
- Ingestion is slower when a delay is set: ~14 minutes for 500 chunks on the
  Voyage free tier. This is a provider constraint, not overhead introduced here.
- The token estimate is approximate. If a provider's real tokenization runs
  significantly denser than 4 chars/token, lower `EMBEDDING_BATCH_TOKENS`.

## Related

- [D05](D05-embedding-provider-abstraction.md) — embedding provider abstraction
- [D06](D06-idempotent-ingestion.md) — stable chunk IDs make retries safe
