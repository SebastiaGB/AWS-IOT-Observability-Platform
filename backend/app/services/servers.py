from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.schemas.common import OperationalStatus
from app.schemas.server import ServerCreate, ServerRead
from app.services.room import RoomNotFoundError
from iot_common.models import Incident, Room, Server

MAX_SERVERS = 12


class ServerNotFoundError(Exception):
    pass


class ServerLimitError(Exception):
    pass


class ServerHasActiveIncidentsError(Exception):
    pass


def _lock_room(db: Session) -> None:
    room = db.scalar(
        select(Room)
        .where(Room.id == 1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if room is None:
        raise RoomNotFoundError()


def _get_server(db: Session, server_id: int) -> Server:
    server = db.scalar(
        select(Server)
        .where(Server.id == server_id, Server.deleted_at.is_(None))
        .execution_options(populate_existing=True)
    )
    if server is None:
        raise ServerNotFoundError()
    return server


def list_servers(db: Session) -> list[ServerRead]:
    servers = db.scalars(
        select(Server).where(Server.deleted_at.is_(None)).order_by(Server.id)
    )
    return [ServerRead.model_validate(server) for server in servers]


def create_server(db: Session, payload: ServerCreate) -> ServerRead:
    _lock_room(db)
    count = db.scalar(
        select(func.count()).select_from(Server).where(Server.deleted_at.is_(None))
    )
    if count >= MAX_SERVERS:
        raise ServerLimitError()
    server = Server(name=payload.name, size=payload.size, status="ON")
    db.add(server)
    db.flush()
    response = ServerRead.model_validate(server)
    db.commit()
    return response


def update_server_status(
    db: Session, server_id: int, status: OperationalStatus
) -> ServerRead:
    _lock_room(db)
    server = _get_server(db, server_id)
    server.status = status
    db.flush()
    response = ServerRead.model_validate(server)
    db.commit()
    return response


def delete_server(db: Session, server_id: int) -> None:
    _lock_room(db)
    server = _get_server(db, server_id)
    active = db.scalar(
        select(Incident.id)
        .where(Incident.server_id == server_id, Incident.status == "ACTIVE")
        .limit(1)
    )
    if active is not None:
        raise ServerHasActiveIncidentsError()
    server.deleted_at = datetime.now(timezone.utc)
    db.flush()
    db.commit()
