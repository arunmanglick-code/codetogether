from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from graph.state import AnswerResult, GradeResult, RetrievedDocument, WebResult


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


def _make_kb_state(answer_text: str = "Answer [chunk-0]. Also [chunk-1]."):
    return {
        "question": "What is RAG?",
        "retrieved_docs": [
            RetrievedDocument(content="RAG is ...", source="doc.pdf", chunk_id="chunk-0"),
            RetrievedDocument(content="It works ...", source="doc.pdf", chunk_id="chunk-1"),
        ],
        "kb_grade": GradeResult(score=0.85, decision="good", reason="relevant"),
    }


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

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM(
            "RAG stands for Retrieval-Augmented Generation [chunk-0]. It combines retrieval with generation [chunk-1]."
        ))
        result = mod.generate_kb_answer(_make_kb_state())
        answer: AnswerResult = result["answer"]
        assert answer.source_type == "kb"
        assert len(answer.sources) == 2
        assert answer.confidence > 0.0

    def test_orphan_references_noted_in_limitations(self, monkeypatch):
        import agents.kb_generator as mod

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM(
            "Answer [chunk-0] and [nonexistent]."
        ))
        result = mod.generate_kb_answer(_make_kb_state())
        answer: AnswerResult = result["answer"]
        assert "nonexistent" in answer.limitations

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

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _FakeLLM("No evidence found."))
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
    """

    def test_kb_generator_handles_block_list(self, monkeypatch):
        monkeypatch.setattr(
            "agents.kb_generator.get_llm",
            lambda **kw: _ThinkingBlockLLM("Answer [chunk-0]."),
        )
        from agents.kb_generator import generate_kb_answer

        result = generate_kb_answer(_make_kb_state())
        answer: AnswerResult = result["answer"]
        assert answer.answer == "Answer [chunk-0]."
        assert "Unable to generate" not in answer.answer
        assert len(answer.sources) == 1
        assert answer.sources[0].chunk_id == "chunk-0"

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
