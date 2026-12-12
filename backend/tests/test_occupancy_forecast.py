
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.ai.occupancy_forecast import (
    ForecastAllocation,
    ForecastBed,
    ForecastEmployee,
    ForecastHiringPlan,
    OccupancyForecastError,
    calculate_daily_occupancy,
    generate_occupancy_forecast,
)


FORECAST_DATE = date(2026, 12, 20)


def make_employee(
    *,
    employee_id=None,
    contract_start_date=date(2026, 1, 1),
    contract_end_date=None,
    employment_status="active",
):
    return ForecastEmployee(
        id=employee_id or uuid4(),
        contract_start_date=contract_start_date,
        contract_end_date=contract_end_date,
        employment_status=employment_status,
    )


def make_allocation(
    employee_id,
    *,
    bed_id=None,
    start_date=date(2026, 1, 1),
    end_date=None,
    status="active",
):
    return ForecastAllocation(
        employee_id=employee_id,
        bed_id=bed_id or uuid4(),
        start_date=start_date,
        end_date=end_date,
        status=status,
    )


def make_bed(
    *,
    bed_id=None,
    status="available",
    room_status="available",
    building_is_active=True,
):
    return ForecastBed(
        id=bed_id or uuid4(),
        status=status,
        room_status=room_status,
        building_is_active=building_is_active,
    )


def make_hiring_plan(
    *,
    planned_headcount=3,
    expected_start_date=FORECAST_DATE,
    department="Engineering",
    worksite="Main Office",
):
    return ForecastHiringPlan(
        department=department,
        planned_headcount=planned_headcount,
        expected_start_date=expected_start_date,
        worksite=worksite,
    )


def test_empty_accommodation_returns_zero_occupancy():
    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[],
        allocations=[],
        hiring_plans=[],
        beds=[],
    )

    assert result.existing_occupancy == 0
    assert result.planned_hiring_demand == 0
    assert result.projected_demand == 0
    assert result.usable_bed_capacity == 0
    assert result.available_beds == 0
    assert result.shortage == 0
    assert result.occupancy_percentage == Decimal("0.00")


def test_active_employee_with_valid_allocation_counts_as_occupied():
    employee = make_employee()
    bed = make_bed()

    allocation = make_allocation(
        employee.id,
        bed_id=bed.id,
    )

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[employee],
        allocations=[allocation],
        hiring_plans=[],
        beds=[bed, make_bed()],
    )

    assert result.existing_occupancy == 1
    assert result.projected_demand == 1
    assert result.usable_bed_capacity == 2
    assert result.available_beds == 1
    assert result.shortage == 0
    assert result.occupancy_percentage == Decimal("50.00")


def test_reserved_allocation_counts_towards_occupancy():
    employee = make_employee()
    bed = make_bed()

    allocation = make_allocation(
        employee.id,
        bed_id=bed.id,
        status="reserved",
    )

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[employee],
        allocations=[allocation],
        hiring_plans=[],
        beds=[bed],
    )

    assert result.existing_occupancy == 1
    assert result.available_beds == 0


@pytest.mark.parametrize(
    "employment_status",
    ["resigned", "terminated", "inactive"],
)
def test_inactive_employment_status_does_not_count(
    employment_status,
):
    employee = make_employee(
        employment_status=employment_status,
    )
    bed = make_bed()

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[employee],
        allocations=[
            make_allocation(employee.id, bed_id=bed.id)
        ],
        hiring_plans=[],
        beds=[bed],
    )

    assert result.existing_occupancy == 0
    assert result.projected_demand == 0


def test_employee_outside_contract_period_does_not_count():
    employee = make_employee(
        contract_start_date=FORECAST_DATE + timedelta(days=1),
    )
    bed = make_bed()

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[employee],
        allocations=[
            make_allocation(employee.id, bed_id=bed.id)
        ],
        hiring_plans=[],
        beds=[bed],
    )

    assert result.existing_occupancy == 0


def test_allocation_outside_valid_date_range_does_not_count():
    employee = make_employee()
    bed = make_bed()

    allocation = make_allocation(
        employee.id,
        bed_id=bed.id,
        start_date=FORECAST_DATE + timedelta(days=1),
    )

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[employee],
        allocations=[allocation],
        hiring_plans=[],
        beds=[bed],
    )

    assert result.existing_occupancy == 0


def test_allocation_to_usable_bed_is_counted():
    employee = make_employee()
    bed = make_bed()

    allocation = make_allocation(
        employee.id,
        bed_id=bed.id,
    )

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[employee],
        allocations=[allocation],
        hiring_plans=[],
        beds=[bed],
    )

    assert result.existing_occupancy == 1
    assert result.usable_bed_capacity == 1


@pytest.mark.parametrize(
    "bed",
    [
        make_bed(status="under_maintenance"),
        make_bed(room_status="under_maintenance"),
        make_bed(building_is_active=False),
        make_bed(status="inactive"),
    ],
)
def test_allocation_to_unusable_bed_is_rejected(bed):
    employee = make_employee()

    allocation = make_allocation(
        employee.id,
        bed_id=bed.id,
    )

    with pytest.raises(OccupancyForecastError):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[employee],
            allocations=[allocation],
            hiring_plans=[],
            beds=[bed],
        )


def test_allocation_referencing_unknown_bed_is_rejected():
    employee = make_employee()

    allocation = make_allocation(
        employee.id,
        bed_id=uuid4(),
    )

    with pytest.raises(OccupancyForecastError):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[employee],
            allocations=[allocation],
            hiring_plans=[],
            beds=[make_bed()],
        )


def test_hiring_demand_starts_on_expected_start_date():
    plan = make_hiring_plan(
        planned_headcount=3,
        expected_start_date=FORECAST_DATE,
    )

    beds = [make_bed(), make_bed(), make_bed()]

    before_start = calculate_daily_occupancy(
        target_date=FORECAST_DATE - timedelta(days=1),
        employees=[],
        allocations=[],
        hiring_plans=[plan],
        beds=beds,
    )

    on_start = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[],
        allocations=[],
        hiring_plans=[plan],
        beds=beds,
    )

    assert before_start.planned_hiring_demand == 0
    assert on_start.planned_hiring_demand == 3
    assert on_start.projected_demand == 3


def test_bed_shortage_is_calculated_correctly():
    plan = make_hiring_plan(planned_headcount=3)

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[],
        allocations=[],
        hiring_plans=[plan],
        beds=[make_bed(), make_bed()],
    )

    assert result.usable_bed_capacity == 2
    assert result.projected_demand == 3
    assert result.available_beds == 0
    assert result.shortage == 1
    assert result.occupancy_percentage == Decimal("150.00")


def test_unusable_beds_are_excluded_from_capacity():
    beds = [
        make_bed(status="available"),
        make_bed(status="under_maintenance"),
        make_bed(room_status="under_maintenance"),
        make_bed(building_is_active=False),
        make_bed(status="inactive"),
    ]

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[],
        allocations=[],
        hiring_plans=[],
        beds=beds,
    )

    assert result.usable_bed_capacity == 1
    assert result.available_beds == 1


def test_multiple_allocations_for_same_employee_are_rejected():
    employee = make_employee()
    bed_one = make_bed()
    bed_two = make_bed()

    allocations = [
        make_allocation(employee.id, bed_id=bed_one.id),
        make_allocation(employee.id, bed_id=bed_two.id),
    ]

    with pytest.raises(
        OccupancyForecastError,
        match="multiple counted allocations",
    ):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[employee],
            allocations=allocations,
            hiring_plans=[],
            beds=[bed_one, bed_two],
        )


def test_duplicate_employee_ids_are_rejected():
    employee_id = uuid4()

    employees = [
        make_employee(employee_id=employee_id),
        make_employee(employee_id=employee_id),
    ]

    with pytest.raises(
        OccupancyForecastError,
        match="Duplicate employee ID",
    ):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=employees,
            allocations=[],
            hiring_plans=[],
            beds=[],
        )


def test_duplicate_usable_bed_ids_are_rejected():
    bed_id = uuid4()

    beds = [
        make_bed(bed_id=bed_id),
        make_bed(bed_id=bed_id),
    ]

    with pytest.raises(
        OccupancyForecastError,
        match="Duplicate bed ID",
    ):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[],
            allocations=[],
            hiring_plans=[],
            beds=beds,
        )


def test_duplicate_unusable_bed_ids_are_rejected():
    duplicate_id = uuid4()

    beds = [
        make_bed(
            bed_id=duplicate_id,
            status="under_maintenance",
        ),
        make_bed(
            bed_id=duplicate_id,
            status="under_maintenance",
        ),
    ]

    with pytest.raises(
        OccupancyForecastError,
        match="Duplicate bed ID",
    ):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[],
            allocations=[],
            hiring_plans=[],
            beds=beds,
        )


def test_zero_capacity_with_demand_does_not_divide_by_zero():
    plan = make_hiring_plan(planned_headcount=2)

    result = calculate_daily_occupancy(
        target_date=FORECAST_DATE,
        employees=[],
        allocations=[],
        hiring_plans=[plan],
        beds=[],
    )

    assert result.projected_demand == 2
    assert result.usable_bed_capacity == 0
    assert result.shortage == 2
    assert result.occupancy_percentage == Decimal("0.00")


def test_forecast_generates_all_dates_inclusive():
    start_date = date(2026, 12, 20)
    end_date = date(2026, 12, 22)

    result = generate_occupancy_forecast(
        forecast_start_date=start_date,
        forecast_end_date=end_date,
        employees=[],
        allocations=[],
        hiring_plans=[],
        beds=[make_bed()],
    )

    assert len(result.daily_forecasts) == 3
    assert result.daily_forecasts[0].forecast_date == start_date
    assert result.daily_forecasts[-1].forecast_date == end_date
    assert result.total_usable_beds == 1


def test_forecast_calculates_peak_demand_and_shortage():
    plan = make_hiring_plan(
        planned_headcount=3,
        expected_start_date=date(2026, 12, 21),
    )

    result = generate_occupancy_forecast(
        forecast_start_date=date(2026, 12, 20),
        forecast_end_date=date(2026, 12, 22),
        employees=[],
        allocations=[],
        hiring_plans=[plan],
        beds=[make_bed(), make_bed()],
    )

    assert result.peak_projected_demand == 3
    assert result.peak_occupancy_percentage == Decimal("150.00")
    assert result.maximum_shortage == 1

    assert result.daily_forecasts[0].projected_demand == 0
    assert result.daily_forecasts[1].projected_demand == 3
    assert result.daily_forecasts[2].projected_demand == 3


def test_end_date_before_start_date_is_rejected():
    with pytest.raises(
        OccupancyForecastError,
        match="cannot be earlier",
    ):
        generate_occupancy_forecast(
            forecast_start_date=date(2026, 12, 22),
            forecast_end_date=date(2026, 12, 20),
            employees=[],
            allocations=[],
            hiring_plans=[],
            beds=[],
        )


def test_forecast_range_longer_than_367_days_is_rejected():
    start_date = date(2026, 1, 1)
    end_date = start_date + timedelta(days=367)

    with pytest.raises(
        OccupancyForecastError,
        match="cannot exceed 367",
    ):
        generate_occupancy_forecast(
            forecast_start_date=start_date,
            forecast_end_date=end_date,
            employees=[],
            allocations=[],
            hiring_plans=[],
            beds=[],
        )


@pytest.mark.parametrize(
    "headcount",
    [0, -1],
)
def test_invalid_hiring_plan_headcount_is_rejected(headcount):
    plan = make_hiring_plan(planned_headcount=headcount)

    with pytest.raises(
        OccupancyForecastError,
        match="headcount must be greater than zero",
    ):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[],
            allocations=[],
            hiring_plans=[plan],
            beds=[],
        )


def test_empty_hiring_plan_department_is_rejected():
    plan = make_hiring_plan(department="   ")

    with pytest.raises(
        OccupancyForecastError,
        match="department cannot be empty",
    ):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[],
            allocations=[],
            hiring_plans=[plan],
            beds=[],
        )


def test_empty_hiring_plan_worksite_is_rejected():
    plan = make_hiring_plan(worksite="   ")

    with pytest.raises(
        OccupancyForecastError,
        match="worksite cannot be empty",
    ):
        calculate_daily_occupancy(
            target_date=FORECAST_DATE,
            employees=[],
            allocations=[],
            hiring_plans=[plan],
            beds=[],
        )
