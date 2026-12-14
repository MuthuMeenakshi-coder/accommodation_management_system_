
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.employee import Employee
from app.models.user import User


def _register_payload(helpers, email, employee_code=None):
    payload = {
        "email": email,
        "password": "StrongPassword@123",
        "full_name": "Linked Resident",
    }

    if employee_code is not None:
        payload["employee_code"] = employee_code

    return payload


def _cleanup_user(email: str) -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            db.delete(user)
            db.commit()


def test_register_links_employee_by_code(client, helpers):
    employee = helpers.make_employee()
    email = f"reg_{helpers.unique_suffix()}@example.com"

    response = client.post(
        "/api/v1/auth/register",
        json=_register_payload(
            helpers,
            email,
            employee_code=employee["employee_code"],
        ),
    )

    assert response.status_code == 201

    with SessionLocal() as db:
        linked = db.get(Employee, employee["id"])
        assert linked.user_id is not None

    _cleanup_user(email)


def test_register_rejects_unknown_employee_code(client, helpers):
    response = client.post(
        "/api/v1/auth/register",
        json=_register_payload(
            helpers,
            f"reg_{helpers.unique_suffix()}@example.com",
            employee_code="DOES-NOT-EXIST",
        ),
    )

    assert response.status_code == 422
    assert (
        response.json()["detail"]["code"] == "EMPLOYEE_NOT_FOUND"
    )


def test_register_rejects_already_linked_employee(client, helpers):
    employee = helpers.make_employee()
    holder = helpers.make_user(role="resident")
    helpers.link_employee_user(employee["id"], holder["id"])

    response = client.post(
        "/api/v1/auth/register",
        json=_register_payload(
            helpers,
            f"reg_{helpers.unique_suffix()}@example.com",
            employee_code=employee["employee_code"],
        ),
    )

    assert response.status_code == 409
    assert (
        response.json()["detail"]["code"]
        == "EMPLOYEE_ALREADY_LINKED"
    )


def test_register_links_employee_by_matching_email(client, helpers):
    employee = helpers.make_employee()
    email = employee["email"]

    response = client.post(
        "/api/v1/auth/register",
        json=_register_payload(helpers, email),
    )

    assert response.status_code == 201

    with SessionLocal() as db:
        linked = db.get(Employee, employee["id"])
        assert linked.user_id is not None

    _cleanup_user(email)
