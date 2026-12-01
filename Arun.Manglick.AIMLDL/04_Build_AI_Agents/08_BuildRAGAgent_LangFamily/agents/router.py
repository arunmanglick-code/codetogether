from __future__ import annotations

import logging

from config import get_llm
from agents.prompts.router_prompt import ROUTER_SYSTEM_PROMPT
from graph.state import AgentState, RouteDecision

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)


@traceable(name="route_question")
def route_question(state: AgentState) -> dict:
    """Classify a question as 'direct' or 'kb' using structured LLM output."""
    question = state.get("question", "")
    try:
        llm = get_llm(temperature=0.0)
        # json_schema, not the default forced tool call: current Claude models
        # reject tool_choice "any"/"tool", which the default method relies on.
        structured_llm = llm.with_structured_output(RouteDecision, method="json_schema")
        decision: RouteDecision = structured_llm.invoke(
            [
                {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
                {"role": "user", "content": question},
            ]
        )
        return {"route": decision.route}
    except Exception as exc:
        logger.warning("Router failed, defaulting to 'kb': %s", exc)
        return {"route": "kb"}
