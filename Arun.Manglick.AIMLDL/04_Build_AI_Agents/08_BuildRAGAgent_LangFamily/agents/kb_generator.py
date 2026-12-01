from __future__ import annotations

import logging
import re

from config import get_llm
from agents.grounding import calculate_confidence, validate_citations
from agents.prompts.kb_answer_prompt import KB_ANSWER_PROMPT
from graph.state import AgentState, AnswerResult, Citation

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)


def _build_kb_evidence(state: AgentState) -> str:
    docs = state.get("retrieved_docs", [])
    if not docs:
        return ""
    parts = []
    for i, doc in enumerate(docs, 1):
        label = f"[{doc.chunk_id}]" if doc.chunk_id else f"[chunk-{i}]"
        parts.append(f"{label}\n{doc.content}")
    return "\n\n---\n\n".join(parts)


@traceable(name="generate_kb_answer")
def generate_kb_answer(state: AgentState) -> dict:
    """Generate a KB-grounded answer with citation validation."""
    question = state.get("question", "")
    docs = state.get("retrieved_docs", [])
    evidence = _build_kb_evidence(state)
    kb_grade = state.get("kb_grade")

    try:
        llm = get_llm(temperature=0.0)
        prompt = KB_ANSWER_PROMPT.format(question=question, evidence=evidence)
        response = llm.invoke([{"role": "user", "content": prompt}])
        # .text, not .content: models that emit thinking blocks return a list
        # of content blocks, and downstream citation parsing needs a string.
        answer_text = str(response.text) if hasattr(response, "text") else str(response)

        valid_citations, orphans = validate_citations(answer_text, docs)

        total_refs = len(valid_citations) + len(orphans)
        citation_ratio = len(valid_citations) / total_refs if total_refs > 0 else 0.0
        confidence = calculate_confidence(kb_grade, citation_ratio, len(valid_citations))

        limitations = ""
        if orphans:
            limitations = f"Orphan references removed: {', '.join(orphans)}"

        return {
            "answer": AnswerResult(
                answer=answer_text,
                sources=valid_citations,
                confidence=confidence,
                source_type="kb",
                limitations=limitations,
            ),
            "source_type": "kb",
        }
    except Exception as exc:
        logger.warning("KB answer generation failed: %s", exc)
        return {
            "answer": AnswerResult(
                answer=f"Unable to generate a KB-grounded answer: {exc}",
                sources=[],
                confidence=0.1,
                source_type="kb",
                limitations=f"Generation error: {exc}",
            ),
            "source_type": "kb",
        }
