from datetime import date
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.services.ledger import PropertyStatus

Rupees = Annotated[int, Field(ge=0, description="Whole rupees")]
PositiveRupees = Annotated[int, Field(gt=0, description="Whole rupees")]
ShortText = Annotated[str, Field(min_length=1, max_length=200)]


def _trimmed(value):
    """Blank text means nothing was said, so it is stored as null."""
    return (value.strip() or None) if isinstance(value, str) else value


def _zone_code(value):
    value = _trimmed(value)
    return value.upper() if value else value


def _optional(max_length: int | None, clean):
    return Annotated[Annotated[str, Field(max_length=max_length)] | None, BeforeValidator(clean)]


OptionalText = _optional(None, _trimmed)
NoteText = _optional(200, _trimmed)
PrintedName = _optional(100, _trimmed)
ZoneCode = _optional(10, _zone_code)


class ORMModel(BaseModel):
    # Fields with defaults are always present in responses; mark them required in the schema.
    model_config = ConfigDict(from_attributes=True, json_schema_serialization_defaults_required=True)


class Summary(BaseModel):
    billed: int
    paid: int
    balance: int
    status: PropertyStatus
    next_visit: date | None
    last_activity: date | None
