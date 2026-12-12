
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError

from app.ai.forecasting_service import (
    ForecastDataAccessError,
    _load_allocations,
    _load_beds,
    _load_employees,
    _load_hiring_plans,
    generate_database_occupancy_forecast,
)
from app.models.enums import (
    AllocationStatus,
    BedStatus,
    EmploymentStatus,
    RoomStatus,
)


FORECAST_START = date(2026, 12, 12)
FORECAST_END = date(2027, 1, 12)
JOINING_DATE = date(2026, 12, 20)


def make_employee(
    *,
    employee_id=None,
    contract_start_date=date(2026, 1, 1),
    contract_end_date=None,
    employment_status=EmploymentStatus.ACTIVE,
):
    return SimpleNamespace(
        id=employee_id or uuid4(),
        contract_start_date=contract_start_date,
        contract_end_date=contract_end_date,
        employment_status=employment_status,
    )


def make_allocation(
    *,
    employee_id=None,
    bed_id=None,
    start_date=date(2026, 1, 1),
    end_date=None,
    status=AllocationStatus.ACTIVE,
):
    return SimpleNamespace(
        employee_id=employee_id or uuid4(),
        bed_id=bed_id or uuid4(),
        start_date=start_date,
        end_date=end_date,
        status=status,
    )


def make_hiring_plan(
    *,
    department="Engineering",
    planned_headcount=3,
    expected_start_date=JOINING_DATE,
    worksite="Main Office",
):
    return SimpleNamespace(
        department=department,
        planned_headcount=planned_headcount,
        expected_start_date=expected_start_date,
        worksite=worksite,
    )


def make_bed_row(
    *,
    bed_id=None,
    bed_status=BedStatus.AVAILABLE,
    room_status=RoomStatus.AVAILABLE,
    building_is_active=True,
):
    bed = SimpleNamespace(
        id=bed_id or uuid4(),
        status=bed_status,
    )

    return bed, room_status, building_is_active


def scalar_result(records):
    result = Mock()
    result.all.return_value = records
    return result


def test_load_employees_maps_database_records():
    employee_id = uuid4()

    employee = make_employee(
        employee_id=employee_id,
        employment_status=EmploymentStatus.ACTIVE,
    )

    db = Mock()
    db.scalars.return_value = scalar_result([employee])

    result = _load_employees(
        db,
        FORECAST_START,
        FORECAST_END,
    )

    assert len(result) == 1
    assert result[0].id == employee_id
    assert result[0].contract_start_date == date(2026, 1, 1)
    assert result[0].contract_end_date is None
    assert result[0].employment_status == "active"

    db.scalars.assert_called_once()


def test_load_employees_normalizes_enum_status():
    employee = make_employee(
        employment_status=EmploymentStatus.ON_LEAVE,
    )

    db = Mock()
    db.scalars.return_value = scalar_result([employee])

    result = _load_employees(
        db,
        FORECAST_START,
        FORECAST_END,
    )

    assert result[0].employment_status == "on_leave"


def test_load_allocations_maps_database_records():
    employee_id = uuid4()
    bed_id = uuid4()

    allocation = make_allocation(
        employee_id=employee_id,
        bed_id=bed_id,
        status=AllocationStatus.RESERVED,
    )

    db = Mock()
    db.scalars.return_value = scalar_result([allocation])

    result = _load_allocations(
        db,
        FORECAST_START,
        FORECAST_END,
    )

    assert len(result) == 1
    assert result[0].employee_id == employee_id
    assert result[0].bed_id == bed_id
    assert result[0].start_date == date(2026, 1, 1)
    assert result[0].end_date is None
    assert result[0].status == "reserved"

    db.scalars.assert_called_once()


def test_load_hiring_plans_maps_database_records():
    plan = make_hiring_plan(
        department="Engineering",
        planned_headcount=3,
        expected_start_date=JOINING_DATE,
        worksite="Main Office",
    )

    db = Mock()
    db.scalars.return_value = scalar_result([plan])

    result = _load_hiring_plans(
        db,
        FORECAST_START,
        FORECAST_END,
    )

    assert len(result) == 1
    assert result[0].department == "Engineering"
    assert result[0].planned_headcount == 3
    assert result[0].expected_start_date == JOINING_DATE
    assert result[0].worksite == "Main Office"

    db.scalars.assert_called_once()


def test_load_beds_maps_joined_database_records():
    bed_id = uuid4()

    db = Mock()
    db.execute.return_value.all.return_value = [
        make_bed_row(
            bed_id=bed_id,
            bed_status=BedStatus.AVAILABLE,
            room_status=RoomStatus.AVAILABLE,
            building_is_active=True,
        )
    ]

    result = _load_beds(db)

    assert len(result) == 1
    assert result[0].id == bed_id
    assert result[0].status == "available"
    assert result[0].room_status == "available"
    assert result[0].building_is_active is True

    db.execute.assert_called_once()


def test_load_beds_preserves_inactive_building_status():
    db = Mock()
    db.execute.return_value.all.return_value = [
        make_bed_row(building_is_active=False)
    ]

    result = _load_beds(db)

    assert len(result) == 1
    assert result[0].building_is_active is False


def test_generate_database_forecast_combines_all_database_records():
    employee_id = uuid4()
    bed_id = uuid4()

    employee = make_employee(
        employee_id=employee_id,
        employment_status=EmploymentStatus.ACTIVE,
    )

    allocation = make_allocation(
        employee_id=employee_id,
        bed_id=bed_id,
        status=AllocationStatus.ACTIVE,
    )

    hiring_plan = make_hiring_plan(
        planned_headcount=3,
        expected_start_date=JOINING_DATE,
    )

    bed_rows = [
        make_bed_row(bed_id=bed_id),
        make_bed_row(),
    ]

    db = Mock()

    db.scalars.side_effect = [
        scalar_result([employee]),
        scalar_result([allocation]),
        scalar_result([hiring_plan]),
    ]

    db.execute.return_value.all.return_value = bed_rows

    result = generate_database_occupancy_forecast(
        db=db,
        forecast_start_date=FORECAST_START,
        forecast_end_date=FORECAST_END,
    )

    assert result.forecast_start_date == FORECAST_START
    assert result.forecast_end_date == FORECAST_END
    assert result.total_usable_beds == 2

    before_hiring = result.daily_forecasts[
        (JOINING_DATE - FORECAST_START).days - 1
    ]

    on_hiring_date = result.daily_forecasts[
        (JOINING_DATE - FORECAST_START).days
    ]

    assert before_hiring.existing_occupancy == 1
    assert before_hiring.planned_hiring_demand == 0
    assert before_hiring.projected_demand == 1

    assert on_hiring_date.existing_occupancy == 1
    assert on_hiring_date.planned_hiring_demand == 3
    assert on_hiring_date.projected_demand == 4
    assert on_hiring_date.usable_bed_capacity == 2
    assert on_hiring_date.shortage == 2
    assert on_hiring_date.occupancy_percentage == Decimal("200.00")

    assert result.peak_projected_demand == 4
    assert result.maximum_shortage == 2

    assert db.scalars.call_count == 3
    db.execute.assert_called_once()


def test_database_forecast_with_no_records_returns_zero_occupancy():
    db = Mock()

    db.scalars.side_effect = [
        scalar_result([]),
        scalar_result([]),
        scalar_result([]),
    ]

    db.execute.return_value.all.return_value = []

    result = generate_database_occupancy_forecast(
        db=db,
        forecast_start_date=FORECAST_START,
        forecast_end_date=FORECAST_END,
    )

    assert result.total_usable_beds == 0
    assert result.peak_projected_demand == 0
    assert result.maximum_shortage == 0
    assert result.peak_occupancy_percentage == Decimal("0.00")

    assert all(
        item.projected_demand == 0
        for item in result.daily_forecasts
    )


def test_database_forecast_rejects_end_date_before_start_date():
    db = Mock()

    with pytest.raises(
        ValueError,
        match="cannot be earlier",
    ):
        generate_database_occupancy_forecast(
            db=db,
            forecast_start_date=FORECAST_END,
            forecast_end_date=FORECAST_START,
        )

    db.scalars.assert_not_called()
    db.execute.assert_not_called()


def test_database_query_errors_are_wrapped():
    db = Mock()

    db.scalars.side_effect = OperationalError(
        "SELECT",
        {},
        Exception("Database connection failed"),
    )

    with pytest.raises(
        ForecastDataAccessError,
        match="Unable to retrieve the database records",
    ) as exc_info:
        generate_database_occupancy_forecast(
            db=db,
            forecast_start_date=FORECAST_START,
            forecast_end_date=FORECAST_END,
        )

    assert isinstance(
        exc_info.value.__cause__,
        OperationalError,
    )


def test_bed_query_errors_are_wrapped():
    db = Mock()

    db.scalars.side_effect = [
        scalar_result([]),
        scalar_result([]),
        scalar_result([]),
    ]

    db.execute.side_effect = OperationalError(
        "SELECT",
        {},
        Exception("Bed query failed"),
    )

    with pytest.raises(ForecastDataAccessError):
        generate_database_occupancy_forecast(
            db=db,
            forecast_start_date=FORECAST_START,
            forecast_end_date=FORECAST_END,
        )
