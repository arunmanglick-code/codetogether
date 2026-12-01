# Agentic RAG — End-to-End Orchestration

Derived from reading every module under `agents/`, `graph/`, `rag/`, `api/`, `config/`, `ui/` and `evaluation/`.

| File | What it is |
|------|------------|
| [agentic_rag_orchestration.svg](agentic_rag_orchestration.svg) | The full poster: clients → gateway → LangGraph → services, plus the ingestion plane. Vector, opens in any browser. |
| [agentic_rag_orchestration.png](agentic_rag_orchestration.png) | Same diagram as a 1900×1400 raster, for slides and docs. |
| this file | Editable Mermaid versions, the inter-agent contract, and findings from the read-through. |

![Agentic RAG end-to-end orchestration](agentic_rag_orchestration.svg)

---

## 1. How the agents talk to each other

They don't. No node calls another node, and none sends a message to another. The only channel is the shared `AgentState` (`graph/state.py`). Each node reads the fields it needs and returns a **partial dict**, which LangGraph merges back into state. Three small pure functions in `graph/workflow.py` then read that state and pick the next edge.

That gives three properties worth keeping:

- **Every hand-off is inspectable.** `kb_grade`, `web_grade` and `route` are typed Pydantic fields, so a trace shows exactly why the graph went where it did.
- **Routing is deterministic code, not an LLM call.** The LLM only produces *signals* (a route label, a 0–1 grade). The thresholds (`0.60` KB, `0.50` web) and the branching are plain Python.
- **Degradation is built into the data.** An empty or failed step does not raise; it writes a `weak` grade, and the gate sends the request down the next-safest path.

## 2. Graph topology (editable)

```mermaid
flowchart LR
    S([START]) --> R["router<br/><i>LLM · json_schema</i><br/>writes: route"]

    R -- "route = direct" --> D["direct_response<br/><i>LLM</i><br/>conf 0.70 · no sources"]
    R -- "route = kb" --> RT["retrieve<br/><i>embed query + Pinecone top-5</i><br/>writes: retrieved_docs"]
    R -. "unexpected value<br/>(unreachable)" .-> FB

    RT --> KG["kb_grader<br/><i>LLM · json_schema</i><br/>writes: kb_grade"]
    KG --> G1{"KB gate<br/>decision = good<br/>AND score ≥ 0.60"}
    G1 -- good --> KA["kb_answer<br/><i>LLM · cites [chunk_id]</i>"]
    G1 -- weak --> WS["web_search<br/><i>Tavily · advanced · 5</i><br/>writes: web_results"]

    WS --> WG["web_grader<br/><i>LLM · json_schema</i><br/>writes: web_grade"]
    WG --> G2{"web gate<br/>decision = good<br/>AND score ≥ 0.50"}
    G2 -- good --> WA["web_answer<br/><i>LLM · cites [url]</i>"]
    G2 -- weak --> FB["fallback<br/><i>deterministic · 0 LLM calls</i><br/>conf 0.00"]

    KA <-. "validate_citations<br/>calculate_confidence" .-> GR[["grounding.py"]]
    WA <-. "validate_citations<br/>calculate_confidence" .-> GR

    D --> E([END])
    KA --> E
    WA --> E
    FB --> E

    classDef llm fill:#1a2040,stroke:#818cf8,color:#e6edf7
    classDef ret fill:#0d2a2e,stroke:#2dd4bf,color:#e6edf7
    classDef web fill:#2b2410,stroke:#fbbf24,color:#e6edf7
    classDef gen fill:#0f2a22,stroke:#34d399,color:#e6edf7
    classDef dir fill:#0e2433,stroke:#38bdf8,color:#e6edf7
    classDef bad fill:#2d1517,stroke:#f87171,color:#e6edf7
    classDef gate fill:#241a3a,stroke:#c084fc,color:#e6edf7
    class R,KG,WG llm
    class RT ret
    class WS web
    class KA,WA gen
    class D dir
    class FB bad
    class G1,G2 gate
```

## 3. One request, in time order (worst case: KB misses, web succeeds)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (UI / HTTP)
    participant A as FastAPI gateway
    participant G as LangGraph
    participant L as LLM (Claude)
    participant E as Embedding model
    participant P as Pinecone
    participant T as Tavily
    participant S as AgentState

    C->>A: POST /api/ask/stream {question}
    A->>A: validate (≤2000 chars), build_graph(), 60 s budget
    A->>G: graph.stream({question}) in worker thread
    G->>S: question
    G->>L: router — classify (json_schema)
    L-->>S: route = "kb"
    A-->>C: SSE node_complete(router)
    G->>E: embed_query(question)
    G->>P: query(vector, top_k=5)
    P-->>S: retrieved_docs[5]
    A-->>C: SSE node_complete(retrieve)
    G->>L: kb_grader — relevance of evidence
    L-->>S: kb_grade {score 0.41, weak}
    Note over G,S: KB gate reads kb_grade → weak → escalate
    G->>T: search(question, advanced, 5)
    T-->>S: web_results[5]
    G->>L: web_grader — relevance, trust, recency
    L-->>S: web_grade {score 0.78, good}
    Note over G,S: web gate reads web_grade → good
    G->>L: web_answer — answer using ONLY results, cite [url]
    L-->>G: text
    G->>G: validate_citations + calculate_confidence
    G->>S: answer{sources, confidence, source_type="web"}
    A-->>C: SSE node_complete(web_answer)
    A-->>C: SSE answer {AnswerResponse}
```

## 4. Inter-agent contract

| Node | Reads | Writes | External call | LLM calls | When it fails |
|------|-------|--------|---------------|-----------|---------------|
| `router` | `question` | `route` | Claude, `json_schema` output | 1 | any exception ⇒ `route = "kb"` |
| `retrieve` | `question` | `retrieved_docs`, and `kb_grade = weak` if empty | embedding model + Pinecone `query(top_k=5)` | 0 | `ImportError` / any exception ⇒ empty docs ⇒ `weak` |
| `kb_grader` | `question`, `retrieved_docs` | `kb_grade` | Claude, `json_schema` output | 1 (0 if no docs) | exception ⇒ `weak`, reason carries the error |
| `web_search` | `question` | `web_results`, and `web_grade = weak` if empty or failed; `errors[]` on failure | Tavily | 0 | exception ⇒ empty results + `ErrorRecord` |
| `web_grader` | `question`, `web_results` | `web_grade` | Claude, `json_schema` output | 1 (0 if no results) | exception ⇒ `weak` |
| `kb_answer` | `question`, `retrieved_docs`, `kb_grade` | `answer`, `source_type="kb"` | Claude, free text | 1 | exception ⇒ low-confidence (0.1) answer carrying the error |
| `web_answer` | `question`, `web_results`, `web_grade` | `answer`, `source_type="web"` | Claude, free text | 1 | same as `kb_answer` |
| `direct_response` | `question` | `answer`, `source_type="direct"` | Claude, free text | 1 | exception ⇒ echo-style stub answer |
| `fallback` | `question`, `kb_grade`, `web_grade` | `answer`, `source_type="fallback"` | none | **0** | cannot fail; it is a string template |

### Routing rules (`graph/workflow.py`)

| Edge function | Condition | Goes to |
|---------------|-----------|---------|
| `_route_after_router` | `route == "direct"` | `direct_response` |
| | `route == "kb"` | `retrieve` |
| | anything else | `fallback` |
| `_route_after_kb_grade` | `kb_grade.decision == "good"` | `kb_answer` |
| | otherwise (weak, `None`, empty) | `web_search` |
| `_route_after_web_grade` | `web_grade.decision == "good"` | `web_answer` |
| | otherwise | `fallback` |

The grader prompts ask the LLM for `decision`, but the code only **downgrades**: a score below the threshold forces `weak`, while an LLM-issued `weak` with a high score stays `weak`. The threshold can tighten the gate but never loosen it.

### Confidence (`agents/grounding.py`)

`confidence = 0.4 × grade.score + 0.3 × citation_ratio + 0.3 × min(valid_citations / 3, 1)`

`citation_ratio` is valid `[refs]` over all `[refs]` in the answer. A reference counts as valid only if it matches a `chunk_id` (KB) or `url` (web) from the evidence the model was shown; orphans are dropped and listed in `limitations`.

## 5. Path cost ledger

| Path | Nodes | LLM calls | Other calls |
|------|-------|-----------|-------------|
| Direct | router → direct_response | 2 | none |
| KB hit | router → retrieve → kb_grader → kb_answer | 3 | 1 embedding, 1 vector query |
| Web rescue | router → retrieve → kb_grader → web_search → web_grader → web_answer | 4 | 1 embedding, 1 vector query, 1 web search |
| Fallback | … → web_grader → fallback | 3 | 1 embedding, 1 vector query, 1 web search |
| Fallback, no web results | router → retrieve → kb_grader → web_search → web_grader → fallback | 2 | same as above; `web_grader` skips its LLM call when `web_results` is empty |

## 6. Ingestion plane (write path)

`python -m rag.ingestion <dir>` → `load_directory` → `recursive_split` (1000/200) → `batch_by_tokens` (8000) → `embed_documents` (retry on 429) → `validate_dimensions` on the first batch → `upsert_chunks` (100 per call).

`chunk_id = md5(source::text::index)` makes re-ingestion idempotent: the same chunk overwrites itself instead of duplicating. The same id is what the generators cite and `validate_citations` checks, so one identifier ties storage, retrieval and grounding together.

## 7. Findings from the read-through

Things the code does that the diagram makes visible, and a few that are worth a decision.

1. **`top_k` is accepted but ignored.** `QuestionRequest` validates `top_k` (1–50) and the Streamlit sidebar sends it, but `app.py` invokes the graph with only `{"question": ...}`. Retrieval always uses `settings.retrieval_top_k`.
2. **`check_unsupported_claims()` is dead code at runtime.** It exists in `grounding.py` and is covered by tests, but neither generator calls it, so sentences with no citation are not flagged.
3. **`fallback_prompt.py` is unused.** `fallback_response` builds its text from a Python template, so no LLM is involved. This is the safer choice for a fail-safe path, but the prompt file is orphaned.
4. **`AgentState.messages` is never written.** The `add_messages` reducer is declared, but no node returns `messages`, and the graph has no checkpointer, so there is no conversation memory across requests.
5. **The router's `fallback` branch cannot fire.** `_route_after_router` appends an `ErrorRecord` to a local copy of `errors` and returns; a routing function cannot update state, so the record is discarded. In practice `route` is `Literal["direct", "kb"]`, so the branch is unreachable.
6. **`build_graph()` runs on every request**, including `/api/ready`. Cheap here, but worth caching if the graph grows.
7. **Retrieval is single-stage dense ANN.** There is no query rewrite, hybrid (BM25) search or reranker, and the Pinecone `score` is not used for gating; only the LLM grader decides. Those are the usual levers if KB-hit quality needs to improve.
