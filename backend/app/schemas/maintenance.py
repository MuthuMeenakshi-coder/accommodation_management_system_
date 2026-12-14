
import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.base import APIBaseSchema
from app.schemas.enums import MaintenancePriority, MaintenanceStatus


class MaintenanceCreate(APIBaseSchema):
    room_id: uuid.UUID
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=3000)
    priority: MaintenancePriority = MaintenancePriority.MEDIUM


class MaintenanceAssignment(APIBaseSchema):
    assigned_to: uuid.UUID


class MaintenanceStatusUpdate(APIBaseSchema):
    status: MaintenanceStatus
    resolution_notes: str | None = Field(
        default=None,
        max_length=3000,
    )


class MaintenanceResponse(APIBaseSchema):
    id: uuid.UUID
    room_id: uuid.UUID
    reported_by: uuid.UUID
    reporter_name: str | None = None
    reporter_email: str | None = None
    assigned_to: uuid.UUID | None
    title: str
    description: str
    priority: MaintenancePriority
    status: MaintenanceStatus
    resolution_notes: str | None
    reported_at: datetime
    assigned_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
