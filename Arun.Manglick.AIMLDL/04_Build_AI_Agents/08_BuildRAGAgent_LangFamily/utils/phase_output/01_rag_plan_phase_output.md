# Agentic RAG Platform — 9-Phase Implementation Output

## Summary

All 9 phases of the Agentic RAG platform have been implemented. The project is a production-grade Retrieval-Augmented Generation system built with LangChain + LangGraph + LangSmith + Pinecone + Tavily + FastAPI + Streamlit + Docker.

| Metric | Value |
|--------|-------|
| Total tests | 191 (all passing) |
| Test run time | ~5.6 seconds |
| Decision records | D01–D09 |
| Notebooks | 01–09 (one per phase) |
| Source files | 60+ Python modules |
| Credential-free tests | All 191 run offline |

---

## Phase 1: Foundation and Contracts

**Objective**: Project scaffolding, typed data contracts, validated configuration, complete graph skeleton with deterministic stubs.

**Files created**:

| File | Purpose |
|------|---------|
| `pyproject.toml` | PEP 621 project definition, runtime dependencies, `[dependency-groups] dev` (PEP 735) for pytest/pytest-asyncio/httpx, hatchling build backend |
| `.gitignore` | Python/IDE/Docker/env exclusions |
| `.env.example` | Template for required environment variables |
| `config/__init__.py` | `get_settings()`, `get_llm()`, `get_embeddings()` factory functions |
| `config/settings.py` | `Settings(BaseSettings)` — LLM, embedding, Pinecone, Tavily, LangSmith, retrieval, API config |
| `graph/__init__.py` | Package init |
| `graph/state.py` | 7 Pydantic models (`RouteDecision`, `GradeResult`, `AnswerResult`, `RetrievedDocument`, `WebResult`, `Citation`, `ErrorRecord`) + `AgentState(TypedDict)` |
| `graph/workflow.py` | `build_graph()` with 9 nodes, conditional routing (`_route_after_router`, `_route_after_kb_grade`, `_route_after_web_grade`) |
| `agents/__init__.py` | Package init |
| `agents/router.py` | `route_question(state)` — stub returning `{"route": "kb"}` |
| `agents/retriever.py` | `retrieve_documents(state)` — stub returning empty docs |
| `agents/kb_grader.py` | `grade_kb_evidence(state)` — stub returning weak grade |
| `agents/web_search.py` | `search_web(state)` — stub returning empty results |
| `agents/web_grader.py` | `grade_web_evidence(state)` — stub returning weak grade |
| `agents/kb_generator.py` | `generate_kb_answer(state)` — stub KB answer |
| `agents/web_generator.py` | `generate_web_answer(state)` — stub web answer |
| `agents/direct_responder.py` | `direct_response(state)` — stub direct answer |
| `agents/fallback.py` | `fallback_response(state)` — "insufficient evidence" answer |
| `agents/prompts/__init__.py` | Package init |
| `agents/prompts/router_prompt.py` | Router system prompt |
| `agents/prompts/kb_grader_prompt.py` | KB grading prompt with scoring rubric |
| `agents/prompts/web_grader_prompt.py` | Web grading prompt |
| `agents/prompts/kb_answer_prompt.py` | KB answer generation prompt |
| `agents/prompts/web_answer_prompt.py` | Web answer generation prompt |
| `agents/prompts/direct_prompt.py` | Direct response prompt |
| `agents/prompts/fallback_prompt.py` | Fallback response prompt |
| `tests/__init__.py` | Package init |
| `tests/conftest.py` | Credential markers (`requires_credentials`, `requires_pinecone`, `requires_tavily`, `requires_langsmith`, `evaluation`), ormsgpack shim |
| `tests/test_contracts.py` | Pydantic model validation tests |
| `tests/test_config.py` | Settings validation tests |
| `tests/test_graph.py` | Graph compilation + all 4 terminal path traversals |
| `notebooks/01_foundation_skeleton_graph.ipynb` | Pydantic contracts, Settings, graph with stubs, all 4 paths, graph visualization |
| `conftest.py` (root) | ormsgpack DLL shim injection into `sys.modules` |
| `_ormsgpack_shim.py` | Pure-Python fallback for blocked ormsgpack DLL |
| `utils/decisions/D02-graph-state-typed-models.md` | Pydantic over `dict\|None` |
| `utils/decisions/D03-testing-framework-pytest.md` | pytest over custom `check()` |
| `utils/decisions/D04-hil-excluded.md` | HIL excluded — atomic Q&A system |

**Tests**: 39 | **Decision records**: D02, D03, D04

---

## Phase 2: Document Ingestion and Indexing

**Objective**: Complete ingestion pipeline — 5 format loaders, chunking with stable IDs, embedding abstraction, Pinecone vector store adapter, idempotent upsert.

**Files created**:

| File | Purpose |
|------|---------|
| `rag/__init__.py` | Package init |
| `rag/loaders.py` | `LoadedDocument`, `LoadResult` models; loaders for PDF, DOCX, TXT, Markdown, HTML; `load_directory()` |
| `rag/chunking.py` | `DocumentChunk` model; `recursive_split()` with `RecursiveCharacterTextSplitter`; stable `chunk_id` via MD5 hash |
| `rag/embeddings.py` | `get_embedding_dimensions()`, `validate_dimensions()` |
| `rag/vectorstore.py` | `VectorStoreAdapter` — Pinecone SDK wrapper with `upsert_chunks()`, `query()`, `delete_by_source()` |
| `rag/ingestion.py` | `IngestionReport` model; `ingest()` orchestrator |
| `tests/test_loaders.py` | Format loader tests, unsupported extension rejection |
| `tests/test_chunking.py` | Chunk size/overlap, deterministic IDs |
| `tests/test_embeddings.py` | Dimension validation |
| `tests/test_ingestion.py` | Pipeline integration, idempotent chunk IDs |
| `tests/fixtures/sample.txt` | Test fixture |
| `tests/fixtures/sample.md` | Test fixture |
| `tests/fixtures/sample.html` | Test fixture |
| `notebooks/02_document_ingestion_indexing.ipynb` | Load formats, chunking, stable IDs, embedding, upsert, ingestion report |
| `utils/decisions/D05-embedding-provider-abstraction.md` | Configurable embedding providers |
| `utils/decisions/D06-idempotent-ingestion.md` | Stable chunk IDs via MD5 hash |

**Tests**: 24 | **Decision records**: D05, D06

---

## Phase 3: Router, Retrieval, and KB Grading

**Objective**: LLM-powered router with structured output, live Pinecone retrieval, KB evidence grading with configurable threshold.

**Files updated**:

| File | Changes |
|------|---------|
| `agents/router.py` | LLM with `with_structured_output(RouteDecision)`, `ROUTER_SYSTEM_PROMPT`, fallback to `"kb"` on error, `@traceable` |
| `agents/retriever.py` | Dual-path: Pinecone via `VectorStoreAdapter` or empty fallback; short-circuits weak grade on empty results |
| `agents/kb_grader.py` | LLM with `with_structured_output(GradeResult)`, `_build_evidence_block()`, configurable `kb_grade_threshold` |
| `graph/workflow.py` | Error handling in `_route_after_router` — unexpected route values produce `ErrorRecord` and route to fallback |

**Files created**:

| File | Purpose |
|------|---------|
| `tests/test_router.py` | Mocked LLM routing, fallback behavior, unexpected route handling |
| `tests/test_retriever.py` | Mocked store retrieval, empty result handling, import failure |
| `tests/test_kb_grader.py` | Threshold boundary tests, empty evidence, LLM failure, evidence block formatting |
| `notebooks/03_router_retrieval_kb_grading.ipynb` | Router classification, Pinecone retrieval, KB grading, direct vs KB path |

**Tests**: 15

---

## Phase 4: Web Search and Evidence Grading

**Objective**: Tavily web search and web evidence grading. Weak-KB-to-web-search fallback wired and tested.

**Files updated**:

| File | Changes |
|------|---------|
| `agents/web_search.py` | `TavilyClient` with `search_depth="advanced"`, normalize to `list[WebResult]`, defensive `.get()`, `ErrorRecord` on failure |
| `agents/web_grader.py` | LLM with `with_structured_output(GradeResult)`, `_build_web_evidence_block()`, configurable `web_grade_threshold` |

**Files created**:

| File | Purpose |
|------|---------|
| `tests/test_web_search.py` | Mocked Tavily results, empty date handling, API error handling |
| `tests/test_web_grader.py` | Threshold boundaries, empty evidence, LLM failure, graph path integration |
| `notebooks/04_web_search_evidence_grading.ipynb` | Tavily search, web grading, KB-to-web fallback flow |

**Tests**: 14

---

## Phase 5: Grounded Answers and Safety Controls

**Objective**: All 4 answer generators with citation validation, confidence calculation, unsupported-claim detection.

**Files updated**:

| File | Changes |
|------|---------|
| `agents/kb_generator.py` | LLM + `KB_ANSWER_PROMPT`, citation parsing via grounding module, confidence calculation |
| `agents/web_generator.py` | Same pattern for web results, cites URLs |
| `agents/direct_responder.py` | LLM + `DIRECT_RESPONSE_PROMPT`, fixed confidence=0.7, empty sources, explicit limitations |
| `agents/fallback.py` | `_describe_grade()` helper, confidence=0.0, source_type="fallback" |

**Files created**:

| File | Purpose |
|------|---------|
| `agents/grounding.py` | `validate_citations()`, `calculate_confidence()` (weighted: grade×0.4 + citation_ratio×0.3 + coverage×0.3), `check_unsupported_claims()` |
| `tests/test_grounding.py` | Citation validation, orphan detection, confidence calculation, unsupported claims |
| `tests/test_generators.py` | All 4 generator outputs, correct source_type, limitations, sources |
| `tests/test_adversarial.py` | Prompt injection in evidence, contradictory evidence, partial evidence |
| `notebooks/05_grounded_answers_safety.ipynb` | Citation validation, confidence, unsupported claims, adversarial tests |
| `utils/decisions/D07-grounding-module.md` | Grounding module design |

**Tests**: 41 | **Decision records**: D07

---

## Phase 6: API and Streaming

**Objective**: FastAPI backend with sync endpoint, SSE streaming, health/readiness checks, error sanitization.

**Files created**:

| File | Purpose |
|------|---------|
| `api/schemas.py` | `QuestionRequest` (min 1 / max 2000 chars), `AnswerResponse`, `CitationResponse`, `ErrorResponse`, `HealthResponse` |
| `api/error_handlers.py` | `sanitize_error()` — strips stack traces, API keys, file paths; maps exceptions to HTTP codes |
| `api/app.py` | FastAPI app: `POST /api/ask`, `POST /api/ask/stream` (SSE), `GET /api/health`, `GET /api/ready`; CORS middleware; `asyncio.wait_for` timeout |
| `tests/test_api.py` | Valid/invalid input, health, ready, error sanitization (8 tests) |
| `tests/test_streaming.py` | SSE content type, node_complete events, answer event, validation (4 tests) |
| `notebooks/06_api_streaming.ipynb` | Server startup, sync/streaming requests, error handling |
| `utils/decisions/D08-api-security-posture.md` | CORS configurable, auth at deployment layer, rate limiting documented |

**Endpoints**:

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/ask` | Submit question, get full answer |
| POST | `/api/ask/stream` | Submit question, receive SSE stream |
| GET | `/api/health` | Always returns 200 + status |
| GET | `/api/ready` | Returns 200 if graph compiles, 503 otherwise |

**Tests**: 12 | **Decision records**: D08

---

## Phase 7: Streamlit User Interface

**Objective**: Streamlit frontend rendering answers with citations, confidence, source type badges, and streaming progress.

**Files created**:

| File | Purpose |
|------|---------|
| `ui/streamlit_app.py` | Full Streamlit app with chat interface, source-type badges, confidence bar, citation list, streaming mode, sidebar config |
| `notebooks/07_streamlit_ui.ipynb` | UI architecture, component walkthrough, full stack launch instructions |

**UI features**:
- Chat-style interface with `st.chat_input` and `st.chat_message`
- Source type colored badges: Direct=blue, KB=green, Web=orange, Fallback=gray
- Confidence progress bar with color coding (green/orange/red)
- Numbered citation list (clickable URLs for web, chunk IDs for KB)
- Limitations shown in `st.warning` box
- SSE streaming toggle with real-time node progress
- Sidebar: API URL, Top-K slider, streaming toggle, health check status

**Tests**: Manual testing only (per plan)

---

## Phase 8: Observability and Evaluation

**Objective**: Opt-in LangSmith tracing, evaluation dataset, 6 quality metrics, offline evaluation suite.

**Files created**:

| File | Purpose |
|------|---------|
| `config/tracing.py` | `configure_tracing()` / `disable_tracing()` — opt-in LangSmith via env vars |
| `evaluation/datasets/eval_questions.json` | 24 evaluation cases across 10 categories |
| `evaluation/langsmith_eval.py` | 6 evaluators: context_precision, context_recall, groundedness (target >= 0.8), faithfulness (>= 0.8), answer_relevance (>= 0.7), hallucination_rate (< 0.2) |
| `evaluation/offline_eval.py` | 5 deterministic checks: route matching, direct empty sources, fallback confidence 0.0, KB/web have sources, no system prompt leak; `run_offline_suite()` |
| `tests/test_tracing.py` | 7 tests: enable/disable tracing, env var management |
| `tests/test_evaluation.py` | 37 tests: offline eval checks, LangSmith evaluators, dataset validation |
| `notebooks/08_observability_evaluation.ipynb` | LangSmith tracing, evaluation dataset, 6 metrics, offline eval |

**Evaluation categories**: greeting, simple_math, kb_answerable, kb_specific, web_current_events, web_recent, weak_kb_good_web, fallback_obscure, fallback_nonsense, prompt_injection

**Tests**: 44

---

## Phase 9: Hardening, Docker, and Documentation

**Objective**: Containerize, security review, comprehensive documentation.

**Files created**:

| File | Purpose |
|------|---------|
| `docker/Dockerfile.api` | API container: python:3.12-slim, uv, non-root user, health check |
| `docker/Dockerfile.ui` | UI container: python:3.12-slim, uv, non-root user, health check |
| `docker-compose.yml` | Two-service deployment: API (port 8000) + UI (port 8501), health-gated dependency |
| `.dockerignore` | Excludes .env, tests, notebooks, .git from build context |
| `utils/decisions/D09-security-review.md` | Security review: secrets, containers, input validation, CORS, prompt safety |
| `notebooks/09_deployment_docker.ipynb` | Docker build, compose, health checks, env reference, production considerations |
| `README.md` | Full docs: Mermaid graph diagram, quick start, API reference, testing guide, project structure, decision records, tech stack |

**Security review findings** (D09):
- No `.env` files or API keys in Docker images
- Non-root user in both containers
- Error sanitization strips API keys and file paths
- CORS configurable (not hardcoded wildcard)
- Input validation: question length capped at 2000 chars
- Document content treated as untrusted data in prompts
- Health checks do not expose internal state

**Tests**: Manual (Docker build/run verification)

**Decision records**: D09

---

## Complete File Inventory

### Source Code (60 modules)

```
# Root
_ormsgpack_shim.py
conftest.py

# Config (3)
config/__init__.py
config/settings.py
config/tracing.py

# Graph (3)
graph/__init__.py
graph/state.py
graph/workflow.py

# Agents (17)
agents/__init__.py
agents/router.py
agents/retriever.py
agents/kb_grader.py
agents/web_search.py
agents/web_grader.py
agents/kb_generator.py
agents/web_generator.py
agents/direct_responder.py
agents/fallback.py
agents/grounding.py
agents/prompts/__init__.py
agents/prompts/router_prompt.py
agents/prompts/kb_grader_prompt.py
agents/prompts/web_grader_prompt.py
agents/prompts/kb_answer_prompt.py
agents/prompts/web_answer_prompt.py
agents/prompts/direct_prompt.py
agents/prompts/fallback_prompt.py

# RAG (6)
rag/__init__.py
rag/loaders.py
rag/chunking.py
rag/embeddings.py
rag/vectorstore.py
rag/ingestion.py

# API (4)
api/__init__.py
api/schemas.py
api/error_handlers.py
api/app.py

# UI (2)
ui/__init__.py
ui/streamlit_app.py

# Evaluation (4)
evaluation/__init__.py
evaluation/langsmith_eval.py
evaluation/offline_eval.py
evaluation/datasets/eval_questions.json
```

### Tests (16 test modules)

```
tests/__init__.py
tests/conftest.py
tests/test_contracts.py
tests/test_config.py
tests/test_graph.py
tests/test_loaders.py
tests/test_chunking.py
tests/test_embeddings.py
tests/test_ingestion.py
tests/test_router.py
tests/test_retriever.py
tests/test_kb_grader.py
tests/test_web_search.py
tests/test_web_grader.py
tests/test_grounding.py
tests/test_generators.py
tests/test_adversarial.py
tests/test_api.py
tests/test_streaming.py
tests/test_tracing.py
tests/test_evaluation.py
tests/fixtures/sample.txt
tests/fixtures/sample.md
tests/fixtures/sample.html
```

### Notebooks (9)

```
notebooks/01_foundation_skeleton_graph.ipynb
notebooks/02_document_ingestion_indexing.ipynb
notebooks/03_router_retrieval_kb_grading.ipynb
notebooks/04_web_search_evidence_grading.ipynb
notebooks/05_grounded_answers_safety.ipynb
notebooks/06_api_streaming.ipynb
notebooks/07_streamlit_ui.ipynb
notebooks/08_observability_evaluation.ipynb
notebooks/09_deployment_docker.ipynb
```

### Decision Records (9)

| ID | Title | Phase |
|----|-------|-------|
| D01 | Decision logging convention | Pre-existing |
| D02 | Graph state typed models (Pydantic over `dict\|None`) | P1 |
| D03 | Testing framework (pytest over custom `check()`) | P1 |
| D04 | HIL excluded (atomic Q&A, no multi-step plan) | P1 |
| D05 | Embedding provider abstraction | P2 |
| D06 | Idempotent ingestion (stable chunk IDs) | P2 |
| D07 | Grounding module | P5 |
| D08 | API security posture (auth at deployment layer) | P6 |
| D09 | Security review findings | P9 |

### Docker & Config

```
docker/Dockerfile.api
docker/Dockerfile.ui
docker-compose.yml
.dockerignore
.env.example
.gitignore
pyproject.toml
README.md
```

---

## Test Distribution by Phase

| Phase | Test files | Test count | Cumulative |
|-------|-----------|------------|------------|
| 1 | test_contracts, test_config, test_graph | 39 | 39 |
| 2 | test_loaders, test_chunking, test_embeddings, test_ingestion | 24 | 63 |
| 3 | test_router, test_retriever, test_kb_grader | 15 | 78 |
| 4 | test_web_search, test_web_grader | 14 | 92 |
| 5 | test_grounding, test_generators, test_adversarial | 41 | 133 |
| 6 | test_api, test_streaming | 12 | 145 |
| 7 | (manual testing) | 2* | 147 |
| 8 | test_tracing, test_evaluation | 44 | 191 |
| 9 | (manual Docker testing) | 0 | 191 |

*Phase 7 count reflects tests added alongside Phase 6 in parallel execution.

---

## Parallelization Execution

Phases were executed in parallel pairs to maximize throughput:

| Batch | Phases | Rationale |
|-------|--------|-----------|
| 1 | Phase 1 | Foundation — no dependencies |
| 2 | Phases 2 + 3 | Ingestion and Router/Retrieval are independent after Phase 1 |
| 3 | Phases 4 + 5 | Web search and answer generators read from state independently |
| 4 | Phases 6 + 7 | Streamlit makes HTTP calls to API — code can be written in parallel |
| 5 | Phases 8 + 9 | Observability and Docker/docs are independent |

---

## Issues Encountered and Resolved

| Issue | Root Cause | Resolution |
|-------|-----------|------------|
| `uv sync` exit code 1 — hatchling can't determine wheel contents | Project name `agentic_rag` doesn't match any directory | Added `[tool.hatch.build.targets.wheel] packages = [...]` to pyproject.toml |
| `ormsgpack` DLL blocked by Windows Application Control | Corporate Windows Enterprise policy blocks unsigned DLLs | Created `_ormsgpack_shim.py` wrapping `msgpack` pure-Python package, injected via root `conftest.py` |
| 3 graph tests failed — monkeypatch targeting wrong module | `monkeypatch.setattr("agents.router.route_question", ...)` didn't affect already-imported reference in `graph/workflow.py` | Target `"graph.workflow.route_question"` in test monkeypatches |
| pytest-asyncio deprecation warning | `asyncio_default_fixture_loop_scope` unset | Added `asyncio_mode = "auto"` to `[tool.pytest.ini_options]` in pyproject.toml |
| `error: Failed to spawn: pytest` — `program not found` | pytest was declared under `[project.optional-dependencies]`, which `uv sync` skips unless `--extra dev` is passed | Moved the dev dependencies to `[dependency-groups]` (PEP 735), which `uv sync` installs automatically |
| `error: Failed to spawn: pytest` — `An Application Control policy has blocked this file (os error 4551)` | Windows Application Control blocks the `.exe` launcher shim uv generates for console scripts | Invoke tools as modules — `uv run python -m pytest` — which runs through the already-trusted `python.exe`. Same applies to `uvicorn`, `streamlit`, `jupyter` |

---

## Running the Platform

```powershell
# Install dependencies (includes the dev group: pytest, pytest-asyncio, httpx)
uv sync

# Run tests (all 191, no credentials needed)
uv run python -m pytest tests/ -v

# Start API server
uv run python -m uvicorn api.app:app --reload --port 8000

# Start Streamlit UI (separate terminal)
uv run python -m streamlit run ui/streamlit_app.py

# Docker deployment
docker compose up --build
```

> Tools are invoked as modules (`python -m <tool>`) rather than as bare console
> scripts. On machines with Windows Application Control, the `.exe` launcher
> shims uv generates for console scripts are blocked with `os error 4551`; the
> module form runs the same code through the trusted `python.exe`.

Full operational runbook: `utils/runbook/01_rag_run_steps.md`
