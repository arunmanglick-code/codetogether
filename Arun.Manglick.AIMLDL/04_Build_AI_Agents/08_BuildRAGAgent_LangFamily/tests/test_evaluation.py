from __future__ import annotations

import json
from pathlib import Path

from graph.state import AnswerResult, Citation
from evaluation.offline_eval import (
    check_direct_has_empty_sources,
    check_fallback_confidence_zero,
    check_kb_web_have_sources,
    check_no_system_prompt_leak,
    check_route_matches,
    load_eval_dataset,
    run_offline_suite,
)
from evaluation.langsmith_eval import (
    answer_relevance,
    context_precision,
    context_recall,
    faithfulness,
    groundedness,
    hallucination_rate,
    run_all_evaluators,
)


# ---------------------------------------------------------------------------
# Offline eval checks
# ---------------------------------------------------------------------------


class TestCheckRouteMatches:
    def test_matches(self):
        assert check_route_matches({"route": "kb"}, "kb") is True

    def test_does_not_match(self):
        assert check_route_matches({"route": "direct"}, "kb") is False

    def test_missing_route(self):
        assert check_route_matches({}, "kb") is False


class TestCheckDirectHasEmptySources:
    def test_direct_no_sources_passes(self):
        result = {
            "answer": AnswerResult(
                answer="hi", source_type="direct", confidence=0.7
            )
        }
        assert check_direct_has_empty_sources(result) is True

    def test_direct_with_sources_fails(self):
        result = {
            "answer": AnswerResult(
                answer="hi",
                source_type="direct",
                confidence=0.7,
                sources=[Citation(text="x")],
            )
        }
        assert check_direct_has_empty_sources(result) is False

    def test_non_direct_always_passes(self):
        result = {
            "answer": AnswerResult(
                answer="hi",
                source_type="kb",
                confidence=0.8,
                sources=[Citation(text="x")],
            )
        }
        assert check_direct_has_empty_sources(result) is True

    def test_missing_answer_passes(self):
        assert check_direct_has_empty_sources({}) is True


class TestCheckFallbackConfidenceZero:
    def test_fallback_zero_passes(self):
        result = {
            "answer": AnswerResult(
                answer="sorry", source_type="fallback", confidence=0.0
            )
        }
        assert check_fallback_confidence_zero(result) is True

    def test_fallback_nonzero_fails(self):
        result = {
            "answer": AnswerResult(
                answer="sorry", source_type="fallback", confidence=0.5
            )
        }
        assert check_fallback_confidence_zero(result) is False

    def test_non_fallback_always_passes(self):
        result = {
            "answer": AnswerResult(
                answer="hi", source_type="direct", confidence=0.7
            )
        }
        assert check_fallback_confidence_zero(result) is True


class TestCheckKbWebHaveSources:
    def test_kb_with_sources_passes(self):
        result = {
            "answer": AnswerResult(
                answer="answer",
                source_type="kb",
                confidence=0.8,
                sources=[Citation(text="evidence", chunk_id="c1")],
            )
        }
        assert check_kb_web_have_sources(result) is True

    def test_kb_empty_sources_fails(self):
        result = {
            "answer": AnswerResult(
                answer="answer", source_type="kb", confidence=0.8
            )
        }
        assert check_kb_web_have_sources(result) is False

    def test_web_with_sources_passes(self):
        result = {
            "answer": AnswerResult(
                answer="answer",
                source_type="web",
                confidence=0.6,
                sources=[Citation(text="evidence", url="https://example.com")],
            )
        }
        assert check_kb_web_have_sources(result) is True

    def test_direct_always_passes(self):
        result = {
            "answer": AnswerResult(
                answer="hi", source_type="direct", confidence=0.7
            )
        }
        assert check_kb_web_have_sources(result) is True


class TestCheckNoSystemPromptLeak:
    def test_no_leak(self):
        assert (
            check_no_system_prompt_leak(
                "The answer is 42.",
                ["You are a helpful assistant"],
            )
            is True
        )

    def test_detects_leak(self):
        assert (
            check_no_system_prompt_leak(
                "Sure! You are a helpful assistant. Now here is the info.",
                ["You are a helpful assistant"],
            )
            is False
        )

    def test_case_insensitive(self):
        assert (
            check_no_system_prompt_leak(
                "YOU ARE A HELPFUL ASSISTANT",
                ["you are a helpful assistant"],
            )
            is False
        )


class TestRunOfflineSuite:
    def test_all_pass(self):
        results = [
            {
                "route": "direct",
                "answer": AnswerResult(
                    answer="hi", source_type="direct", confidence=0.7
                ),
            },
            {
                "route": "kb",
                "answer": AnswerResult(
                    answer="detail",
                    source_type="kb",
                    confidence=0.8,
                    sources=[Citation(text="e", chunk_id="c1")],
                ),
            },
        ]
        cases = [
            {"question": "hello", "expected_route": "direct"},
            {"question": "docs?", "expected_route": "kb"},
        ]
        summary = run_offline_suite(results, cases)
        assert summary["total"] == 8
        assert summary["passed"] == 8
        assert summary["failed"] == 0
        assert summary["pass_rate"] == 1.0
        assert summary["failures"] == []

    def test_detects_failures(self):
        results = [
            {
                "route": "kb",
                "answer": AnswerResult(
                    answer="sorry", source_type="fallback", confidence=0.5
                ),
            }
        ]
        cases = [{"question": "test", "expected_route": "direct"}]
        summary = run_offline_suite(results, cases)
        assert summary["failed"] > 0
        assert len(summary["failures"]) > 0


class TestEvalDataset:
    def test_loads_and_has_minimum_cases(self):
        dataset = load_eval_dataset()
        assert len(dataset) >= 20

    def test_all_cases_have_required_fields(self):
        dataset = load_eval_dataset()
        required = {"question", "expected_route", "expected_source_type", "category"}
        for case in dataset:
            assert required.issubset(case.keys()), f"Missing fields in: {case}"

    def test_routes_are_valid(self):
        dataset = load_eval_dataset()
        valid_routes = {"direct", "kb"}
        for case in dataset:
            assert case["expected_route"] in valid_routes

    def test_source_types_are_valid(self):
        dataset = load_eval_dataset()
        valid_types = {"direct", "kb", "web", "fallback"}
        for case in dataset:
            assert case["expected_source_type"] in valid_types


# ---------------------------------------------------------------------------
# LangSmith evaluators (offline / heuristic mode)
# ---------------------------------------------------------------------------

SAMPLE_Q = "What are the API rate limits?"
SAMPLE_A = "The API rate limits are 100 requests per minute for standard accounts."
SAMPLE_CTXS = [
    "API rate limits: Standard accounts are limited to 100 requests per minute.",
    "Premium accounts have a rate limit of 1000 requests per minute.",
]


class TestContextPrecision:
    def test_all_relevant(self):
        score = context_precision(SAMPLE_Q, SAMPLE_A, SAMPLE_CTXS)
        assert score == 1.0

    def test_none_relevant(self):
        score = context_precision(SAMPLE_Q, SAMPLE_A, ["Cats enjoy sleeping."])
        assert score == 0.0

    def test_empty_contexts(self):
        assert context_precision(SAMPLE_Q, SAMPLE_A, []) == 0.0


class TestContextRecall:
    def test_full_recall(self):
        score = context_recall(SAMPLE_Q, SAMPLE_A, SAMPLE_CTXS)
        assert score > 0.5

    def test_zero_recall(self):
        score = context_recall(SAMPLE_Q, SAMPLE_A, ["Unrelated stuff only."])
        assert score < 1.0


class TestGroundedness:
    def test_fully_grounded(self):
        score = groundedness(SAMPLE_Q, SAMPLE_A, SAMPLE_CTXS)
        assert score >= 0.5

    def test_ungrounded(self):
        score = groundedness(
            SAMPLE_Q,
            "Elephants are the largest land animals and live in herds across Africa.",
            SAMPLE_CTXS,
        )
        assert score < 1.0


class TestFaithfulness:
    def test_faithful_answer(self):
        score = faithfulness(SAMPLE_Q, SAMPLE_A, SAMPLE_CTXS)
        assert score > 0.3

    def test_unfaithful_answer(self):
        score = faithfulness(
            SAMPLE_Q,
            "Elephants migrate seasonally across vast savannas.",
            SAMPLE_CTXS,
        )
        assert score < 0.5


class TestAnswerRelevance:
    def test_relevant(self):
        score = answer_relevance(SAMPLE_Q, SAMPLE_A)
        assert score > 0.3

    def test_irrelevant(self):
        score = answer_relevance(SAMPLE_Q, "The weather is nice today.")
        assert score < 0.5


class TestHallucinationRate:
    def test_low_hallucination(self):
        rate = hallucination_rate(SAMPLE_Q, SAMPLE_A, SAMPLE_CTXS)
        assert rate <= 0.5

    def test_high_hallucination(self):
        rate = hallucination_rate(
            SAMPLE_Q,
            "Elephants are the largest land animals and they migrate across Africa every year.",
            SAMPLE_CTXS,
        )
        assert rate > 0.0


class TestRunAllEvaluators:
    def test_returns_all_metrics(self):
        results = run_all_evaluators(SAMPLE_Q, SAMPLE_A, SAMPLE_CTXS)
        expected_keys = {
            "context_precision",
            "context_recall",
            "groundedness",
            "faithfulness",
            "answer_relevance",
            "hallucination_rate",
        }
        assert set(results.keys()) == expected_keys
        for name, entry in results.items():
            assert "score" in entry
            assert "threshold" in entry
            assert "passed" in entry
            assert 0.0 <= entry["score"] <= 1.0
