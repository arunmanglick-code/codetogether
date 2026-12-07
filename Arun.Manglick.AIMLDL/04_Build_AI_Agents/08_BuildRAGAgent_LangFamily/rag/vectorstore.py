from __future__ import annotations

from typing import Any

from config.settings import Settings
from graph.state import RetrievedDocument
from rag.chunking import DocumentChunk


class VectorStoreAdapter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._index = None

    def _get_index(self):
        if self._index is None:
            from pinecone import Pinecone

            pc = Pinecone(api_key=self._settings.pinecone_api_key)
            self._index = pc.Index(self._settings.pinecone_index_name)
        return self._index

    def validate_index(self) -> bool:
        index = self._get_index()
        stats = index.describe_index_stats()
        return stats.dimension == self._settings.embedding_dimensions

    def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
    ) -> int:
        index = self._get_index()
        vectors = []
        for chunk, embedding in zip(chunks, embeddings):
            # Pinecone metadata cannot hold None, so anchors are added only
            # when they exist. They go last so loader metadata can't shadow them.
            anchor: dict[str, Any] = {}
            if chunk.start_char is not None and chunk.end_char is not None:
                anchor["start_char"] = chunk.start_char
                anchor["end_char"] = chunk.end_char
            if chunk.doc_hash:
                anchor["doc_hash"] = chunk.doc_hash
            vectors.append(
                {
                    "id": chunk.chunk_id,
                    "values": embedding,
                    "metadata": {
                        "content": chunk.content,
                        "source": chunk.source,
                        "doc_type": chunk.doc_type,
                        "chunk_index": chunk.chunk_index,
                        **{
                            k: v
                            for k, v in chunk.metadata.items()
                            if isinstance(v, (str, int, float, bool))
                        },
                        **anchor,
                    },
                }
            )

        batch_size = 100
        upserted = 0
        namespace = self._settings.pinecone_namespace
        for i in range(0, len(vectors), batch_size):
            batch = vectors[i : i + batch_size]
            index.upsert(vectors=batch, namespace=namespace)
            upserted += len(batch)

        return upserted

    def query(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedDocument]:
        index = self._get_index()
        kwargs: dict[str, Any] = {
            "vector": query_embedding,
            "top_k": top_k,
            "include_metadata": True,
            "namespace": self._settings.pinecone_namespace,
        }
        if filters:
            kwargs["filter"] = filters

        results = index.query(**kwargs)
        documents: list[RetrievedDocument] = []
        for match in results.get("matches", []):
            meta = match.get("metadata", {})
            # Pinecone returns numbers as floats.
            start = meta.get("start_char")
            end = meta.get("end_char")
            documents.append(
                RetrievedDocument(
                    content=meta.get("content", ""),
                    source=meta.get("source", ""),
                    doc_type=meta.get("doc_type", ""),
                    start_char=int(start) if start is not None else None,
                    end_char=int(end) if end is not None else None,
                    doc_hash=meta.get("doc_hash", ""),
                    chunk_id=match.get("id", ""),
                    score=match.get("score", 0.0),
                    metadata=meta,
                )
            )
        return documents

    def delete_by_source(self, source: str) -> int:
        index = self._get_index()
        namespace = self._settings.pinecone_namespace
        index.delete(
            filter={"source": {"$eq": source}},
            namespace=namespace,
        )
        return 0
