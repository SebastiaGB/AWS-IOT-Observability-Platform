from fastapi import APIRouter, Depends, HTTPException

from app.auth import get_current_user, require_admin
from app.dependencies import DbSession
from app.schemas.room import RoomModeUpdate, RoomRead
from app.services import room as room_service

router = APIRouter(
    prefix="/api/room",
    tags=["room"],
    dependencies=[Depends(get_current_user)],
)


@router.get("", response_model=RoomRead)
def read_room(db: DbSession) -> RoomRead:
    try:
        return room_service.get_room(db)
    except room_service.RoomNotFoundError:
        raise HTTPException(status_code=404, detail="Room not initialized") from None


@router.patch("/mode", response_model=RoomRead, dependencies=[Depends(require_admin)])
def change_room_mode(payload: RoomModeUpdate, db: DbSession) -> RoomRead:
    try:
        return room_service.update_room_mode(db, payload.incident_mode)
    except room_service.RoomNotFoundError:
        raise HTTPException(status_code=404, detail="Room not initialized") from None
