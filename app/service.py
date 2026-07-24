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
        if "сколько стоит достав" in lower and not re.search(r"\d", lower):
            return "Уточните способ доставки и сумму заказа, чтобы рассчитать стоимость."
        if ("сколько времени" in lower or "срок достав" in lower) and not any(
            place in lower for place in ("москв", "регион", "город")
        ):
            return "Уточните город или регион и способ доставки, чтобы рассчитать срок."
        if "могу не заплат" in lower:
            return "Уточните ситуацию: речь об оплате при получении или об уже оформленном заказе?"
        return None

    @staticmethod
    def _requires_product_catalog(query: str) -> bool:
        """Avoid treating generic policy mentions as evidence for product-specific facts."""
        lower = query.lower()
        return ("стоп" in lower and "размер" in lower) or (
            "какой размер" in lower and "ботин" in lower
        )

    @staticmethod
    def _clarification_section(query: str) -> str | None:
        lower = query.lower()
        if "достав" in lower and ("сколько стоит" in lower or "сколько времени" in lower):
            return "Как уточнить срок и стоимость"
        if "могу не заплат" in lower:
            return "Оплата при получении"
        return None

    @staticmethod
    def _shipping_args(query: str) -> dict[str, object] | None:
        lower = query.lower()
        amount = re.search(r"(?:на|сумм[ауе]?|заказ[ауе]?)?\s*(\d[\d\s]*)\s*(?:₽|руб)", lower)
        if not amount:
            return None
        if "пункт" in lower or "выдач" in lower:
            method = "pickup_point"
        elif "курьер" in lower:
            method = "courier"
        else:
            return None
        return {"method": method, "order_total_rub": float(amount.group(1).replace(" ", ""))}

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
                    "В доступной демонстрационной базе знаний нет подтверждённой "
                    "информации для ответа."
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
            method_label = "в пункт выдачи" if quote["method"] == "pickup_point" else "курьером"
            answer = (
                f"По учебному тарифу доставка {method_label} для заказа на "
                f"{int(quote['order_total_rub']):,} ₽ стоит {quote['shipping_price_rub']} ₽."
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
