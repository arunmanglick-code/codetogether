from __future__ import annotations

import logging

from config import get_llm, get_settings
from agents.prompts.web_grader_prompt import WEB_GRADER_PROMPT
from graph.state import AgentState, GradeResult

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)

_WEAK_EMPTY = GradeResult(score=0.0, decision="weak", reason="No web evidence to grade")


def _build_web_evidence_block(state: AgentState) -> str:
    """Format web results into a numbered evidence block."""
    results = state.get("web_results", [])
    if not results:
        return ""
    parts = []
    for i, r in enumerate(results, 1):
        date_line = f"  Published: {r.published_date}\n" if r.published_date else ""
        parts.append(f"[{i}] {r.title}\n  URL: {r.url}\n{date_line}  {r.content}")
    return "\n\n---\n\n".join(parts)


@traceable(name="grade_web_evidence")
def grade_web_evidence(state: AgentState) -> dict:
    """Grade the relevance of web search results using structured LLM output."""
    results = state.get("web_results", [])
    if not results:
        return {"web_grade": _WEAK_EMPTY}

    question = state.get("question", "")
    evidence = _build_web_evidence_block(state)
    settings = get_settings()

    try:
        llm = get_llm(temperature=0.0)
        # json_schema, not the default forced tool call: current Claude models
        # reject tool_choice "any"/"tool", which the default method relies on.
        structured_llm = llm.with_structured_output(GradeResult, method="json_schema")
        prompt = WEB_GRADER_PROMPT.format(question=question, evidence=evidence)
        grade: GradeResult = structured_llm.invoke(
            [{"role": "user", "content": prompt}]
        )

        if grade.score < settings.web_grade_threshold:
            grade = GradeResult(
                score=grade.score,
                decision="weak",
                reason=grade.reason,
            )

        return {"web_grade": grade}
    except Exception as exc:
        logger.warning("Web grading failed, defaulting to weak: %s", exc)
        return {
            "web_grade": GradeResult(
                score=0.0, decision="weak", reason=f"Grading error: {exc}"
            )
        }
