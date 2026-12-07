# D11: Claim-Level Citation Verification (Provenance + Fact Checks)

**Date:** 2026-12-07
**Status:** Accepted (layers 1-2 implemented; layer 3 deferred)
**Supersedes in part:** D07 (`validate_citations` remains for web answers only)

## Context

Two review comments on the KB answer path:

1. Chunk boundaries drift when the corpus is re-split, so citations stop resolving.
2. "Grounded, not just fluent": in tax/compliance, proving an answer is supported
   is the product.

Before this change, KB grounding was ID-membership only: `validate_citations`
checked that a `[chunk_id]` the model wrote existed in the retrieved set. That
proves nothing about the claim. A real chunk id attached to a wrong number
passed. `Citation.text` was always empty, `check_unsupported_claims` ignored its
`evidence_texts` argument and was never called, and `chunk_id` (an MD5 of
source + content + index) changed on every re-split.

## Decision

The KB generator now takes **structured output**: a list of atomic
`KBClaim(statement, chunk_id, quote)`. Each claim is verified mechanically and
the answer text is rebuilt from verified claims only.

**Layer 1 - provenance (`rag/provenance.py`)**
- The quote must appear in the cited chunk by *exact* match after a narrow,
  offset-preserving normalisation (whitespace collapse, typographic quote/dash
  to ASCII). No case folding, no fuzzy matching.
- Quotes under 15 characters are rejected as non-probative.
- Chunks carry `start_char`, `end_char`, `doc_hash` (offsets into the loaded
  unit, one page for PDFs). Citations carry the same anchor plus the verbatim
  source text. `resolve_citation()` re-checks a stored citation against the full
  document and returns `verified`, `re_anchored` (exact quote still present at
  new offsets) or `unverified`. It works against the whole document, so chunk
  boundaries do not matter, including quotes that straddle a new boundary.

**Layer 2 - fact checks (`agents/grounding.py`)**
Everything the statement asserts must be present in the quote: numbers
(canonicalised; spelled-out numbers and "percent" handled), dates (month names,
whole numeric dates), section/form/schedule references (a statement may be less
specific than the quote, never more), and negation polarity.

**Fail closed.** Claims that fail are dropped and listed in `limitations`. If
none survive, the answer is an explicit abstention with confidence 0. The
confidence ratio is per claim, so repeating a valid citation cannot offset
dropped claims.

## Why not fuzzy matching

A threshold such as 0.95 similarity accepts "10%" vs "12%" and "must" vs "must
not". The cost of a false rejection is a re-ask; the cost of a false acceptance
is a wrong filing. Fuzzy matching is therefore not used anywhere in
verification.

## Why `chunk_id` was not changed

Durability comes from the document-anchored citation, not the id. Re-deriving
the id from offsets would still change on every re-split.

## Known limitations

- **Provenance and arithmetic, not meaning.** Layers 1-2 prove the quote exists
  and that the statement's facts are in it. They do not prove the statement is a
  fair reading of the quote (e.g. "must" vs "may", "exempt" vs "subject to").
  That is layer 3 (per-claim entailment), deferred.
- **Conservative false rejections.** "no later than" counts as a negation, so a
  paraphrase ("by") is rejected. Pinned by
  `test_known_conservative_rejection_of_boundary_paraphrase`.
- **Quotes must sit inside one chunk** at answer time. Cross-chunk quotes are
  rejected there (but resolve offline via `resolve_citation`).
- **A lone "one" is not read as a number** (usually a pronoun); other number
  words, ordinals and fractions ("second", "half") are not normalised.
- **Untrusted sources are still trusted.** An injected instruction inside a
  chunk can be quoted verbatim and will verify. Provenance is not authenticity.
- **Web answers are unchanged** and still use URL-membership validation.
- **Stale vectors are not cleaned up.** Re-ingesting under new ids leaves old
  vectors in the index until `delete_by_source` is called.
- **Not exercised against a live model.** Tests use canned structured output;
  `with_structured_output(method="json_schema")` follows the grader's existing
  pattern but has not been run against the real API for this schema.

## Follow-ups

1. Layer 3: entailment per (statement, quote), behind a config flag.
2. Modal-strength check (must / may / should).
3. Route an all-claims-rejected KB answer to web search/fallback instead of END.
4. Persist full source text so `resolve_citation` can run in production audits.
5. Delete stale vectors on re-ingest.

## Alternatives Considered

- **Fuzzy re-anchoring** - rejected, see above.
- **Parsing `[id]` out of free text and verifying around it** - claims and
  quotes cannot be reliably paired that way.
- **LLM-as-judge for every answer** - D07's cost objection stands; the
  deterministic layers need no extra call, and layer 3 would judge short
  (statement, quote) pairs rather than whole answers.
