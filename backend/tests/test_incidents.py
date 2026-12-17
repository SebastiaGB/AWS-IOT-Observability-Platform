from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

import app.dependencies as dependencies
from app.dependencies import get_db
from app.main import create_app
from app.services.incidents import create_incident
from app.schemas.incident import IncidentCreate

NOW = datetime.now(timezone.utc)


def incident(
    *,
    incident_id=7,
    status="ACTIVE",
    resolved_at=None,
    resolution_type=None,
):
    return SimpleNamespace(
        id=incident_id,
        type="CPU_OVERLOAD",
        server_id=1,
        origin="MANUAL",
        status=status,
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=5),
        resolved_at=resolved_at,
        resolution_type=resolution_type,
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


def fill_generated_id(db, incident_id=11):
    db.flush.side_effect = lambda: setattr(db.add.call_args.args[0], "id", incident_id)


def test_list_includes_active_and_resolved_in_newest_first_order(client, db):
    active = incident()
    resolved = incident(incident_id=6, status="RESOLVED", resolved_at=NOW)
    db.scalars.return_value = [active, resolved]

    response = client.get("/api/incidents")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [7, 6]
    assert [item["status"] for item in response.json()] == ["ACTIVE", "RESOLVED"]
    statement = str(db.scalars.call_args.args[0])
    assert "ORDER BY incidents.created_at DESC, incidents.id DESC" in statement
    db.commit.assert_not_called()


def test_list_empty(client, db):
    db.scalars.return_value = []
    response = client.get("/api/incidents")
    assert response.status_code == 200 and response.json() == []


def test_create_room_incident_sets_manual_origin_and_five_minute_expiry(client, db):
    db.scalar.side_effect = [object(), None]
    fill_generated_id(db)

    response = client.post("/api/incidents", json={"type": "COOLING_FAILURE"})

    assert response.status_code == 201
    result = response.json()
    created = datetime.fromisoformat(result["created_at"].replace("Z", "+00:00"))
    expires = datetime.fromisoformat(result["expires_at"].replace("Z", "+00:00"))
    assert result["origin"] == "MANUAL" and result["status"] == "ACTIVE"
    assert result["server_id"] is None
    assert result["resolution_type"] is None and result["resolved_at"] is None
    assert expires - created == timedelta(minutes=5)
    assert db.add.call_args.args[0].expires_at - db.add.call_args.args[0].created_at == timedelta(minutes=5)
    db.commit.assert_called_once_with()
    assert "FOR UPDATE" in str(db.scalar.call_args_list[0].args[0].compile(dialect=postgresql.dialect()))


def test_create_server_incident_for_existing_server(client, db):
    server = SimpleNamespace(id=3, deleted_at=None)
    db.scalar.side_effect = [object(), server, None]
    fill_generated_id(db, incident_id=12)

    response = client.post(
        "/api/incidents", json={"type": "SERVER_DOWN", "server_id": 3}
    )

    assert response.status_code == 201
    assert response.json()["server_id"] == 3
    assert db.add.call_args.args[0].server_id == 3
    db.commit.assert_called_once_with()


def test_creation_is_allowed_in_random_room_mode(client, db):
    db.scalar.side_effect = [SimpleNamespace(incident_mode="RANDOM"), None]
    fill_generated_id(db)
    response = client.post("/api/incidents", json={"type": "POWER_FAILURE"})
    assert response.status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "UNKNOWN"},
        {"type": "SERVER_DOWN"},
        {"type": "POWER_FAILURE", "server_id": 1},
        {"type": "CPU_OVERLOAD", "server_id": 0},
        {"type": "POWER_FAILURE", "origin": "RANDOM"},
    ],
)
def test_invalid_create_payload_does_not_query_database(client, db, payload):
    assert client.post("/api/incidents", json=payload).status_code == 422
    db.scalar.assert_not_called()
    db.add.assert_not_called()


def test_create_requires_initialized_room(client, db):
    db.scalar.return_value = None
    response = client.post("/api/incidents", json={"type": "POWER_FAILURE"})
    assert response.status_code == 404
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_server_incident_requires_existing_non_deleted_server(client, db):
    db.scalar.side_effect = [object(), None]
    response = client.post(
        "/api/incidents", json={"type": "CPU_OVERLOAD", "server_id": 99}
    )
    assert response.status_code == 404
    assert "deleted_at IS NULL" in str(db.scalar.call_args_list[1].args[0])
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_duplicate_active_incident_returns_conflict(client, db):
    db.scalar.side_effect = [object(), 14]
    response = client.post("/api/incidents", json={"type": "POWER_FAILURE"})
    assert response.status_code == 409
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_resolve_active_incident(client, db):
    active = incident()
    db.scalar.side_effect = [object(), active]

    response = client.patch("/api/incidents/7/resolve")

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "RESOLVED"
    assert result["resolution_type"] == "MANUAL"
    assert result["resolved_at"] is not None
    db.commit.assert_called_once_with()
    assert "FOR UPDATE" in str(db.scalar.call_args_list[0].args[0].compile(dialect=postgresql.dialect()))


def test_resolving_already_resolved_incident_is_idempotent(client, db):
    resolved_at = NOW - timedelta(seconds=30)
    resolved = incident(status="RESOLVED", resolved_at=resolved_at, resolution_type="MANUAL")
    db.scalar.side_effect = [object(), resolved]

    response = client.patch("/api/incidents/7/resolve")

    assert response.status_code == 200
    assert response.json()["resolved_at"] == resolved_at.isoformat().replace("+00:00", "Z")
    assert response.json()["resolution_type"] == "MANUAL"
    db.flush.assert_not_called()
    db.commit.assert_not_called()


def test_resolve_missing_incident_returns_not_found(client, db):
    db.scalar.side_effect = [object(), None]
    assert client.patch("/api/incidents/999/resolve").status_code == 404
    db.commit.assert_not_called()


def test_resolve_requires_initialized_room(client, db):
    db.scalar.return_value = None
    assert client.patch("/api/incidents/7/resolve").status_code == 404
    assert db.scalar.call_count == 1


def test_non_positive_incident_id_is_rejected(client, db):
    assert client.patch("/api/incidents/0/resolve").status_code == 422
    db.scalar.assert_not_called()


def test_commit_failure_rolls_back_through_database_dependency(monkeypatch, db):
    monkeypatch.setenv("AUTH_MODE", "mock")
    db.scalar.side_effect = [object(), None]
    fill_generated_id(db)
    db.commit.side_effect = RuntimeError("commit failed")

    @contextmanager
    def session_context():
        yield db

    monkeypatch.setattr(dependencies, "SessionLocal", lambda: session_context())
    with TestClient(
        create_app(), headers={"Authorization": "Bearer dev-admin-token"}
    ) as test_client:
        with pytest.raises(RuntimeError, match="commit failed"):
            test_client.post("/api/incidents", json={"type": "POWER_FAILURE"})

    db.rollback.assert_called_once_with()


def test_create_payload_uses_shared_incident_contract():
    payload = IncidentCreate(type="CPU_OVERLOAD", server_id=2)
    assert payload.type.value == "CPU_OVERLOAD"
    assert payload.server_id == 2
