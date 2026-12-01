from __future__ import annotations

import pytest

from graph.state import AnswerResult, GradeResult
from graph.workflow import build_graph


class TestGraphCompiles:
    def test_graph_compiles(self):
        graph = build_graph()
        assert graph is not None


class TestDirectPath:
    """START → router → direct_response → END"""

    def test_direct_path(self, monkeypatch):
        monkeypatch.setattr(
            "graph.workflow.route_question",
            lambda state: {"route": "direct"},
        )
        graph = build_graph()
        result = graph.invoke({"question": "Hello!"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "direct"


class TestKBAnswerPath:
    """router → retrieve → kb_grader(good) → kb_answer → END"""

    def test_kb_good_path(self, monkeypatch):
        monkeypatch.setattr(
            "graph.workflow.route_question",
            lambda state: {"route": "kb"},
        )
        monkeypatch.setattr(
            "graph.workflow.retrieve_documents",
            lambda state: {
                "retrieved_docs": [],
                "kb_grade": GradeResult(score=0.8, decision="good", reason="Relevant"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_kb_evidence",
            lambda state: {
                "kb_grade": GradeResult(score=0.8, decision="good", reason="Relevant"),
            },
        )
        graph = build_graph()
        result = graph.invoke({"question": "What does the RFC say?"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "kb"


class TestWebAnswerPath:
    """kb_grader(weak) → web_search → web_grader(good) → web_answer → END"""

    def test_web_good_path(self, monkeypatch):
        monkeypatch.setattr(
            "graph.workflow.route_question",
            lambda state: {"route": "kb"},
        )
        monkeypatch.setattr(
            "graph.workflow.retrieve_documents",
            lambda state: {
                "retrieved_docs": [],
                "kb_grade": GradeResult(score=0.2, decision="weak", reason="No docs"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_kb_evidence",
            lambda state: {
                "kb_grade": GradeResult(score=0.2, decision="weak", reason="No docs"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.search_web",
            lambda state: {
                "web_results": [],
                "web_grade": GradeResult(score=0.7, decision="good", reason="Found results"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_web_evidence",
            lambda state: {
                "web_grade": GradeResult(score=0.7, decision="good", reason="Found results"),
            },
        )
        graph = build_graph()
        result = graph.invoke({"question": "Latest Python release?"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "web"


class TestFallbackPath:
    """web_grader(weak) → fallback → END"""

    def test_fallback_path(self, monkeypatch):
        monkeypatch.setattr(
            "graph.workflow.route_question",
            lambda state: {"route": "kb"},
        )
        monkeypatch.setattr(
            "graph.workflow.retrieve_documents",
            lambda state: {
                "retrieved_docs": [],
                "kb_grade": GradeResult(score=0.1, decision="weak", reason="Nothing"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_kb_evidence",
            lambda state: {
                "kb_grade": GradeResult(score=0.1, decision="weak", reason="Nothing"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.search_web",
            lambda state: {
                "web_results": [],
                "web_grade": GradeResult(score=0.0, decision="weak", reason="No results"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_web_evidence",
            lambda state: {
                "web_grade": GradeResult(score=0.0, decision="weak", reason="No results"),
            },
        )
        graph = build_graph()
        result = graph.invoke({"question": "Obscure question?"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "fallback"
        assert answer.confidence == 0.0


class TestDefaultStubsPath:
    """Unmocked graph invocation — every node calls the real LLM/Pinecone/Tavily.

    This is an integration test, not a unit test: the name predates the agents
    being wired to live providers. It passed offline only because each
    provider call failed and fell through to the fallback node, so it asserted
    the error path while appearing to assert routing.
    """

    @pytest.mark.requires_credentials
    def test_live_graph_produces_an_answer(self):
        graph = build_graph()
        result = graph.invoke({"question": "Test question"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type in {"direct", "kb", "web", "fallback"}
        assert answer.answer
