"""Minimal in-memory trace store: last N triage traces, PII-free.

Kept deliberately small — this is observability for a demo/studio,
not a distributed tracing backend.
"""
from __future__ import annotations

import time
from collections import deque
from typing import Any

MAX_TRACES = 100
_traces: deque[dict[str, Any]] = deque(maxlen=MAX_TRACES)


def record_trace(trace: dict[str, Any]) -> dict[str, Any]:
    entry = {"recorded_at": time.time(), **trace}
    _traces.appendleft(entry)
    return entry


def list_traces(limit: int = 20) -> list[dict[str, Any]]:
    return list(_traces)[:limit]


def clear_traces() -> None:
    _traces.clear()
