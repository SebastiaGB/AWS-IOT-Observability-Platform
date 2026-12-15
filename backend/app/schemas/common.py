from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

PositiveId = Annotated[int, Field(gt=0, strict=True)]
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]
Percentage = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
ServerSize = Literal["SMALL", "MEDIUM", "LARGE"]
OperationalStatus = Literal["ON", "OFF"]
IncidentMode = Literal["MANUAL", "RANDOM"]


class RequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
