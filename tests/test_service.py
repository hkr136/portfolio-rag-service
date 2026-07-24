from pathlib import Path

from app.service import RagService
from app.tools import shipping_quote

ROOT = Path(__file__).resolve().parents[1]


def service() -> RagService:
    return RagService(ROOT / "knowledge_base")


def test_retrieves_return_window() -> None:
    response = service().ask("How many days do I have to return a jacket that does not fit?")
    assert response.status == "answered"
    assert "14 calendar days" in response.answer
    assert response.citations[0].section == "Return window"


def test_routes_missing_delivery_facts_to_clarification() -> None:
    response = service().ask("How much does shipping cost?")
    assert response.status == "needs_clarification"
    assert "method" in response.clarification_question.lower()


def test_refuses_without_evidence() -> None:
    response = service().ask("What boot size should I buy for a 28 cm foot?")
    assert response.status == "insufficient_evidence"
    assert not response.citations


def test_shipping_question_executes_tool() -> None:
    response = service().ask("How much is pickup-point delivery for an order of 3,000 RUB?")
    assert response.status == "answered"
    assert response.tool_calls == ["shipping_quote"]
    assert "350 RUB" in response.answer


def test_shipping_tool_tariff() -> None:
    assert shipping_quote("courier", 6000)["shipping_price_rub"] == 250
