from __future__ import annotations

import pytest

from graph.state import Citation, GradeResult, RetrievedDocument, WebResult
from agents.grounding import calculate_confidence, check_unsupported_claims, validate_citations


class TestValidateCitationsKB:
    def test_valid_chunk_id_references(self):
        docs = [
            RetrievedDocument(content="A", source="a.pdf", chunk_id="abc123"),
            RetrievedDocument(content="B", source="b.pdf", chunk_id="def456"),
        ]
        text = "The answer is X [abc123] and Y [def456]."
        valid, orphans = validate_citations(text, docs)
        assert len(valid) == 2
        assert orphans == []
        assert valid[0].chunk_id == "abc123"
        assert valid[1].chunk_id == "def456"

    def test_orphan_references_detected(self):
        docs = [RetrievedDocument(content="A", source="a.pdf", chunk_id="abc123")]
        text = "See [abc123] and also [nonexistent]."
        valid, orphans = validate_citations(text, docs)
        assert len(valid) == 1
        assert orphans == ["nonexistent"]

    def test_no_references_returns_empty(self):
        docs = [RetrievedDocument(content="A", source="a.pdf", chunk_id="abc123")]
        text = "No citations here."
        valid, orphans = validate_citations(text, docs)
        assert valid == []
        assert orphans == []

    def test_duplicate_references_deduplicated(self):
        docs = [RetrievedDocument(content="A", source="a.pdf", chunk_id="abc123")]
        text = "First [abc123] then again [abc123]."
        valid, orphans = validate_citations(text, docs)
        assert len(valid) == 1

    def test_docs_without_chunk_id_skipped(self):
        docs = [RetrievedDocument(content="A", source="a.pdf")]
        text = "Reference [something]."
        valid, orphans = validate_citations(text, docs)
        assert len(valid) == 0
        assert orphans == ["something"]


class TestValidateCitationsWeb:
    def test_valid_url_references(self):
        results = [
            WebResult(title="T1", url="https://example.com/a", content="A", score=0.9),
            WebResult(title="T2", url="https://example.com/b", content="B", score=0.8),
        ]
        text = "See [https://example.com/a] and [https://example.com/b]."
        valid, orphans = validate_citations(text, results)
        assert len(valid) == 2
        assert orphans == []
        assert valid[0].url == "https://example.com/a"

    def test_mixed_valid_and_orphan_urls(self):
        results = [WebResult(title="T", url="https://real.com", content="X", score=0.9)]
        text = "From [https://real.com] and [https://fake.com]."
        valid, orphans = validate_citations(text, results)
        assert len(valid) == 1
        assert orphans == ["https://fake.com"]


class TestCalculateConfidence:
    def test_no_grade_returns_zero(self):
        assert calculate_confidence(None, 1.0, 5) == 0.0

    def test_perfect_signals(self):
        grade = GradeResult(score=1.0, decision="good", reason="perfect")
        result = calculate_confidence(grade, 1.0, 3)
        assert result == 1.0

    def test_partial_signals(self):
        grade = GradeResult(score=0.5, decision="good", reason="ok")
        result = calculate_confidence(grade, 0.5, 1)
        assert 0.0 < result < 1.0

    def test_zero_sources_zero_coverage(self):
        grade = GradeResult(score=0.8, decision="good", reason="ok")
        result = calculate_confidence(grade, 0.0, 0)
        assert result == pytest.approx(0.32, abs=0.01)

    def test_coverage_caps_at_three(self):
        grade = GradeResult(score=0.5, decision="good", reason="ok")
        c3 = calculate_confidence(grade, 0.5, 3)
        c10 = calculate_confidence(grade, 0.5, 10)
        assert c3 == c10


class TestCheckUnsupportedClaims:
    def test_all_cited_returns_empty(self):
        text = "Claim A [src1]. Claim B [src2]."
        citations = [
            Citation(text="", source="s", chunk_id="src1"),
            Citation(text="", source="s", chunk_id="src2"),
        ]
        result = check_unsupported_claims(text, ["evidence"], citations)
        assert result == []

    def test_uncited_long_sentence_flagged(self):
        text = "This is a short intro. This is a much longer claim that has no citation reference at all."
        citations = []
        result = check_unsupported_claims(text, ["evidence"], citations)
        assert len(result) == 1
        assert "longer claim" in result[0]

    def test_short_sentences_ignored(self):
        text = "OK. Sure. Got it."
        citations = []
        result = check_unsupported_claims(text, [], citations)
        assert result == []

    def test_empty_text_returns_empty(self):
        result = check_unsupported_claims("", [], [])
        assert result == []
