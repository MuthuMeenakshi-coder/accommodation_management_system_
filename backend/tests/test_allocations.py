
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.core.security import create_access_token, hash_password
from app.database.session import SessionLocal
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.building import Building
from app.models.employee import Employee
from app.models.enums import (
    AllocationStatus,
    BedStatus,
    EmploymentStatus,
    Gender,
    RoomStatus,
    UserRole,
)
from app.models.floor import Floor
from app.models.room import Room
from app.models.user import User


TEST_PASSWORD = "TestPassword@123"
MONTHLY_RENT = Decimal("500.00")


def unique_email() -> str:
    return f"allocation_{uuid.uuid4().hex[:12]}@example.com"


def login_headers(
    client: TestClient,
    email: str,
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200, response.text

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def allocation_context(client: TestClient):
    admin_email = unique_email()
    manager_email = unique_email()
    resident_email = unique_email()

    employee_one_email = unique_email()
    employee_two_email = unique_email()

    created_admin = False

    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == UserRole.ADMIN))
        if admin is None:
            admin = User(
                email=admin_email,
                password_hash=hash_password(TEST_PASSWORD),
                full_name="Allocation Test Admin",
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            created_admin = True
        else:
            admin_email = admin.email

        manager = User(
            email=manager_email,
            password_hash=hash_password(TEST_PASSWORD),
            full_name="Allocation Test Manager",
            role=UserRole.ACCOMMODATION_MANAGER,
            is_active=True,
        )

        resident = User(
            email=resident_email,
            password_hash=hash_password(TEST_PASSWORD),
            full_name="Allocation Test Resident",
            role=UserRole.RESIDENT,
            is_active=True,
        )

        db.add_all([manager, resident])
        db.flush()

        employee_one = Employee(
            user_id=resident.id,
            employee_code=f"ALLOC-{uuid.uuid4().hex[:10]}",
            first_name="Resident",
            last_name="One",
            email=employee_one_email,
            department="Engineering",
            nationality="Indian",
            gender=Gender.MALE,
            contract_start_date=date.today() - timedelta(days=365),
            employment_status=EmploymentStatus.ACTIVE,
        )

        employee_two = Employee(
            employee_code=f"ALLOC-{uuid.uuid4().hex[:10]}",
            first_name="Resident",
            last_name="Two",
            email=employee_two_email,
            department="Engineering",
            nationality="Indian",
            gender=Gender.MALE,
            contract_start_date=date.today() - timedelta(days=365),
            employment_status=EmploymentStatus.ACTIVE,
        )

        db.add_all([employee_one, employee_two])
        db.flush()

        building = Building(
            code=f"ALLOC-{uuid.uuid4().hex[:8]}",
            name="Allocation Test Building",
            address="Test Accommodation Address",
            is_active=True,
        )

        db.add(building)
        db.flush()

        floor = Floor(
            building_id=building.id,
            floor_number=0,
            name="Ground Floor",
        )

        db.add(floor)
        db.flush()

        room = Room(
            floor_id=floor.id,
            room_number=f"R-{uuid.uuid4().hex[:6]}",
            room_type="Standard",
            capacity=3,
            gender_policy="mixed",
            status=RoomStatus.AVAILABLE,
        )

        db.add(room)
        db.flush()

        bed_one = Bed(
            room_id=room.id,
            bed_number="B1",
            monthly_rent=MONTHLY_RENT,
            status=BedStatus.AVAILABLE,
        )

        bed_two = Bed(
            room_id=room.id,
            bed_number="B2",
            monthly_rent=MONTHLY_RENT,
            status=BedStatus.AVAILABLE,
        )

        db.add_all([bed_one, bed_two])
        db.commit()

        context = {
            "admin_email": admin_email,
            "manager_email": manager_email,
            "resident_email": resident_email,
            "admin_id": admin.id,
            "manager_id": manager.id,
            "resident_id": resident.id,
            "employee_one_id": employee_one.id,
            "employee_two_id": employee_two.id,
            "bed_one_id": bed_one.id,
            "bed_two_id": bed_two.id,
            "room_id": room.id,
            "building_id": building.id,
            "floor_id": floor.id,
        }

    context["admin_headers"] = {
        "Authorization": f"Bearer {create_access_token(context['admin_id'])}"
    }
    context["manager_headers"] = login_headers(client, manager_email)
    context["resident_headers"] = login_headers(client, resident_email)

    yield context

    with SessionLocal() as db:
        employee_ids = [
            context["employee_one_id"],
            context["employee_two_id"],
        ]

        bed_ids = [
            context["bed_one_id"],
            context["bed_two_id"],
        ]

        db.execute(
            delete(Allocation).where(
                Allocation.employee_id.in_(employee_ids)
            )
        )

        db.execute(
            delete(Employee).where(
                Employee.id.in_(employee_ids)
            )
        )

        db.execute(
            delete(Bed).where(
                Bed.id.in_(bed_ids)
            )
        )

        db.execute(
            delete(Room).where(
                Room.id == context["room_id"]
            )
        )

        db.execute(
            delete(Floor).where(
                Floor.id == context["floor_id"]
            )
        )

        db.execute(
            delete(Building).where(
                Building.id == context["building_id"]
            )
        )

        user_ids_to_delete = [
            context["manager_id"],
            context["resident_id"],
        ]
        if created_admin:
            user_ids_to_delete.append(context["admin_id"])

        db.execute(
            delete(User).where(
                User.id.in_(user_ids_to_delete)
            )
        )

        db.commit()


def create_allocation(
    client: TestClient,
    context: dict,
    *,
    employee_id=None,
    bed_id=None,
    start_date=None,
    end_date=None,
    monthly_rent="500.00",
):
    payload = {
        "employee_id": str(
            employee_id or context["employee_one_id"]
        ),
        "bed_id": str(
            bed_id or context["bed_one_id"]
        ),
        "start_date": (
            start_date or date.today()
        ).isoformat(),
        "monthly_rent": monthly_rent,
    }

    if end_date is not None:
        payload["end_date"] = end_date.isoformat()

    return client.post(
        "/api/v1/allocations",
        json=payload,
        headers=context["admin_headers"],
    )


def test_create_allocation_success(
    client: TestClient,
    allocation_context,
):
    response = create_allocation(
        client,
        allocation_context,
    )

    assert response.status_code == 201, response.text

    data = response.json()

    assert data["employee_id"] == str(
        allocation_context["employee_one_id"]
    )
    assert data["bed_id"] == str(
        allocation_context["bed_one_id"]
    )
    assert data["monthly_rent"] == "500.00"
    assert data["status"] == AllocationStatus.RESERVED.value

    with SessionLocal() as db:
        bed = db.get(
            Bed,
            allocation_context["bed_one_id"],
        )

        assert bed.status == BedStatus.RESERVED


def test_accommodation_manager_can_create_allocation(
    client: TestClient,
    allocation_context,
):
    response = client.post(
        "/api/v1/allocations",
        json={
            "employee_id": str(
                allocation_context["employee_one_id"]
            ),
            "bed_id": str(
                allocation_context["bed_one_id"]
            ),
            "start_date": date.today().isoformat(),
            "monthly_rent": "500.00",
        },
        headers=allocation_context["manager_headers"],
    )

    assert response.status_code == 201, response.text


def test_resident_cannot_create_allocation(
    client: TestClient,
    allocation_context,
):
    response = client.post(
        "/api/v1/allocations",
        json={
            "employee_id": str(
                allocation_context["employee_one_id"]
            ),
            "bed_id": str(
                allocation_context["bed_one_id"]
            ),
            "start_date": date.today().isoformat(),
            "monthly_rent": "500.00",
        },
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 403


def test_create_allocation_without_authentication_returns_401(
    client: TestClient,
    allocation_context,
):
    response = client.post(
        "/api/v1/allocations",
        json={
            "employee_id": str(
                allocation_context["employee_one_id"]
            ),
            "bed_id": str(
                allocation_context["bed_one_id"]
            ),
            "start_date": date.today().isoformat(),
            "monthly_rent": "500.00",
        },
    )

    assert response.status_code == 401


def test_create_allocation_with_unknown_employee_returns_404(
    client: TestClient,
    allocation_context,
):
    response = create_allocation(
        client,
        allocation_context,
        employee_id=uuid.uuid4(),
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "EMPLOYEE_NOT_FOUND"


def test_create_allocation_with_unknown_bed_returns_404(
    client: TestClient,
    allocation_context,
):
    response = create_allocation(
        client,
        allocation_context,
        bed_id=uuid.uuid4(),
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "BED_NOT_FOUND"


def test_create_allocation_with_rent_mismatch_returns_422(
    client: TestClient,
    allocation_context,
):
    response = create_allocation(
        client,
        allocation_context,
        monthly_rent="700.00",
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "ALLOCATION_RENT_MISMATCH"


def test_create_allocation_with_past_start_date_returns_422(
    client: TestClient,
    allocation_context,
):
    response = create_allocation(
        client,
        allocation_context,
        start_date=date.today() - timedelta(days=1),
    )

    assert response.status_code == 422
    assert (
        response.json()["detail"]["code"]
        == "ALLOCATION_START_DATE_IN_PAST"
    )


def test_create_allocation_with_invalid_date_range_returns_422(
    client: TestClient,
    allocation_context,
):
    response = create_allocation(
        client,
        allocation_context,
        start_date=date.today() + timedelta(days=10),
        end_date=date.today() + timedelta(days=5),
    )

    assert response.status_code == 422


def test_create_allocation_for_inactive_employee_returns_409(
    client: TestClient,
    allocation_context,
):
    with SessionLocal() as db:
        employee = db.get(
            Employee,
            allocation_context["employee_one_id"],
        )
        employee.employment_status = EmploymentStatus.ON_LEAVE
        db.commit()

    response = create_allocation(
        client,
        allocation_context,
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "EMPLOYEE_NOT_ACTIVE"


def test_create_allocation_for_unavailable_bed_returns_409(
    client: TestClient,
    allocation_context,
):
    with SessionLocal() as db:
        bed = db.get(
            Bed,
            allocation_context["bed_one_id"],
        )
        bed.status = BedStatus.UNDER_MAINTENANCE
        db.commit()

    response = create_allocation(
        client,
        allocation_context,
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "BED_UNAVAILABLE"


def test_create_allocation_for_wrong_gender_policy_returns_409(
    client: TestClient,
    allocation_context,
):
    with SessionLocal() as db:
        room = db.get(
            Room,
            allocation_context["room_id"],
        )
        room.gender_policy = "female"
        db.commit()

    response = create_allocation(
        client,
        allocation_context,
    )

    assert response.status_code == 409
    assert (
        response.json()["detail"]["code"]
        == "ROOM_GENDER_POLICY_MISMATCH"
    )


def test_list_allocations_as_admin(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )
    assert create_response.status_code == 201

    response = client.get(
        "/api/v1/allocations",
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert any(
        item["id"] == create_response.json()["id"]
        for item in response.json()
    )


def test_list_allocations_as_resident_returns_only_own_records(
    client: TestClient,
    allocation_context,
):
    own_response = create_allocation(
        client,
        allocation_context,
    )

    other_response = create_allocation(
        client,
        allocation_context,
        employee_id=allocation_context["employee_two_id"],
        bed_id=allocation_context["bed_two_id"],
    )

    assert own_response.status_code == 201
    assert other_response.status_code == 201

    response = client.get(
        "/api/v1/allocations",
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 200

    returned_ids = {
        item["id"] for item in response.json()
    }

    assert own_response.json()["id"] in returned_ids
    assert other_response.json()["id"] not in returned_ids


def test_list_allocations_supports_employee_filter(
    client: TestClient,
    allocation_context,
):
    create_allocation(client, allocation_context)

    create_allocation(
        client,
        allocation_context,
        employee_id=allocation_context["employee_two_id"],
        bed_id=allocation_context["bed_two_id"],
    )

    response = client.get(
        "/api/v1/allocations",
        params={
            "employee_id": str(
                allocation_context["employee_two_id"]
            )
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200
    assert all(
        item["employee_id"]
        == str(allocation_context["employee_two_id"])
        for item in response.json()
    )


def test_list_allocations_rejects_invalid_date_filter(
    client: TestClient,
    allocation_context,
):
    response = client.get(
        "/api/v1/allocations",
        params={
            "start_date": (
                date.today() + timedelta(days=10)
            ).isoformat(),
            "end_date": date.today().isoformat(),
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 422
    assert (
        response.json()["detail"]["code"]
        == "INVALID_FILTER_DATE_RANGE"
    )


def test_get_allocation_success(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/allocations/{allocation_id}",
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200
    assert response.json()["id"] == allocation_id


def test_resident_can_view_own_allocation(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/allocations/{allocation_id}",
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 200
    assert response.json()["id"] == allocation_id


def test_resident_cannot_view_another_employee_allocation(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
        employee_id=allocation_context["employee_two_id"],
        bed_id=allocation_context["bed_two_id"],
    )

    allocation_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/allocations/{allocation_id}",
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 403
    assert (
        response.json()["detail"]["code"]
        == "ALLOCATION_ACCESS_DENIED"
    )


def test_get_unknown_allocation_returns_404(
    client: TestClient,
    allocation_context,
):
    response = client.get(
        f"/api/v1/allocations/{uuid.uuid4()}",
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "ALLOCATION_NOT_FOUND"


def test_update_reserved_allocation_success(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    new_end_date = date.today() + timedelta(days=30)

    response = client.patch(
        f"/api/v1/allocations/{allocation_id}",
        json={
            "end_date": new_end_date.isoformat(),
            "notes": "Updated allocation notes",
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200, response.text
    assert response.json()["end_date"] == new_end_date.isoformat()
    assert response.json()["notes"] == "Updated allocation notes"


def test_update_allocation_rejects_empty_payload(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/allocations/{allocation_id}",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 422
    assert (
        response.json()["detail"]["code"]
        == "EMPTY_ALLOCATION_UPDATE"
    )


def test_update_allocation_rejects_rent_mismatch(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/allocations/{allocation_id}",
        json={"monthly_rent": "700.00"},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 422
    assert (
        response.json()["detail"]["code"]
        == "ALLOCATION_RENT_MISMATCH"
    )


def test_check_in_reserved_allocation_success(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={"notes": "Resident checked in"},
        headers=allocation_context["manager_headers"],
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["status"] == AllocationStatus.ACTIVE.value
    assert data["actual_check_in"] is not None
    assert "Resident checked in" in data["notes"]

    with SessionLocal() as db:
        bed = db.get(
            Bed,
            allocation_context["bed_one_id"],
        )
        room = db.get(
            Room,
            allocation_context["room_id"],
        )

        assert bed.status == BedStatus.OCCUPIED
        assert room.status == RoomStatus.OCCUPIED


def test_check_in_before_start_date_returns_conflict(
    client: TestClient,
    allocation_context,
):
    future_start = date.today() + timedelta(days=5)

    create_response = create_allocation(
        client,
        allocation_context,
        start_date=future_start,
    )

    allocation_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "CHECK_IN_TOO_EARLY"


def test_check_in_unknown_allocation_returns_404(
    client: TestClient,
    allocation_context,
):
    response = client.post(
        f"/api/v1/allocations/{uuid.uuid4()}/check-in",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 404


def test_resident_cannot_check_in(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={},
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 403


def test_check_out_active_allocation_success(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    check_in_response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert check_in_response.status_code == 200

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-out",
        json={"notes": "Resident checked out"},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["status"] == AllocationStatus.CHECKED_OUT.value
    assert data["actual_check_out"] is not None
    assert data["end_date"] == date.today().isoformat()
    assert "Resident checked out" in data["notes"]

    with SessionLocal() as db:
        bed = db.get(
            Bed,
            allocation_context["bed_one_id"],
        )
        room = db.get(
            Room,
            allocation_context["room_id"],
        )

        assert bed.status == BedStatus.AVAILABLE
        assert room.status == RoomStatus.AVAILABLE


def test_check_out_reserved_allocation_returns_conflict(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-out",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ALLOCATION_NOT_ACTIVE"


def test_cancel_reserved_allocation_success(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/cancel",
        json={"reason": "Employee no longer requires accommodation"},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["status"] == AllocationStatus.CANCELLED.value
    assert (
        "Employee no longer requires accommodation"
        in data["notes"]
    )

    with SessionLocal() as db:
        bed = db.get(
            Bed,
            allocation_context["bed_one_id"],
        )

        assert bed.status == BedStatus.AVAILABLE


def test_cancel_active_allocation_returns_conflict(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    check_in_response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert check_in_response.status_code == 200

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/cancel",
        json={"reason": "Cancellation attempt"},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 409
    assert (
        response.json()["detail"]["code"]
        == "ALLOCATION_NOT_CANCELLABLE"
    )


def test_transfer_requires_active_allocation(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/transfer",
        json={
            "new_bed_id": str(
                allocation_context["bed_two_id"]
            ),
            "transfer_reason": "Employee requested room change",
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ALLOCATION_NOT_ACTIVE"


def test_transfer_same_day_allocation_returns_conflict(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    allocation_id = create_response.json()["id"]

    check_in_response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert check_in_response.status_code == 200

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/transfer",
        json={
            "new_bed_id": str(
                allocation_context["bed_two_id"]
            ),
            "transfer_reason": "Employee requested room change",
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "INVALID_TRANSFER_DATE"


def test_transfer_active_allocation_success(
    client: TestClient,
    allocation_context,
):
    yesterday = date.today() - timedelta(days=1)

    with SessionLocal() as db:
        allocation = Allocation(
            employee_id=allocation_context["employee_one_id"],
            bed_id=allocation_context["bed_one_id"],
            start_date=yesterday,
            end_date=None,
            actual_check_in=datetime.now(timezone.utc),
            actual_check_out=None,
            monthly_rent=MONTHLY_RENT,
            status=AllocationStatus.ACTIVE.value,
        )

        db.add(allocation)

        bed = db.get(
            Bed,
            allocation_context["bed_one_id"],
        )
        bed.status = BedStatus.OCCUPIED

        room = db.get(
            Room,
            allocation_context["room_id"],
        )
        room.status = RoomStatus.OCCUPIED

        db.commit()
        db.refresh(allocation)

        allocation_id = allocation.id

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/transfer",
        json={
            "new_bed_id": str(
                allocation_context["bed_two_id"]
            ),
            "transfer_reason": "Employee requested room change",
            "notes": "Transfer approved",
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 201, response.text

    new_allocation = response.json()

    assert new_allocation["bed_id"] == str(
        allocation_context["bed_two_id"]
    )
    assert new_allocation["status"] == AllocationStatus.RESERVED.value
    assert new_allocation["start_date"] == (
        date.today() + timedelta(days=1)
    ).isoformat()
    assert new_allocation["transfer_reason"] == (
        "Employee requested room change"
    )

    with SessionLocal() as db:
        old_allocation = db.get(Allocation, allocation_id)

        new_bed = db.get(
            Bed,
            allocation_context["bed_two_id"],
        )

        assert old_allocation.status == AllocationStatus.TRANSFERRED.value
        assert old_allocation.end_date == date.today()
        assert old_allocation.actual_check_out is not None
        assert new_bed.status == BedStatus.RESERVED


def test_resident_cannot_update_allocation(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )
    assert create_response.status_code == 201

    allocation_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/allocations/{allocation_id}",
        json={"notes": "Unauthorized update"},
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 403


def test_resident_cannot_check_out_allocation(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )
    assert create_response.status_code == 201

    allocation_id = create_response.json()["id"]

    check_in_response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={},
        headers=allocation_context["admin_headers"],
    )
    assert check_in_response.status_code == 200

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-out",
        json={},
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 403


def test_resident_cannot_cancel_allocation(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )
    assert create_response.status_code == 201

    allocation_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/cancel",
        json={"reason": "Unauthorized cancellation"},
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 403


def test_resident_cannot_transfer_allocation(
    client: TestClient,
    allocation_context,
):
    yesterday = date.today() - timedelta(days=1)

    with SessionLocal() as db:
        allocation = Allocation(
            employee_id=allocation_context["employee_one_id"],
            bed_id=allocation_context["bed_one_id"],
            start_date=yesterday,
            end_date=None,
            actual_check_in=datetime.now(timezone.utc),
            actual_check_out=None,
            monthly_rent=MONTHLY_RENT,
            status=AllocationStatus.ACTIVE.value,
        )

        db.add(allocation)

        bed = db.get(Bed, allocation_context["bed_one_id"])
        bed.status = BedStatus.OCCUPIED

        room = db.get(Room, allocation_context["room_id"])
        room.status = RoomStatus.OCCUPIED

        db.commit()
        db.refresh(allocation)

        allocation_id = allocation.id

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/transfer",
        json={
            "new_bed_id": str(allocation_context["bed_two_id"]),
            "transfer_reason": "Unauthorized transfer",
        },
        headers=allocation_context["resident_headers"],
    )

    assert response.status_code == 403




def test_check_in_after_end_date_returns_conflict(
    client: TestClient,
    allocation_context,
):
    today = date.today()

    # Create a valid allocation first.
    create_response = create_allocation(
        client,
        allocation_context,
        start_date=today,
        end_date=today,
    )

    assert create_response.status_code == 201, create_response.text

    allocation_id = create_response.json()["id"]

    # Simulate an expired allocation directly in the database.
    yesterday = today - timedelta(days=1)

    with SessionLocal() as db:
        allocation = db.scalar(
            select(Allocation).where(
                Allocation.id == uuid.UUID(allocation_id)
            )
        )

        assert allocation is not None

        allocation.start_date = yesterday
        allocation.end_date = yesterday

        db.commit()

    # Attempt check-in after the allocation has expired.
    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-in",
        json={"notes": "Resident checked in"},
        headers=allocation_context["manager_headers"],
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "ALLOCATION_EXPIRED"


def test_check_out_after_end_date_returns_conflict(
    client: TestClient,
    allocation_context,
):
    yesterday = date.today() - timedelta(days=1)

    with SessionLocal() as db:
        allocation = Allocation(
            employee_id=allocation_context["employee_one_id"],
            bed_id=allocation_context["bed_one_id"],
            start_date=yesterday - timedelta(days=5),
            end_date=yesterday,
            actual_check_in=datetime.now(timezone.utc),
            actual_check_out=None,
            monthly_rent=MONTHLY_RENT,
            status=AllocationStatus.ACTIVE.value,
        )

        db.add(allocation)

        bed = db.get(Bed, allocation_context["bed_one_id"])
        bed.status = BedStatus.OCCUPIED

        room = db.get(Room, allocation_context["room_id"])
        room.status = RoomStatus.OCCUPIED

        db.commit()
        db.refresh(allocation)

        allocation_id = allocation.id

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/check-out",
        json={},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 409, response.text
    assert (
        response.json()["detail"]["code"]
        == "ALLOCATION_ALREADY_EXPIRED"
    )


def test_update_allocation_rejects_end_date_before_start_date(
    client: TestClient,
    allocation_context,
):
    create_response = create_allocation(
        client,
        allocation_context,
    )

    assert create_response.status_code == 201, create_response.text

    allocation_id = create_response.json()["id"]

    invalid_end_date = date.today() - timedelta(days=1)

    response = client.patch(
        f"/api/v1/allocations/{allocation_id}",
        json={"end_date": invalid_end_date.isoformat()},
        headers=allocation_context["admin_headers"],
    )

    # Pydantic validation errors may return a list in detail.
    assert response.status_code == 422, response.text


def test_transfer_after_end_date_returns_conflict(
    client: TestClient,
    allocation_context,
):
    yesterday = date.today() - timedelta(days=1)

    with SessionLocal() as db:
        allocation = Allocation(
            employee_id=allocation_context["employee_one_id"],
            bed_id=allocation_context["bed_one_id"],
            start_date=yesterday - timedelta(days=5),
            end_date=yesterday,
            actual_check_in=datetime.now(timezone.utc),
            actual_check_out=None,
            monthly_rent=MONTHLY_RENT,
            status=AllocationStatus.ACTIVE.value,
        )

        db.add(allocation)

        bed = db.get(Bed, allocation_context["bed_one_id"])
        bed.status = BedStatus.OCCUPIED

        room = db.get(Room, allocation_context["room_id"])
        room.status = RoomStatus.OCCUPIED

        db.commit()
        db.refresh(allocation)

        allocation_id = allocation.id

    response = client.post(
        f"/api/v1/allocations/{allocation_id}/transfer",
        json={
            "new_bed_id": str(
                allocation_context["bed_two_id"]
            ),
            "transfer_reason": "Testing expired allocation transfer",
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 409, response.text
    assert (
        response.json()["detail"]["code"]
        == "ALLOCATION_ALREADY_EXPIRED"
    )


def test_list_allocations_supports_bed_filter(
    client: TestClient,
    allocation_context,
):
    first = create_allocation(
        client,
        allocation_context,
    )
    second = create_allocation(
        client,
        allocation_context,
        employee_id=allocation_context["employee_two_id"],
        bed_id=allocation_context["bed_two_id"],
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    response = client.get(
        "/api/v1/allocations",
        params={
            "bed_id": str(allocation_context["bed_two_id"]),
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200, response.text
    assert len(response.json()) == 1
    assert response.json()[0]["bed_id"] == str(
        allocation_context["bed_two_id"]
    )


def test_list_allocations_supports_status_filter(
    client: TestClient,
    allocation_context,
):
    created = create_allocation(
        client,
        allocation_context,
    )

    assert created.status_code == 201, created.text

    response = client.get(
        "/api/v1/allocations",
        params={"status": AllocationStatus.RESERVED.value},
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200, response.text

    # Assert that the created allocation appears and all returned items
    # have the requested status.  The database may contain other
    # RESERVED allocations from seeded or prior test data, so we do not
    # assert an exact count.
    returned_ids = {item["id"] for item in response.json()}
    assert created.json()["id"] in returned_ids
    assert all(
        item["status"] == AllocationStatus.RESERVED.value
        for item in response.json()
    )


def test_list_allocations_supports_date_range_filter(
    client: TestClient,
    allocation_context,
):
    today = date.today()

    first = create_allocation(
        client,
        allocation_context,
        start_date=today + timedelta(days=1),
        end_date=today + timedelta(days=5),
    )

    second = create_allocation(
        client,
        allocation_context,
        employee_id=allocation_context["employee_two_id"],
        bed_id=allocation_context["bed_two_id"],
        start_date=today + timedelta(days=10),
        end_date=today + timedelta(days=15),
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    response = client.get(
        "/api/v1/allocations",
        params={
            "start_date": (today + timedelta(days=3)).isoformat(),
            "end_date": (today + timedelta(days=7)).isoformat(),
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200, response.text

    returned_ids = {
        item["id"] for item in response.json()
    }

    assert first.json()["id"] in returned_ids
    assert second.json()["id"] not in returned_ids


def test_list_allocations_supports_pagination(
    client: TestClient,
    allocation_context,
):
    today = date.today()

    created_ids = []

    for offset, employee_key, bed_key in [
        (100, "employee_one_id", "bed_one_id"),
        (101, "employee_two_id", "bed_two_id"),
    ]:
        response = create_allocation(
            client,
            allocation_context,
            employee_id=allocation_context[employee_key],
            bed_id=allocation_context[bed_key],
            start_date=today + timedelta(days=offset),
        )

        assert response.status_code == 201, response.text
        created_ids.append(response.json()["id"])

    response = client.get(
        "/api/v1/allocations",
        params={
            "start_date": (today + timedelta(days=100)).isoformat(),
            "skip": 1,
            "limit": 1,
        },
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == 200, response.text
    assert len(response.json()) == 1

    # Results are ordered by start_date descending.
    assert response.json()[0]["id"] == created_ids[0]


@pytest.mark.parametrize(
    ("params", "expected_status"),
    [
        ({"skip": -1}, 422),
        ({"limit": 0}, 422),
        ({"limit": 101}, 422),
    ],
)
def test_list_allocations_rejects_invalid_pagination_parameters(
    client: TestClient,
    allocation_context,
    params,
    expected_status,
):
    response = client.get(
        "/api/v1/allocations",
        params=params,
        headers=allocation_context["admin_headers"],
    )

    assert response.status_code == expected_status, response.text

def test_concurrent_allocation_requests_for_same_bed(
    client: TestClient,
    allocation_context,
):
    context = allocation_context

    request_barrier = Barrier(2)

    payloads = [
        {
            "employee_id": str(context["employee_one_id"]),
            "bed_id": str(context["bed_one_id"]),
            "start_date": date.today().isoformat(),
            "monthly_rent": "500.00",
        },
        {
            "employee_id": str(context["employee_two_id"]),
            "bed_id": str(context["bed_one_id"]),
            "start_date": date.today().isoformat(),
            "monthly_rent": "500.00",
        },
    ]

    def submit_allocation(payload):
        request_barrier.wait(timeout=10)

        return client.post(
            "/api/v1/allocations",
            json=payload,
            headers=context["admin_headers"],
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(submit_allocation, payload)
            for payload in payloads
        ]

        responses = [
            future.result(timeout=30)
            for future in futures
        ]

    successful_responses = [
        response
        for response in responses
        if 200 <= response.status_code < 300
    ]

    failed_responses = [
        response
        for response in responses
        if response.status_code >= 400
    ]

    # Exactly one request must successfully reserve the bed.
    assert len(successful_responses) == 1, [
        response.json() for response in responses
    ]

    # The competing request must be rejected as a conflict.
    assert len(failed_responses) == 1
    assert failed_responses[0].status_code == 409

    # Verify the persisted database state.
    with SessionLocal() as db:
        allocations = db.scalars(
            select(Allocation).where(
                Allocation.bed_id == context["bed_one_id"]
            )
        ).all()

        bed = db.get(
            Bed,
            context["bed_one_id"],
        )

        assert len(allocations) == 1
        assert bed is not None
        assert bed.status == BedStatus.RESERVED

        assert allocations[0].employee_id in {
            context["employee_one_id"],
            context["employee_two_id"],
        }