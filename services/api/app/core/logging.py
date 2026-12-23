"""Structured JSON logging to stdout."""

import json
import logging
import sys
from datetime import UTC, datetime

from app.core.request_context import request_id_var

# Only these `extra=` keys are emitted, so a stray extra cannot leak data.
_ALLOWED_EXTRA = (
    "method",
    "path",
    "status",
    "duration_ms",
    "dependency",
    "error_type",
    "error_code",
    "document_id",
    "run_id",
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if request_id := request_id_var.get():
            payload["request_id"] = request_id
        for key in _ALLOWED_EXTRA:
            if key in record.__dict__:
                payload[key] = record.__dict__[key]
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)
    # RequestContextMiddleware logs requests; uvicorn's version includes query strings.
    logging.getLogger("uvicorn.access").disabled = True
    # These log full URLs or request bodies, which can carry tokens or document text.
    for name in ("httpx", "httpx2", "openai", "anthropic"):
        logging.getLogger(name).setLevel(logging.WARNING)
