from app.schemas.common import (
    IncidentMode,
    Name,
    PositiveId,
    RequestSchema,
    ResponseSchema,
)


class RoomRead(ResponseSchema):
    id: PositiveId
    name: Name
    incident_mode: IncidentMode
    cooling_status: bool
    power_status: bool


class RoomModeUpdate(RequestSchema):
    incident_mode: IncidentMode
