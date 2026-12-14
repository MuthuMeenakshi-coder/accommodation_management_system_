
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.v1.finance import calculate_rent


class FakeAllocation:
    def __init__(
        self,
        *,
        start_date,
        end_date=None,
        check_in=None,
        check_out=None,
    ):
        self.start_date = start_date
        self.end_date = end_date
        self.actual_check_in = check_in or datetime(
            start_date.year,
            start_date.month,
            start_date.day,
            tzinfo=timezone.utc,
        )
        self.actual_check_out = check_out


def _rent(allocation, start, end, monthly=Decimal("6000.00")):
    return calculate_rent(
        allocation=allocation,
        period_start=start,
        period_end=end,
        monthly_rent=monthly,
    )


def test_full_month_charge():
    allocation = FakeAllocation(
        start_date=date(2025, 1, 1),
        check_in=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )

    total, charged, amount = _rent(
        allocation,
        date(2025, 1, 1),
        date(2025, 1, 31),
    )

    assert total == 31
    assert charged == 31
    assert amount == Decimal("6000.00")


def test_partial_month_charge():
    allocation = FakeAllocation(
        start_date=date(2025, 1, 1),
        check_in=datetime(2025, 1, 16, tzinfo=timezone.utc),
    )

    total, charged, amount = _rent(
        allocation,
        date(2025, 1, 1),
        date(2025, 1, 31),
    )

    assert total == 31
    assert charged == 16
    assert amount == Decimal("3096.77")


def test_same_day_check_in_and_check_out_charges_one_day():
    allocation = FakeAllocation(
        start_date=date(2025, 3, 10),
        check_in=datetime(2025, 3, 10, 9, 0, tzinfo=timezone.utc),
        check_out=datetime(2025, 3, 10, 18, 0, tzinfo=timezone.utc),
    )

    total, charged, amount = _rent(
        allocation,
        date(2025, 3, 1),
        date(2025, 3, 31),
    )

    assert charged == 1
    assert amount == Decimal("193.55")


def test_february_non_leap_year():
    allocation = FakeAllocation(
        start_date=date(2025, 2, 1),
        check_in=datetime(2025, 2, 1, tzinfo=timezone.utc),
    )

    total, charged, amount = _rent(
        allocation,
        date(2025, 2, 1),
        date(2025, 2, 28),
    )

    assert total == 28
    assert charged == 28
    assert amount == Decimal("6000.00")


def test_february_leap_year():
    allocation = FakeAllocation(
        start_date=date(2028, 2, 1),
        check_in=datetime(2028, 2, 1, tzinfo=timezone.utc),
    )

    total, charged, amount = _rent(
        allocation,
        date(2028, 2, 1),
        date(2028, 2, 29),
    )

    assert total == 29
    assert charged == 29
    assert amount == Decimal("6000.00")


def test_mid_month_transfer_segments_sum_to_full_month():
    first = FakeAllocation(
        start_date=date(2025, 6, 1),
        end_date=date(2025, 6, 15),
        check_in=datetime(2025, 6, 1, tzinfo=timezone.utc),
        check_out=datetime(2025, 6, 15, tzinfo=timezone.utc),
    )

    second = FakeAllocation(
        start_date=date(2025, 6, 16),
        end_date=None,
        check_in=datetime(2025, 6, 16, tzinfo=timezone.utc),
    )

    _, first_charged, first_amount = _rent(
        first,
        date(2025, 6, 1),
        date(2025, 6, 30),
    )

    _, second_charged, second_amount = _rent(
        second,
        date(2025, 6, 1),
        date(2025, 6, 30),
    )

    assert first_charged == 15
    assert second_charged == 15
    assert first_amount + second_amount == Decimal("6000.00")


def test_out_of_period_allocation_charges_nothing():
    allocation = FakeAllocation(
        start_date=date(2025, 1, 1),
        end_date=date(2025, 1, 20),
    )

    total, charged, amount = _rent(
        allocation,
        date(2025, 2, 1),
        date(2025, 2, 28),
    )

    assert total == 28
    assert charged == 0
    assert amount == Decimal("0.00")


def test_duplicate_statement_generation_returns_conflict(
    client,
    helpers,
):
    chain = helpers.make_property_chain(bed_count=1)
    employee = helpers.make_employee()
    admin = helpers.make_user(role="admin")
    headers = helpers.login_headers(admin, client)

    today = date.today()

    helpers.make_allocation(
        employee_id=employee["id"],
        bed_id=chain["bed_ids"][0],
        start_date=today - timedelta(days=5),
        end_date=None,
        status="active",
        checked_in=True,
    )

    from app.database.session import SessionLocal
    from sqlalchemy import select

    from app.models.allocation import Allocation

    with SessionLocal() as db:
        allocation = db.scalar(
            select(Allocation).where(
                Allocation.employee_id == employee["id"]
            )
        )
        allocation_id = allocation.id

    period_start = today.replace(day=1)
    next_month = (
        period_start.replace(day=28) + timedelta(days=4)
    )
    period_end = next_month - timedelta(
        days=next_month.day
    )

    payload = {
        "allocation_id": str(allocation_id),
        "employee_id": str(employee["id"]),
        "billing_period_start": period_start.isoformat(),
        "billing_period_end": period_end.isoformat(),
        "monthly_rent": "6000.00",
    }

    first = client.post(
        "/api/v1/finance/statements",
        json=payload,
        headers=headers,
    )

    assert first.status_code == 201, first.text

    duplicate = client.post(
        "/api/v1/finance/statements",
        json=payload,
        headers=headers,
    )

    assert duplicate.status_code == 409

    from app.models.finance import RentStatement

    with SessionLocal() as db:
        statements = db.scalars(
            select(RentStatement).where(
                RentStatement.allocation_id == allocation_id
            )
        ).all()

        for statement in statements:
            db.delete(statement)

        db.commit()
