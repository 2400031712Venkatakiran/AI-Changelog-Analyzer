"""Small, dependency-light tracing and metric hooks."""

from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import contextmanager
from typing import Iterator

from app.config import get_settings

logger = logging.getLogger(__name__)
_metrics_lock = threading.Lock()
_metrics: dict[str, list[float]] = {}


def configure_tracing() -> bool:
    settings = get_settings()
    if not settings.langsmith_tracing_enabled:
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        return False
    if not settings.langsmith_api_key:
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        logger.warning("LangSmith tracing requested but no API key is configured")
        return False
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.langsmith_api_key
    os.environ["LANGCHAIN_PROJECT"] = settings.langsmith_project
    logger.info("LangSmith tracing enabled for project %s", settings.langsmith_project)
    return True


def record_metric(name: str, value: float) -> None:
    with _metrics_lock:
        _metrics.setdefault(name, []).append(value)


def get_metrics() -> dict[str, dict[str, float]]:
    with _metrics_lock:
        snapshot = {name: list(values) for name, values in _metrics.items()}
    return {
        name: {
            "count": len(values),
            "sum": sum(values),
            "average": sum(values) / len(values) if values else 0.0,
            "latest": values[-1] if values else 0.0,
        }
        for name, values in snapshot.items()
    }


def reset_metrics() -> None:
    with _metrics_lock:
        _metrics.clear()


@contextmanager
def timed_metric(name: str) -> Iterator[None]:
    started = time.perf_counter()
    try:
        yield
    finally:
        record_metric(name, (time.perf_counter() - started) * 1000)
