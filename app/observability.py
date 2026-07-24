import json
import logging
import time
from collections import Counter
from threading import Lock


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        for name in ("request_id", "path", "status_code", "latency_ms", "cost_usd"):
            value = getattr(record, name, None)
            if value is not None:
                event[name] = value
        return json.dumps(event, ensure_ascii=False)


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("rag_service")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


logger = configure_logging()


class Metrics:
    """In-memory request metrics. Reset on restart; use a collector in real deployment."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.requests = Counter()
        self.errors = 0
        self.latencies_ms: list[float] = []
        self.estimated_cost_usd = 0.0

    def observe(
        self, path: str, status_code: int, latency_ms: float, cost_usd: float = 0.0
    ) -> None:
        with self._lock:
            self.requests[f"{path}:{status_code}"] += 1
            self.errors += int(status_code >= 500)
            self.latencies_ms.append(latency_ms)
            self.estimated_cost_usd += cost_usd

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            total = sum(self.requests.values())
            ordered = sorted(self.latencies_ms)
            p95 = ordered[max(0, int(len(ordered) * 0.95) - 1)] if ordered else 0.0
            return {
                "requests_total": total,
                "errors_total": self.errors,
                "error_rate": self.errors / total if total else 0.0,
                "latency_ms_p95": round(p95, 2),
                "estimated_cost_usd_total": round(self.estimated_cost_usd, 6),
                "requests_by_route_status": dict(self.requests),
                "retention": "process memory; reset on service restart",
            }


metrics = Metrics()


def now_ms() -> float:
    return time.perf_counter() * 1000
