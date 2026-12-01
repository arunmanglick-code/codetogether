from __future__ import annotations

import logging

from config import get_llm
from agents.grounding import calculate_confidence, validate_citations
from agents.prompts.web_answer_prompt import WEB_ANSWER_PROMPT
from graph.state import AgentState, AnswerResult

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)


def _build_web_evidence(state: AgentState) -> str:
    results = state.get("web_results", [])
    if not results:
        return ""
    parts = []
    for i, r in enumerate(results, 1):
        date_line = f"  Published: {r.published_date}\n" if r.published_date else ""
        parts.append(f"[{r.url}]\n  Title: {r.title}\n{date_line}  {r.content}")
    return "\n\n---\n\n".join(parts)


@traceable(name="generate_web_answer")
def generate_web_answer(state: AgentState) -> dict:
    """Generate a web-grounded answer with citation validation."""
    question = state.get("question", "")
    web_results = state.get("web_results", [])
    evidence = _build_web_evidence(state)
    web_grade = state.get("web_grade")

    try:
        llm = get_llm(temperature=0.0)
        prompt = WEB_ANSWER_PROMPT.format(question=question, evidence=evidence)
        response = llm.invoke([{"role": "user", "content": prompt}])
        # .text, not .content: models that emit thinking blocks return a list
        # of content blocks, and downstream citation parsing needs a string.
        answer_text = str(response.text) if hasattr(response, "text") else str(response)

        valid_citations, orphans = validate_citations(answer_text, web_results)

        total_refs = len(valid_citations) + len(orphans)
        citation_ratio = len(valid_citations) / total_refs if total_refs > 0 else 0.0
        confidence = calculate_confidence(web_grade, citation_ratio, len(valid_citations))

        limitations = ""
        if orphans:
            limitations = f"Orphan references removed: {', '.join(orphans)}"

        return {
            "answer": AnswerResult(
                answer=answer_text,
                sources=valid_citations,
                confidence=confidence,
                source_type="web",
                limitations=limitations,
            ),
            "source_type": "web",
        }
    except Exception as exc:
        logger.warning("Web answer generation failed: %s", exc)
        return {
            "answer": AnswerResult(
                answer=f"Unable to generate a web-grounded answer: {exc}",
                sources=[],
                confidence=0.1,
                source_type="web",
                limitations=f"Generation error: {exc}",
            ),
            "source_type": "web",
        }
