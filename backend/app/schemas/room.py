
import uuid
from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.base import APIBaseSchema
from app.schemas.enums import RoomStatus


class RoomCreate(APIBaseSchema):
    floor_id: uuid.UUID
    room_number: str = Field(min_length=1, max_length=30)
    room_type: str = Field(min_length=2, max_length=50)
    capacity: int = Field(ge=1, le=20)
    gender_policy: str = "mixed"
    amenities: str | None = Field(default=None, max_length=500)
    status: RoomStatus = RoomStatus.AVAILABLE

    @field_validator("room_number", "room_type")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be empty.")
        return value.strip()

    @field_validator("amenities")
    @classmethod
    def normalize_amenities(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("gender_policy")
    @classmethod
    def validate_gender_policy(cls, value: str) -> str:
        normalized = value.strip().lower()

        if normalized not in {"male", "female", "mixed"}:
            raise ValueError(
                "Gender policy must be male, female, or mixed."
            )

        return normalized


class RoomUpdate(APIBaseSchema):
    room_number: str | None = Field(default=None, min_length=1, max_length=30)
    room_type: str | None = Field(default=None, min_length=2, max_length=50)
    capacity: int | None = Field(default=None, ge=1, le=20)
    gender_policy: str | None = None
    amenities: str | None = Field(default=None, max_length=500)
    status: RoomStatus | None = None

    @field_validator("room_number", "room_type")
    @classmethod
    def validate_optional_strings(cls, value: str | None) -> str | None:
        if value is not None:
            if not value.strip():
                raise ValueError("This field cannot be empty.")
            return value.strip()
        return value

    @field_validator("amenities")
    @classmethod
    def normalize_amenities(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("gender_policy")
    @classmethod
    def validate_gender_policy(cls, value: str | None) -> str | None:
        if value is None:
            return value

        normalized = value.strip().lower()

        if normalized not in {"male", "female", "mixed"}:
            raise ValueError(
                "Gender policy must be male, female, or mixed."
            )

        return normalized


class RoomResponse(APIBaseSchema):
    id: uuid.UUID
    floor_id: uuid.UUID
    room_number: str
    room_type: str
    capacity: int
    gender_policy: str
    amenities: str | None = None
    status: RoomStatus
    created_at: datetime
    updated_at: datetime
