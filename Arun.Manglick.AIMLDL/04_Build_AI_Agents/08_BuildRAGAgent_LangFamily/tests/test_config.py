from __future__ import annotations

import pytest
from pydantic import ValidationError

from config.settings import Settings


class TestSettings:
    def test_defaults(self):
        s = Settings()
        assert s.llm_provider == "anthropic"
        assert s.retrieval_top_k == 5
        assert s.kb_grade_threshold == 0.6

    def test_invalid_provider_rejected(self):
        with pytest.raises(ValidationError):
            Settings(llm_provider="gemini")

    def test_negative_top_k_rejected(self):
        with pytest.raises(ValidationError):
            Settings(retrieval_top_k=-1)

    def test_top_k_zero_rejected(self):
        with pytest.raises(ValidationError):
            Settings(retrieval_top_k=0)

    def test_temperature_bounds(self):
        s = Settings(llm_temperature=1.5)
        assert s.llm_temperature == 1.5

    def test_temperature_above_max_rejected(self):
        with pytest.raises(ValidationError):
            Settings(llm_temperature=2.1)

    def test_grade_threshold_bounds(self):
        s = Settings(kb_grade_threshold=0.0, web_grade_threshold=1.0)
        assert s.kb_grade_threshold == 0.0
        assert s.web_grade_threshold == 1.0

    def test_grade_threshold_out_of_range(self):
        with pytest.raises(ValidationError):
            Settings(kb_grade_threshold=1.5)

    def test_invalid_embedding_provider_rejected(self):
        with pytest.raises(ValidationError):
            Settings(embedding_provider="cohere")

    def test_embedding_dimensions_must_be_positive(self):
        with pytest.raises(ValidationError):
            Settings(embedding_dimensions=0)
