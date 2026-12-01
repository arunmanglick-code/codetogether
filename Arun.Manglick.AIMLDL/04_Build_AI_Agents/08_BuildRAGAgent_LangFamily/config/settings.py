from __future__ import annotations

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM
    llm_provider: Literal["anthropic", "openai"] = "anthropic"
    llm_model: str = "claude-sonnet-4-20250514"
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    # Current Claude models reject `temperature` with a 400. Leave this off
    # unless the configured model actually accepts sampling parameters.
    llm_send_temperature: bool = False
    anthropic_api_key: str = ""
    openai_api_key: str = ""

    # Embeddings
    embedding_provider: Literal["openai", "voyageai", "bge", "instructor"] = "openai"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(default=1536, gt=0)
    voyageai_api_key: str = ""

    # Ingestion throttling — providers cap tokens per request and requests per
    # minute. Free tiers are tight (Voyage: 3 RPM / 10K TPM), so batches are
    # sized by token budget and optionally spaced apart.
    embedding_batch_tokens: int = Field(default=8000, gt=0)
    embedding_batch_delay: float = Field(default=0.0, ge=0.0)
    embedding_max_retries: int = Field(default=6, ge=1)

    # Pinecone
    pinecone_api_key: str = ""
    pinecone_index_name: str = "agentic-rag"
    pinecone_namespace: str = "default"
    pinecone_environment: str = "us-east-1"

    # Tavily
    tavily_api_key: str = ""
    tavily_max_results: int = Field(default=5, ge=1, le=20)

    # LangSmith
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = "agentic-rag"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    # Retrieval
    retrieval_top_k: int = Field(default=5, ge=1, le=50)
    kb_grade_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    web_grade_threshold: float = Field(default=0.5, ge=0.0, le=1.0)

    # API
    api_timeout: int = Field(default=60, ge=1)
    max_question_length: int = Field(default=2000, ge=1)
