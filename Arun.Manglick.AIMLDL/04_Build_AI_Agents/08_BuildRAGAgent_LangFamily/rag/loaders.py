from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".html", ".htm"}


class LoadedDocument(BaseModel):
    content: str
    source: str
    doc_type: str = ""
    page: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class LoadResult(BaseModel):
    documents: list[LoadedDocument] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


def _ext_to_doc_type(ext: str) -> str:
    return {
        ".pdf": "pdf",
        ".docx": "docx",
        ".txt": "txt",
        ".md": "markdown",
        ".html": "html",
        ".htm": "html",
    }.get(ext, "unknown")


def _load_pdf(path: str) -> list[LoadedDocument]:
    from langchain_community.document_loaders import PyPDFLoader

    loader = PyPDFLoader(path)
    pages = loader.load()
    return [
        LoadedDocument(
            content=page.page_content,
            source=path,
            doc_type="pdf",
            page=page.metadata.get("page"),
            metadata=page.metadata,
        )
        for page in pages
        if page.page_content.strip()
    ]


def _load_docx(path: str) -> list[LoadedDocument]:
    from langchain_community.document_loaders import Docx2txtLoader

    loader = Docx2txtLoader(path)
    docs = loader.load()
    return [
        LoadedDocument(
            content=doc.page_content,
            source=path,
            doc_type="docx",
            metadata=doc.metadata,
        )
        for doc in docs
        if doc.page_content.strip()
    ]


def _load_txt(path: str) -> list[LoadedDocument]:
    from langchain_community.document_loaders import TextLoader

    loader = TextLoader(path, encoding="utf-8")
    docs = loader.load()
    return [
        LoadedDocument(
            content=doc.page_content,
            source=path,
            doc_type="txt",
            metadata=doc.metadata,
        )
        for doc in docs
        if doc.page_content.strip()
    ]


def _load_markdown(path: str) -> list[LoadedDocument]:
    from langchain_community.document_loaders import TextLoader

    loader = TextLoader(path, encoding="utf-8")
    docs = loader.load()
    return [
        LoadedDocument(
            content=doc.page_content,
            source=path,
            doc_type="markdown",
            metadata=doc.metadata,
        )
        for doc in docs
        if doc.page_content.strip()
    ]


def _load_html(path: str) -> list[LoadedDocument]:
    from langchain_community.document_loaders import BSHTMLLoader

    loader = BSHTMLLoader(path, open_encoding="utf-8")
    docs = loader.load()
    return [
        LoadedDocument(
            content=doc.page_content,
            source=path,
            doc_type="html",
            metadata=doc.metadata,
        )
        for doc in docs
        if doc.page_content.strip()
    ]


_LOADER_MAP: dict[str, Any] = {
    ".pdf": _load_pdf,
    ".docx": _load_docx,
    ".txt": _load_txt,
    ".md": _load_markdown,
    ".html": _load_html,
    ".htm": _load_html,
}


def load_file(path: str | Path) -> list[LoadedDocument]:
    path = str(path)
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {ext!r}")
    loader_fn = _LOADER_MAP[ext]
    return loader_fn(path)


def load_directory(path: str | Path) -> LoadResult:
    path = Path(path)
    if not path.is_dir():
        return LoadResult(errors=[f"Not a directory: {path}"])

    documents: list[LoadedDocument] = []
    errors: list[str] = []

    for file_path in sorted(path.rglob("*")):
        if not file_path.is_file():
            continue
        ext = file_path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            continue
        try:
            docs = load_file(file_path)
            documents.extend(docs)
        except Exception as exc:
            errors.append(f"{file_path}: {exc}")

    return LoadResult(documents=documents, errors=errors)
