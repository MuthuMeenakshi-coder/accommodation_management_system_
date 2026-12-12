
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field, field_validator

from app.schemas.base import APIBaseSchema


class BuildingCreate(APIBaseSchema):
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=150)
    address: str = Field(min_length=5, max_length=500)
    worksite_distance_km: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=8,
        decimal_places=2,
    )

    @field_validator("code", "name", "address")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be empty.")
        return value.strip()


class BuildingUpdate(APIBaseSchema):
    code: str | None = Field(default=None, min_length=2, max_length=30)
    name: str | None = Field(default=None, min_length=2, max_length=150)
    address: str | None = Field(default=None, min_length=5, max_length=500)
    worksite_distance_km: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=8,
        decimal_places=2,
    )
    is_active: bool | None = None

    @field_validator("code", "name", "address")
    @classmethod
    def validate_optional_strings(cls, value: str | None) -> str | None:
        if value is not None:
            if not value.strip():
                raise ValueError("This field cannot be empty.")
            return value.strip()
        return value


class BuildingResponse(APIBaseSchema):
    id: uuid.UUID
    code: str
    name: str
    address: str
    worksite_distance_km: Decimal | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
