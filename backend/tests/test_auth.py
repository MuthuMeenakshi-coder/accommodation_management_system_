
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.user import User


def unique_email() -> str:
    return f"test_{uuid.uuid4().hex[:12]}@example.com"


@pytest.fixture
def test_user():
    email = unique_email()
    password = "TestPassword@123"

    with SessionLocal() as db:
        user = User(
            email=email,
            full_name="Authentication Test User",
            password_hash="$argon2id$invalid-placeholder",
            role="resident",
            is_active=True,
        )

        from app.core.security import hash_password

        user.password_hash = hash_password(password)
        db.add(user)
        db.commit()

    yield {"email": email, "password": password}

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            db.delete(user)
            db.commit()


def test_register_user_success(client: TestClient):
    email = unique_email()

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword@123",
            "full_name": "New Resident",
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["user"]["email"] == email
    assert data["user"]["role"] == "resident"
    assert "access_token" in data

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.password_hash != "StrongPassword@123"

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            db.delete(user)
            db.commit()


def test_register_duplicate_email_returns_conflict(client: TestClient, test_user):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": test_user["email"],
            "password": "AnotherPassword@123",
            "full_name": "Duplicate Resident",
        },
    )

    assert response.status_code == 409


def test_login_success(client: TestClient, test_user):
    response = client.post(
        "/api/v1/auth/login",
        json=test_user,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["user"]["email"] == test_user["email"]
    assert data["user"]["role"] == "resident"
    assert data["token_type"] == "bearer"
    assert data["access_token"]


def test_login_wrong_password_returns_401(client: TestClient, test_user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": test_user["email"],
            "password": "WrongPassword@123",
        },
    )

    assert response.status_code == 401


def test_current_user_without_token_returns_401(client: TestClient):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_current_user_with_valid_token_returns_profile(
    client: TestClient,
    test_user,
):
    login_response = client.post(
        "/api/v1/auth/login",
        json=test_user,
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == test_user["email"]
    assert response.json()["role"] == "resident"
