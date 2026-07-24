import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.observability import logger, metrics
from app.schemas import AskRequest, AskResponse, ToolRequest, ToolResponse
from app.service import RagService
from app.tools import SHIPPING_QUOTE_TOOL, execute_tool

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.rag = RagService(PROJECT_ROOT / "knowledge_base")
    yield


app = FastAPI(
    title="Portfolio RAG Service",
    version="0.1.0",
    description="Auditable demo: retrieval, reranking, tool calling, MCP and offline evaluation.",
    lifespan=lifespan,
)


@app.middleware("http")
async def observe_request(request: Request, call_next):
    started = time.perf_counter()
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    try:
        response = await call_next(request)
    except Exception:
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        metrics.observe(request.url.path, 500, latency_ms)
        logger.exception(
            "request_failed",
            extra={
                "request_id": request_id,
                "path": request.url.path,
                "latency_ms": latency_ms,
            },
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "request_id": request_id},
        )
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    metrics.observe(request.url.path, response.status_code, latency_ms)
    logger.info(
        "request_completed",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "status_code": response.status_code,
            "latency_ms": latency_ms,
            "cost_usd": 0.0,
        },
    )
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
async def get_metrics() -> dict[str, object]:
    return metrics.snapshot()


@app.get("/tools")
async def list_tools() -> dict[str, object]:
    return {"tools": [SHIPPING_QUOTE_TOOL.__dict__]}


@app.post("/tools/execute", response_model=ToolResponse)
async def call_tool(payload: ToolRequest) -> ToolResponse:
    try:
        result = execute_tool(payload.name, payload.arguments)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ToolResponse(name=payload.name, result=result)


@app.post("/ask", response_model=AskResponse)
async def ask(payload: AskRequest, request: Request) -> AskResponse:
    return request.app.state.rag.ask(payload.query, payload.top_k, payload.include_debug)
