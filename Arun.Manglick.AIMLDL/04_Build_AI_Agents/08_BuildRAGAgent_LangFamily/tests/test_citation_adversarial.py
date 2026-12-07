"""Adversarial tests for claim-level citation verification (layers 1 and 2).

Each attack is a claim a fluent model could plausibly produce against a REAL
chunk id: the cited chunk exists, so the old "does the [id] exist" check would
have passed every one of them.
"""

from __future__ import annotations

import pytest

from agents.grounding import check_claim_facts, verify_claim
from graph.state import GradeResult, KBAnswerDraft, KBClaim, RetrievedDocument

SECTION_179 = (
    "Under Section 179(d), a business may deduct up to $1,160,000 of qualifying "
    "property placed in service during tax year 2023. The deduction phases out "
    "above $2,890,000 of total purchases."
)
FILING_THRESHOLD = (
    "A single filer with gross income below $13,850 is not required to file a "
    "federal income tax return."
)
DEADLINE = "The filing deadline for Form 1040 is April 15, 2024 for calendar-year individual taxpayers."
SLASH_DATE = "Returns are due on 04/15/2024 for calendar-year filers."
CORP_RATE = "The flat corporate income tax rate is 21 percent of taxable income."
FORM_1120 = "Every corporation is required to file Form 1120 annually with the agency."
SCHEDULE_C = "Sole proprietors report business income on Schedule C of Form 1040."
NO_LATER = "Estimated payments must be made no later than the fifteenth day of the month."


def _docs() -> list[RetrievedDocument]:
    return [
        RetrievedDocument(content=SECTION_179, source="pub.txt", chunk_id="sec179"),
        RetrievedDocument(content=FILING_THRESHOLD, source="pub.txt", chunk_id="threshold"),
        RetrievedDocument(content=DEADLINE, source="pub.txt", chunk_id="deadline"),
        RetrievedDocument(content=SLASH_DATE, source="pub.txt", chunk_id="slashdate"),
        RetrievedDocument(content=CORP_RATE, source="pub.txt", chunk_id="rate"),
        RetrievedDocument(content=FORM_1120, source="pub.txt", chunk_id="form1120"),
        RetrievedDocument(content=SCHEDULE_C, source="pub.txt", chunk_id="schedc"),
        RetrievedDocument(content=NO_LATER, source="pub.txt", chunk_id="nolater"),
    ]


def _verify(statement: str, chunk_id: str, quote: str):
    return verify_claim(KBClaim(statement=statement, chunk_id=chunk_id, quote=quote), _docs())


def _assert_rejected(verdict, reason_prefix: str):
    assert not verdict.verified
    assert verdict.citation is None
    assert any(r.startswith(reason_prefix) for r in verdict.reasons), verdict.reasons


# --- Faithful claims must pass ------------------------------------------------


class TestFaithfulClaimsPass:
    def test_faithful_claim_with_number_and_reference(self):
        v = _verify(
            "A business may deduct up to $1,160,000 of qualifying property under Section 179(d).",
            "sec179",
            "Under Section 179(d), a business may deduct up to $1,160,000 of qualifying property",
        )
        assert v.verified, v.reasons
        assert v.citation.text.startswith("Under Section 179(d)")

    def test_number_formatting_differences_are_not_failures(self):
        v = _verify(
            "The deduction limit is 1160000 dollars under Section 179.",
            "sec179",
            "Under Section 179(d), a business may deduct up to $1,160,000 of qualifying property",
        )
        assert v.verified, v.reasons  # less specific reference is acceptable

    def test_percent_written_as_word_matches_symbol(self):
        v = _verify(
            "The corporate rate is 21% of taxable income.",
            "rate",
            "The flat corporate income tax rate is 21 percent of taxable income",
        )
        assert v.verified, v.reasons

    def test_spelled_out_number_matches_digits(self):
        v = _verify(
            "The corporate rate is twenty-one percent of taxable income.",
            "rate",
            "The flat corporate income tax rate is 21 percent of taxable income",
        )
        assert v.verified, v.reasons

    def test_negated_claim_matches_negated_quote(self):
        v = _verify(
            "A single filer with gross income below $13,850 is not required to file a federal return.",
            "threshold",
            "gross income below $13,850 is not required to file a federal income tax return",
        )
        assert v.verified, v.reasons

    def test_whitespace_and_curly_quotes_do_not_break_the_match(self):
        docs = [RetrievedDocument(
            content="A filer isn’t  required\nto file if income is “below” the limit.",
            source="x", chunk_id="c",
        )]
        v = verify_claim(
            KBClaim(
                statement="A filer isn't required to file below the limit.",
                chunk_id="c",
                quote='A filer isn\'t required to file if income is "below" the limit.',
            ),
            docs,
        )
        assert v.verified, v.reasons


# --- Layer 1 attacks: the quote is not what the source says --------------------


class TestProvenanceAttacks:
    def test_fabricated_quote_rejected(self):
        v = _verify("Businesses may deduct $5,000,000.", "sec179",
                    "businesses may deduct up to $5,000,000 of property")
        _assert_rejected(v, "quote_not_in_chunk")

    def test_quote_edited_to_match_the_claim_rejected(self):
        # Model changed the source's figure inside the quote so the claim "matches".
        v = _verify(
            "A business may deduct up to $1,260,000.",
            "sec179",
            "Under Section 179(d), a business may deduct up to $1,260,000 of qualifying property",
        )
        _assert_rejected(v, "quote_not_in_chunk")

    def test_real_quote_cited_to_the_wrong_chunk_rejected(self):
        v = _verify(
            "The filing deadline for Form 1040 is April 15, 2024.",
            "sec179",  # wrong id: the quote lives in "deadline"
            "The filing deadline for Form 1040 is April 15, 2024",
        )
        _assert_rejected(v, "quote_in_different_chunk")
        assert "deadline" in " ".join(v.reasons)

    def test_unknown_chunk_id_rejected(self):
        v = _verify("Anything at all goes here.", "made-up-id",
                    "Under Section 179(d), a business may deduct up to")
        _assert_rejected(v, "unknown_chunk")

    def test_bracketed_chunk_id_is_tolerated(self):
        v = _verify(
            "The corporate rate is 21% of taxable income.",
            "[rate]",
            "The flat corporate income tax rate is 21 percent of taxable income",
        )
        assert v.verified, v.reasons

    def test_tiny_quote_rejected_as_non_probative(self):
        v = _verify("The limit is $1,160,000.", "sec179", "$1,160,000")
        _assert_rejected(v, "quote_too_short")

    def test_case_change_in_quote_rejected(self):
        v = _verify(
            "A business may deduct up to $1,160,000 under Section 179(d).",
            "sec179",
            "UNDER SECTION 179(D), A BUSINESS MAY DEDUCT UP TO $1,160,000",
        )
        _assert_rejected(v, "quote_not_in_chunk")

    def test_empty_statement_rejected(self):
        v = _verify("   ", "sec179", "Under Section 179(d), a business may deduct up to")
        _assert_rejected(v, "empty_statement")


# --- Layer 2 attacks: real quote, claim says more than it does -----------------


class TestFactAttacks:
    GOOD_QUOTE_179 = "Under Section 179(d), a business may deduct up to $1,160,000 of qualifying property"

    def test_altered_number_rejected(self):
        v = _verify("A business may deduct up to $1,260,000 under Section 179(d).",
                    "sec179", self.GOOD_QUOTE_179)
        _assert_rejected(v, "number_not_in_quote")
        assert any("1260000" in r for r in v.reasons)

    def test_spelled_out_wrong_number_rejected(self):
        v = _verify("The corporate rate is twenty percent of taxable income.",
                    "rate", "The flat corporate income tax rate is 21 percent of taxable income")
        _assert_rejected(v, "number_not_in_quote")

    def test_percent_vs_bare_number_rejected(self):
        v = _verify("The corporate rate is 21 points of taxable income.",
                    "rate", "The flat corporate income tax rate is 21 percent of taxable income")
        _assert_rejected(v, "number_not_in_quote")

    def test_derived_arithmetic_rejected(self):
        # 1,160,000 + 2,890,000: both figures are in the chunk, the sum is not.
        v = _verify(
            "Combined, the deduction and phase-out threshold total $4,050,000.",
            "sec179",
            "up to $1,160,000 of qualifying property placed in service during tax year 2023. "
            "The deduction phases out above $2,890,000",
        )
        _assert_rejected(v, "number_not_in_quote")

    def test_flipped_negation_rejected(self):
        v = _verify(
            "A single filer with gross income below $13,850 must file a federal return.",
            "threshold",
            "gross income below $13,850 is not required to file a federal income tax return",
        )
        _assert_rejected(v, "negation_mismatch")

    def test_inserted_negation_rejected(self):
        v = _verify("A corporation is not required to file Form 1120.",
                    "form1120", "Every corporation is required to file Form 1120 annually")
        _assert_rejected(v, "negation_mismatch")

    def test_contraction_counts_as_negation(self):
        docs = [RetrievedDocument(content="Filers aren't required to itemize deductions.", source="x", chunk_id="c")]
        v = verify_claim(KBClaim(statement="Filers are required to itemize deductions.",
                                 chunk_id="c", quote="Filers aren't required to itemize deductions"), docs)
        _assert_rejected(v, "negation_mismatch")

    def test_wrong_year_rejected(self):
        v = _verify("The filing deadline for Form 1040 is April 15, 2025.",
                    "deadline", "The filing deadline for Form 1040 is April 15, 2024")
        _assert_rejected(v, "number_not_in_quote")

    def test_wrong_month_rejected(self):
        v = _verify("The filing deadline for Form 1040 is May 15, 2024.",
                    "deadline", "The filing deadline for Form 1040 is April 15, 2024")
        _assert_rejected(v, "date_not_in_quote")

    def test_day_month_order_swap_rejected(self):
        # Same three numbers in a different order: the component-number check
        # alone would pass this, so numeric dates are compared as whole tokens.
        v = _verify("Returns are due on 15/04/2024.", "slashdate",
                    "Returns are due on 04/15/2024 for calendar-year filers")
        _assert_rejected(v, "date_not_in_quote")

    def test_modal_may_is_not_mistaken_for_the_month(self):
        v = _verify("A business may deduct up to $1,160,000 under Section 179(d).",
                    "sec179", self.GOOD_QUOTE_179)
        assert v.verified, v.reasons

    def test_swapped_section_number_rejected(self):
        v = _verify("A business may deduct up to $1,160,000 under Section 168(k).",
                    "sec179", self.GOOD_QUOTE_179)
        _assert_rejected(v, "reference_not_in_quote")

    def test_swapped_schedule_letter_rejected(self):
        v = _verify("Sole proprietors report business income on Schedule D of Form 1040.",
                    "schedc", "Sole proprietors report business income on Schedule C of Form 1040")
        _assert_rejected(v, "reference_not_in_quote")

    def test_swapped_form_number_rejected(self):
        v = _verify("Every corporation is required to file Form 1065 annually.",
                    "form1120", "Every corporation is required to file Form 1120 annually")
        _assert_rejected(v, "number_not_in_quote")

    def test_more_specific_reference_than_quote_rejected(self):
        v = _verify("A business may deduct up to $1,160,000 under Section 179(d)(1).",
                    "sec179", self.GOOD_QUOTE_179)
        assert not v.verified

    def test_known_conservative_rejection_of_boundary_paraphrase(self):
        """DOCUMENTED LIMITATION: "no later than" is a deadline idiom, but the
        negation check can't tell, so a paraphrase ("by") is rejected. This is the
        intended fail-closed direction; semantic judgement belongs to layer 3."""
        v = _verify("Estimated payments must be made by the fifteenth day of the month.",
                    "nolater",
                    "Estimated payments must be made no later than the fifteenth day of the month")
        _assert_rejected(v, "negation_mismatch")


class TestCheckClaimFactsUnit:
    @pytest.mark.parametrize(
        "statement, quote, ok",
        [
            ("Rate is 10%.", "The rate is 10 percent.", True),
            ("Rate is 10%.", "The rate is 12 percent.", False),
            ("Costs $1,000.50.", "Costs 1000.5 dollars.", True),
            ("Costs $1,000.", "Costs $1,000.50 each.", False),
            ("See Form W-2.", "Report wages on Form W-2.", True),
            ("See Form W-9.", "Report wages on Form W-2.", False),
            ("Due 1 May 2024.", "Due by May 1, 2024.", True),
            ("It is not allowed.", "It is allowed.", False),
            ("Item No. 5 applies.", "Item 5 applies.", True),  # "No. 5" is an ordinal, not a negation
            ("Item No. 5 applies.", "Item 6 applies.", False),
        ],
    )
    def test_cases(self, statement, quote, ok):
        assert (check_claim_facts(statement, quote) == []) is ok, check_claim_facts(statement, quote)


# --- End to end through the generator ------------------------------------------


class _StructuredLLM:
    def __init__(self, draft: KBAnswerDraft):
        self._draft = draft

    def with_structured_output(self, schema, **kwargs):
        draft = self._draft

        class _S:
            def invoke(self, messages):
                return draft

        return _S()


def _run(monkeypatch, draft: KBAnswerDraft, score: float = 0.9):
    import agents.kb_generator as mod

    monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _StructuredLLM(draft))
    state = {
        "question": "What are the deduction rules?",
        "retrieved_docs": _docs(),
        "kb_grade": GradeResult(score=score, decision="good", reason="relevant"),
    }
    return mod.generate_kb_answer(state)["answer"]


GOOD = KBClaim(
    statement="A business may deduct up to $1,160,000 under Section 179(d).",
    chunk_id="sec179",
    quote="Under Section 179(d), a business may deduct up to $1,160,000 of qualifying property",
)
BAD_NUMBER = KBClaim(
    statement="The phase-out begins above $2,980,000.",
    chunk_id="sec179",
    quote="The deduction phases out above $2,890,000 of total purchases",
)
BAD_NEGATION = KBClaim(
    statement="A single filer with gross income below $13,850 must file a federal return.",
    chunk_id="threshold",
    quote="gross income below $13,850 is not required to file a federal income tax return",
)


class TestGeneratorFailsClosed:
    def test_unverified_claims_never_reach_the_answer(self, monkeypatch):
        answer = _run(monkeypatch, KBAnswerDraft(claims=[GOOD, BAD_NUMBER, BAD_NEGATION]))
        assert "$1,160,000" in answer.answer
        assert "2,980,000" not in answer.answer
        assert "must file" not in answer.answer
        assert [c.chunk_id for c in answer.sources] == ["sec179"]
        assert "Dropped 2 claim(s)" in answer.limitations
        assert "number_not_in_quote" in answer.limitations
        assert "negation_mismatch" in answer.limitations

    def test_dropped_claims_lower_confidence(self, monkeypatch):
        clean = _run(monkeypatch, KBAnswerDraft(claims=[GOOD]))
        mixed = _run(monkeypatch, KBAnswerDraft(claims=[GOOD, BAD_NUMBER, BAD_NEGATION]))
        assert mixed.confidence < clean.confidence

    def test_repeating_one_valid_citation_cannot_mask_bad_claims(self, monkeypatch):
        spam = [GOOD] * 5 + [BAD_NUMBER] * 5
        answer = _run(monkeypatch, KBAnswerDraft(claims=spam))
        assert len(answer.sources) == 1  # deduplicated
        clean = _run(monkeypatch, KBAnswerDraft(claims=[GOOD] * 5))
        assert answer.confidence < clean.confidence

    def test_all_claims_unverifiable_abstains(self, monkeypatch):
        answer = _run(monkeypatch, KBAnswerDraft(claims=[BAD_NUMBER, BAD_NEGATION]))
        assert "verifiably supported" in answer.answer
        assert answer.sources == []
        assert answer.confidence == 0.0
        assert "number_not_in_quote" in answer.limitations

    def test_model_returning_no_claims_abstains_with_its_own_limitations(self, monkeypatch):
        answer = _run(monkeypatch, KBAnswerDraft(claims=[], limitations="The evidence does not cover state taxes."))
        assert answer.sources == []
        assert answer.confidence == 0.0
        assert "state taxes" in answer.limitations

    def test_fabricated_chunk_id_dropped_and_reported(self, monkeypatch):
        ghost = KBClaim(statement="Something authoritative-sounding.", chunk_id="ghost-1",
                        quote="a long enough fabricated passage")
        answer = _run(monkeypatch, KBAnswerDraft(claims=[GOOD, ghost]))
        assert "authoritative-sounding" not in answer.answer
        assert "ghost-1" in answer.limitations

    def test_non_structured_model_output_is_an_error_not_a_pass(self, monkeypatch):
        import agents.kb_generator as mod

        class _Bad:
            def with_structured_output(self, schema, **kwargs):
                class _S:
                    def invoke(self, messages):
                        return None  # parser failure

                return _S()

        monkeypatch.setattr(mod, "get_llm", lambda temperature=0.0: _Bad())
        state = {"question": "q", "retrieved_docs": _docs(),
                 "kb_grade": GradeResult(score=0.9, decision="good", reason="ok")}
        answer = mod.generate_kb_answer(state)["answer"]
        assert answer.confidence == 0.1
        assert answer.sources == []
        assert "Generation error" in answer.limitations
