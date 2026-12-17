import json
import logging

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import create_app
from app.observability import (
    StructuredJsonFormatter,
    configured_request_id,
    redact_sensitive,
)


def test_request_id_validation_and_generation():
    assert configured_request_id([(b"x-request-id", b"trace-123")]) == "trace-123"
    for headers in (
        [],
        [(b"x-request-id", b"bad\nvalue")],
        [(b"x-request-id", b"x" * 65)],
        [(b"x-request-id", b"one"), (b"x-request-id", b"two")],
    ):
        assert len(configured_request_id(headers)) == 32


def test_health_endpoints_are_public_and_liveness_is_independent_of_database():
    with TestClient(create_app()) as client:
        live = client.get("/health")
        assert live.status_code == 200
        assert live.json() == {"status": "ok"}
        assert live.headers["x-request-id"]


def test_readiness_uses_read_only_query_and_closes_connection(monkeypatch):
    from app.routers import health

    calls = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            calls.append("cursor_closed")

        def execute(self, query):
            calls.append(query)

        def fetchone(self):
            return (1,)

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            calls.append("connection_closed")

        def cursor(self):
            return Cursor()

    def connect(**kwargs):
        calls.append(kwargs)
        return Connection()

    monkeypatch.setattr(health.psycopg, "connect", connect)
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert calls[1] == "SELECT 1"
    assert "cursor_closed" in calls and "connection_closed" in calls
    assert calls[0]["connect_timeout"] == 2
    assert calls[0]["options"] == "-c statement_timeout=2000"


def test_readiness_failure_is_generic_503(monkeypatch):
    from app.routers import health

    def fail_connect(**kwargs):
        raise OSError("postgres://admin:secret@example/db")

    monkeypatch.setattr(health.psycopg, "connect", fail_connect)
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable"
    assert "secret" not in response.text


def test_valid_request_id_is_returned_and_logged(caplog):
    with TestClient(create_app()) as client:
        response = client.get("/health", headers={"X-Request-ID": "client-trace.1"})
    assert response.headers["x-request-id"] == "client-trace.1"
    record = next(record for record in caplog.records if record.name == "iot_api.http")
    assert record.request_id == "client-trace.1"
    assert (record.method, record.path, record.status_code) == ("GET", "/health", 200)
    assert record.duration_ms >= 0


def test_invalid_http_request_id_is_replaced():
    with TestClient(create_app()) as client:
        response = client.get("/health", headers={"X-Request-ID": "x" * 65})
    generated = response.headers["x-request-id"]
    assert response.status_code == 200
    assert len(generated) == 32
    assert generated != "x" * 65


def test_http_validation_and_unhandled_errors_are_safe():
    application = create_app()

    @application.get("/test/error/{value}")
    def endpoint(value: int):
        if value == 7:
            raise HTTPException(409, "safe conflict")
        if value == 8:
            raise RuntimeError("token=super-secret")
        return {"value": value}

    with TestClient(application, raise_server_exceptions=False) as client:
        invalid = client.get("/test/error/not-an-int")
        conflict = client.get("/test/error/7")
        failure = client.get("/test/error/8")

    assert invalid.status_code == 422
    assert invalid.json()["request_id"] == invalid.headers["x-request-id"]
    assert "input" not in str(invalid.json())
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "Conflict"
    assert failure.status_code == 500
    assert failure.json()["detail"] == "Internal server error"
    assert "super-secret" not in failure.text
    assert "RuntimeError" not in failure.text


def test_logging_redacts_credentials_and_tokens():
    assert "super-secret" not in redact_sensitive("token=super-secret")
    assert "p4ss" not in redact_sensitive("password: p4ss")
    record = logging.LogRecord(
        "iot_api.errors", logging.ERROR, __file__, 1,
        "authorization: Bearer abc123", (), None,
    )
    output = json.loads(StructuredJsonFormatter().format(record))
    assert "abc123" not in output["message"]
    assert "[REDACTED]" in output["message"]
