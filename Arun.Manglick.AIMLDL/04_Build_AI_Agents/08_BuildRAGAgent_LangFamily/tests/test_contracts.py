from __future__ import annotations

import pytest
from pydantic import ValidationError

from graph.state import (
    AnswerResult,
    Citation,
    ErrorRecord,
    GradeResult,
    RetrievedDocument,
    RouteDecision,
    WebResult,
)


class TestRouteDecision:
    def test_accepts_direct(self):
        rd = RouteDecision(route="direct")
        assert rd.route == "direct"

    def test_accepts_kb(self):
        rd = RouteDecision(route="kb")
        assert rd.route == "kb"

    def test_rejects_invalid_route(self):
        with pytest.raises(ValidationError):
            RouteDecision(route="web")


class TestGradeResult:
    def test_valid_good_grade(self):
        g = GradeResult(score=0.8, decision="good", reason="Relevant evidence")
        assert g.score == 0.8
        assert g.decision == "good"

    def test_valid_weak_grade(self):
        g = GradeResult(score=0.3, decision="weak", reason="Irrelevant")
        assert g.decision == "weak"

    def test_score_lower_bound(self):
        g = GradeResult(score=0.0, decision="weak")
        assert g.score == 0.0

    def test_score_upper_bound(self):
        g = GradeResult(score=1.0, decision="good")
        assert g.score == 1.0

    def test_score_below_zero_rejected(self):
        with pytest.raises(ValidationError):
            GradeResult(score=-0.1, decision="weak")

    def test_score_above_one_rejected(self):
        with pytest.raises(ValidationError):
            GradeResult(score=1.1, decision="good")

    def test_invalid_decision_rejected(self):
        with pytest.raises(ValidationError):
            GradeResult(score=0.5, decision="medium")


class TestAnswerResult:
    def test_valid_source_types(self):
        for st in ("direct", "kb", "web", "fallback"):
            a = AnswerResult(answer="test", source_type=st)
            assert a.source_type == st

    def test_invalid_source_type_rejected(self):
        with pytest.raises(ValidationError):
            AnswerResult(answer="test", source_type="unknown")

    def test_confidence_bounds(self):
        a = AnswerResult(answer="test", source_type="direct", confidence=0.5)
        assert a.confidence == 0.5

    def test_confidence_below_zero_rejected(self):
        with pytest.raises(ValidationError):
            AnswerResult(answer="test", source_type="direct", confidence=-0.1)

    def test_confidence_above_one_rejected(self):
        with pytest.raises(ValidationError):
            AnswerResult(answer="test", source_type="direct", confidence=1.1)

    def test_defaults(self):
        a = AnswerResult(answer="test", source_type="kb")
        assert a.sources == []
        assert a.confidence == 0.0
        assert a.limitations == ""


class TestRetrievedDocument:
    def test_minimal(self):
        d = RetrievedDocument(content="hello", source="file.pdf")
        assert d.content == "hello"
        assert d.metadata == {}

    def test_full(self):
        d = RetrievedDocument(
            content="hello",
            source="file.pdf",
            doc_type="pdf",
            page=3,
            section="intro",
            chunk_id="abc123",
            score=0.95,
            metadata={"author": "test"},
        )
        assert d.page == 3
        assert d.metadata["author"] == "test"


class TestWebResult:
    def test_minimal(self):
        w = WebResult(title="Page", url="https://example.com", content="text")
        assert w.published_date == ""
        assert w.score == 0.0

    def test_full(self):
        w = WebResult(
            title="Page",
            url="https://example.com",
            content="text",
            published_date="2024-01-01",
            score=0.9,
        )
        assert w.published_date == "2024-01-01"


class TestCitation:
    def test_defaults(self):
        c = Citation()
        assert c.text == ""
        assert c.url == ""


class TestErrorRecord:
    def test_basic(self):
        e = ErrorRecord(node="router", error_type="ValueError", message="bad route")
        assert e.recoverable is True
