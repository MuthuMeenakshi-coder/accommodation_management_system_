
from __future__ import annotations

from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai.occupancy_forecast import (
    ForecastAllocation,
    ForecastBed,
    ForecastEmployee,
    ForecastHiringPlan,
    OccupancyForecastResult,
    generate_occupancy_forecast,
)
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.building import Building
from app.models.employee import Employee
from app.models.enums import (
    AllocationStatus,
    BedStatus,
    EmploymentStatus,
)
from app.models.floor import Floor
from app.models.hiring_plan import HiringPlan
from app.models.room import Room


class ForecastDataAccessError(RuntimeError):
    """Raised when forecast data cannot be retrieved."""


def _enum_value(value: object) -> str:
    """Convert an enum or string value into a normalized string."""

    return str(getattr(value, "value", value)).strip().lower()


def _load_employees(
    db: Session,
    forecast_start_date: date,
    forecast_end_date: date,
) -> list[ForecastEmployee]:
    statement = select(Employee).where(
        Employee.contract_start_date <= forecast_end_date,
        or_(
            Employee.contract_end_date.is_(None),
            Employee.contract_end_date >= forecast_start_date,
        ),
        Employee.employment_status.in_(
            [
                EmploymentStatus.ACTIVE,
                EmploymentStatus.ON_LEAVE,
            ]
        ),
    )

    employees = db.scalars(statement).all()

    return [
        ForecastEmployee(
            id=employee.id,
            contract_start_date=employee.contract_start_date,
            contract_end_date=employee.contract_end_date,
            employment_status=_enum_value(
                employee.employment_status
            ),
        )
        for employee in employees
    ]


def _load_allocations(
    db: Session,
    forecast_start_date: date,
    forecast_end_date: date,
) -> list[ForecastAllocation]:
    statement = select(Allocation).where(
        Allocation.status.in_(
            [
                AllocationStatus.RESERVED,
                AllocationStatus.ACTIVE,
            ]
        ),
        Allocation.start_date <= forecast_end_date,
        or_(
            Allocation.end_date.is_(None),
            Allocation.end_date >= forecast_start_date,
        ),
    )

    allocations = db.scalars(statement).all()

    return [
    ForecastAllocation(
        employee_id=allocation.employee_id,
        bed_id=allocation.bed_id,
        start_date=allocation.start_date,
        end_date=allocation.end_date,
        status=_enum_value(allocation.status),
    )
    for allocation in allocations
]


def _load_hiring_plans(
    db: Session,
    forecast_start_date: date,
    forecast_end_date: date,
) -> list[ForecastHiringPlan]:
    statement = select(HiringPlan).where(
        HiringPlan.expected_start_date <= forecast_end_date,
    )

    hiring_plans = db.scalars(statement).all()

    return [
        ForecastHiringPlan(
            department=plan.department,
            planned_headcount=plan.planned_headcount,
            expected_start_date=plan.expected_start_date,
            worksite=plan.worksite,
        )
        for plan in hiring_plans
    ]


def _load_beds(db: Session) -> list[ForecastBed]:
    statement = (
        select(
            Bed,
            Room.status,
            Building.is_active,
        )
        .join(Room, Bed.room_id == Room.id)
        .join(Floor, Room.floor_id == Floor.id)
        .join(Building, Floor.building_id == Building.id)
    )

    rows = db.execute(statement).all()

    return [
        ForecastBed(
            id=bed.id,
            status=_enum_value(bed.status),
            room_status=_enum_value(room_status),
            building_is_active=building_is_active,
        )
        for bed, room_status, building_is_active in rows
    ]


def generate_database_occupancy_forecast(
    *,
    db: Session,
    forecast_start_date: date,
    forecast_end_date: date,
) -> OccupancyForecastResult:
    """
    Generate an occupancy forecast using live database records.

    The forecast includes:
    - Employees whose contracts overlap the forecast period.
    - Reserved and active allocations overlapping the period.
    - Hiring plans whose expected joining dates fall within the period.
    - Beds belonging to rooms and buildings.

    Bed capacity is calculated from the current bed, room, and building
    statuses. Future maintenance and status changes are not predicted.
    """

    if forecast_end_date < forecast_start_date:
        raise ValueError(
            "Forecast end date cannot be earlier than start date."
        )

    try:
        employees = _load_employees(
            db,
            forecast_start_date,
            forecast_end_date,
        )

        allocations = _load_allocations(
            db,
            forecast_start_date,
            forecast_end_date,
        )

        hiring_plans = _load_hiring_plans(
            db,
            forecast_start_date,
            forecast_end_date,
        )

        beds = _load_beds(db)

        return generate_occupancy_forecast(
            forecast_start_date=forecast_start_date,
            forecast_end_date=forecast_end_date,
            employees=employees,
            allocations=allocations,
            hiring_plans=hiring_plans,
            beds=beds,
        )

    except SQLAlchemyError as exc:
        raise ForecastDataAccessError(
            "Unable to retrieve the database records required "
            "for occupancy forecasting."
        ) from exc
