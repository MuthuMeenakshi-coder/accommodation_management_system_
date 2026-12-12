
import uuid
from datetime import datetime

from pydantic import Field
from typing import Literal
from app.schemas.base import APIBaseSchema
from app.schemas.enums import InventoryCondition


class InventoryItemCreate(APIBaseSchema):
    asset_tag: str = Field(min_length=2, max_length=50)
    item_name: str = Field(min_length=2, max_length=150)
    category: str = Field(min_length=2, max_length=100)
    quantity: int = Field(ge=1, le=10000)
    room_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


class InventoryItemUpdate(APIBaseSchema):
    item_name: str | None = Field(default=None, min_length=2, max_length=150)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    quantity: int | None = Field(default=None, ge=1, le=10000)
    room_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


class InventoryItemResponse(APIBaseSchema):
    id: uuid.UUID
    asset_tag: str
    item_name: str
    category: str
    quantity: int
    room_id: uuid.UUID | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class InventoryHandoverCreate(APIBaseSchema):
    allocation_id: uuid.UUID
    inventory_item_id: uuid.UUID
    handover_type: Literal["check_in", "check_out"]
    quantity: int = Field(ge=1, le=10000)
    condition: InventoryCondition
    notes: str | None = Field(default=None, max_length=2000)

    @classmethod
    def validate_handover_type(cls, value: str) -> str:
        if value not in {"check_in", "check_out"}:
            raise ValueError(
                "Handover type must be check_in or check_out."
            )
        return value


class InventoryHandoverResponse(APIBaseSchema):
    id: uuid.UUID
    allocation_id: uuid.UUID
    inventory_item_id: uuid.UUID
    recorded_by: uuid.UUID
    handover_type: str
    quantity: int
    condition: InventoryCondition
    notes: str | None
    handed_over_at: datetime
