"""Structured JSON logging.

Every line is one JSON object with time, level, logger, message and the current request id.
Extra fields are passed with ``logger.info("...", extra={"fields": {...}})``. Callers must never
pass names, emails, phone numbers, tokens or passwords; only ids, codes, routes and timings.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from app.shared.kernel.request_context import get_request_id


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "requestId": get_request_id(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            entry.update(fields)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    """Send all logs to stdout as JSON lines, replacing any existing root handlers."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # The server's own access log would duplicate ours and include raw query strings.
    logging.getLogger("uvicorn.access").disabled = True
