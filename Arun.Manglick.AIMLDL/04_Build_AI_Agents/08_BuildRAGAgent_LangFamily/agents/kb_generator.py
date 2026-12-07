from __future__ import annotations

import logging

from config import get_llm
from agents.grounding import ClaimVerdict, calculate_confidence, verify_claims
from agents.prompts.kb_answer_prompt import KB_ANSWER_PROMPT
from graph.state import AgentState, AnswerResult, Citation, KBAnswerDraft

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)

_NO_EVIDENCE = "No relevant evidence was retrieved from the knowledge base."
_UNVERIFIABLE = (
    "I could not produce an answer that is verifiably supported by the "
    "knowledge base."
)


def _build_kb_evidence(state: AgentState) -> str:
    docs = state.get("retrieved_docs", [])
    if not docs:
        return ""
    parts = []
    for i, doc in enumerate(docs, 1):
        label = f"[{doc.chunk_id}]" if doc.chunk_id else f"[chunk-{i}]"
        parts.append(f"{label}\n{doc.content}")
    return "\n\n---\n\n".join(parts)


def _describe_rejections(verdicts: list[ClaimVerdict]) -> str:
    rejected = [v for v in verdicts if not v.verified]
    if not rejected:
        return ""
    details = []
    for v in rejected:
        statement = " ".join(v.claim.statement.split())
        if len(statement) > 80:
            statement = statement[:77] + "..."
        details.append(f'"{statement}" ({"; ".join(v.reasons)})')
    return f"Dropped {len(rejected)} claim(s) that failed verification: " + " | ".join(details)


def _compose_answer(verdicts: list[ClaimVerdict]) -> str:
    """Answer text is built ONLY from verified claims, so nothing unverified
    can reach the user, whatever the model wrote."""
    return " ".join(
        f"{v.claim.statement.strip()} [{v.citation.chunk_id}]"
        for v in verdicts
        if v.verified and v.citation is not None
    )


@traceable(name="generate_kb_answer")
def generate_kb_answer(state: AgentState) -> dict:
    """Generate a KB-grounded answer in which every claim is verified.

    Each claim must cite one retrieved chunk with a verbatim quote (layer 1) and
    must not assert numbers, dates, references or polarity absent from that
    quote (layer 2). Claims that fail are dropped; if none survive, the answer
    is an explicit abstention rather than unverified prose.
    """
    question = state.get("question", "")
    docs = state.get("retrieved_docs", [])
    kb_grade = state.get("kb_grade")

    if not docs:
        return {
            "answer": AnswerResult(
                answer=_NO_EVIDENCE,
                sources=[],
                confidence=0.0,
                source_type="kb",
                limitations=_NO_EVIDENCE,
            ),
            "source_type": "kb",
        }

    evidence = _build_kb_evidence(state)

    try:
        llm = get_llm(temperature=0.0)
        # json_schema, not the default forced tool call: current Claude models
        # reject tool_choice "any"/"tool", which the default method relies on.
        structured_llm = llm.with_structured_output(KBAnswerDraft, method="json_schema")
        prompt = KB_ANSWER_PROMPT.format(question=question, evidence=evidence)
        draft = structured_llm.invoke([{"role": "user", "content": prompt}])
        if isinstance(draft, dict):
            draft = KBAnswerDraft.model_validate(draft)
        if not isinstance(draft, KBAnswerDraft):
            raise ValueError("model did not return a structured answer")

        verdicts = verify_claims(draft.claims, docs)
        verified = [v for v in verdicts if v.verified and v.citation is not None]

        citations: list[Citation] = []
        seen: set[tuple[str, str]] = set()
        for v in verified:
            key = (v.citation.chunk_id, v.citation.text)
            if key not in seen:
                seen.add(key)
                citations.append(v.citation)

        limitations = " ".join(
            part for part in (draft.limitations.strip(), _describe_rejections(verdicts)) if part
        )
        for v in verdicts:
            if not v.verified:
                logger.info("Claim rejected: %s", v.reasons)

        if not verified:
            return {
                "answer": AnswerResult(
                    answer=_UNVERIFIABLE,
                    sources=[],
                    confidence=0.0,
                    source_type="kb",
                    limitations=limitations or _UNVERIFIABLE,
                ),
                "source_type": "kb",
            }

        # Ratio is per claim, not per unique reference, so repeating one valid
        # citation cannot mask dropped claims.
        citation_ratio = len(verified) / len(verdicts)
        confidence = calculate_confidence(
            kb_grade, citation_ratio, len({c.chunk_id for c in citations})
        )

        return {
            "answer": AnswerResult(
                answer=_compose_answer(verdicts),
                sources=citations,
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
