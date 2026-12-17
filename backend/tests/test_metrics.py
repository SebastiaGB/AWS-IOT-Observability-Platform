from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.dependencies import get_db
from app.main import create_app
from app.services.metrics import get_latest_metrics, latest_metrics_statement
from app.services.room import RoomNotFoundError

NOW = datetime.now(timezone.utc)


def room_metric(alert=False):
    return SimpleNamespace(
        room_id=1,
        timestamp=NOW,
        temperature=23,
        humidity=45,
        power_consumption=600,
        active_servers=3,
        cooling_status=False,
        power_status=True,
        alert=alert,
    )


def server_metric(server_id=1, alert=False):
    return SimpleNamespace(
        server_id=server_id,
        timestamp=NOW,
        cpu_usage=25,
        ram_usage=40,
        storage_usage=30,
        operational_status="ON",
        alert=alert,
    )


def fake_db(rows):
    db = MagicMock()
    db.execute.return_value.all.return_value = rows
    return db


@pytest.mark.parametrize(
    "room,metric,expected",
    [
        (None, None, None),
        (room_metric(), None, None),
        (None, server_metric(), None),
        (room_metric(), server_metric(), False),
        (room_metric(True), None, True),
        (None, server_metric(alert=True), True),
        (room_metric(), server_metric(alert=True), True),
    ],
)
def test_aggregate(room, metric, expected):
    db = fake_db([(1, room, metric)])
    result = get_latest_metrics(db)
    assert result.alert is expected
    assert result.servers[0].server_id == 1
    db.execute.assert_called_once()
    db.commit.assert_not_called()
    db.flush.assert_not_called()


def test_no_servers():
    result = get_latest_metrics(fake_db([(None, room_metric(), None)]))
    assert result.servers == [] and result.alert is False


def test_missing_room():
    with pytest.raises(RoomNotFoundError):
        get_latest_metrics(fake_db([]))


def test_statement():
    sql = str(latest_metrics_statement().compile(dialect=postgresql.dialect())).upper()
    assert sql.count("LATERAL") == 2
    assert "DELETED_AT IS NULL" in sql
    assert "FOR UPDATE" not in sql
    assert sql.count("LIMIT") == 2


@pytest.mark.parametrize(
    "rows,code",
    [([(1, None, None), (2, None, None)], 200), ([], 404)],
)
def test_http(rows, code, monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "mock")
    app = create_app()
    db = fake_db(rows)
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app, headers={"Authorization": "Bearer dev-admin-token"}) as client:
        response = client.get("/api/metrics/latest")
    assert response.status_code == code
    if code == 200:
        assert response.json() == {
            "room": None,
            "servers": [
                {"server_id": 1, "metrics": None},
                {"server_id": 2, "metrics": None},
            ],
            "alert": None,
        }
    db.commit.assert_not_called()
