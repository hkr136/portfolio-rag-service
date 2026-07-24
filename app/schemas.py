from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    document: str
    section: str
    score: float


class RetrievedChunk(Citation):
    content: str
    retrieval_score: float
    rerank_score: float


class AskRequest(BaseModel):
    query: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)
    include_debug: bool = False


class AskResponse(BaseModel):
    status: Literal["answered", "needs_clarification", "insufficient_evidence"]
    answer: str | None
    clarification_question: str | None = None
    citations: list[Citation] = []
    tool_calls: list[str] = []
    latency_ms: float
    estimated_cost_usd: float
    retrieval: list[RetrievedChunk] | None = None


class ToolRequest(BaseModel):
    name: Literal["shipping_quote"]
    arguments: dict[str, object]


class ToolResponse(BaseModel):
    name: str
    result: dict[str, object]
