from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.schemas.incident import IncidentCreate, IncidentRead
from app.services.room import RoomNotFoundError
from iot_common.models import Incident, Room, Server

MANUAL_INCIDENT_DURATION = timedelta(minutes=5)


class IncidentServerNotFoundError(Exception):
    pass


class IncidentNotFoundError(Exception):
    pass


class ActiveIncidentConflictError(Exception):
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


def list_incidents(db: Session) -> list[IncidentRead]:
    incidents = db.scalars(
        select(Incident).order_by(Incident.created_at.desc(), Incident.id.desc())
    )
    return [IncidentRead.model_validate(incident) for incident in incidents]


def create_incident(db: Session, payload: IncidentCreate) -> IncidentRead:
    _lock_room(db)

    server_id = payload.server_id
    if server_id is not None:
        server = db.scalar(
            select(Server)
            .where(Server.id == server_id, Server.deleted_at.is_(None))
            .execution_options(populate_existing=True)
        )
        if server is None:
            raise IncidentServerNotFoundError()

    incident_type = payload.type.value
    duplicate = db.scalar(
        select(Incident.id)
        .where(
            Incident.type == incident_type,
            Incident.server_id == server_id,
            Incident.status == "ACTIVE",
        )
        .limit(1)
    )
    if duplicate is not None:
        raise ActiveIncidentConflictError()

    now = datetime.now(timezone.utc)
    incident = Incident(
        type=incident_type,
        server_id=server_id,
        origin="MANUAL",
        status="ACTIVE",
        created_at=now,
        expires_at=now + MANUAL_INCIDENT_DURATION,
    )
    db.add(incident)
    db.flush()
    response = IncidentRead.model_validate(incident)
    db.commit()
    return response


def resolve_incident(db: Session, incident_id: int) -> IncidentRead:
    _lock_room(db)
    incident = db.scalar(
        select(Incident)
        .where(Incident.id == incident_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if incident is None:
        raise IncidentNotFoundError()

    if incident.status == "RESOLVED":
        return IncidentRead.model_validate(incident)

    incident.status = "RESOLVED"
    incident.resolved_at = datetime.now(timezone.utc)
    incident.resolution_type = "MANUAL"
    db.flush()
    response = IncidentRead.model_validate(incident)
    db.commit()
    return response
