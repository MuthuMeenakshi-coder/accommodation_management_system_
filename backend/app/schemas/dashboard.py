
import uuid
from datetime import date
from decimal import Decimal

from pydantic import Field

from app.schemas.base import APIBaseSchema


class DashboardOverviewResponse(APIBaseSchema):
    buildings: int = Field(ge=0)
    active_buildings: int = Field(ge=0)
    floors: int = Field(ge=0)
    rooms: int = Field(ge=0)
    beds: int = Field(ge=0)
    available_beds: int = Field(ge=0)
    active_employees: int = Field(ge=0)
    active_allocations: int = Field(ge=0)
    reserved_allocations: int = Field(ge=0)
    open_maintenance_requests: int = Field(ge=0)
    unpaid_statement_amount: Decimal = Field(ge=0)


class BuildingOccupancyResponse(APIBaseSchema):
    building_id: uuid.UUID
    building_code: str
    building_name: str
    total_beds: int = Field(ge=0)
    occupied_beds: int = Field(ge=0)
    reserved_beds: int = Field(ge=0)
    available_beds: int = Field(ge=0)
    occupancy_percentage: Decimal = Field(ge=0)


class DashboardOccupancyResponse(APIBaseSchema):
    buildings: list[BuildingOccupancyResponse]


class UpcomingCheckoutResponse(APIBaseSchema):
    allocation_id: uuid.UUID
    employee_id: uuid.UUID
    employee_name: str
    bed_id: uuid.UUID
    room_number: str
    building_code: str
    end_date: date


class DashboardUpcomingCheckoutsResponse(APIBaseSchema):
    within_days: int = Field(gt=0)
    checkouts: list[UpcomingCheckoutResponse]


class MaintenanceStatusCount(APIBaseSchema):
    status: str
    count: int = Field(ge=0)


class DashboardMaintenanceResponse(APIBaseSchema):
    total_requests: int = Field(ge=0)
    open_requests: int = Field(ge=0)
    urgent_open_requests: int = Field(ge=0)
    by_status: list[MaintenanceStatusCount]
