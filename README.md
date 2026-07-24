# Portfolio RAG Service

An auditable portfolio project for AI Automation / LLM Engineer roles: a Python/FastAPI API service with retrieval → reranking → source-grounded answers, deterministic tool calling, a standalone MCP server, Docker, CI, JSON logs, and an offline evaluation set.

This is not a production system and does not claim production traffic. The knowledge base and tariffs in `knowledge_base/` are fictional. The service intentionally runs without an LLM key and never presents its extractive fallback as LLM-generated text.

## What it demonstrates

```text
POST /ask
  → sparse BM25-style retrieval (top 6)
  → transparent lexical reranking (top 3)
  → guardrail: answer / clarification / insufficient evidence
  → tool-calling rule for an exact delivery quote
  → answer with source sections plus latency and cost

MCP client ──stdio──> app/mcp_server.py ──> the same shipping_quote tool
```

| Component | Implementation |
| --- | --- |
| Retrieval | Dependency-free BM25-style sparse scorer over Markdown chunks |
| Reranking | Lexical overlap with a separate debug score |
| Response | Extractive response from the top source; delivery price from a tool result |
| Tool calling | `shipping_quote`, exposed via `/tools/execute` and MCP stdio |
| Observability | JSON logs with request ID / latency / status; `/metrics` for p95, error rate, and estimated cost |
| Verification | 18-case offline eval, pytest, and GitHub Actions |

## Quick start

Python 3.11+ is required.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

API documentation is available at `http://localhost:8000/docs`.

```bash
curl -s http://localhost:8000/ask \
  -H 'content-type: application/json' \
  -d '{"query":"How much is pickup-point delivery for an order of 3,000 RUB?"}'
```

Expected response excerpt:

```json
{
  "status": "answered",
  "answer": "Under the demo tariff, shipping to a pickup point for an order of 3 000 RUB costs 350 RUB.",
  "tool_calls": ["shipping_quote"],
  "estimated_cost_usd": 0.0
}
```

### Docker: local production-like deployment

```bash
docker compose up --build -d
curl http://localhost:8000/healthz
docker compose logs -f rag-api
```

The container uses a non-root user, healthcheck, read-only root filesystem, and `no-new-privileges`. A real cloud deployment still needs separate secrets, a TLS/reverse proxy, and durable telemetry storage; this project does not pretend to provide them.

## Tool calling and MCP

HTTP tool:

```bash
curl -s http://localhost:8000/tools/execute \
  -H 'content-type: application/json' \
  -d '{"name":"shipping_quote","arguments":{"method":"courier","order_total_rub":6000}}'
```

MCP stdio server for a compatible client:

```bash
pip install -e ".[mcp]"
python -m app.mcp_server
```

Both paths use the same `shipping_quote` implementation, so tariff logic cannot silently diverge.

## Quality checks

```bash
ruff check .
pytest -q
python evals/run_evals.py
```

The eval set has 18 English-language requests in three classes: source-supported answers, required clarifications, and evidence-based refusals. It checks both the response status and the expected source section. The script writes a reproducible report to `artifacts/eval-report.json`, which CI uploads as an artifact.

## Metrics and limitations

`GET /metrics` returns request count, 5xx error rate, p95 latency, and total `estimated_cost_usd`. In offline mode, cost is always `0` because no external model is called. Metrics are process-local and reset on restart; this is explicitly not a replacement for Prometheus/OTel and durable storage.

Other deliberate limitations:

- the reranker is lexical, not a cross-encoder; a real corpus needs an embeddings/cross-encoder benchmark;
- there is no authentication, rate limiting, PII redaction, tenant isolation, or asynchronous queue;
- the tool policy is rule-based, not model-driven function calling;
- there are no invented load figures, SLA claims, provider cost claims, or assertions of production use.

## Path toward AdQuantum-level requirements

Honest next increments: replace retrieval with embeddings and a vector store; add a cross-encoder and comparative evals; connect provider-agnostic LLM function calling with limits and timeouts; export telemetry through OpenTelemetry and Prometheus; and add authentication, RBAC, rate limits, tracing, redaction, and CI regression gates. Any resume claim should link to a PR, test, eval report, or deployed environment—not unsupported figures.
