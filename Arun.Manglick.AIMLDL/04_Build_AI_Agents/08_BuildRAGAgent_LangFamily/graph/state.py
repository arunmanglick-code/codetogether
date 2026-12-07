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
    start_char: int | None = None
    end_char: int | None = None
    doc_hash: str = ""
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
    # For KB citations `text` is the verbatim passage copied from the source
    # (not the model's version of it), and start_char/end_char/doc_hash anchor
    # it in the source document so it can be re-resolved after a re-split.
    text: str = ""
    source: str = ""
    chunk_id: str = ""
    url: str = ""
    start_char: int | None = None
    end_char: int | None = None
    doc_hash: str = ""


class KBClaim(BaseModel):
    """One atomic claim the model makes, with the evidence it relies on."""

    statement: str = Field(description="A single factual claim, in the answer's own words.")
    chunk_id: str = Field(description="The label of the ONE evidence chunk supporting it, without brackets.")
    quote: str = Field(description="A contiguous passage copied verbatim from that chunk that supports the claim.")


class KBAnswerDraft(BaseModel):
    """Structured KB answer as emitted by the model, before any verification."""

    claims: list[KBClaim] = Field(default_factory=list)
    limitations: str = Field(default="", description="What the evidence does not cover.")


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
