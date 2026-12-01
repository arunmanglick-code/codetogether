from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from rag.chunking import DocumentChunk
from rag.ingestion import IngestionReport, _embed_with_retry, batch_by_tokens
from rag.loaders import LoadResult, LoadedDocument


FIXTURES = Path(__file__).parent / "fixtures"


def _chunk(content: str, idx: int = 0) -> DocumentChunk:
    return DocumentChunk(
        content=content,
        source="test.txt",
        doc_type="txt",
        chunk_index=idx,
        chunk_id=f"id-{idx}",
    )


class TestIngestionReport:
    def test_defaults(self):
        r = IngestionReport()
        assert r.discovered == 0
        assert r.chunks_upserted == 0
        assert r.errors == []

    def test_with_values(self):
        r = IngestionReport(
            discovered=10,
            processed=8,
            skipped=1,
            failed=1,
            chunks_created=24,
            chunks_upserted=24,
            errors=["file.xyz: unsupported"],
        )
        assert r.processed == 8
        assert len(r.errors) == 1


class TestBatchByTokens:
    def test_empty_input(self):
        assert batch_by_tokens([], 1000) == []

    def test_single_batch_under_budget(self):
        chunks = [_chunk("a" * 100, i) for i in range(3)]
        batches = batch_by_tokens(chunks, 1000)
        assert len(batches) == 1
        assert len(batches[0]) == 3

    def test_splits_when_budget_exceeded(self):
        # ~100 tokens each (400 chars / 4); budget 250 fits two per batch.
        chunks = [_chunk("a" * 400, i) for i in range(5)]
        batches = batch_by_tokens(chunks, 250)
        assert len(batches) == 3
        assert [len(b) for b in batches] == [2, 2, 1]

    def test_no_chunk_is_dropped(self):
        chunks = [_chunk("a" * 400, i) for i in range(7)]
        batches = batch_by_tokens(chunks, 250)
        flat = [c for b in batches for c in b]
        assert len(flat) == 7
        assert [c.chunk_id for c in flat] == [c.chunk_id for c in chunks]

    def test_oversized_chunk_gets_own_batch(self):
        """A chunk larger than the budget must still be emitted, not dropped."""
        chunks = [_chunk("a" * 100, 0), _chunk("b" * 10000, 1), _chunk("c" * 100, 2)]
        batches = batch_by_tokens(chunks, 250)
        flat = [c for b in batches for c in b]
        assert len(flat) == 3
        oversized = [b for b in batches if any(len(c.content) == 10000 for c in b)]
        assert len(oversized) == 1
        assert len(oversized[0]) == 1

    def test_every_batch_nonempty(self):
        chunks = [_chunk("a" * 400, i) for i in range(10)]
        for batch in batch_by_tokens(chunks, 250):
            assert len(batch) > 0


class _FlakyEmbedder:
    def __init__(self, fail_times: int, exc: Exception):
        self.calls = 0
        self._fail_times = fail_times
        self._exc = exc

    def embed_documents(self, texts):
        self.calls += 1
        if self.calls <= self._fail_times:
            raise self._exc
        return [[0.0] * 8 for _ in texts]


class TestEmbedWithRetry:
    def test_returns_on_first_success(self):
        embedder = _FlakyEmbedder(0, RuntimeError("unused"))
        out = _embed_with_retry(embedder, ["a", "b"], max_retries=3)
        assert len(out) == 2
        assert embedder.calls == 1

    def test_retries_rate_limit_then_succeeds(self, monkeypatch):
        monkeypatch.setattr("rag.ingestion.time.sleep", lambda _s: None)
        embedder = _FlakyEmbedder(2, RuntimeError("429 rate limit exceeded"))
        out = _embed_with_retry(embedder, ["a"], max_retries=5)
        assert len(out) == 1
        assert embedder.calls == 3

    def test_non_rate_limit_error_propagates_immediately(self, monkeypatch):
        monkeypatch.setattr("rag.ingestion.time.sleep", lambda _s: None)
        embedder = _FlakyEmbedder(1, ValueError("bad api key"))
        with pytest.raises(ValueError, match="bad api key"):
            _embed_with_retry(embedder, ["a"], max_retries=5)
        assert embedder.calls == 1

    def test_raises_after_exhausting_retries(self, monkeypatch):
        monkeypatch.setattr("rag.ingestion.time.sleep", lambda _s: None)
        embedder = _FlakyEmbedder(99, RuntimeError("429 rate limit"))
        with pytest.raises(RuntimeError, match="rate limit"):
            _embed_with_retry(embedder, ["a"], max_retries=3)
        assert embedder.calls == 3


class TestIngestionPipeline:
    def test_load_and_chunk_fixtures(self):
        """Integration-lite: load fixtures, chunk them, verify counts."""
        from rag.loaders import load_directory
        from rag.chunking import recursive_split

        result = load_directory(FIXTURES)
        assert len(result.documents) >= 3
        assert result.errors == []

        chunks = recursive_split(result.documents, chunk_size=200, chunk_overlap=50)
        assert len(chunks) > 0

        for chunk in chunks:
            assert chunk.chunk_id != ""
            assert chunk.source != ""

    def test_idempotent_chunk_ids(self):
        """Same input produces same chunk IDs."""
        from rag.loaders import load_directory
        from rag.chunking import recursive_split

        result1 = load_directory(FIXTURES)
        result2 = load_directory(FIXTURES)

        chunks1 = recursive_split(result1.documents, chunk_size=200, chunk_overlap=50)
        chunks2 = recursive_split(result2.documents, chunk_size=200, chunk_overlap=50)

        ids1 = [c.chunk_id for c in chunks1]
        ids2 = [c.chunk_id for c in chunks2]
        assert ids1 == ids2
