import re
import time
from pathlib import Path

from app.knowledge import Reranker, Retriever, load_markdown_chunks
from app.schemas import AskResponse, Citation, RetrievedChunk
from app.tools import execute_tool


class RagService:
    def __init__(self, knowledge_dir: Path) -> None:
        self.retriever = Retriever(load_markdown_chunks(knowledge_dir))
        self.reranker = Reranker()

    @staticmethod
    def _clarification(query: str) -> str | None:
        lower = query.lower()
        if ("shipping cost" in lower or "how much" in lower) and not re.search(r"\d", lower):
            return "Please provide a shipping method and order total so I can estimate the price."
        if ("how long" in lower or "delivery time" in lower) and not any(
            place in lower for place in ("moscow", "region", "city")
        ):
            return (
                "Please provide a city or region and a shipping method so I can estimate the time."
            )
        if "not pay" in lower:
            return (
                "Please clarify: do you mean payment on delivery or an order "
                "that has already been placed?"
            )
        return None

    @staticmethod
    def _requires_product_catalog(query: str) -> bool:
        """Avoid treating generic policy mentions as evidence for product-specific facts."""
        lower = query.lower()
        return (
            ("foot" in lower and "size" in lower)
            or ("what size" in lower and "boot" in lower)
            or "loyalty" in lower
        )

    @staticmethod
    def _clarification_section(query: str) -> str | None:
        lower = query.lower()
        if ("shipping" in lower or "delivery" in lower) and (
            "how much" in lower or "how long" in lower
        ):
            return "How to estimate delivery time and price"
        if "not pay" in lower:
            return "Payment on delivery"
        return None

    @staticmethod
    def _shipping_args(query: str) -> dict[str, object] | None:
        lower = query.lower()
        amount = re.search(r"(?:for|total|order)?\s*(\d[\d\s,]*)\s*(?:rub|₽)", lower)
        if not amount:
            return None
        if "pickup" in lower:
            method = "pickup_point"
        elif "courier" in lower:
            method = "courier"
        else:
            return None
        order_total = float(amount.group(1).replace(" ", "").replace(",", ""))
        return {"method": method, "order_total_rub": order_total}

    def ask(self, query: str, top_k: int = 3, include_debug: bool = False) -> AskResponse:
        started = time.perf_counter()
        clarification = self._clarification(query)
        clarification_section = self._clarification_section(query)
        requires_product_catalog = self._requires_product_catalog(query)
        candidates = self.retriever.retrieve(query)
        ranked = self.reranker.rerank(query, candidates, top_k)
        if clarification and clarification_section:
            clarification_chunk = next(
                (
                    chunk
                    for chunk in self.retriever.chunks
                    if chunk.section == clarification_section
                ),
                None,
            )
            if clarification_chunk and all(
                chunk.section != clarification_section for chunk, _, _ in ranked
            ):
                ranked = [(clarification_chunk, 0.0, 1.0), *ranked[:-1]]
        best_score = ranked[0][2] if ranked else 0.0
        citations = [
            Citation(document=chunk.document, section=chunk.section, score=round(score, 3))
            for chunk, _, score in ranked
            if score > 0
        ]
        debug = (
            [
                RetrievedChunk(
                    document=c.document,
                    section=c.section,
                    content=c.content,
                    score=round(rerank_score, 3),
                    retrieval_score=round(retrieval_score, 3),
                    rerank_score=round(rerank_score, 3),
                )
                for c, retrieval_score, rerank_score in ranked
            ]
            if include_debug
            else None
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 2)

        if clarification:
            return AskResponse(
                status="needs_clarification",
                answer=None,
                clarification_question=clarification,
                citations=citations,
                latency_ms=latency_ms,
                estimated_cost_usd=0.0,
                retrieval=debug,
            )
        if requires_product_catalog or best_score < 1.0:
            return AskResponse(
                status="insufficient_evidence",
                answer=(
                    "The available demo knowledge base does not contain evidence for this answer."
                ),
                citations=[],
                latency_ms=latency_ms,
                estimated_cost_usd=0.0,
                retrieval=debug,
            )

        tool_calls: list[str] = []
        quote_args = self._shipping_args(query)
        if quote_args:
            quote = execute_tool("shipping_quote", quote_args)
            tool_calls.append("shipping_quote")
            method_label = (
                "to a pickup point" if quote["method"] == "pickup_point" else "by courier"
            )
            answer = (
                f"Under the demo tariff, shipping {method_label} for an order of "
                f"{int(quote['order_total_rub']):,} RUB costs {quote['shipping_price_rub']} RUB."
            ).replace(",", " ")
        else:
            # The extractive fallback never represents text as an LLM-generated response.
            answer = ranked[0][0].content.replace("\n", " ").strip()
        return AskResponse(
            status="answered",
            answer=answer,
            citations=citations,
            tool_calls=tool_calls,
            latency_ms=latency_ms,
            estimated_cost_usd=0.0,
            retrieval=debug,
        )
