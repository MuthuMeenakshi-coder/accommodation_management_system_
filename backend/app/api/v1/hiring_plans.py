
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.hiring_plan import HiringPlan
from app.models.user import User
from app.schemas.hiring_plan import (
    HiringPlanCreate,
    HiringPlanResponse,
    HiringPlanUpdate,
)

router = APIRouter(prefix="/hiring-plans", tags=["Hiring Plans"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)


@router.post(
    "",
    response_model=HiringPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_hiring_plan(
    payload: HiringPlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Create a new hiring plan."""

    department = payload.department.strip()
    worksite = payload.worksite.strip()

    existing_plan = db.scalar(
        select(HiringPlan).where(
            func.lower(HiringPlan.department) == department.lower(),
            func.lower(HiringPlan.worksite) == worksite.lower(),
            HiringPlan.expected_start_date == payload.expected_start_date,
        )
    )

    if existing_plan:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A hiring plan already exists for this department, worksite, and start date.",
        )

    hiring_plan = HiringPlan(
        department=department,
        planned_headcount=payload.planned_headcount,
        expected_start_date=payload.expected_start_date,
        worksite=worksite,
        notes=payload.notes,
        created_by=current_user.id,
        updated_by=current_user.id,
    )

    try:
        db.add(hiring_plan)
        db.commit()
        db.refresh(hiring_plan)
        return hiring_plan

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The hiring plan conflicts with an existing database record.",
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create the hiring plan.",
        ) from exc


@router.get(
    "",
    response_model=list[HiringPlanResponse],
)
def list_hiring_plans(
    department: str | None = Query(default=None, min_length=2, max_length=100),
    worksite: str | None = Query(default=None, min_length=2, max_length=150),
    start_date_from: date | None = Query(default=None),
    start_date_to: date | None = Query(default=None),
    search: str | None = Query(default=None, min_length=2, max_length=150),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """List hiring plans with filtering and pagination."""

    if (
        start_date_from is not None
        and start_date_to is not None
        and start_date_from > start_date_to
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date_from cannot be later than start_date_to.",
        )

    statement = select(HiringPlan)

    if department:
        statement = statement.where(
            func.lower(HiringPlan.department) == department.strip().lower()
        )

    if worksite:
        statement = statement.where(
            func.lower(HiringPlan.worksite) == worksite.strip().lower()
        )

    if start_date_from:
        statement = statement.where(
            HiringPlan.expected_start_date >= start_date_from
        )

    if start_date_to:
        statement = statement.where(
            HiringPlan.expected_start_date <= start_date_to
        )

    if search:
        search_pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                HiringPlan.department.ilike(search_pattern),
                HiringPlan.worksite.ilike(search_pattern),
                HiringPlan.notes.ilike(search_pattern),
            )
        )

    statement = (
        statement
        .order_by(
            HiringPlan.expected_start_date.asc(),
            HiringPlan.department.asc(),
        )
        .offset(skip)
        .limit(limit)
    )

    try:
        return db.scalars(statement).all()

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve hiring plans.",
        ) from exc


@router.get(
    "/{plan_id}",
    response_model=HiringPlanResponse,
)
def get_hiring_plan(
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Retrieve a hiring plan by ID."""

    hiring_plan = db.get(HiringPlan, plan_id)

    if hiring_plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hiring plan not found.",
        )

    return hiring_plan


@router.patch(
    "/{plan_id}",
    response_model=HiringPlanResponse,
)
def update_hiring_plan(
    plan_id: UUID,
    payload: HiringPlanUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Update an existing hiring plan."""

    hiring_plan = db.scalar(
        select(HiringPlan)
        .where(HiringPlan.id == plan_id)
        .with_for_update()
    )

    if hiring_plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hiring plan not found.",
        )

    updates = payload.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one field must be provided for an update.",
        )

    required_fields = {
        "department",
        "planned_headcount",
        "expected_start_date",
        "worksite",
    }

    for field in required_fields.intersection(updates):
        if updates[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field} cannot be null.",
            )

    if "department" in updates:
        updates["department"] = updates["department"].strip()

    if "worksite" in updates:
        updates["worksite"] = updates["worksite"].strip()

    if "department" in updates and len(updates["department"]) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Department must contain at least 2 characters.",
        )

    if "worksite" in updates and len(updates["worksite"]) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Worksite must contain at least 2 characters.",
        )

    if "expected_start_date" in updates:
        if updates["expected_start_date"] < date.today():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Expected hiring start date cannot be in the past.",
            )

    department = updates.get("department", hiring_plan.department)
    worksite = updates.get("worksite", hiring_plan.worksite)
    expected_start_date = updates.get(
        "expected_start_date",
        hiring_plan.expected_start_date,
    )

    duplicate_plan = db.scalar(
        select(HiringPlan).where(
            HiringPlan.id != plan_id,
            func.lower(HiringPlan.department) == department.lower(),
            func.lower(HiringPlan.worksite) == worksite.lower(),
            HiringPlan.expected_start_date == expected_start_date,
        )
    )

    if duplicate_plan:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another hiring plan already exists for this department, worksite, and start date.",
        )

    try:
        for field, value in updates.items():
            setattr(hiring_plan, field, value)
        hiring_plan.updated_by = current_user.id

        db.commit()
        db.refresh(hiring_plan)
        return hiring_plan

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The update conflicts with an existing database record.",
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update the hiring plan.",
        ) from exc


@router.delete(
    "/{plan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_hiring_plan(
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """Delete a hiring plan. Admin access only."""

    hiring_plan = db.scalar(
        select(HiringPlan)
        .where(HiringPlan.id == plan_id)
        .with_for_update()
    )

    if hiring_plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hiring plan not found.",
        )

    try:
        db.delete(hiring_plan)
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete the hiring plan.",
        ) from exc
