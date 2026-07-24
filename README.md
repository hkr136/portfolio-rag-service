# Portfolio RAG Service

Проверяемый учебный кейс для AI Automation / LLM Engineer: API-сервис на Python/FastAPI с retrieval → reranking → ответом по источнику, детерминированным tool calling, отдельным MCP-сервером, Docker, CI, JSON-логами и offline eval-набором.

Это не production-система и не заявление о продакшн-нагрузке. База знаний и тарифы в `knowledge_base/` учебные; сервис намеренно запускается без ключа модели и не выдаёт extractive fallback за LLM-генерацию.

## Что демонстрирует

```text
POST /ask
  → BM25-подобный sparse retrieval (top 6)
  → прозрачный lexical reranking (top 3)
  → guardrail: answer / clarification / insufficient_evidence
  → правило tool calling для точного расчёта тарифа
  → ответ с секциями-источниками и latency/cost

MCP client ──stdio──> app/mcp_server.py ──> тот же shipping_quote tool
```

| Компонент | Реализация |
| --- | --- |
| Retrieval | dependency-free BM25-подобный sparse scorer по Markdown-чанкам |
| Reranking | lexical overlap с отдельным score для отладки |
| Генерация | extractive ответ из top-1 источника; цена — результат функции-инструмента |
| Tool calling | `shipping_quote`, доступен через `/tools/execute` и MCP stdio |
| Наблюдаемость | JSON logs с request ID / latency / status; `/metrics` с p95, error rate, estimated cost |
| Проверка | 18-case offline eval, pytest и GitHub Actions |

## Быстрый запуск

Требуется Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Документация API будет доступна на `http://localhost:8000/docs`.

```bash
curl -s http://localhost:8000/ask \
  -H 'content-type: application/json' \
  -d '{"query":"Сколько стоит доставка в пункт выдачи для заказа на 3 000 ₽?"}'
```

Ожидаемый фрагмент ответа:

```json
{
  "status": "answered",
  "answer": "По учебному тарифу доставка в пункт выдачи для заказа на 3 000 ₽ стоит 350 ₽.",
  "tool_calls": ["shipping_quote"],
  "estimated_cost_usd": 0.0
}
```

### Docker (локальное production-like развёртывание)

```bash
docker compose up --build -d
curl http://localhost:8000/healthz
docker compose logs -f rag-api
```

Контейнер работает от непривилегированного пользователя, имеет healthcheck, read-only root filesystem и `no-new-privileges`. Для фактического облачного деплоя нужны отдельные секреты, TLS/reverse proxy и постоянное хранилище телеметрии — они намеренно не подменяются в этом кейсе.

## Tool calling и MCP

HTTP-инструмент:

```bash
curl -s http://localhost:8000/tools/execute \
  -H 'content-type: application/json' \
  -d '{"name":"shipping_quote","arguments":{"method":"courier","order_total_rub":6000}}'
```

MCP stdio server (для совместимого клиента):

```bash
pip install -e ".[mcp]"
python -m app.mcp_server
```

Оба пути используют одну реализацию `shipping_quote`, поэтому расхождение тарифов тестируется единым кодом.

## Проверка качества

```bash
ruff check .
pytest -q
python evals/run_evals.py
```

Eval-набор содержит 18 русскоязычных запросов в трёх классах: подтверждённый ответ, обязательное уточнение и честный отказ. Скрипт записывает воспроизводимый отчёт в `artifacts/eval-report.json`; CI сохраняет его как артефакт.

## Метрики и ограничения

`GET /metrics` возвращает число запросов, 5xx error rate, p95 latency и суммарную `estimated_cost_usd`. В offline-режиме стоимость всегда `0`: внешняя модель не вызывается. Метрики process-local и сбрасываются при рестарте — это явно не замена Prometheus/OTel и долговременному хранилищу.

Другие намеренные ограничения:

- reranker лексический, не cross-encoder; для реального корпуса нужен embedding/cross-encoder benchmark;
- нет аутентификации, rate limiting, PII redaction, tenant isolation и async очередей;
- tool policy основана на правилах, а не на модельном function calling;
- нет вымышленной нагрузки, SLA, стоимости внешнего провайдера или claims о production usage.

## Как развивать до вакансий уровня AdQuantum

Следующие честные инкременты: заменить retrieval на embeddings + vector store, добавить cross-encoder и comparative eval; подключить provider-agnostic LLM function calling с лимитами/таймаутами; вынести телеметрию в OpenTelemetry + Prometheus; добавить auth, RBAC, rate limits, tracing, redaction и regression-gates в CI. Каждое утверждение в резюме стоит подкреплять ссылкой на PR, тест, eval-report или задеплоенный environment, а не неподтверждёнными цифрами.
