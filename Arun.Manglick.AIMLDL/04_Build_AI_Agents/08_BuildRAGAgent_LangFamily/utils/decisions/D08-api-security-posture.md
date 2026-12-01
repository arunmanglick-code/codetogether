# D08 — API Security Posture

**Date:** 2026-11-21
**Status:** Accepted
**Phase:** 6 — API & Streaming

## Context

The FastAPI backend exposes the RAG graph over HTTP. We need to decide how much security to build into the application layer versus deferring to the deployment infrastructure.

## Decision

### Built into the application

- **Error sanitization**: `api/error_handlers.py` strips API keys, file paths, and stack traces from all error responses using regex patterns. Long errors are truncated to 500 characters.
- **Input validation**: Pydantic models enforce question length (1–2000 chars), top_k range (1–50), and required fields. FastAPI returns 422 for invalid input.
- **Request timeout**: `asyncio.wait_for` enforces `api_timeout` (default 60s, configurable). Prevents slow LLM calls from holding connections indefinitely.
- **CORS**: Configurable via middleware. Set to `["*"]` for development; production deploys should restrict to specific origins.

### Deferred to deployment layer

- **Authentication & authorization**: API gateway or reverse proxy responsibility. The API does not implement auth tokens, API keys, or user sessions.
- **Rate limiting**: Handled by the load balancer or API gateway (e.g., nginx `limit_req`, AWS API Gateway throttling).
- **TLS**: Handled by the reverse proxy or cloud load balancer.
- **Network isolation**: Kubernetes network policies or VPC rules.

## Rationale

Building auth and rate limiting into the application couples it to a specific deployment model. These concerns are better handled by infrastructure that already exists in production environments. The application focuses on what only it can do: input validation, error sanitization, and timeout enforcement.

## Consequences

- Developers must configure a reverse proxy or API gateway for production deployments.
- The API is safe to expose internally but not directly to the public internet without additional infrastructure.
