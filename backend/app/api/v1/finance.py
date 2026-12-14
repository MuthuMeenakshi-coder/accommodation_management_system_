
import uuid

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.allocation import Allocation
from app.models.employee import Employee
from app.models.enums import (
    AllocationStatus,
    StatementStatus,
    UserRole,
)
from app.models.finance import RentStatement
from app.models.user import User
from app.schemas.finance import (
    RentStatementCreate,
    RentStatementResponse,
)

router = APIRouter(prefix="/finance", tags=["Finance"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)


def get_statement_or_404(
    db: Session,
    statement_id: uuid.UUID,
) -> RentStatement:
    statement = (
        db.query(RentStatement)
        .filter(RentStatement.id == statement_id)
        .first()
    )

    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rent statement not found.",
        )

    return statement


def get_allocation_or_404(
    db: Session,
    allocation_id: uuid.UUID,
    *,
    lock: bool = False,
) -> Allocation:
    query = db.query(Allocation).filter(
        Allocation.id == allocation_id
    )

    if lock:
        query = query.with_for_update()

    allocation = query.first()

    if allocation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Allocation not found.",
        )

    return allocation


def ensure_statement_access(
    db: Session,
    statement: RentStatement,
    current_user: User,
) -> None:
    if current_user.role in MANAGEMENT_ROLES:
        return

    employee = (
        db.query(Employee)
        .filter(Employee.id == statement.employee_id)
        .first()
    )

    if employee is None or employee.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this rent statement.",
        )


def calculate_rent(
    allocation: Allocation,
    period_start: date,
    period_end: date,
    monthly_rent: Decimal,
) -> tuple[int, int, Decimal]:
    """
    Calculate rent using inclusive calendar days.

    The billing period is inclusive.
    The actual check-in date is charged.
    The actual check-out date is also charged.
    """

    total_days = (period_end - period_start).days + 1

    if allocation.actual_check_in is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot generate rent for an allocation without an actual check-in.",
        )

    occupancy_start = max(
        period_start,
        allocation.start_date,
        allocation.actual_check_in.date(),
    )

    occupancy_end = period_end

    if allocation.end_date is not None:
        occupancy_end = min(
            occupancy_end,
            allocation.end_date,
        )

    if allocation.actual_check_out is not None:
        occupancy_end = min(
            occupancy_end,
            allocation.actual_check_out.date(),
        )

    if occupancy_end < occupancy_start:
        charged_days = 0
    else:
        charged_days = (
            occupancy_end - occupancy_start
        ).days + 1

    amount_due = (
        monthly_rent
        * Decimal(charged_days)
        / Decimal(total_days)
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    return total_days, charged_days, amount_due


def commit_and_refresh(
    db: Session,
    record: RentStatement,
) -> RentStatement:
    try:
        db.commit()
        db.refresh(record)
        return record

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A rent statement already exists for this allocation "
                "and billing period, or the data violates a database constraint."
            ),
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save the rent statement.",
        ) from exc


@router.post(
    "/statements",
    response_model=RentStatementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_rent_statement(
    payload: RentStatementCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    allocation = get_allocation_or_404(
        db,
        payload.allocation_id,
        lock=True,
    )

    if allocation.status in {
        AllocationStatus.RESERVED,
        AllocationStatus.CANCELLED,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rent statements cannot be created for reserved or cancelled allocations.",
        )

    if allocation.employee_id != payload.employee_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The employee does not belong to the specified allocation.",
        )

    if allocation.monthly_rent != payload.monthly_rent:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Monthly rent must match the rent recorded in the allocation.",
        )

    if payload.billing_period_end < payload.billing_period_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid billing period.",
        )

    # Prevent billing periods entirely outside the allocation.
    if payload.billing_period_end < allocation.start_date:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The billing period is before the allocation start date.",
        )

    if (
        allocation.end_date is not None
        and payload.billing_period_start > allocation.end_date
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The billing period is after the allocation end date.",
        )

    overlapping_statement = (
        db.query(RentStatement.id)
        .filter(
            RentStatement.allocation_id == allocation.id,
            RentStatement.status != StatementStatus.CANCELLED,
            RentStatement.billing_period_start <= payload.billing_period_end,
            RentStatement.billing_period_end >= payload.billing_period_start,
        )
        .first()
    )

    if overlapping_statement is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An overlapping rent statement already exists for this allocation and period.",
        )

    total_days, charged_days, amount_due = calculate_rent(
        allocation=allocation,
        period_start=payload.billing_period_start,
        period_end=payload.billing_period_end,
        monthly_rent=allocation.monthly_rent,
    )

    statement = RentStatement(
        allocation_id=allocation.id,
        employee_id=allocation.employee_id,
        billing_period_start=payload.billing_period_start,
        billing_period_end=payload.billing_period_end,
        monthly_rent=allocation.monthly_rent,
        total_days=total_days,
        charged_days=charged_days,
        amount_due=amount_due,
        status=StatementStatus.DRAFT,
        created_by=current_user.id,
        updated_by=current_user.id,
    )

    db.add(statement)

    return commit_and_refresh(db, statement)


@router.get(
    "/statements",
    response_model=list[RentStatementResponse],
)
def list_rent_statements(
    employee_id: uuid.UUID | None = Query(default=None),
    allocation_id: uuid.UUID | None = Query(default=None),
    statement_status: StatementStatus | None = Query(
        default=None,
        alias="status",
    ),
    billing_period_start: date | None = Query(default=None),
    billing_period_end: date | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(RentStatement)

    if current_user.role not in MANAGEMENT_ROLES:
        query = query.filter(
            RentStatement.employee_id.in_(
                db.query(Employee.id).filter(
                    Employee.user_id == current_user.id
                )
            )
        )

    if employee_id is not None:
        query = query.filter(
            RentStatement.employee_id == employee_id
        )

    if allocation_id is not None:
        query = query.filter(
            RentStatement.allocation_id == allocation_id
        )

    if statement_status is not None:
        query = query.filter(
            RentStatement.status == statement_status
        )

    if billing_period_start is not None:
        query = query.filter(
            RentStatement.billing_period_start >= billing_period_start
        )

    if billing_period_end is not None:
        query = query.filter(
            RentStatement.billing_period_end <= billing_period_end
        )

    return (
        query
        .order_by(
            RentStatement.billing_period_start.desc(),
            RentStatement.created_at.desc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/statements/{statement_id}",
    response_model=RentStatementResponse,
)
def get_rent_statement(
    statement_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    statement = get_statement_or_404(db, statement_id)

    ensure_statement_access(
        db,
        statement,
        current_user,
    )

    return statement


@router.patch(
    "/statements/{statement_id}/generate",
    response_model=RentStatementResponse,
)
def generate_rent_statement(
    statement_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    statement = (
        db.query(RentStatement)
        .filter(RentStatement.id == statement_id)
        .with_for_update()
        .first()
    )

    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rent statement not found.",
        )

    if statement.status != StatementStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft statements can be generated.",
        )

    statement.status = StatementStatus.GENERATED
    statement.generated_at = datetime.now(timezone.utc)
    statement.updated_by = current_user.id

    return commit_and_refresh(db, statement)


@router.patch(
    "/statements/{statement_id}/pay",
    response_model=RentStatementResponse,
)
def mark_rent_statement_paid(
    statement_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN)
    ),
):
    statement = (
        db.query(RentStatement)
        .filter(RentStatement.id == statement_id)
        .with_for_update()
        .first()
    )

    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rent statement not found.",
        )

    if statement.status != StatementStatus.GENERATED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only generated statements can be marked as paid.",
        )

    statement.status = StatementStatus.PAID
    statement.paid_at = datetime.now(timezone.utc)
    statement.updated_by = current_user.id

    return commit_and_refresh(db, statement)


@router.patch(
    "/statements/{statement_id}/cancel",
    response_model=RentStatementResponse,
)
def cancel_rent_statement(
    statement_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN)
    ),
):
    statement = (
        db.query(RentStatement)
        .filter(RentStatement.id == statement_id)
        .with_for_update()
        .first()
    )

    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rent statement not found.",
        )

    if statement.status not in {
        StatementStatus.DRAFT,
        StatementStatus.GENERATED,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft or generated statements can be cancelled.",
        )

    statement.status = StatementStatus.CANCELLED
    statement.updated_by = current_user.id

    return commit_and_refresh(db, statement)
