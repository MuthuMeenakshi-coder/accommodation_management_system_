
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, model_validator

from app.schemas.base import APIBaseSchema
from app.schemas.enums import AllocationStatus


class AllocationCreate(APIBaseSchema):
    employee_id: uuid.UUID
    bed_id: uuid.UUID
    start_date: date
    end_date: date | None = None
    monthly_rent: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_allocation_dates(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError(
                "Allocation end date cannot be before start date."
            )
        return self


class AllocationUpdate(APIBaseSchema):
    end_date: date | None = None
    monthly_rent: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_end_date(self):
        if self.end_date is not None and self.end_date < date.today():
            raise ValueError("End date cannot be in the past.")
        return self


class AllocationCheckIn(APIBaseSchema):
    notes: str | None = Field(default=None, max_length=2000)


class AllocationCheckOut(APIBaseSchema):
    notes: str | None = Field(default=None, max_length=2000)


class AllocationTransfer(APIBaseSchema):
    new_bed_id: uuid.UUID
    transfer_reason: str = Field(min_length=3, max_length=500)
    notes: str | None = Field(default=None, max_length=2000)


class AllocationCancel(APIBaseSchema):
    reason: str = Field(min_length=3, max_length=500)


class AllocationResponse(APIBaseSchema):
    id: uuid.UUID
    employee_id: uuid.UUID
    bed_id: uuid.UUID
    start_date: date
    end_date: date | None
    actual_check_in: datetime | None
    actual_check_out: datetime | None
    monthly_rent: Decimal
    status: AllocationStatus
    transfer_reason: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
