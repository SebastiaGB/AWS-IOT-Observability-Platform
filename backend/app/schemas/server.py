from pydantic import AwareDatetime

from app.schemas.common import (
    Name,
    OperationalStatus,
    PositiveId,
    RequestSchema,
    ResponseSchema,
    ServerSize,
)


class ServerCreate(RequestSchema):
    name: Name
    size: ServerSize


class ServerStatusUpdate(RequestSchema):
    status: OperationalStatus


class ServerRead(ResponseSchema):
    id: PositiveId
    name: Name
    size: ServerSize
    status: OperationalStatus
    created_at: AwareDatetime
