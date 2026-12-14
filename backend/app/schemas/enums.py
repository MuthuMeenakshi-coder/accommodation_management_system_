
"""
Shared enum definitions.

The database models in ``app.models.enums`` are the single source of
truth for status values. The schema layer re-exports them so request
and response validation can never drift from the database.
"""

from app.models.enums import (
    AllocationStatus,
    BedStatus,
    EmploymentStatus,
    Gender,
    InventoryCondition,
    MaintenancePriority,
    MaintenanceStatus,
    RoomStatus,
    StatementStatus,
    UserRole,
)

__all__ = [
    "AllocationStatus",
    "BedStatus",
    "EmploymentStatus",
    "Gender",
    "InventoryCondition",
    "MaintenancePriority",
    "MaintenanceStatus",
    "RoomStatus",
    "StatementStatus",
    "UserRole",
]
