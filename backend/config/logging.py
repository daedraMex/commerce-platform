"""One dependency-free JSON formatter for every log line the backend writes."""

import json
import logging
from datetime import UTC, datetime

_SENSITIVE_MARKERS = (
    "password",
    "passwd",
    "secret",
    "token",
    "credential",
    "authorization",
    "cookie",
    "email",
    "phone",
    "dsn",
    "api_key",
)
_REDACTED = "***"
_RESERVED_ATTRIBUTES = set(logging.LogRecord("", logging.NOTSET, "", 0, "", (), None).__dict__) | {
    "message",
    "asctime",
}


def _request_summary(value):
    """Render a request-like object as method and path, never its query string."""
    method = getattr(value, "method", None)
    path = getattr(value, "path", None)
    if isinstance(method, str) and isinstance(path, str):
        return f"{method} {path}"
    return None


def _safe_extra(key, value):
    lowered = key.lower()
    if any(marker in lowered for marker in _SENSITIVE_MARKERS):
        return _REDACTED
    if lowered in {"request", "response"}:
        return _request_summary(value) or _REDACTED
    return value


def keep_django_json_logging(**_kwargs):
    """Stop Celery installing its own text handlers on the root logger.

    Celery skips its logging configuration as soon as any receiver answers the
    ``setup_logging`` signal, so Django's single JSON console handler stays in charge.
    """
    return True


class JSONFormatter(logging.Formatter):
    """Render a log record as one JSON object, safe to keep on a single line."""

    def format(self, record):
        payload = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        extra = {
            key: _safe_extra(key, value)
            for key, value in record.__dict__.items()
            if key not in _RESERVED_ATTRIBUTES
        }
        if extra:
            payload["extra"] = extra

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)

        return json.dumps(payload, ensure_ascii=False, default=str)
