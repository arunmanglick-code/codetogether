from __future__ import annotations

from functools import lru_cache

from config.settings import Settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def get_llm(temperature: float | None = None):
    """Build the chat model.

    `temperature` is accepted for call-site compatibility but is only sent when
    the configured model accepts it. Current Claude models reject sampling
    parameters outright ("`temperature` is deprecated for this model"), so
    passing one unconditionally makes every LLM call fail with a 400.
    """
    settings = get_settings()
    temp = temperature if temperature is not None else settings.llm_temperature

    if settings.llm_provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        kwargs = {
            "model": settings.llm_model,
            "api_key": settings.anthropic_api_key,
        }
        if settings.llm_send_temperature:
            kwargs["temperature"] = temp
        return ChatAnthropic(**kwargs)

    from langchain_openai import ChatOpenAI

    kwargs = {
        "model": settings.llm_model,
        "api_key": settings.openai_api_key,
    }
    if settings.llm_send_temperature:
        kwargs["temperature"] = temp
    return ChatOpenAI(**kwargs)


def get_embeddings():
    settings = get_settings()

    if settings.embedding_provider == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            api_key=settings.openai_api_key,
        )

    if settings.embedding_provider == "voyageai":
        from langchain_voyageai import VoyageAIEmbeddings

        return VoyageAIEmbeddings(
            model=settings.embedding_model,
            api_key=settings.voyageai_api_key,
        )

    if settings.embedding_provider == "bge":
        from langchain_community.embeddings import HuggingFaceBgeEmbeddings

        return HuggingFaceBgeEmbeddings(model_name=settings.embedding_model)

    from langchain_community.embeddings import HuggingFaceInstructEmbeddings

    return HuggingFaceInstructEmbeddings(model_name=settings.embedding_model)
