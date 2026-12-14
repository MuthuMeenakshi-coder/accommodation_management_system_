
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.security import hash_password
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.user import (
    StaffUserCreate,
    UserResponse,
    UserUpdate,
)


router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=list[UserResponse])
def list_users(
    role: UserRole | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1, max_length=150),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN)
    ),
):
    """List user accounts. Admin only."""

    query = select(User)

    if role is not None:
        query = query.where(User.role == role)

    if is_active is not None:
        query = query.where(User.is_active.is_(is_active))

    if search is not None:
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                User.email.ilike(term),
                User.full_name.ilike(term),
            )
        )

    query = (
        query.order_by(User.created_at.desc())
        .offset(skip)
        .limit(limit)
    )

    return list(db.scalars(query).all())


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN)
    ),
):
    """Retrieve a single user account. Admin only."""

    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "message": "The specified user was not found.",
            },
        )

    return user


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_staff_user(
    payload: StaffUserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN)
    ),
):
    """Create a manager, employee, or resident account (single admin enforced). Admin only."""

    requested_role = UserRole(payload.role)

    if requested_role == UserRole.ADMIN:
        existing_admin = db.scalar(
            select(User.id).where(User.role == UserRole.ADMIN)
        )
        if existing_admin is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "SINGLE_ADMIN_RESTRICTION",
                    "message": "Only one primary Admin account can exist.",
                },
            )

    existing = db.scalar(
        select(User).where(
            func.lower(User.email) == payload.email.lower()
        )
    )

    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMAIL_ALREADY_REGISTERED",
                "message": "An account with this email already exists.",
            },
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=requested_role,
        is_active=True,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "USER_CONFLICT",
                "message": "The user conflicts with an existing account.",
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "USER_CREATE_FAILED",
                "message": "Unable to create the user account.",
            },
        ) from exc


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
)
def update_user(
    user_id: UUID,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN)
    ),
):
    """Update a user account. Admin only."""

    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "message": "The specified user was not found.",
            },
        )

    updates = payload.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "EMPTY_USER_UPDATE",
                "message": "At least one field must be provided.",
            },
        )

    if "role" in updates and updates["role"] is not None:
        new_role = UserRole(updates["role"])
        if user.role == UserRole.ADMIN and new_role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CANNOT_CHANGE_PRIMARY_ADMIN_ROLE",
                    "message": "The primary Admin account's role cannot be changed.",
                },
            )
        if new_role == UserRole.ADMIN and user.role != UserRole.ADMIN:
            existing_admin = db.scalar(
                select(User.id).where(
                    User.role == UserRole.ADMIN,
                    User.id != user_id,
                )
            )
            if existing_admin is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "SINGLE_ADMIN_RESTRICTION",
                        "message": "Only one primary Admin account can exist.",
                    },
                )
        updates["role"] = new_role

    if "email" in updates and updates["email"] is not None:
        duplicate = db.scalar(
            select(User).where(
                func.lower(User.email) == updates["email"].lower(),
                User.id != user_id,
            )
        )

        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EMAIL_ALREADY_REGISTERED",
                    "message": "Another account already uses this email.",
                },
            )

        updates["email"] = updates["email"].lower()

    if updates.get("is_active") is False:
        if user.id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CANNOT_DEACTIVATE_SELF",
                    "message": "You cannot deactivate your own account.",
                },
            )
        if user.role == UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CANNOT_DEACTIVATE_ADMIN",
                    "message": "The primary Admin account cannot be deactivated.",
                },
            )

    if "password" in updates:
        raw_password = updates.pop("password")
        if raw_password is not None:
            user.password_hash = hash_password(raw_password)

    for field, value in updates.items():
        if value is not None:
            setattr(user, field, value)

    try:
        db.commit()
        db.refresh(user)
        return user

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "USER_CONFLICT",
                "message": "The user conflicts with an existing account.",
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "USER_UPDATE_FAILED",
                "message": "Unable to update the user account.",
            },
        ) from exc
