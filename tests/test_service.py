from pathlib import Path

from app.service import RagService
from app.tools import shipping_quote

ROOT = Path(__file__).resolve().parents[1]


def service() -> RagService:
    return RagService(ROOT / "knowledge_base")


def test_retrieves_return_window() -> None:
    response = service().ask("Через сколько дней я могу вернуть куртку, если она мне не подошла?")
    assert response.status == "answered"
    assert "14 календарных дней" in response.answer
    assert response.citations[0].section == "Срок возврата"


def test_routes_missing_delivery_facts_to_clarification() -> None:
    response = service().ask("Сколько стоит доставка?")
    assert response.status == "needs_clarification"
    assert "способ" in response.clarification_question.lower()


def test_refuses_without_evidence() -> None:
    response = service().ask("На стопу длиной 28 см какой размер ботинка мне лучше купить?")
    assert response.status == "insufficient_evidence"
    assert not response.citations


def test_shipping_question_executes_tool() -> None:
    response = service().ask("Сколько стоит доставка в пункт выдачи для заказа на 3 000 ₽?")
    assert response.status == "answered"
    assert response.tool_calls == ["shipping_quote"]
    assert "350 ₽" in response.answer


def test_shipping_tool_tariff() -> None:
    assert shipping_quote("courier", 6000)["shipping_price_rub"] == 250
