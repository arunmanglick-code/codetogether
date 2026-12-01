from __future__ import annotations

from config.settings import Settings


def get_embedding_dimensions(settings: Settings) -> int:
    return settings.embedding_dimensions


def validate_dimensions(expected: int, actual: int) -> None:
    if expected != actual:
        raise ValueError(
            f"Embedding dimension mismatch: expected {expected}, got {actual}"
        )
