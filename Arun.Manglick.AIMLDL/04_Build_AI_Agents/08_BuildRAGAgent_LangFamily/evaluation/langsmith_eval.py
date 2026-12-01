from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

THRESHOLDS = {
    "context_precision": 0.7,
    "context_recall": 0.7,
    "groundedness": 0.8,
    "faithfulness": 0.8,
    "answer_relevance": 0.7,
    "hallucination_rate": 0.2,
}


def context_precision(
    question: str,
    answer: str,
    contexts: list[str],
) -> float:
    """Fraction of retrieved contexts that are relevant to the question.

    Uses keyword overlap as a proxy. For LangSmith-based evaluation with an
    LLM judge, replace the body with an LLM call.
    """
    if not contexts:
        return 0.0
    q_tokens = set(re.findall(r"\w{3,}", question.lower()))
    if not q_tokens:
        return 0.0
    relevant = 0
    for ctx in contexts:
        ctx_tokens = set(re.findall(r"\w{3,}", ctx.lower()))
        if q_tokens & ctx_tokens:
            relevant += 1
    return relevant / len(contexts)


def context_recall(
    question: str,
    answer: str,
    contexts: list[str],
    reference_answer: str = "",
) -> float:
    """Fraction of key answer terms found in the retrieved contexts.

    If a reference_answer is provided, checks how many of its key terms
    appear in the contexts. Otherwise uses the generated answer.
    """
    target = reference_answer or answer
    target_tokens = set(re.findall(r"\w{3,}", target.lower()))
    if not target_tokens:
        return 0.0
    all_ctx = " ".join(contexts).lower()
    ctx_tokens = set(re.findall(r"\w{3,}", all_ctx))
    found = target_tokens & ctx_tokens
    return len(found) / len(target_tokens)


def groundedness(
    question: str,
    answer: str,
    contexts: list[str],
) -> float:
    """Fraction of answer sentences that are grounded in the contexts.

    A sentence is grounded if it shares substantive tokens with any context
    or is a short transitional sentence.
    """
    sentences = re.split(r"(?<=[.!?])\s+", answer.strip())
    if not sentences:
        return 0.0

    all_ctx_lower = " ".join(contexts).lower()
    ctx_tokens = set(re.findall(r"\w{3,}", all_ctx_lower))

    grounded_count = 0
    for s in sentences:
        if len(s.strip()) < 30:
            grounded_count += 1
            continue
        s_tokens = set(re.findall(r"\w{3,}", s.lower()))
        if not s_tokens:
            grounded_count += 1
            continue
        overlap = s_tokens & ctx_tokens
        if len(overlap) / len(s_tokens) >= 0.3:
            grounded_count += 1

    return grounded_count / len(sentences)


def faithfulness(
    question: str,
    answer: str,
    contexts: list[str],
) -> float:
    """Score of how faithfully the answer represents the contexts.

    Measures that answer claims are present in the evidence, not invented.
    Uses token-level overlap as a heuristic proxy.
    """
    answer_tokens = set(re.findall(r"\w{3,}", answer.lower()))
    if not answer_tokens:
        return 1.0
    all_ctx = " ".join(contexts).lower()
    ctx_tokens = set(re.findall(r"\w{3,}", all_ctx))
    if not ctx_tokens:
        return 0.0
    overlap = answer_tokens & ctx_tokens
    return len(overlap) / len(answer_tokens)


def answer_relevance(
    question: str,
    answer: str,
    contexts: list[str] | None = None,
) -> float:
    """Score of how well the answer addresses the question.

    Checks whether key question terms appear in the answer.
    """
    q_tokens = set(re.findall(r"\w{3,}", question.lower()))
    if not q_tokens:
        return 1.0
    a_tokens = set(re.findall(r"\w{3,}", answer.lower()))
    found = q_tokens & a_tokens
    return len(found) / len(q_tokens)


def hallucination_rate(
    question: str,
    answer: str,
    contexts: list[str],
) -> float:
    """Fraction of answer sentences with no grounding in contexts.

    Lower is better. Target: < 0.2.
    """
    g = groundedness(question, answer, contexts)
    return round(1.0 - g, 4)


ALL_EVALUATORS = {
    "context_precision": context_precision,
    "context_recall": context_recall,
    "groundedness": groundedness,
    "faithfulness": faithfulness,
    "answer_relevance": answer_relevance,
    "hallucination_rate": hallucination_rate,
}


def run_all_evaluators(
    question: str,
    answer: str,
    contexts: list[str],
    reference_answer: str = "",
) -> dict[str, dict]:
    """Run all evaluators and return results with pass/fail against thresholds."""
    results: dict[str, dict] = {}
    for name, func in ALL_EVALUATORS.items():
        if name == "context_recall":
            score = func(question, answer, contexts, reference_answer)
        elif name == "answer_relevance":
            score = func(question, answer, contexts)
        else:
            score = func(question, answer, contexts)

        threshold = THRESHOLDS[name]
        if name == "hallucination_rate":
            passed = score <= threshold
        else:
            passed = score >= threshold

        results[name] = {
            "score": round(score, 4),
            "threshold": threshold,
            "passed": passed,
        }
    return results
