from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path

from app.auth import get_current_user, require_admin
from app.dependencies import DbSession
from app.schemas.incident import IncidentCreate, IncidentRead
from app.services import incidents as service

router = APIRouter(
    prefix="/api/incidents",
    tags=["incidents"],
    dependencies=[Depends(get_current_user)],
)
IncidentId = Annotated[int, Path(gt=0)]


@router.get("", response_model=list[IncidentRead])
def read_incidents(db: DbSession) -> list[IncidentRead]:
    return service.list_incidents(db)


@router.post(
    "",
    status_code=201,
    response_model=IncidentRead,
    dependencies=[Depends(require_admin)],
)
def add_incident(payload: IncidentCreate, db: DbSession) -> IncidentRead:
    try:
        return service.create_incident(db, payload)
    except service.RoomNotFoundError:
        raise HTTPException(404, "Room not initialized") from None
    except service.IncidentServerNotFoundError:
        raise HTTPException(404, "Server not found") from None
    except service.ActiveIncidentConflictError:
        raise HTTPException(409, "An active incident already exists for this target") from None


@router.patch(
    "/{incident_id}/resolve",
    response_model=IncidentRead,
    dependencies=[Depends(require_admin)],
)
def resolve_incident(incident_id: IncidentId, db: DbSession) -> IncidentRead:
    try:
        return service.resolve_incident(db, incident_id)
    except service.RoomNotFoundError:
        raise HTTPException(404, "Room not initialized") from None
    except service.IncidentNotFoundError:
        raise HTTPException(404, "Incident not found") from None
