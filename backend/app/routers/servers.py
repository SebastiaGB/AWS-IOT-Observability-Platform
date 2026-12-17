from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from app.auth import get_current_user, require_admin
from app.dependencies import DbSession
from app.schemas.server import ServerCreate, ServerRead, ServerStatusUpdate
from app.services import servers as service
from app.services.room import RoomNotFoundError

router = APIRouter(
    prefix="/api/servers",
    tags=["servers"],
    dependencies=[Depends(get_current_user)],
)
ServerId = Annotated[int, Path(gt=0)]


@router.get("", response_model=list[ServerRead])
def read_servers(db: DbSession) -> list[ServerRead]:
    return service.list_servers(db)


@router.post("", status_code=201, response_model=ServerRead, dependencies=[Depends(require_admin)])
def add_server(payload: ServerCreate, db: DbSession) -> ServerRead:
    try:
        return service.create_server(db, payload)
    except RoomNotFoundError:
        raise HTTPException(404, "Room not initialized") from None
    except service.ServerLimitError:
        raise HTTPException(409, "Maximum of 12 servers reached") from None


@router.patch(
    "/{server_id}/status",
    response_model=ServerRead,
    dependencies=[Depends(require_admin)],
)
def change_server_status(
    server_id: ServerId, payload: ServerStatusUpdate, db: DbSession
) -> ServerRead:
    try:
        return service.update_server_status(db, server_id, payload.status)
    except RoomNotFoundError:
        raise HTTPException(404, "Room not initialized") from None
    except service.ServerNotFoundError:
        raise HTTPException(404, "Server not found") from None


@router.delete(
    "/{server_id}",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_admin)],
)
def remove_server(server_id: ServerId, db: DbSession) -> Response:
    try:
        service.delete_server(db, server_id)
    except RoomNotFoundError:
        raise HTTPException(404, "Room not initialized") from None
    except service.ServerNotFoundError:
        raise HTTPException(404, "Server not found") from None
    except service.ServerHasActiveIncidentsError:
        raise HTTPException(
            409, "Resolve active server incidents before deletion"
        ) from None
    return Response(status_code=204)
