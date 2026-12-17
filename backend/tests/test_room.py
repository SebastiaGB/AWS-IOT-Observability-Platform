from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.dependencies import get_db
from app.main import create_app
from app.services.room import get_room, update_room_mode


@pytest.fixture
def room():
    return SimpleNamespace(
        id=1,
        name="Data Center 01",
        incident_mode="MANUAL",
        cooling_status=False,
        power_status=True,
    )


@pytest.fixture
def db(room):
    session = MagicMock()
    session.get.return_value = room
    session.scalar.return_value = room
    return session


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


def test_get_room(client, db):
    response = client.get("/api/room")
    assert response.status_code == 200
    assert response.json()["incident_mode"] == "MANUAL"
    assert response.json()["cooling_status"] is False
    db.commit.assert_not_called()


def test_update_mode(client, db, room):
    response = client.patch("/api/room/mode", json={"incident_mode": "RANDOM"})
    assert response.status_code == 200
    assert response.json()["incident_mode"] == "RANDOM"
    assert room.incident_mode == "RANDOM"
    assert room.cooling_status is False
    assert room.power_status is True
    db.commit.assert_called_once_with()


def test_write_uses_room_lock(db):
    update_room_mode(db, "RANDOM")
    statement = db.scalar.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in sql
    assert "room.id" in sql


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"incident_mode": "AUTO"},
        {"incident_mode": None},
        {"incident_mode": "RANDOM", "power_status": False},
    ],
)
def test_invalid_mode(client, db, payload):
    response = client.patch("/api/room/mode", json=payload)
    assert response.status_code == 422
    db.commit.assert_not_called()
    db.scalar.assert_not_called()


def test_missing_room_read(client, db):
    db.get.return_value = None
    assert client.get("/api/room").status_code == 404
    db.commit.assert_not_called()


def test_missing_room_write(client, db):
    db.scalar.return_value = None
    response = client.patch(
        "/api/room/mode", json={"incident_mode": "RANDOM"}
    )
    assert response.status_code == 404
    db.commit.assert_not_called()


def test_commit_failure_propagates(db):
    db.commit.side_effect = RuntimeError("commit failed")
    with pytest.raises(RuntimeError, match="commit failed"):
        update_room_mode(db, "RANDOM")
