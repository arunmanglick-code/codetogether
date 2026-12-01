from __future__ import annotations

import os

import pytest


def _has_key(name: str) -> bool:
    return bool(os.environ.get(name, ""))


requires_credentials = pytest.mark.skipif(
    not (_has_key("ANTHROPIC_API_KEY") or _has_key("OPENAI_API_KEY")),
    reason="No LLM API key set",
)

requires_pinecone = pytest.mark.skipif(
    not _has_key("PINECONE_API_KEY"),
    reason="PINECONE_API_KEY not set",
)

requires_tavily = pytest.mark.skipif(
    not _has_key("TAVILY_API_KEY"),
    reason="TAVILY_API_KEY not set",
)

requires_langsmith = pytest.mark.skipif(
    not _has_key("LANGSMITH_API_KEY"),
    reason="LANGSMITH_API_KEY not set",
)


def pytest_configure(config):
    config.addinivalue_line("markers", "requires_credentials: needs LLM API key")
    config.addinivalue_line("markers", "requires_pinecone: needs PINECONE_API_KEY")
    config.addinivalue_line("markers", "requires_tavily: needs TAVILY_API_KEY")
    config.addinivalue_line("markers", "requires_langsmith: needs LANGSMITH_API_KEY")
    config.addinivalue_line("markers", "evaluation: LangSmith evaluation suite")
