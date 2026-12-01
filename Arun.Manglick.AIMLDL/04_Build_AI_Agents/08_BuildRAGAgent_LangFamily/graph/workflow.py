from __future__ import annotations

import logging

from langgraph.graph import END, START, StateGraph

from agents.direct_responder import direct_response
from agents.fallback import fallback_response
from agents.kb_generator import generate_kb_answer
from agents.kb_grader import grade_kb_evidence
from agents.retriever import retrieve_documents
from agents.router import route_question
from agents.web_generator import generate_web_answer
from agents.web_grader import grade_web_evidence
from agents.web_search import search_web
from graph.state import AgentState, ErrorRecord

logger = logging.getLogger(__name__)


def _route_after_router(state: AgentState) -> str:
    route = state.get("route", "")
    if route == "direct":
        return "direct_response"
    if route == "kb":
        return "retrieve"
    logger.error("Unexpected route value: %r — falling back", route)
    errors = list(state.get("errors", []))
    errors.append(
        ErrorRecord(
            node="router",
            error_type="ValueError",
            message=f"Unexpected route value: {route!r}",
            recoverable=True,
        )
    )
    return "fallback"


def _route_after_kb_grade(state: AgentState) -> str:
    kb_grade = state.get("kb_grade")
    if kb_grade is not None and kb_grade.decision == "good":
        return "kb_answer"
    return "web_search"


def _route_after_web_grade(state: AgentState) -> str:
    web_grade = state.get("web_grade")
    if web_grade is not None and web_grade.decision == "good":
        return "web_answer"
    return "fallback"


def build_graph(checkpointer=None):
    builder = StateGraph(AgentState)

    builder.add_node("router", route_question)
    builder.add_node("retrieve", retrieve_documents)
    builder.add_node("kb_grader", grade_kb_evidence)
    builder.add_node("web_search", search_web)
    builder.add_node("web_grader", grade_web_evidence)
    builder.add_node("kb_answer", generate_kb_answer)
    builder.add_node("web_answer", generate_web_answer)
    builder.add_node("direct_response", direct_response)
    builder.add_node("fallback", fallback_response)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        _route_after_router,
        {"direct_response": "direct_response", "retrieve": "retrieve", "fallback": "fallback"},
    )
    builder.add_edge("retrieve", "kb_grader")
    builder.add_conditional_edges(
        "kb_grader",
        _route_after_kb_grade,
        {"kb_answer": "kb_answer", "web_search": "web_search"},
    )
    builder.add_edge("web_search", "web_grader")
    builder.add_conditional_edges(
        "web_grader",
        _route_after_web_grade,
        {"web_answer": "web_answer", "fallback": "fallback"},
    )

    builder.add_edge("direct_response", END)
    builder.add_edge("kb_answer", END)
    builder.add_edge("web_answer", END)
    builder.add_edge("fallback", END)

    return builder.compile(checkpointer=checkpointer)
