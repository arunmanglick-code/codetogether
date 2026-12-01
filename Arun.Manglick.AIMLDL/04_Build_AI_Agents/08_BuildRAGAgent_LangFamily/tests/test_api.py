from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from graph.state import AnswerResult, Citation


def _make_stub_graph():
    graph = MagicMock()
    graph.invoke.return_value = {
        "answer": AnswerResult(
            answer="RAG stands for Retrieval-Augmented Generation.",
            sources=[Citation(text="RAG is...", source="doc.pdf", chunk_id="c1")],
            confidence=0.85,
            source_type="kb",
            limitations="",
        ),
        "source_type": "kb",
    }
    return graph


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr("api.app.build_graph", lambda **kw: _make_stub_graph())
    from api.app import app

    return TestClient(app)


class TestAskEndpoint:
    def test_valid_question_returns_200(self, client):
        resp = client.post("/api/ask", json={"question": "What is RAG?"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["answer"] == "RAG stands for Retrieval-Augmented Generation."
        assert body["source_type"] == "kb"
        assert body["confidence"] == 0.85
        assert len(body["sources"]) == 1

    def test_empty_question_returns_422(self, client):
        resp = client.post("/api/ask", json={"question": ""})
        assert resp.status_code == 422

    def test_oversized_question_returns_422(self, client):
        resp = client.post("/api/ask", json={"question": "x" * 2001})
        assert resp.status_code == 422

    def test_missing_question_returns_422(self, client):
        resp = client.post("/api/ask", json={})
        assert resp.status_code == 422

    def test_top_k_out_of_range_returns_422(self, client):
        resp = client.post("/api/ask", json={"question": "test", "top_k": 100})
        assert resp.status_code == 422


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["version"] == "0.1.0"


class TestReadyEndpoint:
    def test_ready_returns_200(self, client):
        resp = client.get("/api/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"


class TestErrorSanitization:
    def test_error_response_has_no_api_keys(self):
        from api.error_handlers import sanitize_error

        exc = RuntimeError("Failed with key sk-abc123def456ghi789jkl012")
        result = sanitize_error(exc)
        assert "sk-abc123def456ghi789jkl012" not in result.detail
        assert "[REDACTED]" in result.detail

    def test_error_response_has_no_file_paths(self):
        from api.error_handlers import sanitize_error

        exc = RuntimeError("Error at C:\\Users\\admin\\secret\\file.py line 42")
        result = sanitize_error(exc)
        assert "C:\\Users" not in result.detail

    def test_long_error_truncated(self):
        from api.error_handlers import sanitize_error

        exc = RuntimeError("x" * 1000)
        result = sanitize_error(exc)
        assert len(result.detail) <= 504
