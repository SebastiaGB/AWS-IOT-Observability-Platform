from fastapi import APIRouter, Depends, HTTPException

from app.auth import get_current_user
from app.dependencies import DbSession
from app.schemas.metrics import LatestMetricsRead
from app.services.metrics import get_latest_metrics
from app.services.room import RoomNotFoundError

router = APIRouter(
    prefix="/api/metrics",
    tags=["metrics"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/latest", response_model=LatestMetricsRead)
def read_latest_metrics(db: DbSession) -> LatestMetricsRead:
    try:
        return get_latest_metrics(db)
    except RoomNotFoundError:
        raise HTTPException(404, "Room not initialized") from None
