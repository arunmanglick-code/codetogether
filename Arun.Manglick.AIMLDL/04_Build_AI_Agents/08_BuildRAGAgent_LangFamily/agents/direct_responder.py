from __future__ import annotations

import logging

from config import get_llm
from agents.prompts.direct_prompt import DIRECT_RESPONSE_PROMPT
from graph.state import AgentState, AnswerResult

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)


@traceable(name="direct_response")
def direct_response(state: AgentState) -> dict:
    """Answer a question directly using LLM general knowledge."""
    question = state.get("question", "")

    try:
        llm = get_llm(temperature=0.0)
        prompt = DIRECT_RESPONSE_PROMPT.format(question=question)
        response = llm.invoke([{"role": "user", "content": prompt}])
        # .text, not .content: models that emit thinking blocks return a list
        # of content blocks rather than a plain string.
        answer_text = str(response.text) if hasattr(response, "text") else str(response)
    except Exception as exc:
        logger.warning("Direct response failed: %s", exc)
        answer_text = f"Direct response to: {question}"

    return {
        "answer": AnswerResult(
            answer=answer_text,
            sources=[],
            confidence=0.7,
            source_type="direct",
            limitations="General knowledge only — no documents or web sources consulted.",
        ),
        "source_type": "direct",
    }
