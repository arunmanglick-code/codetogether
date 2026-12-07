"""Layer 1: exact provenance, and citations surviving a re-split."""

from __future__ import annotations

from agents.grounding import verify_claim
from graph.state import KBClaim, RetrievedDocument
from rag.chunking import recursive_split
from rag.loaders import LoadedDocument
from rag.provenance import (
    document_fingerprint,
    locate_quote,
    normalize_text,
    normalize_with_map,
    resolve_citation,
)


def _doc_text() -> str:
    # ~3,000 chars of distinct, numbered sentences so every span is unique.
    return " ".join(
        f"Rule {i} states that item {i} is limited to ${i}00 per year."
        for i in range(1, 60)
    )


def _as_retrieved(chunk) -> RetrievedDocument:
    return RetrievedDocument(
        content=chunk.content,
        source=chunk.source,
        chunk_id=chunk.chunk_id,
        start_char=chunk.start_char,
        end_char=chunk.end_char,
        doc_hash=chunk.doc_hash,
    )


class TestNormalization:
    def test_collapses_whitespace_and_maps_typography(self):
        assert normalize_text("A  \n\t b ’s “q” x ") == "A b 's \"q\" x"

    def test_index_map_points_back_into_original(self):
        original = "  alpha   beta\n\ngamma  "
        norm, index_map = normalize_with_map(original)
        assert norm == "alpha beta gamma"
        for pos, ch in enumerate(norm):
            if ch != " ":
                assert original[index_map[pos]] == ch

    def test_does_not_fold_case(self):
        assert normalize_text("Must") != normalize_text("must")


class TestLocateQuote:
    def test_exact_match_returns_original_offsets(self):
        text = "Intro.\n\nThe  deduction is   $1,160,000 per year.\nOutro."
        span = locate_quote(text, "The deduction is $1,160,000 per year.")
        assert span is not None
        assert normalize_text(text[span.start : span.end]) == "The deduction is $1,160,000 per year."

    def test_one_digit_difference_is_not_a_match(self):
        text = "The deduction is $1,160,000 per year."
        assert locate_quote(text, "The deduction is $1,260,000 per year.") is None

    def test_case_difference_is_not_a_match(self):
        assert locate_quote("Taxpayers MUST file.", "Taxpayers must file.") is None

    def test_empty_quote_never_matches(self):
        assert locate_quote("anything", "   ") is None

    def test_duplicate_quote_picks_occurrence_nearest_hint(self):
        boiler = "Consult a qualified tax professional."
        text = f"{boiler} " + "x" * 500 + f" {boiler} " + "y" * 500 + f" {boiler}"
        spans = [locate_quote(text, boiler, hint_start=h) for h in (0, 540, len(text))]
        assert spans[0].start < spans[1].start < spans[2].start


class TestResolveCitation:
    def test_verified_when_offsets_still_hold(self):
        text = _doc_text()
        quote = "Rule 7 states that item 7 is limited to $700 per year."
        span = locate_quote(text, quote)
        res = resolve_citation(
            quote, text, doc_hash=document_fingerprint(text),
            start_char=span.start, end_char=span.end,
        )
        assert res.status == "verified"
        assert res.document_changed is False

    def test_re_anchored_when_text_shifts(self):
        text = _doc_text()
        quote = "Rule 7 states that item 7 is limited to $700 per year."
        span = locate_quote(text, quote)
        shifted = "NEW PREAMBLE ADDED BY THE PUBLISHER. " + text
        res = resolve_citation(
            quote, shifted, doc_hash=document_fingerprint(text),
            start_char=span.start, end_char=span.end,
        )
        assert res.status == "re_anchored"
        assert res.document_changed is True
        assert normalize_text(shifted[res.start : res.end]) == quote

    def test_unverified_when_quote_text_was_amended(self):
        text = _doc_text()
        quote = "Rule 7 states that item 7 is limited to $700 per year."
        span = locate_quote(text, quote)
        amended = text.replace("$700 per year", "$900 per year")
        res = resolve_citation(
            quote, amended, doc_hash=document_fingerprint(text),
            start_char=span.start, end_char=span.end,
        )
        assert res.status == "unverified"
        assert res.document_changed is True

    def test_no_stored_anchor_still_resolves_by_exact_search(self):
        text = _doc_text()
        res = resolve_citation("Rule 9 states that item 9 is limited to $900 per year.", text)
        assert res.status == "re_anchored"


class TestChunkAnchors:
    def test_offsets_reproduce_chunk_content(self):
        doc = LoadedDocument(content=_doc_text(), source="p.txt", doc_type="txt")
        chunks = recursive_split([doc], chunk_size=300, chunk_overlap=50)
        assert len(chunks) > 5
        for chunk in chunks:
            assert chunk.start_char is not None
            assert doc.content[chunk.start_char : chunk.end_char] == chunk.content

    def test_doc_hash_is_split_independent_and_content_dependent(self):
        doc = LoadedDocument(content=_doc_text(), source="p.txt", doc_type="txt")
        other = LoadedDocument(content=_doc_text() + " Extra.", source="p.txt", doc_type="txt")
        a = recursive_split([doc], chunk_size=1000, chunk_overlap=200)
        b = recursive_split([doc], chunk_size=300, chunk_overlap=50)
        c = recursive_split([other], chunk_size=1000, chunk_overlap=200)
        assert {x.doc_hash for x in a} == {x.doc_hash for x in b}
        assert {x.doc_hash for x in a} != {x.doc_hash for x in c}


class TestResplitDurability:
    """The reviewer's scenario: chunk boundaries drift and the quote stops matching."""

    def test_citation_survives_resplit_at_different_sizes(self):
        doc = LoadedDocument(content=_doc_text(), source="p.txt", doc_type="txt")
        old_chunks = recursive_split([doc], chunk_size=1000, chunk_overlap=200)
        old = _as_retrieved(old_chunks[2])

        # A sentence that genuinely lives in the old chunk.
        sentence = next(
            s for s in (f"Rule {i} states that item {i} is limited to ${i}00 per year." for i in range(1, 60))
            if s in old.content
        )
        verdict = verify_claim(
            KBClaim(statement=sentence, chunk_id=old.chunk_id, quote=sentence), [old]
        )
        assert verdict.verified
        citation = verdict.citation

        new_chunks = recursive_split([doc], chunk_size=300, chunk_overlap=50)
        # The chunk-id based reference no longer exists after the re-split...
        assert citation.chunk_id not in {c.chunk_id for c in new_chunks}
        # ...but the document-anchored citation still resolves, unchanged.
        res = resolve_citation(
            citation.text, doc.content,
            doc_hash=citation.doc_hash, start_char=citation.start_char, end_char=citation.end_char,
        )
        assert res.status == "verified"
        assert res.document_changed is False

    def test_quote_straddling_new_chunk_boundary_still_resolves(self):
        doc = LoadedDocument(content=_doc_text(), source="p.txt", doc_type="txt")
        chunks = recursive_split([doc], chunk_size=300, chunk_overlap=0)
        boundary = chunks[1].end_char
        # A quote spanning the seam between two chunks.
        quote = normalize_text(doc.content[boundary - 40 : boundary + 40])
        assert not any(locate_quote(c.content, quote) for c in chunks)
        assert locate_quote(doc.content, quote) is not None
        assert resolve_citation(quote, doc.content).status == "re_anchored"
