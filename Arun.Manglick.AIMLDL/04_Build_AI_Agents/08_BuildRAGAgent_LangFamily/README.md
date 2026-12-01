# Agentic RAG Platform

Production-grade Retrieval-Augmented Generation platform with evidence grading, citation validation, and multi-source fallback. Built with LangChain, LangGraph, LangSmith, Pinecone, Tavily, FastAPI, and Streamlit.

## Architecture

The platform uses an evidence-routing workflow implemented as a LangGraph StateGraph. Questions are classified by a router and flow through retrieval, grading, and answer generation nodes with automatic fallback.

```mermaid
graph TD
    START([START]) --> router

    router -->|direct| direct_response
    router -->|kb| retrieve
    router -->|unexpected| fallback

    retrieve --> kb_grader

    kb_grader -->|good| kb_answer
    kb_grader -->|weak| web_search

    web_search --> web_grader

    web_grader -->|good| web_answer
    web_grader -->|weak| fallback

    direct_response --> END([END])
    kb_answer --> END
    web_answer --> END
    fallback --> END

    style router fill:#6366f1,color:#fff
    style retrieve fill:#0ea5e9,color:#fff
    style kb_grader fill:#f59e0b,color:#fff
    style web_search fill:#0ea5e9,color:#fff
    style web_grader fill:#f59e0b,color:#fff
    style direct_response fill:#22c55e,color:#fff
    style kb_answer fill:#22c55e,color:#fff
    style web_answer fill:#22c55e,color:#fff
    style fallback fill:#6b7280,color:#fff
```

### Workflow Paths

| Path | Route | Description |
|------|-------|-------------|
| Direct | `router → direct_response → END` | General knowledge questions answered without retrieval |
| KB | `router → retrieve → kb_grader(good) → kb_answer → END` | Questions answered from the knowledge base |
| KB → Web | `router → retrieve → kb_grader(weak) → web_search → web_grader(good) → web_answer → END` | KB evidence insufficient; web search provides the answer |
| Fallback | `... → web_grader(weak) → fallback → END` | Neither KB nor web produced sufficient evidence |

## Features

- **Evidence-routing workflow** — Router classifies questions as `direct` or `kb`; weak KB evidence triggers automatic web search fallback
- **5-format document ingestion** — PDF, DOCX, TXT, Markdown, HTML via LangChain loaders
- **Configurable embeddings** — OpenAI, VoyageAI, BGE, Instructor XL providers with dimension validation
- **Pinecone vector storage** — Idempotent upsert with stable chunk IDs (MD5 hash of source + content + index)
- **Tavily web search** — Advanced search as KB fallback with structured result normalization
- **Citation validation** — Grounding module validates citations against actual sources, flags orphans
- **Confidence scoring** — Weighted formula: `grade×0.4 + citation_ratio×0.3 + coverage×0.3`
- **FastAPI backend** — Sync and SSE streaming endpoints with error sanitization
- **Streamlit UI** — Source-type badges, confidence bar, citation list, streaming progress
- **LangSmith observability** — Opt-in tracing with `@traceable` decorators on all agent nodes
- **Docker deployment** — Two-container setup with health checks and non-root execution

## Quick Start

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- API keys (at minimum one LLM provider):
  - **Anthropic** or **OpenAI** (required for LLM)
  - **Pinecone** (for knowledge base retrieval)
  - **Tavily** (for web search fallback)
  - **LangSmith** (optional, for tracing)

### Installation

```bash
cd 08_BuildRAGAgent_LangFamily
uv sync
```

### Configuration

```bash
cp .env.example .env
# Edit .env with your API keys
```

See the [Environment Variable Reference](#environment-variable-reference) below for all options.

### Running Locally

```bash
# Terminal 1: Start the API server
uv run uvicorn api.app:app --reload --port 8000

# Terminal 2: Start the Streamlit UI
uv run streamlit run ui/streamlit_app.py
```

- API: http://localhost:8000 (docs at http://localhost:8000/docs)
- UI: http://localhost:8501

### Docker Deployment

```bash
# Build and start both containers
docker compose up -d

# View logs
docker compose logs -f

# Stop
docker compose down
```

The UI container waits for the API health check before starting. Secrets are injected from `.env` via `env_file` — they are never baked into images.

## Document Ingestion

Ingest documents into Pinecone before asking KB questions:

```bash
# Ingest a directory of documents
uv run python -m rag.ingestion /path/to/documents

# Supported formats: .pdf, .docx, .txt, .md, .html
```

The ingestion pipeline:
1. **Loads** documents using format-specific LangChain loaders
2. **Chunks** text with `RecursiveCharacterTextSplitter` (configurable size/overlap)
3. **Generates stable chunk IDs** via MD5 hash (idempotent re-ingestion)
4. **Embeds** chunks using the configured embedding provider
5. **Upserts** to Pinecone with deduplication

## API Reference

### `POST /api/ask`

Ask a question and receive a complete answer.

```bash
curl -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is retrieval-augmented generation?", "top_k": 5}'
```

Response:
```json
{
  "answer": "Retrieval-augmented generation (RAG) is...",
  "sources": [
    {"text": "...", "source": "paper.pdf", "chunk_id": "abc123", "url": ""}
  ],
  "confidence": 0.85,
  "source_type": "kb",
  "limitations": ""
}
```

### `POST /api/ask/stream`

Ask a question with SSE streaming for real-time progress.

```bash
curl -X POST http://localhost:8000/api/ask/stream \
  -H "Content-Type: application/json" \
  -d '{"question": "What is RAG?"}' \
  --no-buffer
```

Events:
```
data: {"event": "node_complete", "data": {"node": "router", "elapsed_ms": 150}}
data: {"event": "node_complete", "data": {"node": "retrieve", "elapsed_ms": 320}}
data: {"event": "answer", "data": {"answer": "...", "confidence": 0.85, ...}}
```

### `GET /api/health`

Returns `{"status": "ok", "version": "0.1.0"}`. Always 200.

### `GET /api/ready`

Returns `{"status": "ready"}` (200) if the graph compiles, or 503 if not.

## Testing

```bash
# Run all offline tests (no credentials needed)
uv run pytest tests/ -v

# Run only specific test files
uv run pytest tests/test_graph.py -v
uv run pytest tests/test_api.py -v

# Run integration tests (requires API keys)
uv run pytest tests/ -v -m requires_credentials

# Run tests with specific markers
uv run pytest tests/ -v -m requires_pinecone
uv run pytest tests/ -v -m requires_tavily
uv run pytest tests/ -v -m requires_langsmith
```

### Test Markers

| Marker | Credentials | Description |
|--------|-------------|-------------|
| *(none)* | None | Offline unit/graph/API tests |
| `requires_credentials` | LLM API key | Integration tests needing any LLM |
| `requires_pinecone` | Pinecone API key | Pinecone vector store tests |
| `requires_tavily` | Tavily API key | Web search tests |
| `requires_langsmith` | LangSmith API key | Tracing/evaluation tests |

## Project Structure

```
08_BuildRAGAgent_LangFamily/
├── config/                  # Settings and factory functions
│   ├── settings.py          # pydantic-settings validated configuration
│   └── __init__.py          # get_settings(), get_llm(), get_embeddings()
├── graph/                   # LangGraph state and workflow
│   ├── state.py             # Pydantic models + AgentState TypedDict
│   └── workflow.py          # StateGraph wiring with conditional routing
├── agents/                  # Agent node functions
│   ├── router.py            # Route question → direct | kb
│   ├── retriever.py         # Pinecone retrieval → RetrievedDocument list
│   ├── kb_grader.py         # Grade KB evidence → good | weak
│   ├── web_search.py        # Tavily search → WebResult list
│   ├── web_grader.py        # Grade web evidence → good | weak
│   ├── kb_generator.py      # Generate KB-grounded answer with citations
│   ├── web_generator.py     # Generate web-grounded answer with citations
│   ├── direct_responder.py  # Direct LLM answer (no retrieval)
│   ├── fallback.py          # Fallback when all evidence is weak
│   ├── grounding.py         # Citation validation, confidence calculation
│   └── prompts/             # LLM prompt templates
├── rag/                     # Document ingestion pipeline
│   ├── loaders.py           # 5-format document loaders
│   ├── chunking.py          # Text chunking with stable IDs
│   ├── embeddings.py        # Embedding provider abstraction
│   ├── vectorstore.py       # Pinecone adapter
│   └── ingestion.py         # Ingestion orchestrator with reporting
├── api/                     # FastAPI backend
│   ├── app.py               # Routes, CORS, streaming
│   ├── schemas.py           # Request/response models
│   └── error_handlers.py    # Error sanitization
├── ui/                      # Streamlit frontend
│   └── streamlit_app.py     # Chat UI with badges, confidence, citations
├── evaluation/              # Observability and evaluation
├── tests/                   # pytest test suite
│   ├── conftest.py          # Credential markers and auto-skip
│   ├── fixtures/            # Sample documents for testing
│   └── test_*.py            # Test modules per component
├── notebooks/               # Progressive notebooks (01–09)
├── docker/                  # Dockerfiles
│   ├── Dockerfile.api       # API server container
│   └── Dockerfile.ui        # Streamlit UI container
├── utils/
│   ├── decisions/           # Architectural decision records (D01–D09)
│   └── plan/                # Implementation plan
├── docker-compose.yml       # Two-container local deployment
├── pyproject.toml           # PEP 621 project definition
├── .env.example             # Template for environment variables
└── _ormsgpack_shim.py       # Pure-Python fallback for blocked ormsgpack DLL
```

## Environment Variable Reference

| Variable | Default | Required | Description |
|----------|---------|----------|-------------|
| `LLM_PROVIDER` | `anthropic` | No | LLM provider (`anthropic` or `openai`) |
| `LLM_MODEL` | `claude-sonnet-4-20250514` | No | Model name |
| `LLM_TEMPERATURE` | `0.0` | No | Sampling temperature (0.0–2.0) |
| `ANTHROPIC_API_KEY` | — | Yes* | Anthropic API key (*if using Anthropic) |
| `OPENAI_API_KEY` | — | Yes* | OpenAI API key (*if using OpenAI) |
| `EMBEDDING_PROVIDER` | `openai` | No | Embedding provider (`openai`, `voyageai`, `bge`, `instructor`) |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | No | Embedding model name |
| `EMBEDDING_DIMENSIONS` | `1536` | No | Embedding vector dimensions |
| `PINECONE_API_KEY` | — | For KB | Pinecone API key |
| `PINECONE_INDEX_NAME` | `agentic-rag` | No | Pinecone index name |
| `PINECONE_NAMESPACE` | `default` | No | Pinecone namespace |
| `PINECONE_ENVIRONMENT` | `us-east-1` | No | Pinecone region |
| `TAVILY_API_KEY` | — | For web | Tavily API key |
| `TAVILY_MAX_RESULTS` | `5` | No | Max web search results (1–20) |
| `LANGSMITH_TRACING` | `false` | No | Enable LangSmith tracing |
| `LANGSMITH_API_KEY` | — | For tracing | LangSmith API key |
| `LANGSMITH_PROJECT` | `agentic-rag` | No | LangSmith project name |
| `LANGSMITH_ENDPOINT` | `https://api.smith.langchain.com` | No | LangSmith API endpoint |
| `RETRIEVAL_TOP_K` | `5` | No | Documents to retrieve (1–50) |
| `KB_GRADE_THRESHOLD` | `0.6` | No | KB evidence quality threshold (0.0–1.0) |
| `WEB_GRADE_THRESHOLD` | `0.5` | No | Web evidence quality threshold (0.0–1.0) |
| `API_TIMEOUT` | `60` | No | Request timeout in seconds |
| `MAX_QUESTION_LENGTH` | `2000` | No | Max question length in characters |

## Decision Records

| ID | Title | Phase |
|----|-------|-------|
| D01 | Decision logging convention | Pre-existing |
| D02 | Graph state typed models (Pydantic over `dict\|None`) | 1 |
| D03 | Testing framework (pytest over custom `check()`) | 1 |
| D04 | HIL excluded (atomic Q&A, no multi-step plan) | 1 |
| D05 | Embedding provider abstraction | 2 |
| D06 | Idempotent ingestion (stable chunk IDs) | 2 |
| D07 | Grounding module (citation validation + confidence) | 5 |
| D08 | API security posture (auth at deployment layer) | 6 |
| D09 | Security review findings | 9 |

Records are stored in `utils/decisions/`.

## Technology Stack

| Component | Technology |
|-----------|-----------|
| Orchestration | LangGraph (StateGraph with conditional routing) |
| LLM | Anthropic Claude (primary), OpenAI (alternative) |
| Embeddings | OpenAI, VoyageAI, BGE, Instructor XL |
| Vector Store | Pinecone |
| Web Search | Tavily |
| API | FastAPI + Uvicorn |
| UI | Streamlit |
| Observability | LangSmith |
| Configuration | pydantic-settings |
| Testing | pytest with credential markers |
| Deployment | Docker + Docker Compose |
| Package Manager | uv (PEP 621) |
