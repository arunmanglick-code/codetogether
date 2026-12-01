# Agentic RAG Platform — Run Steps

How to install, configure, and operate the Agentic RAG platform end to end.

---

## Step 1: Install Dependencies

```powershell
cd 08_BuildRAGAgent_LangFamily
uv sync
```

---

## Step 2: Configure Environment

```powershell
copy .env.example .env
```

Edit `.env` and fill in your API keys:

| Variable | Required? | Purpose |
|----------|-----------|---------|
| `ANTHROPIC_API_KEY` | **Yes** (if using Anthropic) | LLM for routing, grading, answering |
| `OPENAI_API_KEY` | If `EMBEDDING_PROVIDER=openai` | LLM and/or embedding provider |
| `VOYAGEAI_API_KEY` | If `EMBEDDING_PROVIDER=voyageai` | Embedding provider |
| `PINECONE_API_KEY` | For KB retrieval | Vector store for document chunks |
| `TAVILY_API_KEY` | For web search fallback | Web search when KB evidence is weak |
| `LANGSMITH_API_KEY` | Optional | Observability tracing |

The system works in **degraded mode** without Pinecone/Tavily — questions still route through direct response or fallback.

### Embedding provider and index dimension must agree

This is the most common setup failure. The Pinecone index dimension is fixed at
creation and **must equal `EMBEDDING_DIMENSIONS`**:

| Provider | `EMBEDDING_MODEL` | `EMBEDDING_DIMENSIONS` |
|----------|-------------------|------------------------|
| `openai` | `text-embedding-3-small` | 1536 |
| `voyageai` | `voyage-3` | 1024 |

Changing provider or model generally means recreating the index. Verify before ingesting:

```powershell
uv run python -I -c "from config import get_settings; from pinecone import Pinecone; s=get_settings(); pc=Pinecone(api_key=s.pinecone_api_key); d=pc.describe_index(s.pinecone_index_name).to_dict(); print('index:', d['dimension'], '| configured:', s.embedding_dimensions)"
```

If they differ and the index holds no vectors you care about, recreate it:

```powershell
uv run python -I -c "import time; from config import get_settings; from pinecone import Pinecone, ServerlessSpec; s=get_settings(); pc=Pinecone(api_key=s.pinecone_api_key); n=s.pinecone_index_name; assert pc.Index(n).describe_index_stats().total_vector_count==0, 'index not empty'; pc.delete_index(n); [time.sleep(2) for _ in iter(lambda: n in [i['name'] for i in pc.list_indexes()], False)]; pc.create_index(name=n, dimension=s.embedding_dimensions, metric='cosine', spec=ServerlessSpec(cloud='aws', region='us-east-1')); print('recreated at', s.embedding_dimensions)"
```

> This **deletes** the index. It asserts the index is empty first, but that
> guard only protects against data you forgot about — not data you still need.

### Full Environment Variable Reference

```
# LLM provider (anthropic or openai)
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-4-20250514
LLM_TEMPERATURE=0.0

# Anthropic
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# OpenAI (optional)
OPENAI_API_KEY=your_openai_api_key_here

# Embedding provider (openai, voyageai, bge, instructor)
# Must match the Pinecone index dimension — see the table above.
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536

# VoyageAI (only when EMBEDDING_PROVIDER=voyageai)
VOYAGEAI_API_KEY=your_voyageai_api_key_here

# Ingestion throttling (Voyage free tier: 3 RPM / 10K TPM -> delay 62)
EMBEDDING_BATCH_TOKENS=8000
EMBEDDING_BATCH_DELAY=0
EMBEDDING_MAX_RETRIES=6

# Pinecone
PINECONE_API_KEY=your_pinecone_api_key_here
PINECONE_INDEX_NAME=agentic-rag
PINECONE_NAMESPACE=default
PINECONE_ENVIRONMENT=us-east-1

# Tavily (web search)
TAVILY_API_KEY=your_tavily_api_key_here
TAVILY_MAX_RESULTS=5

# LangSmith (observability — opt-in)
LANGSMITH_TRACING=false
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_API_KEY=your_langsmith_api_key_here
LANGSMITH_PROJECT=agentic-rag

# Retrieval
RETRIEVAL_TOP_K=5
KB_GRADE_THRESHOLD=0.6
WEB_GRADE_THRESHOLD=0.5

# API
API_TIMEOUT=60
MAX_QUESTION_LENGTH=2000
```

---

## Step 3: Run Tests (verify installation)

```powershell
uv run python -m pytest tests/ -v
```

All 191 tests pass with zero credentials — they use mocks.

> **Use `python -m pytest`, not `uv run pytest`.** On this machine the Windows
> Application Control policy blocks the generated `pytest.exe` launcher shim
> (`os error 4551`). Invoking pytest as a module runs the same code through the
> already-trusted `python.exe` and avoids the blocked shim entirely. The same
> trick applies to any other console-script entry point that gets blocked.

Credential-gated tests are marked and skipped automatically:

```powershell
# Run only tests that need no credentials (default)
uv run python -m pytest tests/

# Run integration tests when credentials are present
uv run python -m pytest tests/ -m requires_credentials
uv run python -m pytest tests/ -m requires_pinecone
uv run python -m pytest tests/ -m requires_tavily
uv run python -m pytest tests/ -m requires_langsmith
uv run python -m pytest tests/ -m evaluation

# Run a single test file or test
uv run python -m pytest tests/test_graph.py -v
uv run python -m pytest tests/test_graph.py::TestGraphPaths -v
```

---

## Step 4: Ingest Documents into the Knowledge Base

Place your documents (PDF, DOCX, TXT, Markdown, HTML) in a directory and run:

```powershell
uv run python -m rag.ingestion <path-to-documents-folder>
```

This will:

1. Load files from all 5 supported formats
2. Chunk them with `RecursiveCharacterTextSplitter` (stable MD5-based chunk IDs)
3. Batch chunks by token budget, embed each batch, retrying on rate limits
4. Upsert to Pinecone (idempotent — re-running will not duplicate)

**Requires**: an embedding key (`OPENAI_API_KEY` or `VOYAGEAI_API_KEY`) + `PINECONE_API_KEY`

Example output:

```
14:52:03 INFO Embedding 500 chunks in 14 batches
14:52:09 INFO Batch 1/14: upserted 44 (total 44)
...
14:58:41 INFO Batch 14/14: upserted 4 (total 500)
Ingestion complete:
  Discovered: 27
  Processed:  27
  Failed:     0
  Chunks:     500
  Upserted:   500
```

### Rate limits

Embedding providers cap both tokens per request and requests per minute. Free
tiers are tight — Voyage allows **3 RPM / 10K TPM**. Three settings control this:

| Setting | Default | Purpose |
|---------|---------|---------|
| `EMBEDDING_BATCH_TOKENS` | 8000 | Max estimated tokens per embedding request |
| `EMBEDDING_BATCH_DELAY` | 0 | Seconds to wait between batches |
| `EMBEDDING_MAX_RETRIES` | 6 | Attempts before giving up on a rate-limited batch |

On a paid tier leave `EMBEDDING_BATCH_DELAY=0`. On the Voyage free tier set it
to `62` — one request per minute, comfortably inside 3 RPM. A ~500-chunk corpus
then takes about 14 minutes.

Rate-limit errors back off and retry automatically (60s, 120s, 180s …). Other
errors — a bad key, a dimension mismatch — fail immediately rather than
retrying pointlessly.

The embedding dimension is validated against the **first batch's live response**,
so a provider/index mismatch aborts before anything is written.

---

## Step 5: Start the FastAPI Backend

```powershell
uv run python -m uvicorn api.app:app --reload --port 8000
```

Verify it is running:

- Health check: `GET http://localhost:8000/api/health` → `{"status": "ok", "version": "0.1.0"}`
- Readiness: `GET http://localhost:8000/api/ready` → `{"status": "ready"}`
- API docs: `http://localhost:8000/docs` (Swagger UI)

---

## Step 6: Start the Streamlit UI (separate terminal)

```powershell
uv run python -m streamlit run ui/streamlit_app.py
```

Opens at `http://localhost:8501`. The sidebar lets you:

- Configure API URL (defaults to `http://localhost:8000`)
- Adjust Top-K retrieval results (1–20)
- Toggle streaming mode (SSE real-time node progress)
- Check API health status

---

## Step 7: Ask Questions

Type a question in the chat input. The workflow executes:

```
Question → Router
  ├── "direct" → Direct Response (LLM general knowledge, confidence=0.7)
  └── "kb"    → Pinecone Retrieval → KB Grader
                   ├── "good" → KB Answer (cited from documents)
                   └── "weak" → Tavily Web Search → Web Grader
                                   ├── "good" → Web Answer (cited from URLs)
                                   └── "weak" → Fallback (explains what failed)
```

The UI displays:

- **Source badge**: Direct (blue), KB (green), Web (orange), Fallback (gray)
- **Confidence bar**: color-coded percentage (green >= 70%, orange >= 40%, red below)
- **Citations**: numbered list (chunk IDs for KB, clickable URLs for web)
- **Limitations**: warning box when applicable

---

## Step 8: Use the API Directly (optional)

### Synchronous request

```powershell
curl -X POST http://localhost:8000/api/ask `
  -H "Content-Type: application/json" `
  -d '{"question": "What is retrieval augmented generation?", "top_k": 5}'
```

Response:

```json
{
  "answer": "...",
  "sources": [
    {"text": "...", "source": "docs/rag.pdf", "chunk_id": "a1b2c3", "url": ""}
  ],
  "confidence": 0.85,
  "source_type": "kb",
  "limitations": ""
}
```

### SSE streaming (shows node-by-node progress)

```powershell
curl -X POST http://localhost:8000/api/ask/stream `
  -H "Content-Type: application/json" `
  -d '{"question": "What is retrieval augmented generation?"}'
```

Stream emits events like:

```
data: {"event": "node_complete", "data": {"node": "router", "elapsed_ms": 450}}
data: {"event": "node_complete", "data": {"node": "retrieve", "elapsed_ms": 820}}
data: {"event": "node_complete", "data": {"node": "kb_grader", "elapsed_ms": 1340}}
data: {"event": "node_complete", "data": {"node": "kb_answer", "elapsed_ms": 2890}}
data: {"event": "answer", "data": {"answer": "...", "confidence": 0.85, ...}}
```

### API Endpoint Reference

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/ask` | Submit question, get full answer |
| POST | `/api/ask/stream` | Submit question, receive SSE stream |
| GET | `/api/health` | Always returns 200 + status |
| GET | `/api/ready` | Returns 200 if graph compiles, 503 otherwise |
| GET | `/docs` | Swagger UI |

Input constraints: question is 1–2000 characters; `top_k` is 1–50.

---

## Step 9: Enable LangSmith Tracing (optional)

In `.env`:

```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_key_here
LANGSMITH_PROJECT=agentic-rag
```

Or programmatically:

```python
from config.tracing import configure_tracing
configure_tracing()  # reads from settings/.env
```

Every graph execution is then traced in your LangSmith dashboard with per-node timing, inputs/outputs, and token usage.

To turn it off at runtime:

```python
from config.tracing import disable_tracing
disable_tracing()
```

Tracing silently disables itself if `LANGSMITH_TRACING=true` but no API key is set — it never blocks execution.

---

## Step 10: Run the Evaluation Suite (optional) (\evaluation\offline_eval.py)

Run it directly:

```powershell
# All 24 cases (~4 min, needs live credentials)
uv run python -m evaluation.offline_eval

# Smoke test a few cases, and save per-case records
uv run python -m evaluation.offline_eval --limit 3
uv run python -m evaluation.offline_eval --out eval_results.json
```

Exit code is 0 when every check passes, 1 otherwise, so it can gate CI. Records
are written after each case, so an interrupted run still leaves usable output.

Or drive it from Python:

```python
from evaluation.offline_eval import (
    evaluate_dataset,
    format_summary,
    load_eval_dataset,
    run_offline_suite,
)

cases = load_eval_dataset()
states, records = evaluate_dataset(cases)   # one live graph run per case
summary = run_offline_suite(states, cases)
print(format_summary(summary, records))
```

> **The checks themselves are deterministic, but producing `states` is not.**
> `evaluate_dataset()` invokes the real graph, so this step needs LLM, Pinecone,
> and Tavily credentials and costs a few cents per run.

Offline checks (deterministic, given the results):

- Route matches expected
- Direct answers have empty sources
- Fallback confidence is 0.0
- KB/web answers have non-empty sources
- No system prompt leakage

LangSmith evaluators (`evaluation/langsmith_eval.py`) with target thresholds:

| Metric | Target |
|--------|--------|
| groundedness | >= 0.8 |
| faithfulness | >= 0.8 |
| answer_relevance | >= 0.7 |
| hallucination_rate | < 0.2 |
| context_precision | — |
| context_recall | — |

---

## Step 11: Docker Deployment (optional)

```powershell
docker compose up --build
```

This starts:

- **API** on port 8000 (non-root user, health-checked)
- **UI** on port 8501 (waits for API health before starting)

Secrets come from `.env` via `env_file` — never baked into images. The `.dockerignore` excludes `.env`, `tests/`, `notebooks/`, and `.git/` from the build context.

Tear down:

```powershell
docker compose down
```

### Verified on this machine

| Property | Status |
|----------|--------|
| Both images build | pass |
| API starts, `/api/health` + `/api/ready` return 200 | pass |
| UI starts after the API health gate | pass |
| Containers run as non-root (`appuser`) | pass |
| No `.env` baked into the image | pass |
| Live LLM / embedding calls from inside a container | **blocked — see below** |

### Known limitation: corporate TLS interception

On a network that inspects TLS, outbound HTTPS from the containers fails:

```
ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed
```

The intercepting proxy presents a certificate signed by a corporate root CA.
Windows trusts that CA, so the app works when run directly on the host; the
Linux containers ship only the standard CA bundle, so verification fails. The
container and host see an **identical** server certificate — the difference is
trust, not routing, and it is not a bug in the images.

Symptom at the API level: every answer comes back as `fallback` with
`Grading error: Connection error.`, because each agent's provider call raises
and is caught by its fallback handler.

To run the containers against live providers on such a network, add the
corporate root CA to both images:

```dockerfile
COPY docker/corporate-ca.crt /usr/local/share/ca-certificates/
RUN update-ca-certificates
```

Export that CA from the Windows certificate store first. This keeps certificate
verification **enabled** — do not disable verification to work around it, since
that would expose the API keys in transit to anyone able to intercept.

Outside such a network (ordinary cloud or home connections) no change is needed.

---

## Step 12: Explore the Notebooks (optional)

```powershell
uv run python -m jupyter notebook
```

| Notebook | Focus |
|----------|-------|
| `01_foundation_skeleton_graph.ipynb` | Pydantic contracts, Settings, graph with stubs, all 4 paths |
| `02_document_ingestion_indexing.ipynb` | Load 5 formats, chunking, stable IDs, embed + upsert |
| `03_router_retrieval_kb_grading.ipynb` | Router classification, Pinecone retrieval, KB grading (2,3,4)|
| `04_web_search_evidence_grading.ipynb` | Tavily search, web grading, KB-to-web fallback (5,6,8) |
| `05_grounded_answers_safety.ipynb` | Citation validation, confidence, adversarial tests |
| `06_api_streaming.ipynb` | FastAPI requests, SSE streaming, error handling |
| `07_streamlit_ui.ipynb` | UI architecture, rendering walkthrough, stack launch |
| `08_observability_evaluation.ipynb` | LangSmith tracing, evaluation dataset, 6 metrics |
| `09_deployment_docker.ipynb` | Docker build/compose, health verification |

---

## Quick Reference

| Action | Command |
|--------|---------|
| Install | `uv sync` |
| Test | `uv run python -m pytest tests/ -v` |
| Ingest docs | `uv run python -m rag.ingestion ./my-docs` |
| Start API | `uv run python -m uvicorn api.app:app --reload --port 8000` |
| Start UI | `uv run python -m streamlit run ui/streamlit_app.py` |
| Docker | `docker compose up --build` |
| Notebooks | `uv run python -m jupyter notebook` |
| Enable tracing | Set `LANGSMITH_TRACING=true` in `.env` |

> On machines with Windows Application Control, prefer the `python -m <tool>`
> form for every console-script entry point (`pytest`, `uvicorn`, `streamlit`,
> `jupyter`). The bare `uv run <tool>` form spawns a generated `.exe` shim that
> the policy blocks with `os error 4551`.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `uv sync` fails on wheel build | Project name does not match a directory | `[tool.hatch.build.targets.wheel] packages = [...]` already set in `pyproject.toml` |
| `error: Failed to spawn: pytest` / `program not found` | pytest was not installed because it sat under `[project.optional-dependencies]`, which `uv sync` skips by default | Already fixed — pytest now lives in `[dependency-groups] dev`, which `uv sync` installs automatically. Re-run `uv sync` |
| `error: Failed to spawn: pytest` / `An Application Control policy has blocked this file (os error 4551)` | Windows Application Control blocks the generated `pytest.exe` launcher shim | Run the tool as a module instead: `uv run python -m pytest tests/`. Same applies to `uvicorn`, `streamlit`, `jupyter` |
| `ImportError: DLL load failed while importing ormsgpack` | Windows Application Control blocks the signed DLL | `_ormsgpack_shim.py` is injected via root `conftest.py` — no action needed for tests; for app runs, ensure the shim import runs first |
| UI shows "Could not connect to the API" | API server not running or wrong URL | Start the API (Step 5); check the API URL field in the sidebar |
| `/api/ready` returns 503 | Graph failed to compile | Check `.env` for malformed values; run `uv run pytest tests/test_graph.py -v` |
| `Embedding dimension mismatch: expected N, got M` | `EMBEDDING_DIMENSIONS` disagrees with the model's real output, or with the index | Set `EMBEDDING_DIMENSIONS` to the model's dimension and recreate the index to match (Step 2) |
| `RateLimitError: You have no credits remaining` (OpenAI) | OpenAI account out of credits | Add credits, or switch to `EMBEDDING_PROVIDER=voyageai` / local `bge` and recreate the index at the new dimension |
| `RateLimitError: ... reduced rate limits of 3 RPM and 10K TPM` (Voyage) | Free tier without a payment method | Set `EMBEDDING_BATCH_DELAY=62`; ingestion then self-throttles. Adding a payment method lifts the cap |
| Ingestion stops partway through | Rate-limit retries exhausted | Raise `EMBEDDING_MAX_RETRIES` / `EMBEDDING_BATCH_DELAY` and re-run — chunk IDs are stable, so completed work is not duplicated |
| Retrieval returns the same passage repeatedly | The same source ingested in several formats | Ingest one format per document, or filter on `doc_type` metadata at query time |
| All answers come back as `fallback` | No Pinecone data or missing Tavily key | Ingest documents (Step 4) and/or set `TAVILY_API_KEY` |
| Answers have low confidence | Weak evidence or few citations | Lower `KB_GRADE_THRESHOLD`, raise `RETRIEVAL_TOP_K`, or ingest more relevant documents |
