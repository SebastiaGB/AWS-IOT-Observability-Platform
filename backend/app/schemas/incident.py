from typing import Literal, Self

from pydantic import AwareDatetime, model_validator

from app.schemas.common import PositiveId, RequestSchema, ResponseSchema
from iot_common.incident_types import (
    ROOM_INCIDENT_TYPES,
    SERVER_INCIDENT_TYPES,
    IncidentType,
)


class IncidentCreate(RequestSchema):
    type: IncidentType
    server_id: PositiveId | None = None

    @model_validator(mode="after")
    def validate_target(self) -> Self:
        if self.type in SERVER_INCIDENT_TYPES and self.server_id is None:
            raise ValueError("Server incident requires server_id")
        if self.type in ROOM_INCIDENT_TYPES and self.server_id is not None:
            raise ValueError("Room incident must not have server_id")
        return self


class IncidentRead(ResponseSchema):
    id: PositiveId
    type: IncidentType
    server_id: PositiveId | None
    origin: Literal["MANUAL", "RANDOM"]
    status: Literal["ACTIVE", "RESOLVED"]
    created_at: AwareDatetime
    expires_at: AwareDatetime
    resolved_at: AwareDatetime | None
    resolution_type: Literal["MANUAL", "AUTOMATIC"] | None
