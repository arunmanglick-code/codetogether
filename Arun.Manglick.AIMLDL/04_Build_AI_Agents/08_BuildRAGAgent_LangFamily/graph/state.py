from __future__ import annotations

from typing import Annotated, Any, Literal

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict


# ---------------------------------------------------------------------------
# Pydantic data contracts
# ---------------------------------------------------------------------------


class RetrievedDocument(BaseModel):
    content: str
    source: str
    doc_type: str = ""
    page: int | None = None
    section: str = ""
    chunk_id: str = ""
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebResult(BaseModel):
    title: str
    url: str
    content: str
    published_date: str = ""
    score: float = 0.0


class GradeResult(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    decision: Literal["good", "weak"]
    reason: str = ""


class Citation(BaseModel):
    text: str = ""
    source: str = ""
    chunk_id: str = ""
    url: str = ""


class AnswerResult(BaseModel):
    answer: str
    sources: list[Citation] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_type: Literal["direct", "kb", "web", "fallback"]
    limitations: str = ""


class RouteDecision(BaseModel):
    route: Literal["direct", "kb"]


class ErrorRecord(BaseModel):
    node: str
    error_type: str
    message: str
    recoverable: bool = True


# ---------------------------------------------------------------------------
# LangGraph state
# ---------------------------------------------------------------------------


class AgentState(TypedDict, total=False):
    question: str
    route: str
    retrieved_docs: list[RetrievedDocument]
    web_results: list[WebResult]
    kb_grade: GradeResult | None
    web_grade: GradeResult | None
    answer: AnswerResult | None
    source_type: str
    errors: list[ErrorRecord]
    messages: Annotated[list[BaseMessage], add_messages]
