from fastapi.testclient import TestClient

from app.main import app


def test_health_and_ask() -> None:
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        response = client.post(
            "/ask",
            json={"query": "Можно ли вернуть нижнее бельё?", "include_debug": True},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "answered"
        assert body["citations"][0]["section"] == "Исключения"
        assert body["retrieval"][0]["rerank_score"] >= body["retrieval"][0]["retrieval_score"]


def test_tools_and_metrics() -> None:
    with TestClient(app) as client:
        tool = client.post(
            "/tools/execute",
            json={
                "name": "shipping_quote",
                "arguments": {"method": "courier", "order_total_rub": 6000},
            },
        )
        assert tool.json()["result"]["shipping_price_rub"] == 250
        metrics = client.get("/metrics").json()
        assert metrics["requests_total"] >= 1
