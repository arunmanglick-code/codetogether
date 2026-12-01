from __future__ import annotations

import logging

from config import get_settings
from graph.state import AgentState, ErrorRecord, GradeResult, WebResult

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)

_WEAK_EMPTY = GradeResult(score=0.0, decision="weak", reason="No web results found")


@traceable(name="search_web")
def search_web(state: AgentState) -> dict:
    """Search the web using Tavily and return normalized results."""
    question = state.get("question", "")
    settings = get_settings()

    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=settings.tavily_api_key)
        raw = client.search(
            query=question,
            search_depth="advanced",
            max_results=settings.tavily_max_results,
        )

        results = [
            WebResult(
                title=r.get("title", ""),
                url=r.get("url", ""),
                content=r.get("content", ""),
                published_date=r.get("published_date", "") or "",
                score=float(r.get("score", 0.0)),
            )
            for r in raw.get("results", [])
        ]
    except Exception as exc:
        logger.warning("Web search failed: %s", exc)
        errors = list(state.get("errors", []))
        errors.append(
            ErrorRecord(
                node="web_search",
                error_type=type(exc).__name__,
                message=str(exc),
                recoverable=True,
            )
        )
        return {"web_results": [], "web_grade": _WEAK_EMPTY, "errors": errors}

    if not results:
        return {"web_results": [], "web_grade": _WEAK_EMPTY}

    return {"web_results": results}
