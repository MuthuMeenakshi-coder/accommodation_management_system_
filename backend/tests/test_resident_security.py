
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.finance import RentStatement


def _statement_headers(client, helpers):
    chain = helpers.make_property_chain(bed_count=2)
    employee = helpers.make_employee()
    other_employee = helpers.make_employee()

    user = helpers.make_user(role="resident")
    other_user = helpers.make_user(role="resident")

    helpers.link_employee_user(employee["id"], user["id"])
    helpers.link_employee_user(other_employee["id"], other_user["id"])

    today = date.today()

    own_allocation = helpers.make_allocation(
        employee_id=employee["id"],
        bed_id=chain["bed_ids"][0],
        start_date=today - timedelta(days=5),
        end_date=None,
        status="active",
        checked_in=True,
    )

    other_allocation = helpers.make_allocation(
        employee_id=other_employee["id"],
        bed_id=chain["bed_ids"][1],
        start_date=today - timedelta(days=5),
        end_date=None,
        status="active",
        checked_in=True,
    )

    headers = helpers.login_headers(user, client)

    return {
        "headers": headers,
        "own_allocation_id": own_allocation,
        "other_allocation_id": other_allocation,
        "own_employee_id": employee["id"],
        "other_employee_id": other_employee["id"],
    }


def _seed_statement(allocation_id, employee_id) -> str:
    period_start = date.today().replace(day=1)
    period_end = period_start + timedelta(days=27)

    with SessionLocal() as db:
        statement = RentStatement(
            allocation_id=allocation_id,
            employee_id=employee_id,
            billing_period_start=period_start,
            billing_period_end=period_end,
            monthly_rent=Decimal("6000.00"),
            total_days=28,
            charged_days=28,
            amount_due=Decimal("6000.00"),
            status="generated",
        )
        db.add(statement)
        db.commit()

        statement_id = statement.id

    return str(statement_id)


def _cleanup_statement(statement_id: str) -> None:
    import uuid as uuid_module

    with SessionLocal() as db:
        statement = db.get(
            RentStatement,
            uuid_module.UUID(statement_id),
        )
        if statement is not None:
            db.delete(statement)
            db.commit()


def test_resident_cannot_access_employee_endpoints(client, helpers):
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    response = client.get(
        "/api/v1/employees",
        headers=headers,
    )

    assert response.status_code == 403


def test_resident_cannot_create_users(client, helpers):
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    response = client.post(
        "/api/v1/users",
        json={
            "email": f"mgr_{helpers.unique_suffix()}@example.com",
            "password": "StrongPassword@123",
            "full_name": "Should Not Exist",
            "role": "accommodation_manager",
        },
        headers=headers,
    )

    assert response.status_code == 403


def test_unlinked_resident_cannot_list_allocations(client, helpers):
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    response = client.get(
        "/api/v1/allocations",
        headers=headers,
    )

    assert response.status_code == 403
    assert (
        response.json()["detail"]["code"]
        == "EMPLOYEE_PROFILE_NOT_LINKED"
    )


def test_linked_resident_lists_only_own_statements(client, helpers):
    context = _statement_headers(client, helpers)

    own_id = _seed_statement(
        context["own_allocation_id"],
        context["own_employee_id"],
    )
    other_id = _seed_statement(
        context["other_allocation_id"],
        context["other_employee_id"],
    )

    try:
        listing = client.get(
            "/api/v1/finance/statements",
            headers=context["headers"],
        )

        assert listing.status_code == 200

        listed_ids = {
            row["id"] for row in listing.json()
        }

        assert own_id in listed_ids
        assert other_id not in listed_ids

        own = client.get(
            f"/api/v1/finance/statements/{own_id}",
            headers=context["headers"],
        )
        assert own.status_code == 200

        other = client.get(
            f"/api/v1/finance/statements/{other_id}",
            headers=context["headers"],
        )
        assert other.status_code == 403

    finally:
        _cleanup_statement(own_id)
        _cleanup_statement(other_id)
