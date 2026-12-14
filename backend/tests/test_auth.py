import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.core.security import create_access_token, hash_password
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
            password_hash=hash_password(password),
            role="resident",
            is_active=True,
        )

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
    assert data["access_token"]

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.password_hash != "StrongPassword@123"

        db.delete(user)
        db.commit()


def test_register_user_cannot_assign_admin_role(client: TestClient):
    email = unique_email()

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword@123",
            "full_name": "Unauthorized Admin",
            "role": "admin",
        },
    )

    if response.status_code == 201:
        assert response.json()["user"]["role"] == "resident"

        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == email))
            if user:
                db.delete(user)
                db.commit()
    else:
        assert response.status_code == 422


def test_register_duplicate_email_returns_conflict(
    client: TestClient,
    test_user,
):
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


def test_login_wrong_password_returns_401(
    client: TestClient,
    test_user,
):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": test_user["email"],
            "password": "WrongPassword@123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_inactive_user_cannot_login(
    client: TestClient,
    test_user,
):
    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(User.email == test_user["email"])
        )

        assert user is not None
        user.is_active = False
        db.commit()

    response = client.post(
        "/api/v1/auth/login",
        json=test_user,
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ACCOUNT_INACTIVE"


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

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == test_user["email"]
    assert response.json()["role"] == "resident"

def test_current_user_with_invalid_token_returns_401(
    client: TestClient,
):
    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": "Bearer invalid.jwt.token"
        },
    )

    assert response.status_code == 401

def test_current_user_with_expired_token_returns_401(
    client: TestClient,
    test_user,
):
    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(User.email == test_user["email"])
        )
        assert user is not None
        user_id = user.id

    now = datetime.now(timezone.utc)

    expired_token = jwt.encode(
        {
            "sub": str(user_id),
            "iat": now - timedelta(minutes=60),
            "exp": now - timedelta(minutes=30),
            "type": "access",
        },
        settings.JWT_SECRET_KEY.get_secret_value(),
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {expired_token}"
        },
    )

    assert response.status_code == 401

def test_current_user_with_tampered_token_returns_401(
    client: TestClient,
    test_user,
):
    login_response = client.post(
        "/api/v1/auth/login",
        json=test_user,
    )

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    tampered_token = token[:-5] + "xxxxx"

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {tampered_token}"
        },
    )

    assert response.status_code == 401

def test_current_user_with_refresh_token_returns_401(
    client: TestClient,
):
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=10),
        "type": "refresh",
    }

    refresh_token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY.get_secret_value(),
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {refresh_token}"
        },
    )

    assert response.status_code == 401

def test_current_user_with_nonexistent_user_token_returns_401(
    client: TestClient,
):
    token = create_access_token(uuid.uuid4())

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 401