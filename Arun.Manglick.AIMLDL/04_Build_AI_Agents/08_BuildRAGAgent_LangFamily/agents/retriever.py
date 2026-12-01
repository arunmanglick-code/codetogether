from __future__ import annotations

import logging

from config import get_settings, get_embeddings
from graph.state import AgentState, GradeResult

try:
    from langsmith import traceable
except ImportError:
    def traceable(func=None, **kwargs):
        if func is not None:
            return func
        return lambda f: f

logger = logging.getLogger(__name__)

_WEAK_EMPTY = GradeResult(score=0.0, decision="weak", reason="No documents retrieved")


@traceable(name="retrieve_documents")
def retrieve_documents(state: AgentState) -> dict:
    """Embed the question and query the vector store for relevant documents."""
    question = state.get("question", "")
    settings = get_settings()

    try:
        from rag.vectorstore import VectorStoreAdapter

        embeddings = get_embeddings()
        query_vector = embeddings.embed_query(question)

        adapter = VectorStoreAdapter(settings)
        docs = adapter.query(query_vector, top_k=settings.retrieval_top_k)
    except ImportError:
        logger.info("VectorStoreAdapter not available yet; returning empty results")
        docs = []
    except Exception as exc:
        logger.warning("Retrieval failed: %s", exc)
        docs = []

    if not docs:
        return {"retrieved_docs": docs, "kb_grade": _WEAK_EMPTY}

    return {"retrieved_docs": docs}
