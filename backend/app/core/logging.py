"""Logging estructurado JSON con redacción de secretos."""

from __future__ import annotations

import json
import logging
import logging.handlers
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_CONFIGURED = False

SECRET_KEYS = ("token", "authorization", "api_key", "apikey", "password", "secret", "cookie")
_URL_CREDENTIALS = re.compile(r"(https?://)([^/@\s:]+):([^/@\s]+)@")
_BEARER = re.compile(r"(?i)\b(bearer|token|api[_-]?key)\b\s*[:=]?\s*[\w\-.~+/=]{6,}")
_HOME_PATH = re.compile(r"/home/[^/\s]+")


def redact(value: str) -> str:
    """Redacta secretos y rutas personales en textos de log."""
    text = _URL_CREDENTIALS.sub(r"\1***:***@", value)
    text = _BEARER.sub(lambda m: f"{m.group(1)}=***", text)
    text = _HOME_PATH.sub("/home/***", text)
    return text


def _redact_obj(obj: Any) -> Any:
    if isinstance(obj, dict):
        result: dict[str, Any] = {}
        for key, item in obj.items():
            if any(secret in str(key).lower() for secret in SECRET_KEYS):
                result[key] = "***"
            else:
                result[key] = _redact_obj(item)
        return result
    if isinstance(obj, list):
        return [_redact_obj(item) for item in obj]
    if isinstance(obj, str):
        return redact(obj)
    return obj


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage())[:1000],
        }
        extra = getattr(record, "extra_data", None)
        if isinstance(extra, dict):
            payload["data"] = _redact_obj(extra)
        if record.exc_info:
            payload["exception"] = redact(self.formatException(record.exc_info))[:4000]
        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO", log_dir: Path | None = None) -> None:
    global _CONFIGURED
    root = logging.getLogger()
    if _CONFIGURED:
        return
    root.setLevel(level.upper())
    handler: logging.Handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    if log_dir is not None:
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = logging.handlers.RotatingFileHandler(
                log_dir / "app.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(JsonFormatter())
            root.addHandler(file_handler)
        except OSError:
            logging.getLogger(__name__).warning("No se pudo crear el archivo de log")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    _CONFIGURED = True


def log_event(logger: logging.Logger, level: int, message: str, **data: Any) -> None:
    logger.log(level, message, extra={"extra_data": data})
