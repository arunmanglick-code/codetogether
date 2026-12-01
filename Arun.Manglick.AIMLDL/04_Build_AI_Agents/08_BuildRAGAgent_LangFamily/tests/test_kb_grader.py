from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from graph.state import GradeResult, RetrievedDocument


class _MockStructuredGrader:
    """Mock that returns a predetermined GradeResult."""

    def __init__(self, score: float, decision: str, reason: str = "mock"):
        self._result = GradeResult(score=score, decision=decision, reason=reason)

    def invoke(self, messages):
        return self._result


class _MockLLM:
    def __init__(self, score: float, decision: str):
        self._score = score
        self._decision = decision

    def with_structured_output(self, schema, **kwargs):
        return _MockStructuredGrader(self._score, self._decision)


def _make_docs(n: int = 2) -> list[RetrievedDocument]:
    return [
        RetrievedDocument(
            content=f"Evidence chunk {i}",
            source=f"doc{i}.pdf",
            chunk_id=f"chunk-{i}",
        )
        for i in range(n)
    ]


class TestKBGraderEmptyEvidence:
    def test_empty_docs_returns_weak_no_llm(self):
        from agents.kb_grader import grade_kb_evidence

        result = grade_kb_evidence({"question": "test", "retrieved_docs": []})
        assert result["kb_grade"].decision == "weak"
        assert result["kb_grade"].score == 0.0

    def test_missing_docs_key_returns_weak(self):
        from agents.kb_grader import grade_kb_evidence

        result = grade_kb_evidence({"question": "test"})
        assert result["kb_grade"].decision == "weak"


class TestKBGraderThreshold:
    def test_score_below_threshold_overridden_to_weak(self, monkeypatch):
        mock_settings = MagicMock(kb_grade_threshold=0.6)
        monkeypatch.setattr("agents.kb_grader.get_settings", lambda: mock_settings)
        monkeypatch.setattr(
            "agents.kb_grader.get_llm",
            lambda **kw: _MockLLM(0.59, "good"),
        )
        from agents.kb_grader import grade_kb_evidence

        result = grade_kb_evidence({
            "question": "test",
            "retrieved_docs": _make_docs(),
        })
        assert result["kb_grade"].decision == "weak"
        assert result["kb_grade"].score == 0.59

    def test_score_at_threshold_stays_good(self, monkeypatch):
        mock_settings = MagicMock(kb_grade_threshold=0.6)
        monkeypatch.setattr("agents.kb_grader.get_settings", lambda: mock_settings)
        monkeypatch.setattr(
            "agents.kb_grader.get_llm",
            lambda **kw: _MockLLM(0.6, "good"),
        )
        from agents.kb_grader import grade_kb_evidence

        result = grade_kb_evidence({
            "question": "test",
            "retrieved_docs": _make_docs(),
        })
        assert result["kb_grade"].decision == "good"
        assert result["kb_grade"].score == 0.6

    def test_high_score_good(self, monkeypatch):
        mock_settings = MagicMock(kb_grade_threshold=0.6)
        monkeypatch.setattr("agents.kb_grader.get_settings", lambda: mock_settings)
        monkeypatch.setattr(
            "agents.kb_grader.get_llm",
            lambda **kw: _MockLLM(0.9, "good"),
        )
        from agents.kb_grader import grade_kb_evidence

        result = grade_kb_evidence({
            "question": "test",
            "retrieved_docs": _make_docs(),
        })
        assert result["kb_grade"].decision == "good"


class TestKBGraderFailure:
    def test_llm_failure_returns_weak(self, monkeypatch):
        mock_settings = MagicMock(kb_grade_threshold=0.6)
        monkeypatch.setattr("agents.kb_grader.get_settings", lambda: mock_settings)

        class _FailLLM:
            def with_structured_output(self, schema, **kwargs):
                class _Fail:
                    def invoke(self, msgs):
                        raise RuntimeError("LLM down")
                return _Fail()

        monkeypatch.setattr("agents.kb_grader.get_llm", lambda **kw: _FailLLM())
        from agents.kb_grader import grade_kb_evidence

        result = grade_kb_evidence({
            "question": "test",
            "retrieved_docs": _make_docs(),
        })
        assert result["kb_grade"].decision == "weak"


class TestBuildEvidenceBlock:
    def test_formats_docs_with_chunk_ids(self):
        from agents.kb_grader import _build_evidence_block

        state = {"retrieved_docs": _make_docs(2)}
        block = _build_evidence_block(state)
        assert "[chunk-0]" in block
        assert "[chunk-1]" in block
        assert "Evidence chunk 0" in block

    def test_empty_docs_returns_empty_string(self):
        from agents.kb_grader import _build_evidence_block

        assert _build_evidence_block({"retrieved_docs": []}) == ""
