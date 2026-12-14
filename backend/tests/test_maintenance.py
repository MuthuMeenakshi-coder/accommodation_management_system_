

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import or_, select

from app.core.security import create_access_token, hash_password
from app.database.session import SessionLocal
from app.models.building import Building
from app.models.floor import Floor
from app.models.maintenance import MaintenanceRequest
from app.models.room import Room
from app.models.user import User
from app.models.enums import RoomStatus

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

def unique_email() -> str:
    return f"maintenance_{uuid.uuid4().hex[:12]}@example.com"


def unique_building_code() -> str:
    return f"MNT-{uuid.uuid4().hex[:10].upper()}"


def auth_headers(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


@pytest.fixture
def create_user():
    created_user_ids = []

    def _create_user(
        role: str = "resident",
        *,
        is_active: bool = True,
    ) -> dict:
        email = unique_email()
        password = "TestPassword@123"

        with SessionLocal() as db:
            if role == "admin":
                existing_admin = db.scalar(
                    select(User).where(User.role == "admin")
                )
                if existing_admin is not None:
                    return {
                        "id": str(existing_admin.id),
                        "email": existing_admin.email,
                        "password": password,
                        "token": create_access_token(existing_admin.id),
                    }

            user = User(
                email=email,
                full_name=f"Maintenance Test {role.title()}",
                password_hash=hash_password(password),
                role=role,
                is_active=is_active,
            )

            db.add(user)
            db.commit()
            db.refresh(user)

            user_id = user.id
            token = create_access_token(user_id)

        created_user_ids.append(user_id)

        return {
            "id": str(user_id),
            "email": email,
            "password": password,
            "token": token,
        }

    yield _create_user

    if created_user_ids:
        with SessionLocal() as db:
            db.query(MaintenanceRequest).filter(
                or_(
                    MaintenanceRequest.reported_by.in_(
                        created_user_ids
                    ),
                    MaintenanceRequest.assigned_to.in_(
                        created_user_ids
                    ),
                )
            ).delete(synchronize_session=False)

            users = db.scalars(
                select(User).where(
                    User.id.in_(created_user_ids)
                )
            ).all()

            for user in users:
                db.delete(user)

            db.commit()


@pytest.fixture
def admin_user(create_user):
    return create_user("admin")


@pytest.fixture
def manager_user(create_user):
    return create_user("accommodation_manager")


@pytest.fixture
def resident_user(create_user):
    return create_user("resident")


@pytest.fixture
def maintenance_context(create_user):
    """
    Creates an independent building, floor, and room hierarchy.

    This fixture depends on create_user so its cleanup runs before
    the user fixture cleanup.
    """
    with SessionLocal() as db:
        building = Building(
            code=unique_building_code(),
            name="Maintenance Test Building",
            address="Coimbatore, Tamil Nadu",
            worksite_distance_km=5.0,
            is_active=True,
        )

        db.add(building)
        db.flush()

        floor = Floor(
            building_id=building.id,
            floor_number=1,
            name="Ground Floor",
        )

        db.add(floor)
        db.flush()

        room = Room(
            floor_id=floor.id,
            room_number=f"M-{uuid.uuid4().hex[:6]}",
            room_type="standard",
            capacity=2,
            gender_policy="mixed",
            status="available",
        )

        db.add(room)
        db.commit()

        building_id = building.id
        floor_id = floor.id
        room_id = room.id

    yield {
        "building_id": building_id,
        "floor_id": floor_id,
        "room_id": room_id,
    }

    with SessionLocal() as db:
        db.query(MaintenanceRequest).filter(
            MaintenanceRequest.room_id == room_id
        ).delete(synchronize_session=False)

        room = db.get(Room, room_id)
        if room:
            db.delete(room)

        floor = db.get(Floor, floor_id)
        if floor:
            db.delete(floor)

        building = db.get(Building, building_id)
        if building:
            db.delete(building)

        db.commit()


def create_request(
    *,
    room_id,
    reported_by,
    status="open",
    priority="medium",
    assigned_to=None,
    title="Water leakage",
    description="Water leakage near the bathroom.",
    resolution_notes=None,
):
    with SessionLocal() as db:
        request = MaintenanceRequest(
            room_id=room_id,
            reported_by=reported_by,
            assigned_to=assigned_to,
            title=title,
            description=description,
            priority=priority,
            status=status,
            resolution_notes=resolution_notes,
        )

        db.add(request)
        db.commit()
        db.refresh(request)

        return request.id


def create_payload(room_id, **overrides):
    payload = {
        "room_id": str(room_id),
        "title": "Water leakage",
        "description": "Water leakage near the bathroom.",
        "priority": "high",
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------
# Creation tests
# ---------------------------------------------------------------------


def test_resident_can_create_maintenance_request(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    payload = create_payload(
        maintenance_context["room_id"]
    )

    response = client.post(
        "/api/v1/maintenance",
        json=payload,
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["room_id"] == str(
        maintenance_context["room_id"]
    )
    assert data["reported_by"] == resident_user["id"]
    assert data["title"] == payload["title"]
    assert data["description"] == payload["description"]
    assert data["priority"] == "high"
    assert data["status"] == "open"
    assert data["assigned_to"] is None


def test_manager_can_create_maintenance_request(
    client: TestClient,
    manager_user,
    maintenance_context,
):
    response = client.post(
        "/api/v1/maintenance",
        json=create_payload(
            maintenance_context["room_id"]
        ),
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 201
    assert response.json()["reported_by"] == manager_user["id"]


def test_create_request_uses_default_priority(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    payload = create_payload(
        maintenance_context["room_id"]
    )
    payload.pop("priority")

    response = client.post(
        "/api/v1/maintenance",
        json=payload,
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 201
    assert response.json()["priority"] == "medium"


def test_create_request_trims_whitespace(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    payload = create_payload(
        maintenance_context["room_id"],
        title="  Water leakage  ",
        description="  Water leakage near bathroom.  ",
    )

    response = client.post(
        "/api/v1/maintenance",
        json=payload,
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 201
    assert response.json()["title"] == "Water leakage"
    assert response.json()["description"] == (
        "Water leakage near bathroom."
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "  "),
        ("description", "    "),
        ("title", "AB"),
        ("description", "Test"),
    ],
)
def test_create_request_rejects_invalid_text(
    client: TestClient,
    resident_user,
    maintenance_context,
    field,
    value,
):
    payload = create_payload(
        maintenance_context["room_id"],
        **{field: value},
    )

    response = client.post(
        "/api/v1/maintenance",
        json=payload,
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 422


def test_create_request_rejects_invalid_priority(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    response = client.post(
        "/api/v1/maintenance",
        json=create_payload(
            maintenance_context["room_id"],
            priority="critical",
        ),
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 422


def test_create_request_rejects_invalid_room_id(
    client: TestClient,
    resident_user,
):
    response = client.post(
        "/api/v1/maintenance",
        json=create_payload(uuid.uuid4()),
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 404


def test_create_request_rejects_inactive_room(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    room_id = maintenance_context["room_id"]

    with SessionLocal() as db:
        room = db.get(Room, room_id)
        room.status = RoomStatus.INACTIVE
        db.commit()

    response = client.post(
        "/api/v1/maintenance",
        json=create_payload(room_id),
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Maintenance requests cannot be created for inactive rooms."
    )


def test_create_request_allows_room_under_maintenance(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    room_id = maintenance_context["room_id"]

    with SessionLocal() as db:
        room = db.get(Room, room_id)
        room.status = RoomStatus.UNDER_MAINTENANCE
        db.commit()

    response = client.post(
        "/api/v1/maintenance",
        json=create_payload(room_id),
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 201
    assert response.json()["status"] == "open"
    assert response.json()["room_id"] == str(room_id)


def test_list_filters_by_priority(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    urgent_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        priority="urgent",
    )

    create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        priority="low",
    )

    response = client.get(
        "/api/v1/maintenance",
        params={"priority": "urgent"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200

    returned_ids = {
        item["id"] for item in response.json()
    }

    assert str(urgent_id) in returned_ids
    assert all(
        item["priority"] == "urgent"
        for item in response.json()
    )


def test_list_filters_by_room(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.get(
        "/api/v1/maintenance",
        params={
            "room_id": str(maintenance_context["room_id"])
        },
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200

    returned_ids = {
        item["id"] for item in response.json()
    }

    assert str(request_id) in returned_ids

    assert all(
        item["room_id"] == str(
            maintenance_context["room_id"]
        )
        for item in response.json()
    )


def test_list_supports_pagination(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    for _ in range(3):
        create_request(
            room_id=maintenance_context["room_id"],
            reported_by=uuid.UUID(resident_user["id"]),
        )

    response = client.get(
        "/api/v1/maintenance",
        params={"skip": 0, "limit": 2},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


@pytest.mark.parametrize(
    ("params", "expected_status"),
    [
        ({"skip": -1}, 422),
        ({"limit": 0}, 422),
        ({"limit": 101}, 422),
        ({"status": "invalid"}, 422),
        ({"priority": "invalid"}, 422),
        ({"room_id": "invalid-uuid"}, 422),
    ],
)
def test_list_rejects_invalid_query_parameters(
    client: TestClient,
    manager_user,
    params,
    expected_status,
):
    response = client.get(
        "/api/v1/maintenance",
        params=params,
        headers=auth_headers(manager_user),
    )

    assert response.status_code == expected_status


# ---------------------------------------------------------------------
# Individual request retrieval tests
# ---------------------------------------------------------------------


def test_reporter_can_get_own_request(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.get(
        f"/api/v1/maintenance/{request_id}",
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(request_id)


def test_manager_can_get_another_users_request(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.get(
        f"/api/v1/maintenance/{request_id}",
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200


def test_other_resident_cannot_get_request(
    client: TestClient,
    resident_user,
    create_user,
    maintenance_context,
):
    another_resident = create_user("resident")

    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.get(
        f"/api/v1/maintenance/{request_id}",
        headers=auth_headers(another_resident),
    )

    assert response.status_code == 403


def test_get_missing_request_returns_404(
    client: TestClient,
    manager_user,
):
    response = client.get(
        f"/api/v1/maintenance/{uuid.uuid4()}",
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 404


# ---------------------------------------------------------------------
# Assignment tests
# ---------------------------------------------------------------------


def test_manager_can_assign_request(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": admin_user["id"]},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["assigned_to"] == admin_user["id"]
    assert data["status"] == "assigned"
    assert data["assigned_at"] is not None


def test_admin_can_assign_request(
    client: TestClient,
    admin_user,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": manager_user["id"]},
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 200
    assert response.json()["assigned_to"] == manager_user["id"]


def test_resident_cannot_assign_request(
    client: TestClient,
    resident_user,
    admin_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": admin_user["id"]},
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 403


def test_assignment_rejects_missing_technician(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": str(uuid.uuid4())},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 404


def test_assignment_rejects_inactive_technician(
    client: TestClient,
    manager_user,
    create_user,
    resident_user,
    maintenance_context,
):
    inactive_user = create_user(
        "accommodation_manager",
        is_active=False,
    )

    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": inactive_user["id"]},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 400


def test_assignment_rejects_resident_as_technician(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": resident_user["id"]},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 400


def test_assignment_rejects_closed_request(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        status="closed",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": admin_user["id"]},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 409


def test_assignment_rejects_invalid_payload(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/assign",
        json={"assigned_to": "invalid-uuid"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------
# Status transition tests
# ---------------------------------------------------------------------


def test_assigned_request_can_start_work(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        assigned_to=uuid.UUID(admin_user["id"]),
        status="assigned",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "in_progress"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"


def test_unassigned_request_cannot_start_work(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        status="assigned",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "in_progress"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 400


def test_work_can_be_resolved_with_notes(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        assigned_to=uuid.UUID(admin_user["id"]),
        status="in_progress",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={
            "status": "resolved",
            "resolution_notes": "Leak repaired and tested.",
        },
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "resolved"
    assert data["resolution_notes"] == (
        "Leak repaired and tested."
    )
    assert data["resolved_at"] is not None


def test_resolved_request_can_be_closed(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        status="resolved",
        resolution_notes="Repair completed.",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "closed"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "closed"
    assert data["closed_at"] is not None


def test_open_request_can_be_rejected_with_notes(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        status="open",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={
            "status": "rejected",
            "resolution_notes": "Duplicate request.",
        },
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200, response.text   
    assert response.json()["status"] == "rejected"
    assert response.json()["resolution_notes"] == (
        "Duplicate request."
    )


@pytest.mark.parametrize(
    "current_status",
    ["open", "assigned", "in_progress"],
)
def test_resolved_and_rejected_require_notes(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
    current_status,
):
    assigned_to = (
        uuid.UUID(admin_user["id"])
        if current_status in {"assigned", "in_progress"}
        else None
    )

    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        status=current_status,
        assigned_to=assigned_to,
    )

    target_status = (
    "resolved"
    if current_status == "in_progress"
    else "rejected"
   )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={
            "status": target_status,
            "resolution_notes": "   ",
        },
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 422


def test_status_update_rejects_same_status(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        status="open",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "open"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    ("current_status", "new_status"),
    [
        ("open", "resolved"),
        ("open", "closed"),
        ("assigned", "closed"),
        ("in_progress", "closed"),
        ("resolved", "assigned"),
        ("closed", "open"),
        ("rejected", "open"),
    ],
)
def test_status_update_rejects_forbidden_transitions(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
    current_status,
    new_status,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        status=current_status,
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={
            "status": new_status,
            "resolution_notes": "Transition test.",
        },
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 409


def test_assigned_request_can_be_reopened(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        assigned_to=uuid.UUID(admin_user["id"]),
        status="assigned",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "open"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "open"


def test_in_progress_request_can_return_to_assigned(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        assigned_to=uuid.UUID(admin_user["id"]),
        status="in_progress",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "assigned"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "assigned"


def test_resolved_request_can_return_to_in_progress(
    client: TestClient,
    manager_user,
    admin_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
        assigned_to=uuid.UUID(admin_user["id"]),
        status="resolved",
        resolution_notes="Initial repair completed.",
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "in_progress"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "in_progress"
    assert data["resolved_at"] is None
    assert data["closed_at"] is None


def test_resident_cannot_update_status(
    client: TestClient,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "rejected"},
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 403


def test_status_update_rejects_invalid_status(
    client: TestClient,
    manager_user,
    resident_user,
    maintenance_context,
):
    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=uuid.UUID(resident_user["id"]),
    )

    response = client.patch(
        f"/api/v1/maintenance/{request_id}/status",
        json={"status": "invalid"},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 422


def test_status_update_rejects_missing_request(
    client: TestClient,
    manager_user,
):
    response = client.patch(
        f"/api/v1/maintenance/{uuid.uuid4()}/status",
        json={"status": "closed", "resolution_notes": "Invalid."},
        headers=auth_headers(manager_user),
    )

    assert response.status_code == 404, response.text



def test_concurrent_status_updates_allow_only_one_transition(
    client,
    create_user,
    admin_user,
    resident_user,
    manager_user,
    maintenance_context,
):
    second_manager = create_user("accommodation_manager")

    request_id = create_request(
        room_id=maintenance_context["room_id"],
        reported_by=resident_user["id"],
        status="in_progress",
        assigned_to=admin_user["id"],
    )

    barrier = Barrier(2)

    def update_status(user, new_status, notes):
        barrier.wait(timeout=10)

        return client.patch(
            f"/api/v1/maintenance/{request_id}/status",
            headers=auth_headers(user),
            json={
                "status": new_status,
                "resolution_notes": notes,
            },
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        resolved_future = executor.submit(
            update_status,
            manager_user,
            "resolved",
            "Maintenance work completed successfully.",
        )

        rejected_future = executor.submit(
            update_status,
            second_manager,
            "rejected",
            "Request rejected after inspection.",
        )

        resolved_response = resolved_future.result(timeout=30)
        rejected_response = rejected_future.result(timeout=30)

    responses = [
        resolved_response,
        rejected_response,
    ]

    assert sorted(
        response.status_code for response in responses
    ) == [200, 409]

    successful_response = next(
        response
        for response in responses
        if response.status_code == 200
    )

    assert successful_response.json()["status"] in {
        "resolved",
        "rejected",
    }

    final_response = client.get(
        f"/api/v1/maintenance/{request_id}",
        headers=auth_headers(manager_user),
    )

    assert final_response.status_code == 200

    assert (
        final_response.json()["status"]
        == successful_response.json()["status"]
    )
