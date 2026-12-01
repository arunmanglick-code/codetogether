from __future__ import annotations

import hashlib
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field

from rag.loaders import LoadedDocument


class DocumentChunk(BaseModel):
    content: str
    source: str
    doc_type: str = ""
    chunk_id: str = ""
    chunk_index: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


def generate_chunk_id(source: str, content: str, index: int) -> str:
    raw = f"{source}::{content}::{index}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def recursive_split(
    documents: list[LoadedDocument],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[DocumentChunk]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    chunks: list[DocumentChunk] = []
    for doc in documents:
        splits = splitter.split_text(doc.content)
        for idx, text in enumerate(splits):
            chunk_id = generate_chunk_id(doc.source, text, idx)
            chunks.append(
                DocumentChunk(
                    content=text,
                    source=doc.source,
                    doc_type=doc.doc_type,
                    chunk_id=chunk_id,
                    chunk_index=idx,
                    metadata={**doc.metadata, "page": doc.page},
                )
            )

    return chunks
