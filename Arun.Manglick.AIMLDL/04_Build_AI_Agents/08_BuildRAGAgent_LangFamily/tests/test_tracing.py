from __future__ import annotations

import os
from types import SimpleNamespace

from config.tracing import configure_tracing, disable_tracing


def _make_settings(**overrides):
    defaults = {
        "langsmith_tracing": False,
        "langsmith_api_key": "",
        "langsmith_project": "agentic-rag",
        "langsmith_endpoint": "https://api.smith.langchain.com",
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


class TestConfigureTracing:
    def test_returns_false_when_disabled(self, monkeypatch):
        _clear_env(monkeypatch)
        settings = _make_settings(langsmith_tracing=False, langsmith_api_key="key123")
        assert configure_tracing(settings) is False
        assert os.environ.get("LANGCHAIN_TRACING_V2") is None

    def test_returns_false_when_no_api_key(self, monkeypatch):
        _clear_env(monkeypatch)
        settings = _make_settings(langsmith_tracing=True, langsmith_api_key="")
        assert configure_tracing(settings) is False
        assert os.environ.get("LANGCHAIN_TRACING_V2") is None

    def test_returns_true_when_enabled_with_key(self, monkeypatch):
        _clear_env(monkeypatch)
        settings = _make_settings(
            langsmith_tracing=True, langsmith_api_key="lsv2_test_key_123"
        )
        assert configure_tracing(settings) is True
        assert os.environ["LANGCHAIN_TRACING_V2"] == "true"
        assert os.environ["LANGCHAIN_API_KEY"] == "lsv2_test_key_123"
        assert os.environ["LANGCHAIN_PROJECT"] == "agentic-rag"
        assert os.environ["LANGCHAIN_ENDPOINT"] == "https://api.smith.langchain.com"

    def test_sets_project_and_endpoint(self, monkeypatch):
        _clear_env(monkeypatch)
        settings = _make_settings(
            langsmith_tracing=True,
            langsmith_api_key="key",
            langsmith_project="my-project",
            langsmith_endpoint="https://custom.endpoint.com",
        )
        configure_tracing(settings)
        assert os.environ["LANGCHAIN_PROJECT"] == "my-project"
        assert os.environ["LANGCHAIN_ENDPOINT"] == "https://custom.endpoint.com"

    def test_skips_empty_project_and_endpoint(self, monkeypatch):
        _clear_env(monkeypatch)
        settings = _make_settings(
            langsmith_tracing=True,
            langsmith_api_key="key",
            langsmith_project="",
            langsmith_endpoint="",
        )
        configure_tracing(settings)
        assert os.environ.get("LANGCHAIN_PROJECT") is None
        assert os.environ.get("LANGCHAIN_ENDPOINT") is None


class TestDisableTracing:
    def test_clears_all_env_vars(self, monkeypatch):
        monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
        monkeypatch.setenv("LANGCHAIN_API_KEY", "key")
        monkeypatch.setenv("LANGCHAIN_PROJECT", "proj")
        monkeypatch.setenv("LANGCHAIN_ENDPOINT", "https://x.com")
        disable_tracing()
        for key in [
            "LANGCHAIN_TRACING_V2",
            "LANGCHAIN_API_KEY",
            "LANGCHAIN_PROJECT",
            "LANGCHAIN_ENDPOINT",
        ]:
            assert os.environ.get(key) is None

    def test_does_not_fail_when_vars_missing(self, monkeypatch):
        _clear_env(monkeypatch)
        disable_tracing()


def _clear_env(monkeypatch):
    for key in [
        "LANGCHAIN_TRACING_V2",
        "LANGCHAIN_API_KEY",
        "LANGCHAIN_PROJECT",
        "LANGCHAIN_ENDPOINT",
    ]:
        monkeypatch.delenv(key, raising=False)
