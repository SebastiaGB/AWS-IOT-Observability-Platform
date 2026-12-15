from sqlalchemy import select, true
from sqlalchemy.orm import Session, aliased

from app.schemas.metrics import (
    LatestMetricsRead,
    RoomMetricRead,
    ServerMetricRead,
    ServerMetricSnapshot,
)
from app.services.room import RoomNotFoundError
from iot_common.models import Room, RoomMetric, Server, ServerMetric


def latest_metrics_statement():
    room_latest = (
        select(RoomMetric)
        .where(RoomMetric.room_id == Room.id)
        .order_by(RoomMetric.timestamp.desc(), RoomMetric.id.desc())
        .limit(1)
        .correlate(Room)
        .lateral("room_latest")
    )
    server_latest = (
        select(ServerMetric)
        .where(ServerMetric.server_id == Server.id)
        .order_by(ServerMetric.timestamp.desc(), ServerMetric.id.desc())
        .limit(1)
        .correlate(Server)
        .lateral("server_latest")
    )
    room_metric = aliased(RoomMetric, room_latest)
    server_metric = aliased(ServerMetric, server_latest)
    return (
        select(Server.id, room_metric, server_metric)
        .select_from(Room)
        .outerjoin(Server, Server.deleted_at.is_(None))
        .outerjoin(room_latest, true())
        .outerjoin(server_latest, true())
        .where(Room.id == 1)
        .order_by(Server.id)
    )


def aggregate_alert(
    room: RoomMetricRead | None,
    servers: list[ServerMetricSnapshot],
) -> bool | None:
    values = [room.alert if room is not None else None]
    values.extend(
        snapshot.metrics.alert if snapshot.metrics is not None else None
        for snapshot in servers
    )
    if any(value is True for value in values):
        return True
    if any(value is None for value in values):
        return None
    return False


def get_latest_metrics(db: Session) -> LatestMetricsRead:
    rows = db.execute(latest_metrics_statement()).all()
    if not rows:
        raise RoomNotFoundError()

    latest_room_metric = rows[0][1]
    room = (
        RoomMetricRead.model_validate(latest_room_metric)
        if latest_room_metric is not None
        else None
    )
    servers = [
        ServerMetricSnapshot(
            server_id=server_id,
            metrics=(
                ServerMetricRead.model_validate(metric)
                if metric is not None
                else None
            ),
        )
        for server_id, _, metric in rows
        if server_id is not None
    ]
    return LatestMetricsRead(
        room=room,
        servers=servers,
        alert=aggregate_alert(room, servers),
    )
