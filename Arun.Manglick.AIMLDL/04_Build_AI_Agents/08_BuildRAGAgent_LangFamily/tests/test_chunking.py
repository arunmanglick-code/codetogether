from __future__ import annotations

from rag.chunking import DocumentChunk, generate_chunk_id, recursive_split
from rag.loaders import LoadedDocument


class TestGenerateChunkId:
    def test_deterministic(self):
        id1 = generate_chunk_id("file.txt", "hello world", 0)
        id2 = generate_chunk_id("file.txt", "hello world", 0)
        assert id1 == id2

    def test_different_content_different_id(self):
        id1 = generate_chunk_id("file.txt", "hello", 0)
        id2 = generate_chunk_id("file.txt", "world", 0)
        assert id1 != id2

    def test_different_index_different_id(self):
        id1 = generate_chunk_id("file.txt", "hello", 0)
        id2 = generate_chunk_id("file.txt", "hello", 1)
        assert id1 != id2

    def test_different_source_different_id(self):
        id1 = generate_chunk_id("a.txt", "hello", 0)
        id2 = generate_chunk_id("b.txt", "hello", 0)
        assert id1 != id2

    def test_returns_hex_string(self):
        cid = generate_chunk_id("f.txt", "content", 0)
        assert len(cid) == 32
        int(cid, 16)


class TestRecursiveSplit:
    def _make_doc(self, content: str, source: str = "test.txt") -> LoadedDocument:
        return LoadedDocument(content=content, source=source, doc_type="txt")

    def test_single_short_document(self):
        doc = self._make_doc("Short text.")
        chunks = recursive_split([doc], chunk_size=100, chunk_overlap=0)
        assert len(chunks) == 1
        assert chunks[0].content == "Short text."
        assert chunks[0].chunk_id != ""

    def test_respects_chunk_size(self):
        long_text = "word " * 500
        doc = self._make_doc(long_text)
        chunks = recursive_split([doc], chunk_size=100, chunk_overlap=20)
        for chunk in chunks:
            assert len(chunk.content) <= 100 + 20

    def test_preserves_source(self):
        doc = self._make_doc("Some content", source="my_file.pdf")
        chunks = recursive_split([doc])
        for chunk in chunks:
            assert chunk.source == "my_file.pdf"

    def test_chunk_ids_are_unique(self):
        long_text = "word " * 500
        doc = self._make_doc(long_text)
        chunks = recursive_split([doc], chunk_size=50, chunk_overlap=0)
        ids = [c.chunk_id for c in chunks]
        assert len(ids) == len(set(ids))

    def test_chunk_index_sequential(self):
        long_text = "word " * 500
        doc = self._make_doc(long_text)
        chunks = recursive_split([doc], chunk_size=50, chunk_overlap=0)
        for i, chunk in enumerate(chunks):
            assert chunk.chunk_index == i

    def test_multiple_documents(self):
        docs = [
            self._make_doc("First document content.", source="a.txt"),
            self._make_doc("Second document content.", source="b.txt"),
        ]
        chunks = recursive_split(docs, chunk_size=1000, chunk_overlap=0)
        assert len(chunks) == 2
        sources = {c.source for c in chunks}
        assert sources == {"a.txt", "b.txt"}

    def test_empty_document_list(self):
        chunks = recursive_split([])
        assert chunks == []
