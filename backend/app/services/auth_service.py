
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.employee import Employee
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest
from app.schemas.user import UserCreate, UserResponse


def _resolve_employee_link(
    db: Session,
    user_data: UserCreate,
) -> Employee | None:
    """
    Resolve the employee record a resident registration links to.

    Linking precedence:
    1. An explicit employee code supplied during registration.
    2. An employee record sharing the registration email.

    Explicit codes must match an existing, unlinked employee record.
    """

    code = (user_data.employee_code or "").strip()

    if code:
        employee = db.scalar(
            select(Employee).where(
                func.lower(Employee.employee_code) == code.lower()
            )
        )

        if employee is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "EMPLOYEE_NOT_FOUND",
                    "message": (
                        "The provided employee code does not match "
                        "any registered employee."
                    ),
                },
            )

        if employee.user_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EMPLOYEE_ALREADY_LINKED",
                    "message": (
                        "This employee record is already linked "
                        "to another user account."
                    ),
                },
            )

        return employee

    employee = db.scalar(
        select(Employee).where(
            func.lower(Employee.email) == user_data.email.lower()
        )
    )

    if employee is not None and employee.user_id is None:
        return employee

    return None


def register_user(
    db: Session,
    user_data: UserCreate,
) -> AuthResponse:
    """Register a new resident account and issue an access token."""

    employee_link = _resolve_employee_link(
        db,
        user_data,
    )

    existing_user = db.scalar(
        select(User).where(
            func.lower(User.email) == user_data.email.lower()
        )
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMAIL_ALREADY_REGISTERED",
                "message": "An account with this email already exists.",
            },
        )

    user = User(
        email=user_data.email.lower(),
        password_hash=hash_password(user_data.password),
        full_name=user_data.full_name,
        role=UserRole.RESIDENT,
        is_active=True,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "REGISTRATION_CONFLICT",
                "message": "An account with these details already exists.",
            },
        ) from exc

    if employee_link is not None:
        employee_link.user_id = user.id

        try:
            db.commit()

        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EMPLOYEE_LINK_CONFLICT",
                    "message": (
                        "The employee record could not be linked "
                        "to the new account."
                    ),
                },
            ) from exc

    access_token = create_access_token(user.id)

    return AuthResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


def authenticate_user(
    db: Session,
    credentials: LoginRequest,
) -> AuthResponse:
    """Authenticate a user and issue an access token."""

    user = db.scalar(
        select(User).where(
            func.lower(User.email) == credentials.email.lower()
        )
    )

    if user is None or not verify_password(
        credentials.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Email or password is incorrect.",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_INACTIVE",
                "message": "This account is inactive. Contact an administrator.",
            },
        )

    user.last_login_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise

    access_token = create_access_token(user.id)

    return AuthResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )
