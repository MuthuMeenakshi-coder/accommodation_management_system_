
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, model_validator

from app.schemas.base import APIBaseSchema
from app.schemas.enums import StatementStatus


class RentStatementCreate(APIBaseSchema):
    allocation_id: uuid.UUID
    employee_id: uuid.UUID
    billing_period_start: date
    billing_period_end: date
    monthly_rent: Decimal = Field(
        ge=0,
        max_digits=10,
        decimal_places=2,
    )

    @model_validator(mode="after")
    def validate_billing_period(self):
        if self.billing_period_end < self.billing_period_start:
            raise ValueError(
                "Billing period end cannot be before billing period start."
            )
        return self



class RentStatementResponse(APIBaseSchema):
    id: uuid.UUID
    allocation_id: uuid.UUID
    employee_id: uuid.UUID
    billing_period_start: date
    billing_period_end: date
    monthly_rent: Decimal
    total_days: int
    charged_days: int
    amount_due: Decimal
    status: StatementStatus
    generated_at: datetime | None
    paid_at: datetime | None
    created_at: datetime
