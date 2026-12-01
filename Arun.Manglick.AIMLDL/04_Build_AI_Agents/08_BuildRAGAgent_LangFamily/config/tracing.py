from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)


def configure_tracing(settings=None) -> bool:
    """Configure LangSmith tracing if enabled and credentials present.

    Returns True if tracing was enabled, False otherwise.
    """
    if settings is None:
        from config import get_settings

        settings = get_settings()

    if not settings.langsmith_tracing:
        logger.debug("LangSmith tracing disabled in settings")
        return False

    if not settings.langsmith_api_key:
        logger.info("LangSmith tracing enabled but API key not set — disabling")
        return False

    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.langsmith_api_key
    if settings.langsmith_project:
        os.environ["LANGCHAIN_PROJECT"] = settings.langsmith_project
    if settings.langsmith_endpoint:
        os.environ["LANGCHAIN_ENDPOINT"] = settings.langsmith_endpoint

    logger.info(
        "LangSmith tracing enabled for project: %s", settings.langsmith_project
    )
    return True


def disable_tracing() -> None:
    """Disable LangSmith tracing by clearing env vars."""
    for key in [
        "LANGCHAIN_TRACING_V2",
        "LANGCHAIN_API_KEY",
        "LANGCHAIN_PROJECT",
        "LANGCHAIN_ENDPOINT",
    ]:
        os.environ.pop(key, None)
