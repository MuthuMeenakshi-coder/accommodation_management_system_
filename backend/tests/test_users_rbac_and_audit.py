from datetime import date, timedelta
from decimal import Decimal
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import create_access_token, hash_password
from app.database.session import SessionLocal
from app.models.allocation import Allocation
from app.models.enums import UserRole
from app.models.finance import RentStatement
from app.models.hiring_plan import HiringPlan
from app.models.user import User


def _unique_email(prefix: str = "rbac") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}@example.com"


def _get_or_create_admin(created_users: list) -> dict:
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == UserRole.ADMIN))
        if admin is None:
            admin = User(
                email=_unique_email("primary_admin"),
                full_name="Primary Test Admin",
                password_hash=hash_password("AdminPass@12345"),
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            created_users.append(admin.id)
        return {
            "id": admin.id,
            "email": admin.email,
            "headers": {"Authorization": f"Bearer {create_access_token(admin.id)}"},
        }


@pytest.fixture
def rbac_cleanup():
    user_ids: list[uuid.UUID] = []
    hiring_plan_ids: list[uuid.UUID] = []
    yield {"user_ids": user_ids, "hiring_plan_ids": hiring_plan_ids}

    with SessionLocal() as db:
        for hp_id in hiring_plan_ids:
            hp = db.get(HiringPlan, hp_id)
            if hp is not None:
                db.delete(hp)
        db.commit()

        for uid in user_ids:
            u = db.get(User, uid)
            if u is not None:
                db.delete(u)
        db.commit()


def test_single_admin_restriction_api_and_db(client: TestClient, rbac_cleanup):
    admin = _get_or_create_admin(rbac_cleanup["user_ids"])

    # 1. API rejects creating a second Admin via POST /users
    resp = client.post(
        "/api/v1/users",
        json={
            "email": _unique_email("second_admin"),
            "password": "StrongPassword@123",
            "full_name": "Second Admin",
            "role": "admin",
        },
        headers=admin["headers"],
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "SINGLE_ADMIN_RESTRICTION"

    # 2. DB partial unique index rejects inserting a second Admin directly
    with SessionLocal() as db:
        second = User(
            email=_unique_email("db_admin"),
            full_name="DB Second Admin",
            password_hash=hash_password("StrongPassword@123"),
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add(second)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    # 3. Cannot demote or deactivate the primary Admin
    demote = client.patch(
        f"/api/v1/users/{admin['id']}",
        json={"role": "accommodation_manager"},
        headers=admin["headers"],
    )
    assert demote.status_code == 409
    assert demote.json()["detail"]["code"] == "CANNOT_CHANGE_PRIMARY_ADMIN_ROLE"

    deactivate = client.patch(
        f"/api/v1/users/{admin['id']}",
        json={"is_active": False},
        headers=admin["headers"],
    )
    assert deactivate.status_code == 409

    # 4. Cannot promote a manager to Admin
    mgr_resp = client.post(
        "/api/v1/users",
        json={
            "email": _unique_email("mgr_promote"),
            "password": "StrongPassword@123",
            "full_name": "Manager User",
            "role": "accommodation_manager",
        },
        headers=admin["headers"],
    )
    assert mgr_resp.status_code == 201
    mgr_id = mgr_resp.json()["id"]
    rbac_cleanup["user_ids"].append(uuid.UUID(mgr_id))

    promote = client.patch(
        f"/api/v1/users/{mgr_id}",
        json={"role": "admin"},
        headers=admin["headers"],
    )
    assert promote.status_code == 409
    assert promote.json()["detail"]["code"] == "SINGLE_ADMIN_RESTRICTION"


def test_multiple_managers_and_role_change_invalidation(client: TestClient, rbac_cleanup):
    admin = _get_or_create_admin(rbac_cleanup["user_ids"])

    # Create 3 manager accounts and verify all 3 can log in and access management APIs
    manager_tokens = []
    manager_ids = []
    for idx in range(3):
        email = _unique_email(f"mgr{idx}")
        password = "ManagerPassword@123"
        resp = client.post(
            "/api/v1/users",
            json={
                "email": email,
                "password": password,
                "full_name": f"Manager {idx}",
                "role": "accommodation_manager",
            },
            headers=admin["headers"],
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert "password_hash" not in body
        manager_ids.append(body["id"])
        rbac_cleanup["user_ids"].append(uuid.UUID(body["id"]))

        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        manager_tokens.append(login.json()["access_token"])

    # Manager cannot access Admin-only /users
    assert client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {manager_tokens[0]}"},
    ).status_code == 403

    # Manager can access /dashboard/overview
    assert client.get(
        "/api/v1/dashboard/overview",
        headers={"Authorization": f"Bearer {manager_tokens[0]}"},
    ).status_code == 200

    # Role change takes effect immediately on existing JWT token
    demote = client.patch(
        f"/api/v1/users/{manager_ids[0]}",
        json={"role": "resident"},
        headers=admin["headers"],
    )
    assert demote.status_code == 200
    assert demote.json()["role"] == "resident"

    assert client.get(
        "/api/v1/dashboard/overview",
        headers={"Authorization": f"Bearer {manager_tokens[0]}"},
    ).status_code == 403

    # Deactivation takes effect immediately on existing JWT token
    deact = client.patch(
        f"/api/v1/users/{manager_ids[1]}",
        json={"is_active": False},
        headers=admin["headers"],
    )
    assert deact.status_code == 200
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {manager_tokens[1]}"},
    ).status_code == 401


def test_more_than_two_employees_and_employee_role_isolation(
    client: TestClient,
    helpers,
    rbac_cleanup,
):
    admin = _get_or_create_admin(rbac_cleanup["user_ids"])

    # Create 4 employees (no hardcoded limit of 2)
    created_emp_ids = []
    for i in range(4):
        resp = client.post(
            "/api/v1/employees",
            json={
                "employee_code": f"EMP-M{uuid.uuid4().hex[:6].upper()}",
                "first_name": f"Emp{i}",
                "last_name": "Worker",
                "email": _unique_email(f"emp{i}"),
                "department": "Engineering",
                "nationality": "Indian",
                "gender": "male",
                "contract_start_date": (date.today() - timedelta(days=30)).isoformat(),
            },
            headers=admin["headers"],
        )
        assert resp.status_code == 201, resp.text
        created_emp_ids.append(resp.json()["id"])

    # Create an Employee-role user and link to Employee 0
    emp_user_email = _unique_email("emp_user")
    emp_user_resp = client.post(
        "/api/v1/users",
        json={
            "email": emp_user_email,
            "password": "EmployeePass@123",
            "full_name": "Emp0 Worker",
            "role": "employee",
        },
        headers=admin["headers"],
    )
    assert emp_user_resp.status_code == 201, emp_user_resp.text
    emp_user_id = emp_user_resp.json()["id"]
    rbac_cleanup["user_ids"].append(uuid.UUID(emp_user_id))

    link_resp = client.patch(
        f"/api/v1/employees/{created_emp_ids[0]}",
        json={"user_id": emp_user_id},
        headers=admin["headers"],
    )
    assert link_resp.status_code == 200
    assert link_resp.json()["user_id"] == emp_user_id

    login = client.post(
        "/api/v1/auth/login",
        json={"email": emp_user_email, "password": "EmployeePass@123"},
    )
    assert login.status_code == 200
    emp_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Employee can access own profile, but NOT all employees or management/admin endpoints
    assert client.get("/api/v1/employees/me", headers=emp_headers).status_code == 200
    assert client.get("/api/v1/employees", headers=emp_headers).status_code == 403
    assert client.get("/api/v1/users", headers=emp_headers).status_code == 403
    assert client.get("/api/v1/dashboard/overview", headers=emp_headers).status_code == 403
    assert client.post("/api/v1/ai/search", json={"query": "Find one bed"}, headers=emp_headers).status_code == 403

    # Employee sees only own allocations (not another employee's allocation)
    chain = helpers.make_property_chain(bed_count=2)
    other_alloc = helpers.make_allocation(
        employee_id=uuid.UUID(created_emp_ids[1]),
        bed_id=chain["bed_ids"][0],
        start_date=date.today(),
        end_date=None,
        status="active",
        checked_in=True,
    )
    own_alloc = helpers.make_allocation(
        employee_id=uuid.UUID(created_emp_ids[0]),
        bed_id=chain["bed_ids"][1],
        start_date=date.today(),
        end_date=None,
        status="active",
        checked_in=True,
    )

    alloc_list = client.get("/api/v1/allocations", headers=emp_headers)
    assert alloc_list.status_code == 200
    listed_ids = {row["id"] for row in alloc_list.json()}
    assert str(own_alloc) in listed_ids
    assert str(other_alloc) not in listed_ids
    assert client.get(f"/api/v1/allocations/{other_alloc}", headers=emp_headers).status_code == 403

    # Cleanup manually created employees & allocations
    from app.models.employee import Employee

    with SessionLocal() as db:
        for aid in (other_alloc, own_alloc):
            a = db.get(Allocation, aid)
            if a is not None:
                db.delete(a)
        db.commit()
        for eid in created_emp_ids:
            emp = db.get(Employee, uuid.UUID(eid))
            if emp is not None:
                db.delete(emp)
        db.commit()


def test_property_guards_overlapping_billing_and_audit_tracking(
    client: TestClient,
    helpers,
    rbac_cleanup,
):
    admin = _get_or_create_admin(rbac_cleanup["user_ids"])
    manager = helpers.make_user(role="accommodation_manager")
    mgr_headers = helpers.login_headers(manager, client)
    resident = helpers.make_user(role="resident")
    res_headers = helpers.login_headers(resident, client)

    # Maintenance assignees endpoint works for management, 403 for resident
    assert client.get("/api/v1/maintenance/assignees", headers=mgr_headers).status_code == 200
    assert client.get("/api/v1/maintenance/assignees", headers=res_headers).status_code == 403

    # Property chain with active allocation
    chain = helpers.make_property_chain(gender_policy="male", bed_count=2)
    emp = helpers.make_employee(gender="male")
    alloc_resp = client.post(
        "/api/v1/allocations",
        json={
            "employee_id": str(emp["id"]),
            "bed_id": str(chain["bed_ids"][0]),
            "start_date": date.today().isoformat(),
        },
        headers=mgr_headers,
    )
    assert alloc_resp.status_code == 201
    alloc_id = uuid.UUID(alloc_resp.json()["id"])

    # Cannot deactivate building while active/reserved allocation exists
    deact_b = client.delete(f"/api/v1/buildings/{chain['building_id']}", headers=admin["headers"])
    assert deact_b.status_code == 409
    assert deact_b.json()["detail"]["code"] == "BUILDING_HAS_ACTIVE_ALLOCATIONS"

    # Cannot set room under_maintenance or change gender_policy incompatibly
    maint_r = client.patch(
        f"/api/v1/rooms/{chain['room_id']}",
        json={"status": "under_maintenance"},
        headers=admin["headers"],
    )
    assert maint_r.status_code == 409
    assert maint_r.json()["detail"]["code"] == "ROOM_HAS_ALLOCATIONS"

    gender_r = client.patch(
        f"/api/v1/rooms/{chain['room_id']}",
        json={"gender_policy": "female"},
        headers=admin["headers"],
    )
    assert gender_r.status_code == 409
    assert gender_r.json()["detail"]["code"] == "ROOM_GENDER_POLICY_CONFLICT"

    # Check in allocation and verify audit columns + overlapping statement guard
    ci = client.post(f"/api/v1/allocations/{alloc_id}/check-in", json={}, headers=mgr_headers)
    assert ci.status_code == 200

    with SessionLocal() as db:
        alloc_row = db.get(Allocation, alloc_id)
        assert alloc_row.created_by == manager["id"]
        assert alloc_row.updated_by == manager["id"]

    period_start = date.today().replace(day=1)
    period_end = period_start + timedelta(days=27)
    st1 = client.post(
        "/api/v1/finance/statements",
        json={
            "allocation_id": str(alloc_id),
            "employee_id": str(emp["id"]),
            "billing_period_start": period_start.isoformat(),
            "billing_period_end": period_end.isoformat(),
            "monthly_rent": "6000.00",
        },
        headers=mgr_headers,
    )
    assert st1.status_code == 201

    # Overlapping sub-period is rejected
    st_overlap = client.post(
        "/api/v1/finance/statements",
        json={
            "allocation_id": str(alloc_id),
            "employee_id": str(emp["id"]),
            "billing_period_start": period_start.isoformat(),
            "billing_period_end": (period_start + timedelta(days=10)).isoformat(),
            "monthly_rent": "6000.00",
        },
        headers=mgr_headers,
    )
    assert st_overlap.status_code == 409

    # Hiring plan audit tracking
    hp = client.post(
        "/api/v1/hiring-plans",
        json={
            "department": f"QA-{uuid.uuid4().hex[:6]}",
            "planned_headcount": 4,
            "expected_start_date": (date.today() + timedelta(days=15)).isoformat(),
            "worksite": "Main campus",
        },
        headers=mgr_headers,
    )
    assert hp.status_code == 201
    hp_id = uuid.UUID(hp.json()["id"])
    rbac_cleanup["hiring_plan_ids"].append(hp_id)

    with SessionLocal() as db:
        hp_row = db.get(HiringPlan, hp_id)
        assert hp_row.created_by == manager["id"]

        for st in db.scalars(select(RentStatement).where(RentStatement.allocation_id == alloc_id)).all():
            db.delete(st)
        db.commit()
        a_row = db.get(Allocation, alloc_id)
        if a_row is not None:
            db.delete(a_row)
        db.commit()
