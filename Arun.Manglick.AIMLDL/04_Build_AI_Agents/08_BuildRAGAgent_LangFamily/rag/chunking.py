from __future__ import annotations

import hashlib
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field

from rag.loaders import LoadedDocument
from rag.provenance import document_fingerprint


class DocumentChunk(BaseModel):
    content: str
    source: str
    doc_type: str = ""
    chunk_id: str = ""
    chunk_index: int = 0
    # Provenance anchor. Offsets are into the loaded unit's text (one page for
    # PDFs), and doc_hash identifies that unit's content. Together they let a
    # citation be re-resolved against the source after the corpus is re-split;
    # chunk_id deliberately is NOT relied on for that, since it changes with
    # chunk boundaries.
    start_char: int | None = None
    end_char: int | None = None
    doc_hash: str = ""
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
        doc_hash = document_fingerprint(doc.content)
        search_from = 0
        for idx, text in enumerate(splits):
            chunk_id = generate_chunk_id(doc.source, text, idx)
            # Overlapping chunks start before the previous one ends, so search
            # from just past the previous START, not its end.
            start = doc.content.find(text, search_from)
            if start == -1:
                start_char = end_char = None
            else:
                start_char, end_char = start, start + len(text)
                search_from = start + 1
            chunks.append(
                DocumentChunk(
                    content=text,
                    source=doc.source,
                    doc_type=doc.doc_type,
                    chunk_id=chunk_id,
                    chunk_index=idx,
                    start_char=start_char,
                    end_char=end_char,
                    doc_hash=doc_hash,
                    metadata={**doc.metadata, "page": doc.page},
                )
            )

    return chunks
