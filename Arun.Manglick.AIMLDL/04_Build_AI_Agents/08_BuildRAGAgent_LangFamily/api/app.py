from __future__ import annotations

import asyncio
import json
import logging
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from api.error_handlers import (
    generic_error_handler,
    sanitize_error,
    timeout_error_handler,
    validation_error_handler,
)
from api.schemas import (
    AnswerResponse,
    CitationResponse,
    ErrorResponse,
    HealthResponse,
    QuestionRequest,
)
from config import get_settings
from config.tracing import configure_tracing
from graph.state import AnswerResult
from graph.workflow import build_graph

logger = logging.getLogger(__name__)

app = FastAPI(title="Agentic RAG API", version="0.1.0")

settings = get_settings()

# Must run before any agent builds an LLM: LangSmith is activated through
# environment variables that LangChain reads at client construction.
if configure_tracing(settings):
    logger.info("LangSmith tracing enabled (project=%s)", settings.langsmith_project)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(ValidationError, validation_error_handler)
app.add_exception_handler(asyncio.TimeoutError, timeout_error_handler)
app.add_exception_handler(Exception, generic_error_handler)


def _answer_result_to_response(answer: AnswerResult) -> AnswerResponse:
    sources = [
        CitationResponse(
            text=c.text,
            source=c.source,
            chunk_id=c.chunk_id,
            url=c.url,
            start_char=c.start_char,
            end_char=c.end_char,
            doc_hash=c.doc_hash,
        )
        for c in answer.sources
    ]
    return AnswerResponse(
        answer=answer.answer,
        sources=sources,
        confidence=answer.confidence,
        source_type=answer.source_type,
        limitations=answer.limitations,
    )


@app.post("/api/ask", response_model=AnswerResponse)
async def ask_question(request: QuestionRequest):
    graph = build_graph()

    async def _invoke():
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: graph.invoke({"question": request.question}),
        )

    result = await asyncio.wait_for(_invoke(), timeout=settings.api_timeout)
    answer: AnswerResult = result["answer"]
    return _answer_result_to_response(answer)


@app.post("/api/ask/stream")
async def ask_question_stream(request: QuestionRequest):
    graph = build_graph()

    async def _event_generator():
        loop = asyncio.get_running_loop()
        start = time.monotonic()

        # graph.stream() is a blocking sync generator. Draining it in a worker
        # thread and handing each event to the event loop as it arrives is what
        # makes this endpoint stream: collecting into a list first would hold
        # every event until the whole graph finished.
        queue: asyncio.Queue = asyncio.Queue()
        _DONE = object()

        def _drain() -> None:
            try:
                for event in graph.stream({"question": request.question}):
                    loop.call_soon_threadsafe(queue.put_nowait, event)
            except Exception as exc:
                loop.call_soon_threadsafe(queue.put_nowait, exc)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, _DONE)

        task = loop.run_in_executor(None, _drain)
        answer: AnswerResult | None = None

        try:
            while True:
                item = await queue.get()
                if item is _DONE:
                    break
                if isinstance(item, Exception):
                    logger.warning("Graph streaming failed: %s", item)
                    detail = sanitize_error(item).detail
                    yield f'data: {json.dumps({"event": "error", "data": {"detail": detail}})}\n\n'
                    return

                for node_name, node_data in item.items():
                    elapsed = int((time.monotonic() - start) * 1000)
                    sse_data = json.dumps(
                        {
                            "event": "node_complete",
                            "data": {"node": node_name, "elapsed_ms": elapsed},
                        }
                    )
                    yield f"data: {sse_data}\n\n"

                    if isinstance(node_data, dict) and node_data.get("answer") is not None:
                        answer = node_data["answer"]
        finally:
            await task

        if answer is not None:
            response = _answer_result_to_response(answer)
            sse_data = json.dumps({"event": "answer", "data": response.model_dump()})
            yield f"data: {sse_data}\n\n"
        else:
            sse_data = json.dumps(
                {"event": "error", "data": {"detail": "No answer produced"}}
            )
            yield f"data: {sse_data}\n\n"

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/health", response_model=HealthResponse)
async def health():
    return HealthResponse()


@app.get("/api/ready")
async def ready():
    try:
        build_graph()
        return {"status": "ready"}
    except Exception as exc:
        logger.warning("Readiness check failed: %s", exc)
        return StreamingResponse(
            content=json.dumps(ErrorResponse(detail="Graph compilation failed", error_type="not_ready").model_dump()),
            status_code=503,
            media_type="application/json",
        )
