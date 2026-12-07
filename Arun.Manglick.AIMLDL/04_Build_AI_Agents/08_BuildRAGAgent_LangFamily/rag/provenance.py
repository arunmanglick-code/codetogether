"""Layer 1 of citation grounding: exact provenance of a quoted passage.

Everything here is a pure function over strings, so it can run at answer time
(quote vs. retrieved chunk) and offline (quote vs. the full source document,
e.g. after the corpus has been re-split with different chunk boundaries).

"Exact" means exact after a deliberately narrow normalisation: runs of
whitespace collapse to one space, and typographic quotes/dashes/NBSP map to
their ASCII forms. The mapping is strictly one character to one character, so
offsets in the normalised text can always be translated back to offsets in the
original. There is NO case folding and NO fuzzy matching: in tax and compliance
text "10%" vs "12%" or "must" vs "must not" are one edit away from each other
and a similarity threshold would happily accept them.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal

# Shorter quotes ("10%", "the tax") match almost anywhere and prove nothing.
MIN_QUOTE_CHARS = 15

_CHAR_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "‐": "-",
        "‑": "-",
        "‒": "-",
        "–": "-",
        "—": "-",
        " ": " ",
    }
)


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Normalise `text`; return (normalised, index_map).

    `index_map[i]` is the offset in the ORIGINAL text of normalised char `i`.
    """
    out: list[str] = []
    index_map: list[int] = []
    prev_space = True  # also drops leading whitespace
    for i, ch in enumerate(text.translate(_CHAR_MAP)):
        if ch.isspace():
            if prev_space:
                continue
            out.append(" ")
            index_map.append(i)
            prev_space = True
        else:
            out.append(ch)
            index_map.append(i)
            prev_space = False
    if out and out[-1] == " ":
        out.pop()
        index_map.pop()
    return "".join(out), index_map


def normalize_text(text: str) -> str:
    return normalize_with_map(text)[0]


def document_fingerprint(text: str) -> str:
    """Content hash of a document, insensitive to whitespace-only changes."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Span:
    start: int  # offset into the original text, inclusive
    end: int  # offset into the original text, exclusive


def locate_quote(
    text: str, quote: str, hint_start: int | None = None
) -> Span | None:
    """Find `quote` in `text` by exact normalised match.

    If the quote occurs more than once (boilerplate), the occurrence closest to
    `hint_start` wins, so a re-anchored citation stays near where it used to be.
    Returns None when there is no exact match.
    """
    norm_quote = normalize_text(quote)
    if not norm_quote:
        return None
    norm_text, index_map = normalize_with_map(text)

    positions: list[int] = []
    pos = norm_text.find(norm_quote)
    while pos != -1:
        positions.append(pos)
        pos = norm_text.find(norm_quote, pos + 1)
    if not positions:
        return None

    def _orig_start(p: int) -> int:
        return index_map[p]

    if hint_start is None:
        best = positions[0]
    else:
        best = min(positions, key=lambda p: abs(_orig_start(p) - hint_start))

    start = index_map[best]
    end = index_map[best + len(norm_quote) - 1] + 1
    return Span(start=start, end=end)


ResolveStatus = Literal["verified", "re_anchored", "unverified"]


@dataclass(frozen=True)
class Resolution:
    status: ResolveStatus
    start: int | None = None
    end: int | None = None
    # True when the stored doc_hash no longer matches the document supplied.
    document_changed: bool = False


def resolve_citation(
    quote: str,
    doc_text: str,
    *,
    doc_hash: str = "",
    start_char: int | None = None,
    end_char: int | None = None,
) -> Resolution:
    """Re-resolve a stored citation against the (possibly re-split) source doc.

    - "verified":    the stored offsets still hold exactly this quote.
    - "re_anchored": offsets drifted (re-split, edited text) but the exact quote
                     still exists in the document; new offsets are returned.
    - "unverified":  the quote no longer exists. Treat the citation as broken.

    Chunk boundaries never matter here, because the check is against the whole
    document rather than against any one chunk.
    """
    changed = bool(doc_hash) and doc_hash != document_fingerprint(doc_text)
    norm_quote = normalize_text(quote)

    if (
        norm_quote
        and start_char is not None
        and end_char is not None
        and 0 <= start_char < end_char <= len(doc_text)
        and normalize_text(doc_text[start_char:end_char]) == norm_quote
    ):
        return Resolution("verified", start_char, end_char, changed)

    span = locate_quote(doc_text, quote, hint_start=start_char)
    if span is None:
        return Resolution("unverified", None, None, changed)
    return Resolution("re_anchored", span.start, span.end, changed)
