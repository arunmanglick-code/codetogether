from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from graph.state import (
    AnswerResult,
    GradeResult,
    KBAnswerDraft,
    KBClaim,
    RetrievedDocument,
    WebResult,
)


class _FakeResponse:
    """Mimics LangChain's AIMessage: `.content` may be a plain string or a list
    of content blocks, while `.text` always yields the concatenated text."""

    def __init__(self, content):
        self.content = content

    @property
    def text(self) -> str:
        if isinstance(self.content, str):
            return self.content
        return "".join(
            block.get("text", "")
            for block in self.content
            if isinstance(block, dict) and block.get("type") == "text"
        )


class _FakeLLM:
    def __init__(self, text: str):
        self._text = text

    def invoke(self, messages):
        return _FakeResponse(self._text)


class _ThinkingBlockLLM:
    """Returns content as a block list, as models with thinking enabled do."""

    def __init__(self, text: str):
        self._text = text

    def invoke(self, messages):
        return _FakeResponse(
            [
                {"type": "thinking", "thinking": "internal reasoning"},
                {"type": "text", "text": self._text},
            ]
        )


class _FailingLLM:
    def invoke(self, messages):
        raise RuntimeError("LLM unavailable")

    def with_structured_output(self, schema, **kwargs):
        return self


class _StructuredLLM:
    """LLM whose structured output is a canned KBAnswerDraft."""

    def __init__(self, draft: KBAnswerDraft):
        self._draft = draft

    def with_structured_output(self, schema, **kwargs):
        draft = self._draft

        class _Structured:
            def invoke(self, messages):
                return draft

        return _Structured()


CHUNK0_TEXT = "RAG stands for Retrieval-Augmented Generation, a technique that combines retrieval with generation."
CHUNK1_TEXT = "It works by retrieving relevant documents and passing them to a language model."


def _make_kb_state():
    return {
        "question": "What is RAG?",
        "retrieved_docs": [
            RetrievedDocument(content=CHUNK0_TEXT, source="doc.pdf", chunk_id="chunk-0"),
            RetrievedDocument(content=CHUNK1_TEXT, source="doc.pdf", chunk_id="chunk-1"),
        ],
        "kb_grade": GradeResult(score=0.85, decision="good", reason="relevant"),
    }


def _claim(statement: str, chunk_id: str, quote: str) -> KBClaim:
    return KBClaim(statement=statement, chunk_id=chunk_id, quote=quote)


def _make_web_state():
    return {
        "question": "What is RAG?",
        "web_results": [
            WebResult(title="Wiki", url="https://wiki.com/rag", content="RAG explanation", score=0.9),
        ],
        "web_grade": GradeResult(score=0.75, decision="good", reason="relevant"),
    }


class TestKBGenerator:
    def test_generates_answer_with_citations(self, monkeypatch):
        import agents.kb_generator as mod

        draft = KBAnswerDraft(claims=[
            _claim("RAG stands for Retrieval-Augmented Generation.", "chunk-0",
                   "RAG stands for Retrieval-Augmented Generation"),
            _claim("It combines retrieval with generation.", "chunk-0",
                   "a technique that combines retrieval with generation"),
            _claim("It passes retrieved documents to a language model.", "chunk-1",
                   "retrieving relevant documents and passing them to a language model"),
        ])
        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _StructuredLLM(draft))
        result = mod.generate_kb_answer(_make_kb_state())
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "kb"
        assert len(answer.sources) == 3
        assert answer.confidence > 0.0
        assert "[chunk-0]" in answer.answer and "[chunk-1]" in answer.answer
        assert answer.limitations == ""
        # Citation text is the SOURCE's wording, not the model's copy.
        assert answer.sources[0].text == "RAG stands for Retrieval-Augmented Generation"

    def test_citation_carries_document_anchor(self, monkeypatch):
        import agents.kb_generator as mod

        doc = RetrievedDocument(
            content=CHUNK0_TEXT, source="doc.pdf", chunk_id="chunk-0",
            start_char=100, end_char=100 + len(CHUNK0_TEXT), doc_hash="h1",
        )
        draft = KBAnswerDraft(claims=[
            _claim("RAG stands for Retrieval-Augmented Generation.", "chunk-0",
                   "RAG stands for Retrieval-Augmented Generation"),
        ])
        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _StructuredLLM(draft))
        state = {"question": "q", "retrieved_docs": [doc],
                 "kb_grade": GradeResult(score=0.9, decision="good", reason="ok")}
        citation = mod.generate_kb_answer(state)["answer"].sources[0]
        assert (citation.start_char, citation.end_char) == (100, 100 + len("RAG stands for Retrieval-Augmented Generation"))
        assert citation.doc_hash == "h1"

    def test_orphan_references_noted_in_limitations(self, monkeypatch):
        import agents.kb_generator as mod

        draft = KBAnswerDraft(claims=[
            _claim("RAG stands for Retrieval-Augmented Generation.", "chunk-0",
                   "RAG stands for Retrieval-Augmented Generation"),
            _claim("An unsupported claim.", "nonexistent", "some quote that is long enough"),
        ])
        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _StructuredLLM(draft))
        result = mod.generate_kb_answer(_make_kb_state())
        answer: AnswerResult = result["answer"]
        assert "nonexistent" in answer.limitations
        # The dropped claim is gone from the text, not merely mentioned.
        assert "unsupported claim" not in answer.answer
        assert len(answer.sources) == 1

    def test_llm_failure_returns_error_answer(self, monkeypatch):
        import agents.kb_generator as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FailingLLM())
        result = mod.generate_kb_answer(_make_kb_state())
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "kb"
        assert answer.confidence == 0.1
        assert "Generation error" in answer.limitations

    def test_no_docs_produces_zero_citations(self, monkeypatch):
        import agents.kb_generator as mod

        # No docs: must abstain without even calling the model.
        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FailingLLM())
        state = {"question": "test", "retrieved_docs": [], "kb_grade": None}
        result = mod.generate_kb_answer(state)
        assert result["answer"].sources == []
        assert result["answer"].confidence == 0.0


class TestWebGenerator:
    def test_generates_answer_with_url_citations(self, monkeypatch):
        import agents.web_generator as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM(
            "According to web sources [https://wiki.com/rag], RAG is a framework."
        ))
        result = mod.generate_web_answer(_make_web_state())
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "web"
        assert len(answer.sources) == 1
        assert answer.sources[0].url == "https://wiki.com/rag"

    def test_llm_failure_returns_error_answer(self, monkeypatch):
        import agents.web_generator as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FailingLLM())
        result = mod.generate_web_answer(_make_web_state())
        answer: AnswerResult = result["answer"]
        assert answer.confidence == 0.1
        assert "Generation error" in answer.limitations

    def test_empty_web_results_zero_confidence(self, monkeypatch):
        import agents.web_generator as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM("No web results."))
        state = {"question": "test", "web_results": [], "web_grade": None}
        result = mod.generate_web_answer(state)
        assert result["answer"].confidence == 0.0


class TestDirectResponder:
    def test_generates_direct_answer(self, monkeypatch):
        import agents.direct_responder as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM("Hello! How can I help?"))
        result = mod.direct_response({"question": "Hello"})
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "direct"
        assert answer.confidence == 0.7
        assert answer.sources == []

    def test_llm_failure_fallback_text(self, monkeypatch):
        import agents.direct_responder as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FailingLLM())
        result = mod.direct_response({"question": "Hi"})
        assert "Direct response to: Hi" in result["answer"].answer


class TestFallbackResponder:
    def test_includes_grade_details(self):
        from agents.fallback import fallback_response

        kb_grade = GradeResult(score=0.2, decision="weak", reason="irrelevant")
        web_grade = GradeResult(score=0.1, decision="weak", reason="no results")
        result = fallback_response({
            "question": "obscure topic",
            "kb_grade": kb_grade,
            "web_grade": web_grade,
        })
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "fallback"
        assert answer.confidence == 0.0
        assert "KB retrieval" in answer.answer
        assert "Web search" in answer.answer

    def test_missing_grades_handled(self):
        from agents.fallback import fallback_response

        result = fallback_response({"question": "test"})
        assert "not attempted" in result["answer"].answer

    def test_fallback_always_zero_confidence(self):
        from agents.fallback import fallback_response

        result = fallback_response({"question": "anything"})
        assert result["answer"].confidence == 0.0


class TestThinkingBlockContent:
    """Models with thinking enabled return `.content` as a list of blocks, not a
    string. Citation parsing runs `re.findall` over the answer, so a list reaches
    it as `expected string or bytes-like object, got 'list'` — swallowed by the
    generators' except-clause into a confidence-0.1 stub.

    (The KB generator no longer parses free text: it takes structured output, so
    there is no content-block string to mishandle on that path.)
    """

    def test_web_generator_handles_block_list(self, monkeypatch):
        monkeypatch.setattr(
            "agents.web_generator.get_llm",
            lambda **kw: _ThinkingBlockLLM("Per [https://example.com/a] it works."),
        )
        from agents.web_generator import generate_web_answer

        result = generate_web_answer(_make_web_state())
        answer: AnswerResult = result["answer"]
        assert "Unable to generate" not in answer.answer
        assert answer.answer.startswith("Per [https://example.com/a]")

    def test_direct_responder_handles_block_list(self, monkeypatch):
        monkeypatch.setattr(
            "agents.direct_responder.get_llm",
            lambda **kw: _ThinkingBlockLLM("A direct answer."),
        )
        from agents.direct_responder import direct_response

        result = direct_response({"question": "hi"})
        assert result["answer"].answer == "A direct answer."
