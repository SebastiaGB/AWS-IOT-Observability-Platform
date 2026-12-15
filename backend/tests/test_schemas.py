from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.schemas.incident import IncidentCreate, IncidentRead
from app.schemas.metrics import (
    LatestMetricsRead,
    RoomMetricRead,
    ServerMetricRead,
    ServerMetricSnapshot,
)
from app.schemas.room import RoomModeUpdate, RoomRead
from app.schemas.server import ServerCreate, ServerRead, ServerStatusUpdate


NOW = datetime.now(timezone.utc)


def test_server_create():
    assert ServerCreate(name=" SRV-04 ", size="LARGE").name == "SRV-04"


@pytest.mark.parametrize(
    "data",
    [
        {"name": " ", "size": "SMALL"},
        {"name": "a" * 101, "size": "SMALL"},
        {"name": "SRV", "size": "XL"},
        {"name": "SRV", "size": "SMALL", "status": "OFF"},
    ],
)
def test_invalid_server(data):
    with pytest.raises(ValidationError):
        ServerCreate.model_validate(data)


def test_updates():
    assert RoomModeUpdate(incident_mode="RANDOM").incident_mode == "RANDOM"
    assert ServerStatusUpdate(status="OFF").status == "OFF"
    with pytest.raises(ValidationError):
        RoomModeUpdate(incident_mode="AUTO")
    with pytest.raises(ValidationError):
        ServerStatusUpdate(status="STOPPED")


def test_read_from_attributes():
    server = SimpleNamespace(
        id=1,
        name="SRV-01",
        size="SMALL",
        status="ON",
        created_at=NOW,
    )
    result = ServerRead.model_validate(server)
    assert result.id == 1
    assert "deleted_at" not in result.model_dump()
    room = SimpleNamespace(
        id=1,
        name="Data Center 01",
        incident_mode="MANUAL",
        cooling_status=True,
        power_status=True,
    )
    assert RoomRead.model_validate(room).power_status is True
    with pytest.raises(ValidationError):
        ServerRead.model_validate(
            SimpleNamespace(**{**vars(server), "created_at": NOW.replace(tzinfo=None)})
        )


@pytest.mark.parametrize(
    "kind", ["CPU_OVERLOAD", "RAM_OVERLOAD", "STORAGE_FULL", "SERVER_DOWN"]
)
def test_server_incidents(kind):
    assert IncidentCreate(type=kind, server_id=1).server_id == 1
    with pytest.raises(ValidationError):
        IncidentCreate(type=kind)


@pytest.mark.parametrize(
    "kind", ["COOLING_FAILURE", "HIGH_HUMIDITY", "POWER_FAILURE"]
)
def test_room_incidents(kind):
    assert IncidentCreate(type=kind).server_id is None
    with pytest.raises(ValidationError):
        IncidentCreate(type=kind, server_id=1)


@pytest.mark.parametrize(
    "data",
    [
        {"type": "UNKNOWN"},
        {"type": "CPU_OVERLOAD", "server_id": 0},
        {"type": "CPU_OVERLOAD", "server_id": True},
        {"type": "POWER_FAILURE", "origin": "RANDOM"},
        {"type": "POWER_FAILURE", "expires_at": NOW},
    ],
)
def test_invalid_incidents(data):
    with pytest.raises(ValidationError):
        IncidentCreate.model_validate(data)


def test_incident_read():
    incident = SimpleNamespace(
        id=1,
        type="POWER_FAILURE",
        server_id=None,
        origin="MANUAL",
        status="ACTIVE",
        created_at=NOW,
        expires_at=NOW,
        resolved_at=None,
        resolution_type=None,
    )
    result = IncidentRead.model_validate(incident).model_dump(mode="json")
    assert result["type"] == "POWER_FAILURE"
    assert result["resolved_at"] is None


def test_empty_metrics():
    snapshot = LatestMetricsRead(
        room=None,
        servers=[ServerMetricSnapshot(server_id=1, metrics=None)],
        alert=None,
    )
    assert snapshot.model_dump() == {
        "room": None,
        "servers": [{"server_id": 1, "metrics": None}],
        "alert": None,
    }


def test_metrics_serialization():
    room = RoomMetricRead(
        room_id=1,
        timestamp=NOW,
        temperature=23,
        humidity=45,
        power_consumption=600,
        active_servers=3,
        cooling_status=False,
        power_status=True,
        alert=False,
    )
    server = ServerMetricRead(
        server_id=1,
        timestamp=NOW,
        cpu_usage=95,
        ram_usage=40,
        storage_usage=30,
        operational_status="ON",
        alert=True,
    )
    snapshot = LatestMetricsRead(
        room=room,
        servers=[ServerMetricSnapshot(server_id=1, metrics=server)],
        alert=True,
    )
    result = snapshot.model_dump(mode="json")
    assert result["alert"] is True
    assert result["room"]["alert"] is False
    assert isinstance(result["room"]["timestamp"], str)
    with pytest.raises(ValidationError):
        ServerMetricRead.model_validate({**server.model_dump(), "cpu_usage": 101})
    with pytest.raises(ValidationError):
        RoomMetricRead.model_validate({**room.model_dump(), "power_consumption": -1})
