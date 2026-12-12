
import uuid
from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.base import APIBaseSchema


class FloorCreate(APIBaseSchema):
    building_id: uuid.UUID
    floor_number: int = Field(ge=0, le=200)
    name: str | None = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is not None:
            if not value.strip():
                raise ValueError("Floor name cannot be empty.")
            return value.strip()
        return value


class FloorUpdate(APIBaseSchema):
    floor_number: int | None = Field(default=None, ge=0, le=200)
    name: str | None = Field(default=None, max_length=100)


class FloorResponse(APIBaseSchema):
    id: uuid.UUID
    building_id: uuid.UUID
    floor_number: int
    name: str | None
    created_at: datetime
