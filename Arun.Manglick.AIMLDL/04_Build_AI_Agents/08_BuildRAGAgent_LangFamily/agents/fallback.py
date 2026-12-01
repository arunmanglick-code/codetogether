from __future__ import annotations

import logging

from graph.state import AgentState, AnswerResult

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)


def _describe_grade(grade, label: str) -> str:
    if grade is None:
        return f"{label}: not attempted"
    return f"{label}: score={grade.score:.2f}, decision={grade.decision} — {grade.reason}"


@traceable(name="fallback_response")
def fallback_response(state: AgentState) -> dict:
    """Produce a fallback response explaining what was tried and why it failed."""
    question = state.get("question", "")
    kb_grade = state.get("kb_grade")
    web_grade = state.get("web_grade")

    kb_status = _describe_grade(kb_grade, "KB retrieval")
    web_status = _describe_grade(web_grade, "Web search")

    answer_text = (
        "I was unable to find sufficient evidence to answer your question. "
        f"{kb_status}. {web_status}. "
        "Try rephrasing with more specific terms or narrowing the scope of your question."
    )

    return {
        "answer": AnswerResult(
            answer=answer_text,
            sources=[],
            confidence=0.0,
            source_type="fallback",
            limitations=(
                f"Tried KB retrieval and web search for: '{question}'. "
                "Both produced weak or no evidence."
            ),
        ),
        "source_type": "fallback",
    }
