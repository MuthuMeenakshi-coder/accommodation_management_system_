
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Sequence
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ForecastEmployee:
    id: UUID
    contract_start_date: date
    contract_end_date: date | None
    employment_status: str


@dataclass(frozen=True, slots=True)
class ForecastAllocation:
    employee_id: UUID
    bed_id: UUID
    start_date: date
    end_date: date | None
    status: str


@dataclass(frozen=True, slots=True)
class ForecastHiringPlan:
    department: str
    planned_headcount: int
    expected_start_date: date
    worksite: str


@dataclass(frozen=True, slots=True)
class ForecastBed:
    id: UUID
    status: str
    room_status: str
    building_is_active: bool


@dataclass(frozen=True, slots=True)
class DailyOccupancyForecast:
    forecast_date: date
    existing_occupancy: int
    planned_hiring_demand: int
    projected_demand: int
    usable_bed_capacity: int
    available_beds: int
    shortage: int
    occupancy_percentage: Decimal


@dataclass(frozen=True, slots=True)
class OccupancyForecastResult:
    forecast_start_date: date
    forecast_end_date: date
    total_usable_beds: int
    peak_projected_demand: int
    peak_occupancy_percentage: Decimal
    maximum_shortage: int
    daily_forecasts: tuple[DailyOccupancyForecast, ...]


ACTIVE_EMPLOYMENT_STATUSES = frozenset({"active", "on_leave"})
COUNTED_ALLOCATION_STATUSES = frozenset({"reserved", "active"})
USABLE_BED_STATUSES = frozenset({"available", "occupied", "reserved"})
USABLE_ROOM_STATUSES = frozenset({"available", "occupied"})

MAX_FORECAST_DAYS = 367
ZERO_PERCENTAGE = Decimal("0.00")
PERCENTAGE_PRECISION = Decimal("0.01")


class OccupancyForecastError(ValueError):
    """Raised when forecast inputs are invalid."""


def _normalize_status(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OccupancyForecastError(
            f"{field_name} must be a non-empty string."
        )

    return value.strip().lower()


def _validate_date(value: date, field_name: str) -> None:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise OccupancyForecastError(
            f"{field_name} must be a valid date value."
        )


def _validate_date_range(
    start_date: date,
    end_date: date,
) -> None:
    _validate_date(start_date, "Forecast start date")
    _validate_date(end_date, "Forecast end date")

    if end_date < start_date:
        raise OccupancyForecastError(
            "Forecast end date cannot be earlier than start date."
        )


def _employee_is_employed_on(
    employee: ForecastEmployee,
    target_date: date,
) -> bool:
    status = _normalize_status(
        employee.employment_status,
        "employment_status",
    )

    if status not in ACTIVE_EMPLOYMENT_STATUSES:
        return False

    _validate_date(
        employee.contract_start_date,
        "Employee contract start date",
    )

    if employee.contract_end_date is not None:
        _validate_date(
            employee.contract_end_date,
            "Employee contract end date",
        )

        if employee.contract_end_date < employee.contract_start_date:
            raise OccupancyForecastError(
                f"Invalid contract dates for employee {employee.id}."
            )

    if target_date < employee.contract_start_date:
        return False

    if (
        employee.contract_end_date is not None
        and target_date > employee.contract_end_date
    ):
        return False

    return True


def _allocation_is_valid_on(
    allocation: ForecastAllocation,
    target_date: date,
) -> bool:
    status = _normalize_status(
        allocation.status,
        "allocation_status",
    )

    if status not in COUNTED_ALLOCATION_STATUSES:
        return False

    _validate_date(
        allocation.start_date,
        "Allocation start date",
    )

    if allocation.end_date is not None:
        _validate_date(
            allocation.end_date,
            "Allocation end date",
        )

        if allocation.end_date < allocation.start_date:
            raise OccupancyForecastError(
                "Allocation end date cannot be earlier than "
                "allocation start date."
            )

    if target_date < allocation.start_date:
        return False

    if (
        allocation.end_date is not None
        and target_date > allocation.end_date
    ):
        return False

    return True


def _is_bed_usable(bed: ForecastBed) -> bool:
    bed_status = _normalize_status(
        bed.status,
        "bed_status",
    )

    room_status = _normalize_status(
        bed.room_status,
        "room_status",
    )

    if not isinstance(bed.building_is_active, bool):
        raise OccupancyForecastError(
            "building_is_active must be a boolean."
        )

    return (
        bed_status in USABLE_BED_STATUSES
        and room_status in USABLE_ROOM_STATUSES
        and bed.building_is_active
    )


def _validate_hiring_plan(plan: ForecastHiringPlan) -> None:
    if (
        isinstance(plan.planned_headcount, bool)
        or not isinstance(plan.planned_headcount, int)
        or plan.planned_headcount <= 0
    ):
        raise OccupancyForecastError(
            "Hiring plan headcount must be greater than zero."
        )

    if (
        not isinstance(plan.department, str)
        or not plan.department.strip()
    ):
        raise OccupancyForecastError(
            "Hiring plan department cannot be empty."
        )

    if (
        not isinstance(plan.worksite, str)
        or not plan.worksite.strip()
    ):
        raise OccupancyForecastError(
            "Hiring plan worksite cannot be empty."
        )

    _validate_date(
        plan.expected_start_date,
        "Hiring plan expected start date",
    )


def _build_usable_bed_ids(
    beds: Sequence[ForecastBed],
) -> set[UUID]:
    seen_bed_ids: set[UUID] = set()
    usable_bed_ids: set[UUID] = set()

    for bed in beds:
        if bed.id in seen_bed_ids:
            raise OccupancyForecastError(
                f"Duplicate bed ID found: {bed.id}"
            )

        seen_bed_ids.add(bed.id)

        if _is_bed_usable(bed):
            usable_bed_ids.add(bed.id)

    return usable_bed_ids


def calculate_daily_occupancy(
    *,
    target_date: date,
    employees: Sequence[ForecastEmployee],
    allocations: Sequence[ForecastAllocation],
    hiring_plans: Sequence[ForecastHiringPlan],
    beds: Sequence[ForecastBed],
) -> DailyOccupancyForecast:
    """Calculate projected accommodation demand for one date."""

    _validate_date(target_date, "target_date")

    employees_by_id: dict[UUID, ForecastEmployee] = {}

    for employee in employees:
        if employee.id in employees_by_id:
            raise OccupancyForecastError(
                f"Duplicate employee ID found: {employee.id}"
            )

        _validate_date(
            employee.contract_start_date,
            "Employee contract start date",
        )

        if employee.contract_end_date is not None:
            _validate_date(
                employee.contract_end_date,
                "Employee contract end date",
            )

            if employee.contract_end_date < employee.contract_start_date:
                raise OccupancyForecastError(
                    f"Invalid contract dates for employee {employee.id}."
                )

        employees_by_id[employee.id] = employee

    usable_bed_ids = _build_usable_bed_ids(beds)
    allocated_employee_ids: set[UUID] = set()

    for allocation in allocations:
        if not _allocation_is_valid_on(allocation, target_date):
            continue

        employee = employees_by_id.get(allocation.employee_id)

        if employee is None:
            continue

        if not _employee_is_employed_on(employee, target_date):
            continue

        if allocation.bed_id not in usable_bed_ids:
            raise OccupancyForecastError(
                "An active allocation references an unknown or "
                f"unusable bed: {allocation.bed_id}"
            )

        if allocation.employee_id in allocated_employee_ids:
            raise OccupancyForecastError(
                "An employee has multiple counted allocations on "
                f"{target_date}: {allocation.employee_id}"
            )

        allocated_employee_ids.add(allocation.employee_id)

    existing_occupancy = len(allocated_employee_ids)
    planned_hiring_demand = 0

    for plan in hiring_plans:
        _validate_hiring_plan(plan)

        if target_date >= plan.expected_start_date:
            planned_hiring_demand += plan.planned_headcount

    usable_bed_capacity = len(usable_bed_ids)
    projected_demand = existing_occupancy + planned_hiring_demand

    available_beds = max(
        usable_bed_capacity - projected_demand,
        0,
    )

    shortage = max(
        projected_demand - usable_bed_capacity,
        0,
    )

    if usable_bed_capacity > 0:
        occupancy_percentage = (
            Decimal(projected_demand)
            / Decimal(usable_bed_capacity)
            * Decimal("100")
        )
    else:
        occupancy_percentage = ZERO_PERCENTAGE

    return DailyOccupancyForecast(
        forecast_date=target_date,
        existing_occupancy=existing_occupancy,
        planned_hiring_demand=planned_hiring_demand,
        projected_demand=projected_demand,
        usable_bed_capacity=usable_bed_capacity,
        available_beds=available_beds,
        shortage=shortage,
        occupancy_percentage=occupancy_percentage.quantize(
            PERCENTAGE_PRECISION
        ),
    )


def generate_occupancy_forecast(
    *,
    forecast_start_date: date,
    forecast_end_date: date,
    employees: Sequence[ForecastEmployee],
    allocations: Sequence[ForecastAllocation],
    hiring_plans: Sequence[ForecastHiringPlan],
    beds: Sequence[ForecastBed],
) -> OccupancyForecastResult:
    """Generate a daily occupancy forecast over an inclusive date range."""

    _validate_date_range(
        forecast_start_date,
        forecast_end_date,
    )

    if (forecast_end_date - forecast_start_date).days > (
        MAX_FORECAST_DAYS - 1
    ):
        raise OccupancyForecastError(
            "Forecast range cannot exceed 367 calendar days."
        )

    daily_forecasts: list[DailyOccupancyForecast] = []
    current_date = forecast_start_date

    while current_date <= forecast_end_date:
        daily_forecast = calculate_daily_occupancy(
            target_date=current_date,
            employees=employees,
            allocations=allocations,
            hiring_plans=hiring_plans,
            beds=beds,
        )

        daily_forecasts.append(daily_forecast)
        current_date += timedelta(days=1)

    total_usable_beds = (
        daily_forecasts[0].usable_bed_capacity
        if daily_forecasts
        else 0
    )

    peak_projected_demand = max(
        (item.projected_demand for item in daily_forecasts),
        default=0,
    )

    peak_occupancy_percentage = max(
        (item.occupancy_percentage for item in daily_forecasts),
        default=ZERO_PERCENTAGE,
    )

    maximum_shortage = max(
        (item.shortage for item in daily_forecasts),
        default=0,
    )

    return OccupancyForecastResult(
        forecast_start_date=forecast_start_date,
        forecast_end_date=forecast_end_date,
        total_usable_beds=total_usable_beds,
        peak_projected_demand=peak_projected_demand,
        peak_occupancy_percentage=peak_occupancy_percentage,
        maximum_shortage=maximum_shortage,
        daily_forecasts=tuple(daily_forecasts),
    )
