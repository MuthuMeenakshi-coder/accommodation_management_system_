import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import create_access_token, hash_password
from app.database.session import SessionLocal
from app.models.building import Building
from app.models.user import User


def unique_email() -> str:
    return f"building_{uuid.uuid4().hex[:12]}@example.com"


def unique_building_code() -> str:
    return f"BLD-{uuid.uuid4().hex[:10].upper()}"


@pytest.fixture
def create_user():
    created_emails = []

    def _create_user(role: str = "resident") -> dict:
        email = unique_email()
        password = "TestPassword@123"

        with SessionLocal() as db:
            if role == "admin":
                existing_admin = db.scalar(
                    select(User).where(User.role == "admin")
                )
                if existing_admin is not None:
                    return {
                        "email": existing_admin.email,
                        "password": password,
                        "token": create_access_token(existing_admin.id),
                    }

            user = User(
                email=email,
                full_name=f"Building Test {role.title()}",
                password_hash=hash_password(password),
                role=role,
                is_active=True,
            )

            db.add(user)
            db.commit()
            db.refresh(user)

            token = create_access_token(user.id)

        created_emails.append(email)

        return {
            "email": email,
            "password": password,
            "token": token,
        }

    yield _create_user

    with SessionLocal() as db:
        for email in created_emails:
            user = db.scalar(
                select(User).where(User.email == email)
            )

            if user:
                db.delete(user)

        db.commit()


@pytest.fixture
def admin_user(create_user):
    return create_user("admin")


@pytest.fixture
def resident_user(create_user):
    return create_user("resident")


@pytest.fixture
def building():
    code = unique_building_code()

    with SessionLocal() as db:
        record = Building(
            code=code,
            name="Test Accommodation Building",
            address="Coimbatore, Tamil Nadu",
            worksite_distance_km=5.5,
            is_active=True,
        )

        db.add(record)
        db.commit()
        db.refresh(record)

        building_id = record.id

    yield {
        "id": str(building_id),
        "code": code,
    }

    with SessionLocal() as db:
        record = db.get(Building, building_id)

        if record:
            db.delete(record)
            db.commit()


def auth_headers(user: dict) -> dict:
    return {
        "Authorization": f"Bearer {user['token']}"
    }


def building_payload() -> dict:
    return {
        "code": unique_building_code(),
        "name": "New Accommodation Building",
        "address": "Coimbatore, Tamil Nadu",
        "worksite_distance_km": 7.5,
    }


def test_admin_can_create_building(
    client: TestClient,
    admin_user,
):
    payload = building_payload()

    response = client.post(
        "/api/v1/buildings",
        json=payload,
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["code"] == payload["code"]
    assert data["name"] == payload["name"]
    assert data["address"] == payload["address"]
    assert data["is_active"] is True

    with SessionLocal() as db:
        record = db.scalar(
            select(Building).where(
                Building.code == payload["code"]
            )
        )

        assert record is not None

        db.delete(record)
        db.commit()


def test_resident_cannot_create_building(
    client: TestClient,
    resident_user,
):
    response = client.post(
        "/api/v1/buildings",
        json=building_payload(),
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == (
        "INSUFFICIENT_PERMISSIONS"
    )


def test_unauthenticated_user_cannot_create_building(
    client: TestClient,
):
    response = client.post(
        "/api/v1/buildings",
        json=building_payload(),
    )

    assert response.status_code == 401


def test_resident_can_list_buildings(
    client: TestClient,
    resident_user,
    building,
):
    response = client.get(
        "/api/v1/buildings",
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 200
    assert isinstance(response.json(), list)

    building_ids = [
        item["id"] for item in response.json()
    ]

    assert building["id"] in building_ids


def test_resident_can_get_building(
    client: TestClient,
    resident_user,
    building,
):
    response = client.get(
        f"/api/v1/buildings/{building['id']}",
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 200
    assert response.json()["id"] == building["id"]
    assert response.json()["code"] == building["code"]


def test_resident_cannot_update_building(
    client: TestClient,
    resident_user,
    building,
):
    response = client.patch(
        f"/api/v1/buildings/{building['id']}",
        json={"name": "Unauthorized Building Update"},
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == (
        "INSUFFICIENT_PERMISSIONS"
    )


def test_admin_can_update_building(
    client: TestClient,
    admin_user,
    building,
):
    response = client.patch(
        f"/api/v1/buildings/{building['id']}",
        json={"name": "Updated Accommodation Building"},
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 200
    assert response.json()["name"] == (
        "Updated Accommodation Building"
    )


def test_resident_cannot_deactivate_building(
    client: TestClient,
    resident_user,
    building,
):
    response = client.delete(
        f"/api/v1/buildings/{building['id']}",
        headers=auth_headers(resident_user),
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == (
        "INSUFFICIENT_PERMISSIONS"
    )


def test_admin_can_deactivate_building(
    client: TestClient,
    admin_user,
    building,
):
    response = client.delete(
        f"/api/v1/buildings/{building['id']}",
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 204

    with SessionLocal() as db:
        record = db.get(
            Building,
            uuid.UUID(building["id"]),
        )

        assert record is not None
        assert record.is_active is False


def test_duplicate_building_code_returns_conflict(
    client: TestClient,
    admin_user,
    building,
):
    response = client.post(
        "/api/v1/buildings",
        json={
            "code": building["code"],
            "name": "Duplicate Building",
            "address": "Coimbatore, Tamil Nadu",
            "worksite_distance_km": 3.0,
        },
        headers=auth_headers(admin_user),
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == (
        "BUILDING_CODE_EXISTS"
    )


def test_building_gender_policy_defaults_to_mixed_and_updates(
    client: TestClient,
    admin_user,
    building,
):
    get_res = client.get(
        f"/api/v1/buildings/{building['id']}",
        headers=auth_headers(admin_user),
    )
    assert get_res.status_code == 200
    assert get_res.json()["gender_policy"] == "mixed"

    patch_res = client.patch(
        f"/api/v1/buildings/{building['id']}",
        json={"gender_policy": "male"},
        headers=auth_headers(admin_user),
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["gender_policy"] == "male"