from __future__ import annotations

import logging

from config import get_llm, get_settings
from agents.prompts.kb_grader_prompt import KB_GRADER_PROMPT
from graph.state import AgentState, GradeResult

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)

_WEAK_EMPTY = GradeResult(score=0.0, decision="weak", reason="No evidence to grade")


def _build_evidence_block(state: AgentState) -> str:
    """Format retrieved documents into a numbered evidence block."""
    docs = state.get("retrieved_docs", [])
    if not docs:
        return ""
    parts = []
    for i, doc in enumerate(docs, 1):
        chunk_label = f"[{doc.chunk_id}]" if doc.chunk_id else f"[chunk-{i}]"
        parts.append(f"{chunk_label}\n{doc.content}")
    return "\n\n---\n\n".join(parts)


@traceable(name="grade_kb_evidence")
def grade_kb_evidence(state: AgentState) -> dict:
    """Grade the relevance of retrieved KB evidence using structured LLM output."""
    docs = state.get("retrieved_docs", [])
    if not docs:
        return {"kb_grade": _WEAK_EMPTY}

    question = state.get("question", "")
    evidence = _build_evidence_block(state)
    settings = get_settings()

    try:
        llm = get_llm(temperature=0.0)
        # json_schema, not the default forced tool call: current Claude models
        # reject tool_choice "any"/"tool", which the default method relies on.
        structured_llm = llm.with_structured_output(GradeResult, method="json_schema")
        prompt = KB_GRADER_PROMPT.format(question=question, evidence=evidence)
        grade: GradeResult = structured_llm.invoke(
            [{"role": "user", "content": prompt}]
        )

        if grade.score < settings.kb_grade_threshold:
            grade = GradeResult(
                score=grade.score,
                decision="weak",
                reason=grade.reason,
            )

        return {"kb_grade": grade}
    except Exception as exc:
        logger.warning("KB grading failed, defaulting to weak: %s", exc)
        return {
            "kb_grade": GradeResult(
                score=0.0, decision="weak", reason=f"Grading error: {exc}"
            )
        }
