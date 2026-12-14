
from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    ACCOMMODATION_MANAGER = "accommodation_manager"
    EMPLOYEE = "employee"
    RESIDENT = "resident"


class Gender(str, Enum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class RoomStatus(str, Enum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    UNDER_MAINTENANCE = "under_maintenance"
    INACTIVE = "inactive"


class BedStatus(str, Enum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    RESERVED = "reserved"
    UNDER_MAINTENANCE = "under_maintenance"
    INACTIVE = "inactive"


class AllocationStatus(str, Enum):
    RESERVED = "reserved"
    ACTIVE = "active"
    TRANSFERRED = "transferred"
    CHECKED_OUT = "checked_out"
    CANCELLED = "cancelled"


class MaintenanceStatus(str, Enum):
    OPEN = "open"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"
    REJECTED = "rejected"


class MaintenancePriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class EmploymentStatus(str, Enum):
    ACTIVE = "active"
    ON_LEAVE = "on_leave"
    RESIGNED = "resigned"
    TERMINATED = "terminated"


class InventoryCondition(str, Enum):
    NEW = "new"
    GOOD = "good"
    DAMAGED = "damaged"
    MISSING = "missing"


class StatementStatus(str, Enum):
    DRAFT = "draft"
    GENERATED = "generated"
    PAID = "paid"
    CANCELLED = "cancelled"
