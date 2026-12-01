from __future__ import annotations

import re

from graph.state import Citation, GradeResult, RetrievedDocument, WebResult


def validate_citations(
    answer_text: str,
    available_sources: list[RetrievedDocument] | list[WebResult],
) -> tuple[list[Citation], list[str]]:
    """Find citation references in answer text and match against available sources.

    For KB sources: looks for [chunk_id] patterns.
    For Web sources: looks for [url] patterns.
    Returns (valid_citations, orphan_references).
    """
    refs = re.findall(r"\[([^\]]+)\]", answer_text)
    if not refs:
        return [], []

    source_lookup: dict[str, Citation] = {}
    for src in available_sources:
        if isinstance(src, RetrievedDocument):
            if src.chunk_id:
                source_lookup[src.chunk_id] = Citation(
                    text="", source=src.source, chunk_id=src.chunk_id
                )
        elif isinstance(src, WebResult):
            source_lookup[src.url] = Citation(
                text="", source=src.title, url=src.url
            )

    valid: list[Citation] = []
    orphans: list[str] = []
    seen: set[str] = set()

    for ref in refs:
        if ref in seen:
            continue
        seen.add(ref)
        if ref in source_lookup:
            valid.append(source_lookup[ref])
        else:
            orphans.append(ref)

    return valid, orphans


def calculate_confidence(
    grade: GradeResult | None,
    citation_ratio: float,
    source_count: int,
) -> float:
    """Calculate confidence score from evidence quality signals.

    Weighted: grade.score * 0.4 + citation_ratio * 0.3 + coverage * 0.3
    where coverage = min(source_count / 3, 1.0).
    Returns 0.0 if no grade.
    """
    if grade is None:
        return 0.0
    coverage = min(source_count / 3.0, 1.0) if source_count > 0 else 0.0
    raw = grade.score * 0.4 + citation_ratio * 0.3 + coverage * 0.3
    return round(min(max(raw, 0.0), 1.0), 4)


def check_unsupported_claims(
    answer_text: str,
    evidence_texts: list[str],
    citations: list[Citation],
) -> list[str]:
    """Find sentences in the answer that have no nearby citation.

    A sentence is considered "supported" if it contains a bracketed reference
    or is a short transitional/introductory sentence (< 30 chars).
    Returns list of unsupported claim sentences.
    """
    sentences = re.split(r"(?<=[.!?])\s+", answer_text.strip())
    if not sentences:
        return []

    citation_refs = {c.chunk_id for c in citations if c.chunk_id}
    citation_refs |= {c.url for c in citations if c.url}

    unsupported: list[str] = []
    for sentence in sentences:
        if len(sentence.strip()) < 30:
            continue
        if re.search(r"\[([^\]]+)\]", sentence):
            continue
        unsupported.append(sentence.strip())

    return unsupported
