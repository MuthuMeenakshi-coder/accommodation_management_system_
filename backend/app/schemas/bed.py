
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field, field_validator

from app.schemas.base import APIBaseSchema
from app.schemas.enums import BedStatus


class BedCreate(APIBaseSchema):
    room_id: uuid.UUID
    bed_number: str = Field(min_length=1, max_length=30)
    monthly_rent: Decimal = Field(
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    status: BedStatus = BedStatus.AVAILABLE

    @field_validator("bed_number")
    @classmethod
    def validate_bed_number(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Bed number cannot be empty.")
        return value.strip()


class BedUpdate(APIBaseSchema):
    bed_number: str | None = Field(default=None, min_length=1, max_length=30)
    monthly_rent: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    status: BedStatus | None = None

    @field_validator("bed_number")
    @classmethod
    def validate_bed_number(cls, value: str | None) -> str | None:
        if value is not None:
            if not value.strip():
                raise ValueError("Bed number cannot be empty.")
            return value.strip()
        return value


class BedResponse(APIBaseSchema):
    id: uuid.UUID
    room_id: uuid.UUID
    bed_number: str
    monthly_rent: Decimal
    status: BedStatus
    created_at: datetime
    updated_at: datetime
