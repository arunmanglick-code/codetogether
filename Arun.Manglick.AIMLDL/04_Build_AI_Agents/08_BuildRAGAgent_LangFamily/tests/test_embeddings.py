from __future__ import annotations

import pytest

from config.settings import Settings
from rag.embeddings import get_embedding_dimensions, validate_dimensions


class TestGetEmbeddingDimensions:
    def test_returns_configured_value(self):
        s = Settings(embedding_dimensions=768)
        assert get_embedding_dimensions(s) == 768

    def test_default_dimensions(self):
        """The class default, isolated from any local .env — a developer
        pointing .env at a different provider must not fail this test."""
        s = Settings(_env_file=None)
        assert get_embedding_dimensions(s) == 1536


class TestValidateDimensions:
    def test_matching_dimensions_pass(self):
        validate_dimensions(1536, 1536)

    def test_mismatched_dimensions_raise(self):
        with pytest.raises(ValueError, match="dimension mismatch"):
            validate_dimensions(1536, 768)

    def test_zero_mismatch(self):
        with pytest.raises(ValueError):
            validate_dimensions(1536, 0)
