from __future__ import annotations

from unittest.mock import MagicMock

from graph.state import GradeResult, WebResult


class _FakeTavilyClient:
    def __init__(self, **kwargs):
        self.api_key = kwargs.get("api_key", "")

    def search(self, **kwargs):
        return {
            "results": [
                {
                    "title": "Python 3.12 Release",
                    "url": "https://python.org/release",
                    "content": "Python 3.12 was released in October 2023.",
                    "published_date": "2023-10-02",
                    "score": 0.95,
                },
                {
                    "title": "Python Downloads",
                    "url": "https://python.org/downloads",
                    "content": "Download the latest version of Python.",
                    "score": 0.8,
                },
            ]
        }


class _EmptyTavilyClient:
    def __init__(self, **kwargs):
        pass

    def search(self, **kwargs):
        return {"results": []}


class _FailingTavilyClient:
    def __init__(self, **kwargs):
        pass

    def search(self, **kwargs):
        raise ConnectionError("Tavily API unavailable")


class TestSearchWebWithMockedClient:
    def test_returns_web_results(self, monkeypatch):
        import agents.web_search as mod

        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(
            tavily_api_key="fake-key",
            tavily_max_results=5,
        ))

        import tavily as tavily_mod
        monkeypatch.setattr(tavily_mod, "TavilyClient", _FakeTavilyClient)

        result = mod.search_web({"question": "Python release"})
        assert len(result["web_results"]) == 2
        assert result["web_results"][0].title == "Python 3.12 Release"
        assert result["web_results"][0].url == "https://python.org/release"
        assert result["web_results"][0].published_date == "2023-10-02"
        assert "web_grade" not in result

    def test_preserves_empty_published_date(self, monkeypatch):
        import agents.web_search as mod

        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(
            tavily_api_key="fake-key",
            tavily_max_results=5,
        ))

        import tavily as tavily_mod
        monkeypatch.setattr(tavily_mod, "TavilyClient", _FakeTavilyClient)

        result = mod.search_web({"question": "Python downloads"})
        assert result["web_results"][1].published_date == ""

    def test_empty_results_set_weak_grade(self, monkeypatch):
        import agents.web_search as mod

        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(
            tavily_api_key="fake-key",
            tavily_max_results=5,
        ))

        import tavily as tavily_mod
        monkeypatch.setattr(tavily_mod, "TavilyClient", _EmptyTavilyClient)

        result = mod.search_web({"question": "Nothing here"})
        assert result["web_results"] == []
        assert result["web_grade"].decision == "weak"
        assert result["web_grade"].score == 0.0


class TestSearchWebFailure:
    def test_api_error_returns_empty_and_error_record(self, monkeypatch):
        import agents.web_search as mod

        monkeypatch.setattr(mod, "get_settings", lambda: MagicMock(
            tavily_api_key="fake-key",
            tavily_max_results=5,
        ))

        import tavily as tavily_mod
        monkeypatch.setattr(tavily_mod, "TavilyClient", _FailingTavilyClient)

        result = mod.search_web({"question": "Will fail"})
        assert result["web_results"] == []
        assert result["web_grade"].decision == "weak"
        assert len(result["errors"]) == 1
        assert result["errors"][0].node == "web_search"
        assert result["errors"][0].error_type == "ConnectionError"
