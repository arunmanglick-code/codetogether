from __future__ import annotations

import json
import time
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from graph.state import AnswerResult, Citation


def _make_streaming_stub_graph():
    graph = MagicMock()

    def _stream(inputs, **kwargs):
        yield {"router": {"route": "direct"}}
        yield {
            "direct_response": {
                "answer": AnswerResult(
                    answer="Hello!",
                    sources=[],
                    confidence=0.7,
                    source_type="direct",
                    limitations="General knowledge only.",
                ),
                "source_type": "direct",
            }
        }

    graph.stream.return_value = list(_stream({}))
    graph.invoke.return_value = {
        "answer": AnswerResult(
            answer="Hello!",
            sources=[],
            confidence=0.7,
            source_type="direct",
            limitations="General knowledge only.",
        ),
    }
    return graph


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr("api.app.build_graph", lambda **kw: _make_streaming_stub_graph())
    from api.app import app

    return TestClient(app)


class TestStreamingEndpoint:
    def test_stream_returns_event_stream_content_type(self, client):
        resp = client.post("/api/ask/stream", json={"question": "Hello"})
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]

    def test_stream_contains_node_complete_events(self, client):
        resp = client.post("/api/ask/stream", json={"question": "Hello"})
        lines = resp.text.strip().split("\n\n")
        node_events = []
        for line in lines:
            if line.startswith("data: "):
                data = json.loads(line[6:])
                if data.get("event") == "node_complete":
                    node_events.append(data)
        assert len(node_events) >= 1

    def test_stream_ends_with_answer_event(self, client):
        resp = client.post("/api/ask/stream", json={"question": "Hello"})
        lines = resp.text.strip().split("\n\n")
        last_data = None
        for line in lines:
            if line.startswith("data: "):
                last_data = json.loads(line[6:])
        assert last_data is not None
        assert last_data["event"] == "answer"
        assert last_data["data"]["answer"] == "Hello!"
        assert last_data["data"]["source_type"] == "direct"

    def test_stream_validation_error(self, client):
        resp = client.post("/api/ask/stream", json={"question": ""})
        assert resp.status_code == 422


def _make_slow_graph(delay: float, node_count: int = 3):
    """Graph whose stream() yields one event per `delay` seconds.

    Returns a fresh generator per call — unlike a pre-materialized list, this
    only produces events as they are consumed, so a buffering endpoint shows up
    as a late first event.
    """
    graph = MagicMock()

    def _stream(inputs, **kwargs):
        for i in range(node_count):
            time.sleep(delay)
            yield {f"node_{i}": {"step": i}}
        time.sleep(delay)
        yield {
            "final": {
                "answer": AnswerResult(
                    answer="Done.",
                    sources=[],
                    confidence=0.5,
                    source_type="direct",
                    limitations="",
                ),
                "source_type": "direct",
            }
        }

    graph.stream.side_effect = _stream
    return graph


class TestStreamingIsIncremental:
    """The endpoint must forward events as the graph produces them.

    A previous implementation drained graph.stream() into a list before
    yielding anything, so every event landed at once after the full run and
    each carried the same elapsed_ms. The UI's progress display showed nothing
    until the answer was already complete.
    """

    def test_first_event_arrives_before_graph_finishes(self, monkeypatch):
        delay = 0.3
        node_count = 3
        monkeypatch.setattr(
            "api.app.build_graph", lambda **kw: _make_slow_graph(delay, node_count)
        )
        from api.app import app

        start = time.monotonic()
        first_at = None
        with TestClient(app) as c:
            with c.stream("POST", "/api/ask/stream", json={"question": "Hi"}) as resp:
                assert resp.status_code == 200
                for line in resp.iter_lines():
                    if line.strip().startswith("data: ") and first_at is None:
                        first_at = time.monotonic() - start
        total = time.monotonic() - start

        assert first_at is not None
        # Total run is (node_count + 1) delays. A buffered implementation puts
        # the first event at ~total; an incremental one at ~one delay.
        assert first_at < total * 0.6, (
            f"first event at {first_at:.2f}s of {total:.2f}s total — "
            "events appear to be buffered until the graph completes"
        )

    def test_elapsed_ms_increases_across_nodes(self, monkeypatch):
        monkeypatch.setattr(
            "api.app.build_graph", lambda **kw: _make_slow_graph(0.3, 3)
        )
        from api.app import app

        elapsed = []
        with TestClient(app) as c:
            resp = c.post("/api/ask/stream", json={"question": "Hi"})
            for chunk in resp.text.strip().split("\n\n"):
                if chunk.startswith("data: "):
                    data = json.loads(chunk[6:])
                    if data.get("event") == "node_complete":
                        elapsed.append(data["data"]["elapsed_ms"])

        assert len(elapsed) >= 3
        # Timings are measured as each node lands, so they must be distinct and
        # ascending. Buffering produced identical values for every node.
        assert elapsed == sorted(elapsed)
        assert len(set(elapsed)) > 1, f"all nodes reported the same elapsed_ms: {elapsed}"
