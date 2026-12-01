from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

from pydantic import BaseModel, Field

from config import get_embeddings, get_settings
from config.settings import Settings
from rag.chunking import recursive_split
from rag.embeddings import get_embedding_dimensions, validate_dimensions
from rag.loaders import load_directory
from rag.vectorstore import VectorStoreAdapter


logger = logging.getLogger(__name__)


class IngestionReport(BaseModel):
    discovered: int = 0
    processed: int = 0
    skipped: int = 0
    failed: int = 0
    chunks_created: int = 0
    chunks_upserted: int = 0
    errors: list[str] = Field(default_factory=list)


def _estimate_tokens(text: str) -> int:
    """Rough token estimate. Deliberately conservative — overshooting the real
    count keeps batches under the provider's limit."""
    return len(text) // 4 + 1


def batch_by_tokens(
    chunks: list[DocumentChunk], budget: int
) -> list[list[DocumentChunk]]:
    """Group chunks so each batch stays within the token budget.

    A chunk larger than the budget gets its own batch rather than being dropped.
    """
    batches: list[list[DocumentChunk]] = []
    current: list[DocumentChunk] = []
    used = 0

    for chunk in chunks:
        cost = _estimate_tokens(chunk.content)
        if current and used + cost > budget:
            batches.append(current)
            current, used = [], 0
        current.append(chunk)
        used += cost

    if current:
        batches.append(current)
    return batches


def _is_rate_limit(exc: Exception) -> bool:
    text = str(exc).lower()
    return "rate limit" in text or "ratelimit" in text or "429" in text


def _embed_with_retry(embedder, texts: list[str], max_retries: int) -> list[list[float]]:
    """Embed a batch, backing off on rate-limit errors. Other errors propagate."""
    for attempt in range(1, max_retries + 1):
        try:
            return embedder.embed_documents(texts)
        except Exception as exc:
            if not _is_rate_limit(exc) or attempt == max_retries:
                raise
            wait = 60 * attempt
            logger.warning(
                "Rate limited; retry %d/%d after %ds", attempt, max_retries, wait
            )
            time.sleep(wait)
    raise RuntimeError("unreachable")


def ingest(
    directory: str | Path,
    settings: Settings | None = None,
) -> IngestionReport:
    settings = settings or get_settings()
    report = IngestionReport()

    load_result = load_directory(directory)
    report.errors.extend(load_result.errors)
    report.failed = len(load_result.errors)
    report.discovered = len(load_result.documents) + report.failed
    report.processed = len(load_result.documents)

    if not load_result.documents:
        return report

    chunks = recursive_split(load_result.documents)
    report.chunks_created = len(chunks)

    if not chunks:
        return report

    embedder = get_embeddings()
    expected_dims = get_embedding_dimensions(settings)
    adapter = VectorStoreAdapter(settings)

    batches = batch_by_tokens(chunks, settings.embedding_batch_tokens)
    logger.info("Embedding %d chunks in %d batches", len(chunks), len(batches))

    for i, batch in enumerate(batches, 1):
        texts = [c.content for c in batch]
        embeddings = _embed_with_retry(
            embedder, texts, settings.embedding_max_retries
        )

        # Validate against the first real response so a provider/index mismatch
        # fails before anything is written.
        if i == 1 and embeddings:
            validate_dimensions(expected_dims, len(embeddings[0]))

        report.chunks_upserted += adapter.upsert_chunks(batch, embeddings)
        logger.info(
            "Batch %d/%d: upserted %d (total %d)",
            i, len(batches), len(batch), report.chunks_upserted,
        )

        if settings.embedding_batch_delay and i < len(batches):
            time.sleep(settings.embedding_batch_delay)

    return report


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m rag.ingestion <directory>")
        sys.exit(1)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    target_dir = sys.argv[1]
    result = ingest(target_dir)
    print(f"Ingestion complete:")
    print(f"  Discovered: {result.discovered}")
    print(f"  Processed:  {result.processed}")
    print(f"  Failed:     {result.failed}")
    print(f"  Chunks:     {result.chunks_created}")
    print(f"  Upserted:   {result.chunks_upserted}")
    if result.errors:
        print(f"  Errors:")
        for err in result.errors:
            print(f"    - {err}")
