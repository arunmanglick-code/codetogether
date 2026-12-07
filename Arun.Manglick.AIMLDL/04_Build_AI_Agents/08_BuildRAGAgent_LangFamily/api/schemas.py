from __future__ import annotations

from pydantic import BaseModel, Field


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)


class CitationResponse(BaseModel):
    text: str = ""
    source: str = ""
    chunk_id: str = ""
    url: str = ""
    start_char: int | None = None
    end_char: int | None = None
    doc_hash: str = ""


class AnswerResponse(BaseModel):
    answer: str
    sources: list[CitationResponse] = Field(default_factory=list)
    confidence: float = 0.0
    source_type: str = ""
    limitations: str = ""


class ErrorResponse(BaseModel):
    detail: str
    error_type: str = "internal_error"


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"
