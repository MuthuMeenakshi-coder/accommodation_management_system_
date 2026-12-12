
import uuid
from datetime import date, datetime

from pydantic import Field, field_validator

from app.schemas.base import APIBaseSchema


class HiringPlanCreate(APIBaseSchema):
    department: str = Field(min_length=2, max_length=100)
    planned_headcount: int = Field(ge=1, le=10000)
    expected_start_date: date
    worksite: str = Field(min_length=2, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("department", "worksite")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be empty.")
        return value.strip()

    @field_validator("expected_start_date")
    @classmethod
    def validate_start_date(cls, value: date) -> date:
        if value < date.today():
            raise ValueError(
                "Expected hiring start date cannot be in the past."
            )
        return value


class HiringPlanUpdate(APIBaseSchema):
    department: str | None = Field(default=None, min_length=2, max_length=100)
    planned_headcount: int | None = Field(default=None, ge=1, le=10000)
    expected_start_date: date | None = None
    worksite: str | None = Field(default=None, min_length=2, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class HiringPlanResponse(APIBaseSchema):
    id: uuid.UUID
    department: str
    planned_headcount: int
    expected_start_date: date
    worksite: str
    notes: str | None
    created_at: datetime
    updated_at: datetime
