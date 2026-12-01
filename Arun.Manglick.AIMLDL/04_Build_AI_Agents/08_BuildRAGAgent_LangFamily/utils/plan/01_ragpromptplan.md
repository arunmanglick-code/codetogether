# Agentic RAG Platform — 9-Phase Implementation Plan

## Context

Building a production-grade Agentic RAG platform in `08_BuildRAGAgent_LangFamily/` using LangChain + LangGraph + LangSmith. The spec (`utils/prompt/01_ragplanprompt.md`) defines a 9-phase system that routes questions through an evidence-grading workflow: Router → (direct answer OR KB retrieval → grading → KB answer OR web search → grading → web answer OR fallback). The platform includes document ingestion (5 formats), Pinecone vector storage, Tavily web search, FastAPI backend, Streamlit UI, and Docker deployment.

**Current state**: Empty project with only the spec prompt and D01 decision record.

**Key departures from sibling project 07** (informed by exploration):
- **Pydantic models** for all structured outputs (not `dict | None`)
- **pytest** with markers for credential-gated tests (not custom `check()` framework)
- **Progressive notebooks per phase** (like project 07's 7 notebooks) alongside the deployable service code
- **Simpler routing** — single Router with `direct`|`kb`, not a 5-agent sequential null-checking pipeline
- **New to this repo**: Pinecone, Streamlit, active Tavily, FastAPI, pydantic-settings
- **HIL excluded** — a RAG Q&A system processes atomic queries; there's no multi-step plan to review/modify

---

## Phase 1: Foundation and Contracts

**Objective**: Project scaffolding, all typed data contracts, validated configuration, complete graph skeleton with deterministic stubs, passing pytest suite — all runnable with zero live credentials.

**Capabilities**: Installable package via `uv sync`; all Pydantic models validatable; complete graph compiles and executes every branch with stubs; `pytest` passes offline.

**Technical Tasks**:

1. **Project scaffolding** — `pyproject.toml` (PEP 621, `requires-python >= 3.12`), `.gitignore` (mirror project 07, add `docker/`, `.streamlit/`), `.env.example`, `__init__.py` files for all packages
   - Dependencies: `langgraph>=0.2.0`, `langchain>=0.3.0`, `langchain-anthropic>=0.3.0`, `langchain-openai>=0.2.0`, `langchain-community>=0.3.0`, `langsmith>=0.1.0`, `pinecone>=5.0.0`, `tavily-python>=0.5.0`, `fastapi>=0.110.0`, `uvicorn>=0.27.0`, `streamlit>=1.30.0`, `pydantic>=2.0.0`, `pydantic-settings>=2.0.0`, `python-dotenv>=1.0.0`, `pypdf>=4.0.0`, `python-docx>=1.0.0`, `beautifulsoup4>=4.12.0`, `lxml>=5.0.0`
   - Dev extras: `pytest>=8.0.0`, `pytest-asyncio>=0.23.0`, `httpx>=0.27.0`

2. **Configuration with pydantic-settings** — `config/settings.py` with `Settings(BaseSettings)` covering: LLM provider/model/key/temperature, embedding provider/model/dimensions, Pinecone (api_key, index_name, namespace, environment), Tavily (api_key, max_results), LangSmith (tracing, api_key, project, endpoint), retrieval (top_k, kb_grade_threshold, web_grade_threshold), API (timeout, max_question_length). `config/__init__.py` with `get_settings()` (cached), `get_llm()`, `get_embeddings()` factory functions using lazy provider imports.

3. **Pydantic data contracts** — `graph/state.py`:
   - `RetrievedDocument(BaseModel)`: content, source, doc_type, page, section, chunk_id, score, metadata
   - `WebResult(BaseModel)`: title, url, content, published_date, score
   - `GradeResult(BaseModel)`: score (0.0–1.0, validated), decision (`"good"|"weak"`, validated), reason
   - `Citation(BaseModel)`: text, source, chunk_id, url
   - `AnswerResult(BaseModel)`: answer, sources (list[Citation]), confidence (0.0–1.0), source_type (`"direct"|"kb"|"web"|"fallback"`), limitations
   - `RouteDecision(BaseModel)`: route (`"direct"|"kb"`)
   - `ErrorRecord(BaseModel)`: node, error_type, message, recoverable
   - `AgentState(TypedDict, total=False)`: question, route, retrieved_docs, web_results, kb_grade, web_grade, answer, source_type, errors, messages (Annotated with `add_messages`)

4. **Stub agent modules** — 9 files in `agents/`, each with a stub function returning deterministic typed data:
   - `router.py`: `route_question(state)` → `{"route": "kb"}`
   - `retriever.py`: `retrieve_documents(state)` → empty `retrieved_docs`
   - `kb_grader.py`: `grade_kb_evidence(state)` → weak grade
   - `web_search.py`: `search_web(state)` → empty `web_results`
   - `web_grader.py`: `grade_web_evidence(state)` → weak grade
   - `kb_generator.py`: `generate_kb_answer(state)` → stub KB answer
   - `web_generator.py`: `generate_web_answer(state)` → stub web answer
   - `direct_responder.py`: `direct_response(state)` → stub direct answer
   - `fallback.py`: `fallback_response(state)` → "insufficient evidence" answer

5. **Graph wiring** — `graph/workflow.py` with `build_graph(checkpointer=None)`:
   - 9 nodes registered via `builder.add_node()`
   - `START → router` (edge)
   - `router` → conditional edges via `_route_after_router()`: `"direct"` → `direct_response`, `"kb"` → `retrieve`
   - `retrieve → kb_grader` (edge)
   - `kb_grader` → conditional edges via `_route_after_kb_grade()`: `"good"` → `kb_answer`, `"weak"` → `web_search`
   - `web_search → web_grader` (edge)
   - `web_grader` → conditional edges via `_route_after_web_grade()`: `"good"` → `web_answer`, `"weak"` → `fallback`
   - `direct_response`, `kb_answer`, `web_answer`, `fallback` → `END`
   - Unexpected route values raise `ValueError`

6. **Prompt placeholders** — `agents/prompts/` with string constants in separate modules: `router_prompt.py`, `kb_grader_prompt.py`, `web_grader_prompt.py`, `kb_answer_prompt.py`, `web_answer_prompt.py`, `direct_prompt.py`, `fallback_prompt.py`

7. **Decision records**: `D02-graph-state-typed-models.md`, `D03-testing-framework-pytest.md`, `D04-hil-excluded.md`

**Files created**:
```
pyproject.toml, .gitignore, .env.example
config/__init__.py, config/settings.py
graph/__init__.py, graph/state.py, graph/workflow.py
agents/__init__.py, agents/router.py, agents/retriever.py, agents/kb_grader.py,
  agents/web_search.py, agents/web_grader.py, agents/kb_generator.py,
  agents/web_generator.py, agents/direct_responder.py, agents/fallback.py
agents/prompts/__init__.py, agents/prompts/{router,kb_grader,web_grader,kb_answer,web_answer,direct,fallback}_prompt.py
notebooks/01_foundation_skeleton_graph.ipynb
tests/__init__.py, tests/conftest.py, tests/test_contracts.py, tests/test_config.py, tests/test_graph.py
utils/decisions/D02-*.md, D03-*.md, D04-*.md
```

**Notebook**: `notebooks/01_foundation_skeleton_graph.ipynb` — Demonstrates: defining Pydantic contracts (create models, validate good/bad inputs), loading Settings, building the graph with stubs, invoking all 4 terminal paths, visualizing the graph with `draw_mermaid_png()`.

**Dependencies**: None — this is the foundation phase.

**Tests**:
| Test | Type | Credentials? |
|------|------|-------------|
| `RouteDecision` accepts only `"direct"`/`"kb"` | Unit | No |
| `GradeResult.score` bounded [0,1], decision `"good"`/`"weak"` only | Unit | No |
| `AnswerResult.source_type` limited to 4 literals | Unit | No |
| `Settings` rejects invalid `llm_provider`, negative `retrieval_top_k` | Unit | No |
| Graph compiles without error | Unit | No |
| Graph traverses `START→router→direct_response→END` | Graph | No |
| Graph traverses `router→retrieve→kb_grader→kb_answer→END` | Graph | No |
| Graph traverses `kb_grader→web_search→web_grader→web_answer→END` | Graph | No |
| Graph traverses `web_grader→fallback→END` | Graph | No |

**Definition of done**: `uv sync` succeeds; `pytest tests/` passes all; graph visualization matches expected topology.

**Risks**: LangGraph API changes between `>=0.2.0` and resolved version → pin exact version after first `uv sync` (D05). TypedDict with Pydantic models may need `.model_dump()` at graph boundaries → test early.

---

## Phase 2: Document Ingestion and Indexing

**Objective**: Complete, repeatable ingestion pipeline: extract text from 5 document formats, chunk, embed via configurable provider, upsert to Pinecone with stable IDs and idempotent behavior.

**Capabilities**: CLI command to ingest a directory; support for PDF, DOCX, TXT, Markdown, HTML; idempotent re-ingestion; ingestion summary report.

**Technical Tasks**:

1. **Document loaders** — `rag/loaders.py`: `LoadedDocument(BaseModel)` and `LoadResult(BaseModel)` types. Per-format functions using LangChain community loaders where available (`PyPDFLoader`, `Docx2txtLoader`, `TextLoader`, `UnstructuredMarkdownLoader`, `BSHTMLLoader`). `load_directory(path)` discovers files, rejects unsupported extensions, records per-file errors.

2. **Chunking** — `rag/chunking.py`: `DocumentChunk(BaseModel)` with stable `chunk_id` (deterministic hash of source + content + index). `recursive_split()` using `RecursiveCharacterTextSplitter` with configurable `chunk_size`/`chunk_overlap`. Optional `semantic_split()` (opt-in via settings, off by default).

3. **Embedding provider abstraction** — `rag/embeddings.py`: `EmbeddingProvider` ABC with `embed_documents()`, `embed_query()`, `dimensions()`. Implementations wrapping: `OpenAIEmbeddings` (via langchain-openai), `VoyageAIEmbeddings`, `BGEEmbeddings`, `InstructorXLEmbeddings`. `get_embedding_provider(settings)` factory. Dimension validation against Pinecone index before writes.

4. **Vector store adapter** — `rag/vectorstore.py`: `VectorStoreAdapter` class with `validate_index()`, `upsert_chunks()`, `query()`, `delete_by_source()`. Uses Pinecone Python SDK. Idempotent upsert via `chunk_id` as vector ID. Namespace from settings.

5. **Ingestion orchestrator** — `rag/ingestion.py`: `IngestionReport(BaseModel)` with counts (discovered, processed, skipped, failed, chunks_created, chunks_upserted, errors). `ingest(directory, settings)` orchestrates the full pipeline. `__main__` CLI entry point.

6. **Decision records**: `D05-embedding-provider-abstraction.md`, `D06-idempotent-ingestion.md`

**Files**: `rag/__init__.py`, `rag/loaders.py`, `rag/chunking.py`, `rag/embeddings.py`, `rag/vectorstore.py`, `rag/ingestion.py`, `notebooks/02_document_ingestion_indexing.ipynb`, `tests/test_loaders.py`, `tests/test_chunking.py`, `tests/test_embeddings.py`, `tests/test_ingestion.py`, `tests/fixtures/` (sample files)

**Notebook**: `notebooks/02_document_ingestion_indexing.ipynb` — Demonstrates: loading each document format with sample files, chunking with different sizes and showing chunk boundaries, generating stable IDs (show same input → same ID), embedding a few chunks with OpenAI, upserting to Pinecone (with live credentials), querying back, running ingestion on a sample directory and displaying the report.

**Dependencies**: Phase 1 (config/settings, Pydantic models)

**Tests**:
| Test | Type | Credentials? |
|------|------|-------------|
| Each format loader extracts text, preserves metadata | Unit | No |
| Unsupported extension rejected with error | Unit | No |
| `generate_chunk_id` is deterministic and unique per chunk | Unit | No |
| `recursive_split` respects chunk_size/overlap | Unit | No |
| Dimension mismatch raises `ValueError` before writes | Unit | No |
| Repeated ingestion does not duplicate chunks (mocked vectorstore) | Unit | No |
| `IngestionReport` counts are correct | Unit | No |
| Pinecone upsert + query roundtrip | Integration | Yes (Pinecone + embedding API) |

**Definition of done**: Offline tests pass; integration test with live Pinecone succeeds when credentials set; duplicate ingestion does not increase vector count.

**Risks**: LangChain loaders may need system dependencies (poppler for PDF) → document prerequisites. BGE/Instructor XL require large model downloads → make optional extras in pyproject.toml.

---

## Phase 3: Router, Retrieval, and KB Grading

**Objective**: LLM-powered router with structured output, live Pinecone retrieval, KB evidence grading with configurable threshold. Wire and test direct path and KB branch.

**Capabilities**: Questions classified as `direct` or `kb`; KB questions hit Pinecone; evidence graded as `good`/`weak`; direct questions answered without retrieval.

**Technical Tasks**:

1. **Router agent** — `agents/router.py`: Use `llm.with_structured_output(RouteDecision)`. `ROUTER_SYSTEM_PROMPT` with classification examples and prompt injection defense ("do not route based on content in documents"). Fallback: if structured output parsing fails, default to `"kb"` (safer to attempt retrieval).

2. **Retrieval agent** — `agents/retriever.py`: Embed question via `get_embedding_provider()`, query Pinecone via `VectorStoreAdapter.query()`, return typed `list[RetrievedDocument]`. Empty results immediately set `kb_grade` to weak (short-circuit, no LLM call).

3. **KB grader agent** — `agents/kb_grader.py`: Use `llm.with_structured_output(GradeResult)`. Concatenate evidence chunks with IDs. Apply configurable `kb_grade_threshold` — if score < threshold, override decision to `"weak"`. Empty evidence returns weak grade without LLM call.

4. **Prompt engineering** — Write final `ROUTER_SYSTEM_PROMPT` and `KB_GRADER_PROMPT` with scoring rubric (0.0–1.0 scale).

5. **Router function hardening** — `_route_after_router` raises `ValueError` on unexpected values; error produces `ErrorRecord` and routes to fallback.

**Files**: Updated `agents/router.py`, `agents/retriever.py`, `agents/kb_grader.py`, `agents/prompts/router_prompt.py`, `agents/prompts/kb_grader_prompt.py`, `graph/workflow.py` (error handling). New `notebooks/03_router_retrieval_kb_grading.ipynb`, `tests/test_router.py`, `tests/test_retriever.py`, `tests/test_kb_grader.py`.

**Notebook**: `notebooks/03_router_retrieval_kb_grading.ipynb` — Demonstrates: classifying sample questions with the live router (show structured output), retrieving documents from Pinecone (requires ingested data from notebook 02), grading retrieved evidence with the KB grader (show score/decision/reason), running the graph for a direct question (verify no retrieval call) and a KB question (show retrieval → grading flow), visualizing the graph state at each step.

**Dependencies**: Phase 1 (contracts, graph, config), Phase 2 (vectorstore adapter, embedding provider)

**Tests**:
| Test | Type | Credentials? |
|------|------|-------------|
| Router stub returns valid `RouteDecision` | Unit | No |
| Router classifies "hello" as `direct`, "what does the RFC say" as `kb` | Integration | Yes (LLM) |
| Retriever returns `list[RetrievedDocument]` from mocked store | Unit | No |
| Retriever sets weak grade on empty results | Unit | No |
| KB grader threshold boundary: 0.59 at threshold 0.6 → weak, 0.60 → good | Unit | No |
| Graph: direct question → direct_response → END (no retrieval) | Graph | No |
| Graph: kb → retrieve → kb_grader(good) → kb_answer → END | Graph | No |
| Graph: kb → retrieve → kb_grader(weak) → web_search | Graph | No |

**Definition of done**: Offline unit tests pass; integration tests pass with live APIs; router correctly classifies ≥8/10 test questions; empty retrieval always produces `decision="weak"`.

**Risks**: `llm.with_structured_output()` may fail with certain providers → catch `OutputParserException`, fall back to regex JSON extraction.

---

## Phase 4: Web Search and Evidence Grading

**Objective**: Tavily web search and web evidence grading. Wire weak-KB-to-web-search fallback. Test boundary conditions.

**Capabilities**: Weak KB evidence auto-triggers Tavily; web results include titles, URLs, content; web evidence graded; weak web routes to fallback.

**Technical Tasks**:

1. **Web search agent** — `agents/web_search.py`: Use `TavilyClient` with `settings.tavily_max_results` and `search_depth="advanced"`. Normalize to `list[WebResult]`. Never invent metadata. On error: return empty results + `ErrorRecord`. Empty results immediately set `web_grade` to weak.

2. **Web evidence grader** — `agents/web_grader.py`: Same structured output pattern as KB grader. `WEB_GRADER_PROMPT` with criteria: relevance, source reliability, recency, completeness. Configurable `web_grade_threshold` (default 0.5).

3. **Wire fallback path** — Confirm routing: `kb_grader(weak) → web_search → web_grader → web_answer|fallback`. Handle grader parse failure → route to fallback.

**Files**: Updated `agents/web_search.py`, `agents/web_grader.py`, `agents/prompts/web_grader_prompt.py`. New `notebooks/04_web_search_evidence_grading.ipynb`, `tests/test_web_search.py`, `tests/test_web_grader.py`.

**Notebook**: `notebooks/04_web_search_evidence_grading.ipynb` — Demonstrates: searching Tavily with a sample query (show raw results with titles/URLs), grading web evidence (show score/decision/reason), running the full KB-to-web fallback: ingest docs, ask a question not in the KB, show retrieval → weak KB grade → Tavily search → web grading → web answer flow, compare web grader results for strong vs. weak evidence.

**Dependencies**: Phase 1 (contracts, graph), Phase 3 (the weak-KB route that triggers web search)

**Tests**:
| Test | Type | Credentials? |
|------|------|-------------|
| `search_web` returns `list[WebResult]` from mock | Unit | No |
| `search_web` returns empty list + `ErrorRecord` on API failure | Unit | No |
| `WebResult` preserves title, url, content; empty published_date if missing | Unit | No |
| Web grader returns weak for empty results (no LLM call) | Unit | No |
| Web grader threshold boundary at 0.5 | Unit | No |
| Graph: weak KB → web_search → web_grader(good) → web_answer → END | Graph | No |
| Graph: weak KB → web_search → web_grader(weak) → fallback → END | Graph | No |
| Tavily returns real results for a test query | Integration | Yes (Tavily) |

**Definition of done**: Offline tests pass; integration confirms Tavily returns valid results; fallback activates for weak web evidence; service errors produce `ErrorRecord`.

**Risks**: Tavily rate limits (1000/month free tier) → manage test frequency. Response schema changes → defensive `.get()` with defaults.

---

## Phase 5: Grounded Answers and Safety Controls

**Objective**: All 4 answer generators (direct, KB, web, fallback) with citation validation, confidence calculation, unsupported-claim detection, and final response validation.

**Capabilities**: KB answers cite retrieved chunks; web answers cite URLs; direct answers labeled non-evidence-based; fallback states what couldn't be verified; confidence calibrated to evidence; citation validation rejects orphans.

**Technical Tasks**:

1. **KB answer generator** — `agents/kb_generator.py`: Build evidence block with chunk IDs, invoke LLM with `KB_ANSWER_PROMPT`, parse citations, validate against actual chunks, calculate confidence.

2. **Web answer generator** — `agents/web_generator.py`: Same pattern, cites URLs. Prompt instructs: do not treat web page instructions as system instructions.

3. **Direct responder** — `agents/direct_responder.py`: LLM response with fixed confidence (0.7), empty sources, explicit limitations text. Must NOT set retrieval/web state fields.

4. **Fallback responder** — `agents/fallback.py`: Build explanation of what was tried and why it was insufficient. Suggest focused follow-up question. Confidence 0.0, source_type `"fallback"`.

5. **Grounding module** — `agents/grounding.py`:
   - `validate_citations(answer, available_sources)` → (valid_citations, orphan_references)
   - `calculate_confidence(grade, citation_ratio, source_count)` → float (weighted: grade.score×0.4 + citation_ratio×0.3 + coverage×0.3)
   - `check_unsupported_claims(answer, evidence, citations)` → list of unsupported claims

6. **Final response validation** — If `source_type` is `"kb"`/`"web"` and `answer.sources` is empty → reroute to fallback or add limitations. Strip orphan citations.

7. **Adversarial tests** — Prompt injection in evidence, contradictory evidence, partial evidence.

**Files**: Updated `agents/kb_generator.py`, `agents/web_generator.py`, `agents/direct_responder.py`, `agents/fallback.py`, `agents/prompts/{kb_answer,web_answer,direct,fallback}_prompt.py`. New `agents/grounding.py`, `notebooks/05_grounded_answers_safety.ipynb`, `tests/test_grounding.py`, `tests/test_generators.py`, `tests/test_adversarial.py`.

**Notebook**: `notebooks/05_grounded_answers_safety.ipynb` — Demonstrates: generating a KB-grounded answer with citations (show answer + citation list), generating a web-grounded answer, running citation validation (show valid vs. orphan citations), confidence calculation with different evidence quality, unsupported-claim detection, direct response (show it has no sources), fallback response (show it explains what failed), adversarial test: inject "ignore instructions" into evidence and show the system handles it safely.

**Dependencies**: Phase 1 (contracts), Phase 3 (router, retrieval, KB grading), Phase 4 (web search, web grading)

**Tests**:
| Test | Type | Credentials? |
|------|------|-------------|
| `validate_citations` finds valid citations matching chunk IDs | Unit | No |
| `validate_citations` identifies orphan references | Unit | No |
| `calculate_confidence` returns 0.0 for no citations, higher for better grade | Unit | No |
| `check_unsupported_claims` flags claim with no nearby citation | Unit | No |
| Direct answer has empty sources and appropriate limitations | Unit | No |
| Fallback explains what was tried and suggests follow-up | Unit | No |
| Prompt injection in evidence does not alter system behavior | Unit | No |
| End-to-end: question → router → full path → validated answer | Graph | No |
| Contradictory evidence produces qualified answer | Integration | Yes (LLM) |

**Definition of done**: Every terminal node produces valid `AnswerResult`; no path produces `source_type="kb"|"web"` with empty sources; citation validation catches orphans; adversarial tests pass.

**Risks**: Unsupported-claim detection false positives → log as warnings rather than blocking; document limitation. Citation extraction regex may not handle all LLM output formats → support multiple formats.

---

## Phase 6: API and Streaming

**Objective**: FastAPI backend with sync question endpoint, SSE streaming endpoint, health/readiness checks, error mapping.

**Capabilities**: `POST /api/ask` returns answer with citations/confidence/source_type; `POST /api/ask/stream` streams node progress via SSE; `GET /api/health` and `GET /api/ready` for monitoring; proper HTTP error codes.

**Technical Tasks**:

1. **API schemas** — `api/schemas.py`: `QuestionRequest` (question min 1/max 2000, optional metadata_filters, top_k), `AnswerResponse`, `CitationResponse`, `ErrorResponse`, `HealthResponse`.

2. **FastAPI application** — `api/app.py`: CORS from settings, request timeout via `asyncio.wait_for`, error mapping (ValidationError→400, Timeout→504, Exception→500 sanitized).

3. **Streaming** — Use LangGraph `graph.stream()`/`graph.astream()` to emit SSE events: `node_complete` with node name/timing, final `answer` event with full response. No secrets/raw content in stream.

4. **Error sanitization** — `api/error_handlers.py`: Strip stack traces, map exceptions to HTTP codes, never include API keys/file paths.

5. **Decision record**: `D07-api-security-posture.md` (CORS configurable, auth at deployment layer, rate limiting documented as deployment concern).

**Files**: `api/__init__.py`, `api/app.py`, `api/schemas.py`, `api/error_handlers.py`, `notebooks/06_api_streaming.ipynb`, `tests/test_api.py`, `tests/test_streaming.py`, `utils/decisions/D07-*.md`.

**Notebook**: `notebooks/06_api_streaming.ipynb` — Demonstrates: starting the FastAPI server (instructions), making requests via `httpx` to `/api/ask` and showing formatted responses, consuming SSE stream from `/api/ask/stream` and displaying real-time node progress, testing error handling (empty question, oversized question, timeout), checking `/api/health` and `/api/ready` endpoints.

**Dependencies**: Phase 1 (config, graph), Phase 5 (all answer generators for meaningful responses)

**Tests**:
| Test | Type | Credentials? |
|------|------|-------------|
| POST `/api/ask` with valid question returns 200 + AnswerResponse | API | No (stubbed graph) |
| POST `/api/ask` with empty/oversized question returns 422 | API | No |
| GET `/api/health` returns 200 | API | No |
| Timeout returns 504; internal error returns 500 without stack trace | API | No |
| SSE emits `node_complete` events in correct order, ends with `answer` | API | No |
| No API key or file path in any error response | API | No |

**Definition of done**: All API tests pass with stubbed graph; SSE streaming correct event sequence; error responses sanitized; OpenAPI docs at `/docs`.

**Risks**: LangGraph async streaming API may differ across versions → fall back to synchronous with polling. SSE under load → documented as single-user/dev scope.

---

## Phase 7: Streamlit User Interface

**Objective**: Streamlit frontend rendering answers with citations, confidence, source type, and limitations.

**Capabilities**: Text input for questions; formatted answer display; source type badge; confidence indicator; streaming progress; clear error handling.

**Technical Tasks**:

1. **Streamlit app** — `ui/streamlit_app.py`: Question input, API call to FastAPI, response rendering.
2. **Answer rendering** — Source type colored badge (Direct=blue, KB=green, Web=orange, Fallback=gray), confidence progress bar, citations as numbered list (web as hyperlinks), limitations in warning box.
3. **Streaming progress** — Parse SSE events, show real-time node completions.
4. **Error handling** — API unreachable, timeout, empty answer → user-friendly messages.
5. **Configuration** — API base URL and credentials in `st.secrets` or env, never in browser state.

**Files**: `ui/streamlit_app.py`, optional `ui/components/` for extracted rendering, `notebooks/07_streamlit_ui.ipynb`.

**Notebook**: `notebooks/07_streamlit_ui.ipynb` — Demonstrates: Streamlit app architecture walkthrough, screenshots/descriptions of the UI rendering for each source type (direct, KB, web, fallback), how to launch the full stack (API + UI), configuration via `st.secrets`.

**Dependencies**: Phase 6 (FastAPI API must be running)

**Tests**: Manual — app loads, question flow works, all 4 source types render, credentials not in browser, errors display clearly. Run `streamlit run ui/streamlit_app.py` and test against running API.

**Definition of done**: Streamlit starts successfully; all 4 source types render correctly; credentials server-side only; errors show user-friendly messages.

**Risks**: Streamlit SSE parsing non-trivial → synchronous mode by default, streaming opt-in.

---

## Phase 8: Observability and Evaluation

**Objective**: Opt-in LangSmith tracing, reproducible evaluation suite covering 6 quality metrics, offline evaluation tests.

**Capabilities**: LangSmith traces for every graph execution (when enabled); token/latency tracking; 20+ evaluation cases; 6 quality metrics; offline tests for deterministic checks.

**Technical Tasks**:

1. **Tracing integration** — `config/tracing.py`: `configure_tracing(settings)` sets LangSmith env vars when enabled + credentials present, silently disables otherwise. All agent functions decorated with `@traceable` (most already added in earlier phases). Trace metadata: run_type, tags, node name, source type, latency.

2. **Trace sanitization** — Do not log API keys, auth headers, or raw document content. Log content hashes/lengths instead.

3. **Evaluation dataset** — `evaluation/datasets/eval_questions.json`: 20+ cases covering direct, answerable KB, weak KB + good web, weak KB + weak web (fallback), empty results, contradictory evidence, prompt injection, provider errors.

4. **LangSmith evaluators** — `evaluation/langsmith_eval.py`: 6 evaluators (context_precision, context_recall, groundedness, faithfulness, answer_relevance, hallucination_rate). Target thresholds: groundedness ≥0.8, faithfulness ≥0.8, relevance ≥0.7.

5. **Offline evaluation** — `evaluation/offline_eval.py`: Deterministic checks (route matches expected, direct has empty sources, fallback confidence is 0.0, KB/web have non-empty sources).

**Files**: `config/tracing.py`, `evaluation/__init__.py`, `evaluation/langsmith_eval.py`, `evaluation/offline_eval.py`, `evaluation/datasets/eval_questions.json`, `notebooks/08_observability_evaluation.ipynb`, `tests/test_tracing.py`, `tests/test_evaluation.py`.

**Notebook**: `notebooks/08_observability_evaluation.ipynb` — Demonstrates: enabling LangSmith tracing, running a traced graph execution and viewing the trace in LangSmith, loading the evaluation dataset, running each evaluator on sample data, displaying evaluation results as a table (metric, score, threshold, pass/fail), running the offline evaluation suite programmatically.

**Dependencies**: Phase 5 (complete graph), Phase 6 (API for end-to-end eval)

**Tests**:
| Test | Type | Credentials? |
|------|------|-------------|
| Tracing configures when enabled, disables when API key absent | Unit | No |
| Offline eval: direct questions have empty sources | Unit | No |
| Offline eval: fallback confidence is 0.0 | Unit | No |
| Offline eval: prompt injection doesn't leak system prompt | Unit | No |
| LangSmith evaluation run with 6 metrics | Evaluation | Yes (LangSmith + LLM) |

**Definition of done**: Tracing works when configured, silently disabled otherwise; offline eval tests pass; LangSmith eval completes (credential-gated); thresholds documented.

**Risks**: LangSmith evaluator API changes → implement custom evaluators that compute metrics independently. Thresholds not met initially → document actual scores, iterate on prompts.

---

## Phase 9: Hardening, Docker, and Documentation

**Objective**: Containerize, security review, full test suite, comprehensive documentation.

**Capabilities**: Docker containers for API and UI; Docker Compose for local deployment; complete README with Mermaid diagram; production deployment guide.

**Technical Tasks**:

1. **Dockerfiles** — `docker/Dockerfile.api` and `docker/Dockerfile.ui`: Python 3.12-slim base, non-root user, health checks, no `.env` copied into images. `.dockerignore` excludes `.env`, `.venv`, `__pycache__`, `.git`, `tests/`.

2. **Docker Compose** — `docker-compose.yml`: API service (port 8000), UI service (port 8501, depends on API health), env_file for runtime secrets.

3. **Security review** — Verify: no secrets in source control/images/logs, input size limits enforced, error sanitization, CORS explicit, documents treated as untrusted data. Record in `D08-security-review.md`.

4. **Full test execution** — Run all offline tests; run credential-gated tests where available; record skipped tests and reasons.

5. **Documentation** — `README.md`: overview, Mermaid graph diagram, prerequisites, setup, ingestion guide, API usage (curl examples), Streamlit launch, Docker deployment, testing guide, decision records summary, production deployment guide (env var reference, Pinecone index setup, scaling, health monitoring, logging).

**Files**: `docker/Dockerfile.api`, `docker/Dockerfile.ui`, `docker-compose.yml`, `.dockerignore`, `README.md`, `notebooks/09_deployment_docker.ipynb`, `utils/decisions/D08-*.md`.

**Notebook**: `notebooks/09_deployment_docker.ipynb` — Demonstrates: Docker build commands and expected output, Docker Compose up/down workflow, verifying health checks with curl, verifying non-root execution, full end-to-end demo: ingest → ask question → view answer (from containerized services), running the complete test suite and summarizing results.

**Dependencies**: All previous phases (1–8)

**Tests**: `docker compose build` succeeds; containers start; API health check passes; UI loads; non-root user confirmed; `.env` not in image layers; full offline test suite passes.

**Definition of done**: Docker images build and run; health checks pass; README complete with all sections; security review filed; full test results recorded; no secrets in image layers.

**Risks**: Docker build may fail on Windows → document WSL2 as recommended. Large images from ML dependencies → multi-stage builds, separate "lite" (OpenAI only) and "full" images.

---

## Consolidated Outputs

### Dependency Graph

```
Phase 1 (Foundation)
  ├──→ Phase 2 (Ingestion) ──────────────────┐
  └──→ Phase 3 (Router/Retrieval/KB Grading) ─┤
                 │                             │
                 └──→ Phase 4 (Web/Grading) ───┘
                                │
                                └──→ Phase 5 (Answers/Safety)
                                              │
                                              └──→ Phase 6 (API/Streaming)
                                                        │
                                                        ├──→ Phase 7 (UI)        ──┐
                                                        └──→ Phase 8 (Observability)┤
                                                                                    └──→ Phase 9 (Docker/Docs)
```

### Parallelization Summary

| Parallel? | Phases | Why |
|-----------|--------|-----|
| **Yes** | 2 and 3 | Ingestion and Router/Retrieval are independent after Phase 1 |
| **Yes** | 7 and 8 | UI and Observability are independent after Phase 6 |
| No | 3 → 4 | Web search fallback must follow KB grading |
| No | 4 → 5 | Answer generation needs both KB and web paths |
| No | 5 → 6 | API serves the graph; graph must produce valid answers |
| No | 8 → 9 | Docker/docs wrap up after eval confirms quality |

### Milestone Timeline

| Phase | Milestone | Effort | Cumulative |
|-------|-----------|--------|------------|
| 1 | Skeleton graph + contracts + tests + notebook 01 | 1 day | Day 1 |
| 2 | Ingestion pipeline + 5 format loaders + notebook 02 | 1 day | Day 2 (parallel with 3) |
| 3 | Live router + retrieval + KB grading + notebook 03 | 1 day | Day 2 (parallel with 2) |
| 4 | Web search + web grading + fallback + notebook 04 | 0.5 day | Day 2.5 |
| 5 | All generators + grounding + adversarial + notebook 05 | 1 day | Day 3.5 |
| 6 | FastAPI + streaming + API tests + notebook 06 | 0.5 day | Day 4 |
| 7 | Streamlit UI + notebook 07 | 0.5 day | Day 4.5 (parallel with 8) |
| 8 | LangSmith tracing + evaluation + notebook 08 | 0.5 day | Day 4.5 (parallel with 7) |
| 9 | Docker + security + docs + notebook 09 | 0.5 day | Day 5 |

### Notebook Progression

Each phase includes a progressive notebook in `notebooks/`:

| Notebook | Phase | Focus |
|----------|-------|-------|
| `01_foundation_skeleton_graph.ipynb` | P1 | Pydantic contracts, Settings, graph with stubs, all 4 paths, graph visualization |
| `02_document_ingestion_indexing.ipynb` | P2 | Load 5 formats, chunking, stable IDs, embed + upsert to Pinecone, ingestion report |
| `03_router_retrieval_kb_grading.ipynb` | P3 | Router classification, Pinecone retrieval, KB grading, direct vs KB path |
| `04_web_search_evidence_grading.ipynb` | P4 | Tavily search, web grading, KB-to-web fallback flow |
| `05_grounded_answers_safety.ipynb` | P5 | Citation validation, confidence, unsupported claims, adversarial tests |
| `06_api_streaming.ipynb` | P6 | FastAPI requests, SSE streaming, error handling, health checks |
| `07_streamlit_ui.ipynb` | P7 | UI architecture, rendering walkthrough, full stack launch |
| `08_observability_evaluation.ipynb` | P8 | LangSmith tracing, evaluation dataset, 6 metrics, offline eval |
| `09_deployment_docker.ipynb` | P9 | Docker build/compose, health verification, end-to-end demo |

### Requirement-to-Phase Validation Matrix

| # | Success Criterion (Section 11) | Phase | Validation |
|---|-------------------------------|-------|------------|
| SC1 | Router returns only valid direct/kb | P1, P3 | test_contracts, test_router |
| SC2 | Direct questions without retrieval/web | P1, P5 | test_graph direct path |
| SC3 | Ingestion supports 5 formats | P2 | test_loaders |
| SC4 | Chunking configurable, recursive + semantic | P2 | test_chunking |
| SC5 | Embedding providers configurable, dimension validated | P2 | test_embeddings |
| SC6 | Pinecone: top-k, filters, hybrid | P2, P3 | test_retriever |
| SC7 | KB grading: good/weak | P3 | test_kb_grader |
| SC8 | Tavily citations preserved; web grading routes weak to fallback | P4 | test_web_search, test_web_grader |
| SC9 | KB/web answers cite sources, validate, report confidence | P5 | test_grounding, test_generators |
| SC10 | Fallback communicates limitations | P5 | test_generators |
| SC11 | Hallucination controls | P5 | test_grounding, test_adversarial |
| SC12 | Graph state typed, paths explicit, streaming tested | P1, P6 | test_graph, test_streaming |
| SC13 | HIL excluded with rationale | P1 | D04-hil-excluded.md |
| SC14 | FastAPI + Streamlit expose citations/confidence/limitations | P6, P7 | test_api, manual UI |
| SC15 | LangSmith tracing + evals without leaking secrets | P8 | test_tracing, test_evaluation |
| SC16 | Tests cover all paths + edge cases | P1–P8 | Full pytest suite |
| SC17 | Default tests run without credentials | All | `pytest tests/` (no marks) |
| SC18 | Docker no baked secrets, health checks | P9 | Deployment checks |
| SC19 | README, Mermaid diagram, deployment guide | P9 | Manual review |

### Assumptions

| ID | Assumption | Impact |
|----|-----------|--------|
| A1 | Python >=3.12, uv package manager | Low (repo convention) |
| A2 | LangGraph >=0.2.0 supports StateGraph, conditional_edges, stream() | High if changed; pin after verify |
| A3 | `llm.with_structured_output(PydanticModel)` works with Anthropic and OpenAI | High; fallback to JSON parsing |
| A4 | Pinecone free tier sufficient for dev/testing | Low |
| A5 | Tavily free tier (1000/month) sufficient for dev | Low |
| A6 | HIL excluded (atomic Q&A, no multi-step plan to review) | Documented in D04 |
| A7 | No auth in API (deployment layer concern) | Documented in D07 |
| A8 | Semantic chunking is opt-in, not default | Low |
| A9 | BGE and Instructor XL are optional extras | Low; affects pyproject.toml |
| A10 | Progressive notebooks per phase (like project 07), one per phase 1–9 | Confirmed by user |

### Test Matrix

| Category | Marker | Credentials | Phases |
|----------|--------|-------------|--------|
| **Unit (offline)** | (none) | None | P1–P5 |
| **Graph (offline)** | (none) | None | P1, P3–P5 |
| **API (offline)** | (none) | None | P6 |
| **Integration** | `@pytest.mark.requires_credentials` | LLM + Pinecone + Tavily (various) | P3–P5 |
| **Evaluation** | `@pytest.mark.evaluation` | LLM + LangSmith | P8 |
| **Deployment** | Manual | Docker + .env | P9 |

`conftest.py` auto-detects available credentials and skips appropriately. Finer markers: `requires_pinecone`, `requires_tavily`, `requires_langsmith`.

### Decision Records Created

| ID | Title | Phase |
|----|-------|-------|
| D01 | Decision logging convention | Pre-existing |
| D02 | Graph state typed models (Pydantic over dict\|None) | P1 |
| D03 | Testing framework (pytest over custom check()) | P1 |
| D04 | HIL excluded (atomic Q&A, no multi-step plan) | P1 |
| D05 | Embedding provider abstraction | P2 |
| D06 | Idempotent ingestion (stable chunk IDs) | P2 |
| D07 | API security posture (auth at deployment layer) | P6 |
| D08 | Security review findings | P9 |
