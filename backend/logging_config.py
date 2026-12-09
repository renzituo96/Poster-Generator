"""Structured single-line JSON logging with daily rotation via TimedRotatingFileHandler."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from typing import Any

from backend.config import LOGS_DIR


class JsonLineFormatter(logging.Formatter):
    """Formats every log record as a compact single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3],
            "level": record.levelname,
            "event": getattr(record, "event", record.getMessage()),
        }
        task_id = getattr(record, "task_id", None)
        if task_id:
            payload["task_id"] = task_id
        duration_ms = getattr(record, "duration_ms", None)
        if duration_ms is not None:
            payload["duration_ms"] = round(float(duration_ms), 2)
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload.update(extra_fields)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging() -> logging.Logger:
    """Configure root poster logger with daily midnight rotation and console output."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("poster")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    logger.propagate = False

    formatter = JsonLineFormatter()
    file_handler = TimedRotatingFileHandler(
        filename=str(LOGS_DIR / "app.log"),
        when="midnight",
        interval=1,
        backupCount=14,
        encoding="utf-8",
    )
    file_handler.suffix = "%Y-%m-%d"
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def log_event(
    logger: logging.Logger,
    level: int,
    event: str,
    *,
    task_id: str | None = None,
    duration_ms: float | None = None,
    **fields: Any,
) -> None:
    """Emit a structured JSON log record."""
    logger.log(
        level,
        event,
        extra={
            "event": event,
            "task_id": task_id,
            "duration_ms": duration_ms,
            "extra_fields": fields,
        },
    )


def get_recent_logs(limit: int = 12) -> list[str]:
    """Read the last `limit` structured JSON log lines from app.log."""
    log_path = LOGS_DIR / "app.log"
    if not log_path.exists():
        return []
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        return [line for line in lines[-limit:] if line.strip()]
    except OSError:
        return []
