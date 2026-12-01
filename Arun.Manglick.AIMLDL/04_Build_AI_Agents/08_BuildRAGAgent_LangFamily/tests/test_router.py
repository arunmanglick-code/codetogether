from __future__ import annotations

import pytest

from graph.state import GradeResult, RouteDecision


class _MockStructuredLLM:
    """Mock that returns a predetermined RouteDecision."""

    def __init__(self, route: str = "kb"):
        self._route = route

    def invoke(self, messages):
        return RouteDecision(route=self._route)


class _MockLLM:
    """Mock LLM whose with_structured_output returns a _MockStructuredLLM."""

    def __init__(self, route: str = "kb"):
        self._route = route

    def with_structured_output(self, schema, **kwargs):
        return _MockStructuredLLM(self._route)


class _FailingStructuredLLM:
    def invoke(self, messages):
        raise ValueError("LLM parse failure")


class _FailingLLM:
    def with_structured_output(self, schema, **kwargs):
        return _FailingStructuredLLM()


class TestRouterWithMockedLLM:
    def test_routes_to_kb(self, monkeypatch):
        monkeypatch.setattr("agents.router.get_llm", lambda **kw: _MockLLM("kb"))
        from agents.router import route_question

        result = route_question({"question": "What does the RFC say about auth?"})
        assert result == {"route": "kb"}

    def test_routes_to_direct(self, monkeypatch):
        monkeypatch.setattr("agents.router.get_llm", lambda **kw: _MockLLM("direct"))
        from agents.router import route_question

        result = route_question({"question": "Hello!"})
        assert result == {"route": "direct"}

    def test_fallback_to_kb_on_failure(self, monkeypatch):
        monkeypatch.setattr("agents.router.get_llm", lambda **kw: _FailingLLM())
        from agents.router import route_question

        result = route_question({"question": "anything"})
        assert result == {"route": "kb"}


class TestRouterGraphIntegration:
    def test_unexpected_route_goes_to_fallback(self, monkeypatch):
        monkeypatch.setattr(
            "graph.workflow.route_question",
            lambda state: {"route": "invalid_value"},
        )
        from graph.workflow import build_graph

        graph = build_graph()
        result = graph.invoke({"question": "test"})
        assert result["answer"].source_type == "fallback"
