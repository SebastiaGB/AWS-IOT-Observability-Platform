from sqlalchemy import select
from sqlalchemy.orm import Session

from app.schemas.common import IncidentMode
from app.schemas.room import RoomRead
from iot_common.models import Room


class RoomNotFoundError(Exception):
    pass


def get_room(db: Session) -> RoomRead:
    room = db.get(Room, 1)
    if room is None:
        raise RoomNotFoundError()
    return RoomRead.model_validate(room)


def update_room_mode(db: Session, mode: IncidentMode) -> RoomRead:
    room = db.scalar(
        select(Room)
        .where(Room.id == 1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if room is None:
        raise RoomNotFoundError()

    room.incident_mode = mode
    db.flush()
    response = RoomRead.model_validate(room)
    db.commit()
    return response
