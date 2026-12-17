import json
import logging
import re
import sys
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4


REQUEST_ID_HEADER = b"x-request-id"
REQUEST_ID_PATTERN = re.compile(rb"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")
request_id_context: ContextVar[str] = ContextVar("request_id", default="-")

http_logger = logging.getLogger("iot_api.http")
error_logger = logging.getLogger("iot_api.errors")
health_logger = logging.getLogger("iot_api.health")
_api_logger = logging.getLogger("iot_api")

_SENSITIVE_PATTERNS = (
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;]+"),
    re.compile(r"(?i)(authorization\s*[:=]\s*basic\s+)[A-Za-z0-9+/=]+"),
    re.compile(
        r"(?i)\b(password|passwd|secret|token|api[_-]?key)\b"
        r"(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
    ),
    re.compile(r"(?i)://[^:@/\s]+(?::[^@/\s]*)?@"),
)


def redact_sensitive(value: str) -> str:
    redacted = value
    redacted = _SENSITIVE_PATTERNS[0].sub(r"\1[REDACTED]", redacted)
    redacted = _SENSITIVE_PATTERNS[1].sub(r"\1[REDACTED]", redacted)
    redacted = _SENSITIVE_PATTERNS[2].sub(r"\1\2[REDACTED]", redacted)
    redacted = _SENSITIVE_PATTERNS[3].sub("://[REDACTED]@", redacted)
    return redacted


def is_valid_request_id(value: bytes) -> bool:
    return len(value) <= 64 and REQUEST_ID_PATTERN.fullmatch(value) is not None


def configured_request_id(headers: list[tuple[bytes, bytes]]) -> str:
    values = [value for name, value in headers if name.lower() == REQUEST_ID_HEADER]
    if len(values) == 1 and is_valid_request_id(values[0]):
        try:
            return values[0].decode("ascii")
        except UnicodeDecodeError:
            pass
    return uuid4().hex


class StructuredJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(
                record.created, timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive(record.getMessage()),
        }
        request_id = getattr(record, "request_id", request_id_context.get())
        if request_id != "-":
            payload["request_id"] = request_id
        for field in ("method", "path", "status_code", "duration_ms", "error_type"):
            if hasattr(record, field):
                value = getattr(record, field)
                payload[field] = redact_sensitive(value) if isinstance(value, str) else value
        if record.exc_info:
            payload["exception"] = redact_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    if not any(getattr(handler, "_iot_api_json", False) for handler in _api_logger.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(StructuredJsonFormatter())
        handler._iot_api_json = True
        _api_logger.addHandler(handler)
    _api_logger.setLevel(logging.INFO)
    _api_logger.propagate = False


class RequestContextMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = configured_request_id(scope.get("headers", []))
        scope.setdefault("state", {})["request_id"] = request_id
        context_token = request_id_context.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != REQUEST_ID_HEADER
                ]
                headers.append((REQUEST_ID_HEADER, request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 3)
            http_logger.info(
                "http_request",
                extra={
                    "request_id": request_id,
                    "method": scope.get("method", ""),
                    "path": scope.get("path", ""),
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_context.reset(context_token)
