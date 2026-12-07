from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field

from graph.state import (
    Citation,
    GradeResult,
    KBClaim,
    RetrievedDocument,
    WebResult,
)
from rag.provenance import MIN_QUOTE_CHARS, locate_quote, normalize_text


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


# ---------------------------------------------------------------------------
# Claim-level verification (KB answers)
#
# Layer 1 (rag.provenance): the quote must exist, verbatim, in the cited chunk.
# Layer 2 (below): the facts the claim asserts must be present in that quote.
#
# Layer 2 is deliberately mechanical and conservative: it rejects a claim when a
# number, date, section reference or negation appears in the statement but is
# not backed by the quote. It does NOT decide whether the statement is a fair
# reading of the quote (that is semantic entailment, a separate layer), and it
# will sometimes reject a faithful paraphrase. In a compliance setting a false
# rejection costs a re-ask; a false acceptance costs a wrong filing.
# ---------------------------------------------------------------------------

_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALES = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}

_NUMBER_WORD = "|".join(sorted([*_UNITS, *_TENS, *_SCALES], key=len, reverse=True))
_NUMBER_RUN_RE = re.compile(
    rf"\b(?:{_NUMBER_WORD})(?:[\s-]+(?:and[\s-]+)?(?:{_NUMBER_WORD}))*\b", re.I
)
_PERCENT_RE = re.compile(r"\s*(?:per\s?cent|percent|pct\.?)(?![A-Za-z])", re.I)
_NUMBER_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(%)?")
_DATE_RE = re.compile(r"(?<![\w/-])(\d{1,4})[/-](\d{1,2})[/-](\d{1,4})(?![\w/-])")

_MONTHS = {
    "january": "jan", "february": "feb", "march": "mar", "april": "apr",
    "june": "jun", "july": "jul", "august": "aug", "september": "sep",
    "october": "oct", "november": "nov", "december": "dec",
}
_MONTH_FULL_RE = re.compile(
    r"\b(January|February|March|April|June|July|August|September|October|November|December)\b"
)
# "May" is also a modal verb, so only count it when a day or year sits next to it.
_MONTH_MAY_RE = re.compile(r"\bMay\s+\d|\d(?:st|nd|rd|th)?\s+May\b|\bMay\b(?=,?\s+\d{4})")
_MONTH_ABBR_RE = re.compile(r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.?(?=\s+\d)")

_REF_KINDS = {
    "section": "section", "sections": "section", "sec": "section", "§": "section",
    "article": "article", "rule": "rule", "regulation": "regulation",
    "form": "form", "schedule": "schedule", "publication": "pub", "pub": "pub",
    "chapter": "chapter", "part": "part", "subpart": "subpart",
    "paragraph": "paragraph", "clause": "clause",
}
# Kind keyword is case-insensitive; the identifier must start with a digit or be
# an upper-case letter, so "part of the" or "form a view" are not references.
_REF_RE = re.compile(
    r"(?:(§+)|\b((?i:sections?|sec|articles?|rules?|regulations?|forms?|schedules?|"
    r"publications?|pub|chapters?|parts?|subparts?|paragraphs?|clauses?))\.?)"
    r"\s*(\d[\w.()-]*|[A-Z](?:-?\d[\w.()-]*)?)(?![a-z])"
)

_NEGATION_RE = re.compile(
    r"\b(?:not|no|never|none|neither|nor|cannot|without)\b|\b\w+n't\b", re.I
)
_NO_NUMBER_RE = re.compile(r"\bNo\.\s*\d")


def _words_to_digits(text: str) -> str:
    """Rewrite spelled-out numbers ("twelve", "two hundred") as digits.

    Without this, "twelve percent" in a statement would sail past the numeric
    check against a quote that says "10%". A lone "one" is left alone, since it
    is usually a pronoun rather than a quantity.
    """

    def _convert(match: re.Match[str]) -> str:
        run = match.group(0)
        words = re.findall(r"[a-z]+", run.lower())
        if words == ["one"]:
            return run
        total = current = 0
        for word in words:
            if word == "and":
                continue
            if word in _UNITS:
                current += _UNITS[word]
            elif word in _TENS:
                current += _TENS[word]
            elif word == "hundred":
                current = max(current, 1) * 100
            else:
                total += max(current, 1) * _SCALES[word]
                current = 0
        return str(total + current)

    return _NUMBER_RUN_RE.sub(_convert, text)


def _prepare(text: str) -> str:
    return _PERCENT_RE.sub("%", _words_to_digits(normalize_text(text)))


def _canonical_number(whole: str, frac: str | None, pct: str | None) -> str:
    digits = whole.replace(",", "") + (frac or "")
    try:
        value = format(Decimal(digits).normalize(), "f")
    except InvalidOperation:
        value = digits
    return value + (pct or "")


def extract_numbers(text: str) -> set[str]:
    """Canonical numeric tokens: "$1,000.50" -> "1000.5", "10 percent" -> "10%"."""
    prepared = _prepare(text)
    return {
        _canonical_number(m.group(1), m.group(2), m.group(3))
        for m in _NUMBER_RE.finditer(prepared)
    }


def extract_dates(text: str) -> set[str]:
    """Numeric dates ("01/05/2024") and month names ("month:jan")."""
    prepared = normalize_text(text)
    found = {
        "date:" + "/".join(str(int(part)) for part in m.groups())
        for m in _DATE_RE.finditer(prepared)
    }
    for m in _MONTH_FULL_RE.finditer(prepared):
        found.add("month:" + _MONTHS[m.group(1).lower()])
    for m in _MONTH_ABBR_RE.finditer(prepared):
        found.add("month:" + m.group(1).lower()[:3])
    if _MONTH_MAY_RE.search(prepared):
        found.add("month:may")
    return found


def extract_references(text: str) -> set[tuple[str, str]]:
    """Legal/form references as (kind, identifier): ("section", "179(d)")."""
    refs: set[tuple[str, str]] = set()
    for m in _REF_RE.finditer(normalize_text(text)):
        label = "§" if m.group(1) else m.group(2).lower().rstrip(".")
        ident = m.group(3).lower().rstrip(".,;:")
        if ident.endswith(")") and ident.count("(") < ident.count(")"):
            ident = ident[:-1]
        refs.add((_REF_KINDS.get(label, label), ident))
    return refs


def _reference_supported(ref: tuple[str, str], quote_refs: set[tuple[str, str]]) -> bool:
    kind, ident = ref
    for q_kind, q_ident in quote_refs:
        if q_kind != kind:
            continue
        # A statement may be LESS specific than the quote ("Section 179" for
        # "Section 179(d)") but never more specific.
        if q_ident == ident or q_ident.startswith(ident + "("):
            return True
    return False


def has_negation(text: str) -> bool:
    return bool(_NEGATION_RE.search(_NO_NUMBER_RE.sub("", normalize_text(text))))


def check_claim_facts(statement: str, quote: str) -> list[str]:
    """Layer 2: facts asserted by `statement` that `quote` does not back.

    Returns a list of failure reasons, empty when every number, date, reference
    and the negation polarity in the statement is present in the quote.
    """
    reasons: list[str] = []

    for num in sorted(extract_numbers(statement) - extract_numbers(quote)):
        reasons.append(f"number_not_in_quote: {num}")

    for date in sorted(extract_dates(statement) - extract_dates(quote)):
        reasons.append(f"date_not_in_quote: {date.split(':', 1)[1]}")

    quote_refs = extract_references(quote)
    for ref in sorted(extract_references(statement)):
        if not _reference_supported(ref, quote_refs):
            reasons.append(f"reference_not_in_quote: {ref[0]} {ref[1]}")

    s_neg, q_neg = has_negation(statement), has_negation(quote)
    if s_neg != q_neg:
        reasons.append(
            "negation_mismatch: statement is negated, quote is not"
            if s_neg
            else "negation_mismatch: quote is negated, statement is not"
        )
    return reasons


class ClaimVerdict(BaseModel):
    claim: KBClaim
    verified: bool
    reasons: list[str] = Field(default_factory=list)
    citation: Citation | None = None


def verify_claim(claim: KBClaim, docs: list[RetrievedDocument]) -> ClaimVerdict:
    """Run layer 1 then layer 2 on one claim. Fails closed on any problem."""

    def _reject(*reasons: str) -> ClaimVerdict:
        return ClaimVerdict(claim=claim, verified=False, reasons=list(reasons))

    if not claim.statement.strip():
        return _reject("empty_statement")

    chunk_id = claim.chunk_id.strip().strip("[]").strip()
    chunk = next((d for d in docs if d.chunk_id and d.chunk_id == chunk_id), None)
    if chunk is None:
        return _reject(f"unknown_chunk: {chunk_id or '(none)'}")

    if len(normalize_text(claim.quote)) < MIN_QUOTE_CHARS:
        return _reject(f"quote_too_short: needs at least {MIN_QUOTE_CHARS} characters")

    span = locate_quote(chunk.content, claim.quote)
    if span is None:
        other = next(
            (
                d.chunk_id
                for d in docs
                if d is not chunk and locate_quote(d.content, claim.quote) is not None
            ),
            None,
        )
        if other:
            return _reject(f"quote_in_different_chunk: found in {other}, cited {chunk_id}")
        return _reject("quote_not_in_chunk")

    # Everything below is judged against the SOURCE text, not the model's copy.
    source_quote = chunk.content[span.start : span.end]
    fact_failures = check_claim_facts(claim.statement, source_quote)
    if fact_failures:
        return _reject(*fact_failures)

    anchored = chunk.start_char is not None
    return ClaimVerdict(
        claim=claim,
        verified=True,
        citation=Citation(
            text=source_quote,
            source=chunk.source,
            chunk_id=chunk.chunk_id,
            start_char=chunk.start_char + span.start if anchored else None,
            end_char=chunk.start_char + span.end if anchored else None,
            doc_hash=chunk.doc_hash,
        ),
    )


def verify_claims(
    claims: list[KBClaim], docs: list[RetrievedDocument]
) -> list[ClaimVerdict]:
    return [verify_claim(claim, docs) for claim in claims]
