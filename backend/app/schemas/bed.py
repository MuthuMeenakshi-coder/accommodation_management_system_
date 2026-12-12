
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field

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


class BedUpdate(APIBaseSchema):
    bed_number: str | None = Field(default=None, min_length=1, max_length=30)
    monthly_rent: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    status: BedStatus | None = None


class BedResponse(APIBaseSchema):
    id: uuid.UUID
    room_id: uuid.UUID
    bed_number: str
    monthly_rent: Decimal
    status: BedStatus
    created_at: datetime
    updated_at: datetime
