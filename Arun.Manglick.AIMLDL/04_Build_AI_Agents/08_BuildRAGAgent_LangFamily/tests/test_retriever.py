from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from graph.state import GradeResult, RetrievedDocument


class TestRetrieverEmptyResults:
    def test_empty_results_set_weak_grade(self, monkeypatch):
        monkeypatch.setattr(
            "agents.retriever.get_settings",
            lambda: MagicMock(retrieval_top_k=5),
        )
        from agents.retriever import retrieve_documents

        result = retrieve_documents({"question": "test"})
        assert result["retrieved_docs"] == []
        assert result["kb_grade"].decision == "weak"
        assert result["kb_grade"].score == 0.0


class TestRetrieverWithMockedStore:
    def test_returns_retrieved_documents(self, monkeypatch):
        mock_settings = MagicMock(retrieval_top_k=3)
        monkeypatch.setattr("agents.retriever.get_settings", lambda: mock_settings)

        mock_embeddings = MagicMock()
        mock_embeddings.embed_query.return_value = [0.1] * 1536
        monkeypatch.setattr("agents.retriever.get_embeddings", lambda: mock_embeddings)

        mock_adapter_instance = MagicMock()
        # VectorStoreAdapter.query() returns RetrievedDocument objects, not
        # dicts. An earlier mock returned dicts, which let the retriever ship
        # with a .get() call that raised AttributeError against the real
        # adapter and was swallowed into "no documents found".
        mock_adapter_instance.query.return_value = [
            RetrievedDocument(
                content="Test content",
                source="doc.pdf",
                doc_type="pdf",
                chunk_id="abc123",
                score=0.95,
                metadata={},
            )
        ]
        mock_adapter_cls = MagicMock(return_value=mock_adapter_instance)

        # Patch the import that happens inside retrieve_documents
        mock_rag_vs = MagicMock()
        mock_rag_vs.VectorStoreAdapter = mock_adapter_cls
        monkeypatch.setitem(__import__("sys").modules, "rag.vectorstore", mock_rag_vs)

        from agents.retriever import retrieve_documents

        result = retrieve_documents({"question": "test"})

        assert len(result["retrieved_docs"]) == 1
        assert result["retrieved_docs"][0].content == "Test content"
        assert result["retrieved_docs"][0].chunk_id == "abc123"
        assert "kb_grade" not in result


class TestAdapterContract:
    def test_query_is_annotated_to_return_retrieved_documents(self):
        """Pins the contract the retriever mock imitates.

        The retriever consumes query() results as attribute-bearing models. If
        the adapter is ever changed to return dicts, this fails loudly instead
        of the retriever silently degrading to zero results.
        """
        import typing

        from rag.vectorstore import VectorStoreAdapter

        hints = typing.get_type_hints(VectorStoreAdapter.query)
        assert hints["return"] == list[RetrievedDocument]

    def test_retrieved_document_has_no_get_method(self):
        """RetrievedDocument is a Pydantic model, so .get() is unavailable —
        the exact mistake that produced the empty-results bug."""
        doc = RetrievedDocument(content="x", source="s")
        assert not hasattr(doc, "get")


class TestRetrieverImportFailure:
    def test_handles_import_failure_gracefully(self, monkeypatch):
        mock_settings = MagicMock(retrieval_top_k=5)
        monkeypatch.setattr("agents.retriever.get_settings", lambda: mock_settings)

        from agents.retriever import retrieve_documents

        result = retrieve_documents({"question": "test"})
        assert result["retrieved_docs"] == []
        assert result["kb_grade"].decision == "weak"
