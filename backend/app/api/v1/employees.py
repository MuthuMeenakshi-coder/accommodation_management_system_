
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.allocation import Allocation
from app.models.employee import Employee
from app.models.enums import (
    AllocationStatus,
    EmploymentStatus,
    UserRole,
)
from app.models.user import User
from app.schemas.employee import (
    EmployeeCreate,
    EmployeeResponse,
    EmployeeUpdate,
)


router = APIRouter(prefix="/employees", tags=["Employees"])


MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)

ACTIVE_ALLOCATION_STATUSES = (
    AllocationStatus.ACTIVE,
    AllocationStatus.RESERVED,
)


def get_employee_or_404(db: Session, employee_id: UUID) -> Employee:
    employee = db.get(Employee, employee_id)

    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "EMPLOYEE_NOT_FOUND",
                "message": "Employee not found.",
            },
        )

    return employee


@router.get(
    "/me",
    response_model=EmployeeResponse,
    summary="Get the current resident's linked employee profile",
)
def get_my_employee_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the employee record linked to the authenticated user's account."""

    employee = db.scalar(
        select(Employee).where(Employee.user_id == current_user.id)
    )

    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "EMPLOYEE_PROFILE_NOT_LINKED",
                "message": (
                    "Your account is not linked to an employee profile."
                ),
            },
        )

    return employee


def check_active_allocations(
    db: Session,
    employee_id: UUID,
) -> int:
    return (
        db.scalar(
            select(func.count(Allocation.id)).where(
                Allocation.employee_id == employee_id,
                Allocation.status.in_(ACTIVE_ALLOCATION_STATUSES),
            )
        )
        or 0
    )


@router.post(
    "",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_employee(
    employee_data: EmployeeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    normalized_email = str(employee_data.email).strip().lower()
    normalized_code = employee_data.employee_code.strip()

    duplicate_employee = db.scalar(
        select(Employee).where(
            or_(
                func.lower(Employee.email) == normalized_email,
                func.lower(Employee.employee_code) == normalized_code.lower(),
            )
        )
    )

    if duplicate_employee:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMPLOYEE_ALREADY_EXISTS",
                "message": (
                    "An employee with this email or employee code "
                    "already exists."
                ),
            },
        )

    if employee_data.user_id is not None:
        linked_user = db.get(User, employee_data.user_id)

        if linked_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "USER_NOT_FOUND",
                    "message": "The linked user account was not found.",
                },
            )

        if not linked_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USER_INACTIVE",
                    "message": "Cannot link an inactive user account.",
                },
            )

        existing_link = db.scalar(
            select(Employee.id).where(
                Employee.user_id == employee_data.user_id
            )
        )

        if existing_link:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USER_ALREADY_LINKED",
                    "message": (
                        "This user account is already linked "
                        "to another employee."
                    ),
                },
            )

    if employee_data.employment_status in (
        EmploymentStatus.RESIGNED,
        EmploymentStatus.TERMINATED,
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_INITIAL_EMPLOYMENT_STATUS",
                "message": (
                    "Create the employee as active or on leave, "
                    "then use the employee update endpoint to record "
                    "a subsequent employment-status change."
                ),
            },
        )

    employee_values = employee_data.model_dump()
    employee_values["email"] = normalized_email
    employee_values["employee_code"] = normalized_code

    employee = Employee(**employee_values)

    try:
        db.add(employee)
        db.commit()
        db.refresh(employee)
        return employee

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMPLOYEE_CONFLICT",
                "message": (
                    "The employee conflicts with an existing employee "
                    "or user record."
                ),
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "EMPLOYEE_CREATE_FAILED",
                "message": "Unable to create the employee.",
            },
        ) from exc


@router.get("", response_model=list[EmployeeResponse])
def list_employees(
    employee_status: EmploymentStatus | None = Query(
        default=None,
        alias="employment_status",
    ),
    department: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
    ),
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
    ),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    query = select(Employee)

    if employee_status is not None:
        query = query.where(
            Employee.employment_status == employee_status
        )

    if department is not None:
        query = query.where(
            func.lower(Employee.department)
            == department.strip().lower()
        )

    if search is not None:
        search_term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Employee.employee_code.ilike(search_term),
                Employee.first_name.ilike(search_term),
                Employee.last_name.ilike(search_term),
                Employee.email.ilike(search_term),
            )
        )

    query = (
        query.order_by(Employee.employee_code)
        .offset(skip)
        .limit(limit)
    )

    return list(db.scalars(query).all())


@router.get("/{employee_id}", response_model=EmployeeResponse)
def get_employee(
    employee_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    return get_employee_or_404(db, employee_id)


@router.patch(
    "/{employee_id}",
    response_model=EmployeeResponse,
)
def update_employee(
    employee_id: UUID,
    employee_data: EmployeeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    employee = get_employee_or_404(db, employee_id)

    updates = employee_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "EMPTY_EMPLOYEE_UPDATE",
                "message": "At least one field must be provided.",
            },
        )

    if "email" in updates:
        if updates["email"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "INVALID_EMAIL",
                    "message": "Email cannot be null.",
                },
            )
        normalized_email = str(updates["email"]).strip().lower()
        duplicate_email = db.scalar(
            select(Employee.id).where(
                func.lower(Employee.email) == normalized_email,
                Employee.id != employee_id,
            )
        )
        if duplicate_email is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EMPLOYEE_ALREADY_EXISTS",
                    "message": "An employee with this email already exists.",
                },
            )
        updates["email"] = normalized_email

    if "user_id" in updates and updates["user_id"] is not None:
        linked_user = db.get(User, updates["user_id"])
        if linked_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "USER_NOT_FOUND",
                    "message": "The linked user account was not found.",
                },
            )
        if not linked_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USER_INACTIVE",
                    "message": "Cannot link an inactive user account.",
                },
            )
        existing_link = db.scalar(
            select(Employee.id).where(
                Employee.user_id == updates["user_id"],
                Employee.id != employee_id,
            )
        )
        if existing_link is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "USER_ALREADY_LINKED",
                    "message": (
                        "This user account is already linked "
                        "to another employee."
                    ),
                },
            )

    new_start_date = updates.get(
        "contract_start_date",
        employee.contract_start_date,
    )
    new_end_date = updates.get(
        "contract_end_date",
        employee.contract_end_date,
    )

    if new_end_date is not None and new_end_date < new_start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_CONTRACT_DATES",
                "message": (
                    "Contract end date cannot be before "
                    "contract start date."
                ),
            },
        )

    requested_status = updates.get("employment_status")

    if requested_status in (
        EmploymentStatus.RESIGNED,
        EmploymentStatus.TERMINATED,
    ):
        active_allocations = check_active_allocations(
            db,
            employee_id,
        )

        if active_allocations:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EMPLOYEE_HAS_ACTIVE_ALLOCATIONS",
                    "message": (
                        "The employee has active or reserved "
                        "accommodation allocations. Close or cancel "
                        "them before changing employment status."
                    ),
                },
            )

    for field, value in updates.items():
        setattr(employee, field, value)

    try:
        db.commit()
        db.refresh(employee)
        return employee

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMPLOYEE_CONFLICT",
                "message": (
                    "The employee update conflicts with an existing "
                    "database record."
                ),
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "EMPLOYEE_UPDATE_FAILED",
                "message": "Unable to update the employee.",
            },
        ) from exc


@router.delete(
    "/{employee_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def deactivate_employee(
    employee_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    employee = get_employee_or_404(db, employee_id)

    if employee.employment_status in (
        EmploymentStatus.RESIGNED,
        EmploymentStatus.TERMINATED,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMPLOYEE_ALREADY_INACTIVE",
                "message": "The employee is already inactive.",
            },
        )

    active_allocations = check_active_allocations(
        db,
        employee_id,
    )

    if active_allocations:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMPLOYEE_HAS_ACTIVE_ALLOCATIONS",
                "message": (
                    "Cannot deactivate an employee with active "
                    "or reserved accommodation allocations."
                ),
            },
        )

    employee.employment_status = EmploymentStatus.TERMINATED

    try:
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "EMPLOYEE_DEACTIVATION_FAILED",
                "message": "Unable to deactivate the employee.",
            },
        ) from exc
