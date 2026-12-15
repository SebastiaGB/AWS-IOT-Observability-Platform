from typing import Annotated

from pydantic import AwareDatetime, Field

from app.schemas.common import (
    OperationalStatus,
    Percentage,
    PositiveId,
    ResponseSchema,
)


class RoomMetricRead(ResponseSchema):
    room_id: PositiveId
    timestamp: AwareDatetime
    temperature: Annotated[float, Field(allow_inf_nan=False)]
    humidity: Percentage
    power_consumption: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    active_servers: Annotated[int, Field(ge=0, le=12)]
    cooling_status: bool
    power_status: bool
    alert: bool


class ServerMetricRead(ResponseSchema):
    server_id: PositiveId
    timestamp: AwareDatetime
    cpu_usage: Percentage
    ram_usage: Percentage
    storage_usage: Percentage
    operational_status: OperationalStatus
    alert: bool


class ServerMetricSnapshot(ResponseSchema):
    server_id: PositiveId
    metrics: ServerMetricRead | None


class LatestMetricsRead(ResponseSchema):
    room: RoomMetricRead | None
    servers: list[ServerMetricSnapshot]
    alert: bool | None
