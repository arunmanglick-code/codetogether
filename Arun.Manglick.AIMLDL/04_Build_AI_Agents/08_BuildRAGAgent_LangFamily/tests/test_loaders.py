from __future__ import annotations

import os
from pathlib import Path

import pytest

from rag.loaders import SUPPORTED_EXTENSIONS, LoadResult, load_directory, load_file

FIXTURES = Path(__file__).parent / "fixtures"


class TestLoadFile:
    def test_load_txt(self):
        docs = load_file(FIXTURES / "sample.txt")
        assert len(docs) >= 1
        assert "sample text document" in docs[0].content.lower()
        assert docs[0].doc_type == "txt"

    def test_load_markdown(self):
        docs = load_file(FIXTURES / "sample.md")
        assert len(docs) >= 1
        assert "markdown" in docs[0].content.lower()
        assert docs[0].doc_type == "markdown"

    def test_load_html(self):
        docs = load_file(FIXTURES / "sample.html")
        assert len(docs) >= 1
        combined = " ".join(d.content for d in docs).lower()
        assert "sample html" in combined
        assert docs[0].doc_type == "html"

    def test_load_docx(self):
        """Guards the docx2txt dependency — Docx2txtLoader needs it at runtime,
        and its absence only surfaced during a live ingestion run."""
        docs = load_file(FIXTURES / "sample.docx")
        assert len(docs) >= 1
        assert "sample policy document" in docs[0].content.lower()
        assert docs[0].doc_type == "docx"

    def test_unsupported_extension_rejected(self):
        with pytest.raises(ValueError, match="Unsupported file extension"):
            load_file("document.xyz")

    def test_unsupported_extension_csv(self):
        with pytest.raises(ValueError, match="Unsupported file extension"):
            load_file("data.csv")


class TestLoadDirectory:
    def test_loads_all_supported_files(self):
        result = load_directory(FIXTURES)
        assert isinstance(result, LoadResult)
        assert len(result.documents) >= 3

    def test_nonexistent_directory(self):
        result = load_directory("/nonexistent/path")
        assert len(result.errors) == 1
        assert "Not a directory" in result.errors[0]

    def test_preserves_source_path(self):
        result = load_directory(FIXTURES)
        for doc in result.documents:
            assert doc.source != ""


class TestSupportedExtensions:
    def test_expected_extensions(self):
        expected = {".pdf", ".docx", ".txt", ".md", ".html", ".htm"}
        assert SUPPORTED_EXTENSIONS == expected
