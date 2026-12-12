"""Structured JSON logging (one line per event) + per-triage tracing."""
from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from typing import Any


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        return json.dumps(payload, default=str)


def setup_logging(level: str = "INFO") -> logging.Logger:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("support_triage_studio")
    root.handlers = [handler]
    root.setLevel(level)
    root.propagate = False
    return root


def new_trace_id() -> str:
    return uuid.uuid4().hex[:12]


def log_triage(logger: logging.Logger, trace_id: str, **fields: Any) -> None:
    logger.info("triage", extra={"fields": {"trace_id": trace_id, **fields}})
