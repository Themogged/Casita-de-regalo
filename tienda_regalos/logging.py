from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging


_request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def set_current_request_id(request_id: str) -> None:
    _request_id_var.set(request_id or "-")


def get_current_request_id() -> str:
    return _request_id_var.get()


class RequestIDFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_current_request_id()
        return True


class JsonFormatter(logging.Formatter):
    """Compact JSON log formatter suitable for production log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", get_current_request_id()),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
