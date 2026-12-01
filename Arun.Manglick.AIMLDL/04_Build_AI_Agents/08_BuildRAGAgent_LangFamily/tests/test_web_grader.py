from __future__ import annotations

from unittest.mock import MagicMock

from graph.state import GradeResult, WebResult


def _make_state_with_results():
    return {
        "question": "What is Python?",
        "web_results": [
            WebResult(
                title="Python.org",
                url="https://python.org",
                content="Python is a programming language.",
                score=0.9,
            ),
        ],
    }


class _FakeStructuredLLM:
    def __init__(self, score, decision, reason="test"):
        self._grade = GradeResult(score=score, decision=decision, reason=reason)

    def invoke(self, messages):
        return self._grade


class _FakeLLM:
    def __init__(self, score, decision, reason="test"):
        self._structured = _FakeStructuredLLM(score, decision, reason)

    def with_structured_output(self, schema, **kwargs):
        return self._structured


class _FailingLLM:
    def with_structured_output(self, schema, **kwargs):
        raise RuntimeError("LLM unavailable")


class TestWebGraderEmptyEvidence:
    def test_empty_results_returns_weak_no_llm(self):
        from agents.web_grader import grade_web_evidence

        result = grade_web_evidence({"question": "test", "web_results": []})
        assert result["web_grade"].decision == "weak"
        assert result["web_grade"].score == 0.0

    def test_missing_key_returns_weak(self):
        from agents.web_grader import grade_web_evidence

        result = grade_web_evidence({"question": "test"})
        assert result["web_grade"].decision == "weak"


class TestWebGraderThreshold:
    def test_score_below_threshold_overridden_to_weak(self, monkeypatch):
        import agents.web_grader as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM(0.49, "good"))
        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(web_grade_threshold=0.5))

        result = mod.grade_web_evidence(_make_state_with_results())
        assert result["web_grade"].decision == "weak"
        assert result["web_grade"].score == 0.49

    def test_score_at_threshold_stays_good(self, monkeypatch):
        import agents.web_grader as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM(0.50, "good"))
        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(web_grade_threshold=0.5))

        result = mod.grade_web_evidence(_make_state_with_results())
        assert result["web_grade"].decision == "good"
        assert result["web_grade"].score == 0.50

    def test_high_score_good(self, monkeypatch):
        import agents.web_grader as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM(0.9, "good"))
        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(web_grade_threshold=0.5))

        result = mod.grade_web_evidence(_make_state_with_results())
        assert result["web_grade"].decision == "good"


class TestWebGraderFailure:
    def test_llm_failure_returns_weak(self, monkeypatch):
        import agents.web_grader as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FailingLLM())
        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(web_grade_threshold=0.5))

        result = mod.grade_web_evidence(_make_state_with_results())
        assert result["web_grade"].decision == "weak"


class TestBuildWebEvidenceBlock:
    def test_formats_results(self):
        from agents.web_grader import _build_web_evidence_block

        state = _make_state_with_results()
        block = _build_web_evidence_block(state)
        assert "Python.org" in block
        assert "https://python.org" in block
        assert "Python is a programming language" in block

    def test_empty_returns_empty(self):
        from agents.web_grader import _build_web_evidence_block

        assert _build_web_evidence_block({"web_results": []}) == ""


class TestWebGraderGraphPaths:
    def test_weak_kb_good_web_reaches_web_answer(self, monkeypatch):
        from graph.state import AnswerResult
        from graph.workflow import build_graph

        monkeypatch.setattr(
            "graph.workflow.route_question",
            lambda state: {"route": "kb"},
        )
        monkeypatch.setattr(
            "graph.workflow.retrieve_documents",
            lambda state: {
                "retrieved_docs": [],
                "kb_grade": GradeResult(score=0.1, decision="weak", reason="empty"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_kb_evidence",
            lambda state: {
                "kb_grade": GradeResult(score=0.1, decision="weak", reason="empty"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.search_web",
            lambda state: {
                "web_results": [
                    WebResult(title="T", url="https://x.com", content="good stuff", score=0.9),
                ],
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_web_evidence",
            lambda state: {
                "web_grade": GradeResult(score=0.8, decision="good", reason="relevant"),
            },
        )

        graph = build_graph()
        result = graph.invoke({"question": "test"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "web"

    def test_weak_kb_weak_web_reaches_fallback(self, monkeypatch):
        from graph.state import AnswerResult
        from graph.workflow import build_graph

        monkeypatch.setattr(
            "graph.workflow.route_question",
            lambda state: {"route": "kb"},
        )
        monkeypatch.setattr(
            "graph.workflow.retrieve_documents",
            lambda state: {
                "retrieved_docs": [],
                "kb_grade": GradeResult(score=0.0, decision="weak", reason="empty"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.grade_kb_evidence",
            lambda state: {
                "kb_grade": GradeResult(score=0.0, decision="weak", reason="empty"),
            },
        )
        monkeypatch.setattr(
            "graph.workflow.search_web",
            lambda state: {"web_results": [], "web_grade": GradeResult(score=0.0, decision="weak", reason="none")},
        )
        monkeypatch.setattr(
            "graph.workflow.grade_web_evidence",
            lambda state: {
                "web_grade": GradeResult(score=0.0, decision="weak", reason="none"),
            },
        )

        graph = build_graph()
        result = graph.invoke({"question": "obscure"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "fallback"
        assert answer.confidence == 0.0
