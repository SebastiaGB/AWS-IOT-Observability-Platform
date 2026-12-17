from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.dependencies import get_db
from app.main import create_app
from app.schemas.server import ServerCreate
from app.services.servers import create_server


@pytest.fixture
def server():
    return SimpleNamespace(
        id=4,
        name="SRV-04",
        size="LARGE",
        status="ON",
        created_at=datetime.now(timezone.utc),
        deleted_at=None,
    )


@pytest.fixture
def db():
    return MagicMock()


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "mock")
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(
        app, headers={"Authorization": "Bearer dev-admin-token"}
    ) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_list(client, db, server):
    db.scalars.return_value = [server]
    result = client.get("/api/servers")
    assert result.status_code == 200
    assert result.json()[0]["id"] == 4
    sql = str(db.scalars.call_args.args[0])
    assert "deleted_at IS NULL" in sql
    db.commit.assert_not_called()


def test_create(client, db):
    db.scalar.side_effect = [object(), 11]

    def fill_generated_fields():
        item = db.add.call_args.args[0]
        item.id = 4
        item.created_at = datetime.now(timezone.utc)

    db.flush.side_effect = fill_generated_fields
    result = client.post(
        "/api/servers", json={"name": "SRV-04", "size": "LARGE"}
    )
    assert result.status_code == 201
    assert result.json()["status"] == "ON"
    db.commit.assert_called_once_with()
    statements = [call.args[0] for call in db.scalar.call_args_list]
    assert "FOR UPDATE" in str(
        statements[0].compile(dialect=postgresql.dialect())
    )
    assert "count" in str(statements[1]).lower()
    assert "deleted_at IS NULL" in str(statements[1])


def test_limit(client, db):
    db.scalar.side_effect = [object(), 12]
    response = client.post(
        "/api/servers", json={"name": "X", "size": "SMALL"}
    )
    assert response.status_code == 409
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_missing_room(client, db):
    db.scalar.return_value = None
    response = client.post(
        "/api/servers", json={"name": "X", "size": "SMALL"}
    )
    assert response.status_code == 404
    db.commit.assert_not_called()


@pytest.mark.parametrize("status", ["ON", "OFF"])
def test_update_status(client, db, server, status):
    db.scalar.side_effect = [object(), server]
    result = client.patch(f"/api/servers/4/status", json={"status": status})
    assert result.status_code == 200
    assert result.json()["status"] == status
    assert server.status == status
    db.commit.assert_called_once_with()


def test_delete(client, db, server):
    db.scalar.side_effect = [object(), server, None]
    result = client.delete("/api/servers/4")
    assert result.status_code == 204
    assert result.content == b""
    assert server.deleted_at is not None and server.deleted_at.tzinfo is not None
    db.delete.assert_not_called()
    db.commit.assert_called_once_with()


def test_delete_active_incident(client, db, server):
    db.scalar.side_effect = [object(), server, 99]
    assert client.delete("/api/servers/4").status_code == 409
    assert server.deleted_at is None
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    "method,path,payload",
    [
        ("PATCH", "/api/servers/999/status", {"status": "ON"}),
        ("DELETE", "/api/servers/999", None),
    ],
)
def test_missing_server(client, db, method, path, payload):
    db.scalar.side_effect = [object(), None]
    assert client.request(method, path, json=payload).status_code == 404
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "size": "SMALL"},
        {"name": "X", "size": "XL"},
        {"name": "X", "size": "SMALL", "status": "OFF"},
    ],
)
def test_invalid_create(client, db, payload):
    assert client.post("/api/servers", json=payload).status_code == 422
    db.scalar.assert_not_called()


@pytest.mark.parametrize(
    "path,payload",
    [
        ("/api/servers/0/status", {"status": "ON"}),
        ("/api/servers/4/status", {"status": "INVALID"}),
    ],
)
def test_invalid_update(client, db, path, payload):
    assert client.patch(path, json=payload).status_code == 422
    db.scalar.assert_not_called()


def test_commit_failure(db):
    db.scalar.side_effect = [object(), 3]

    def fill_generated_fields():
        item = db.add.call_args.args[0]
        item.id = 4
        item.created_at = datetime.now(timezone.utc)

    db.flush.side_effect = fill_generated_fields
    db.commit.side_effect = RuntimeError("commit failed")
    with pytest.raises(RuntimeError, match="commit failed"):
        create_server(db, ServerCreate(name="X", size="SMALL"))
