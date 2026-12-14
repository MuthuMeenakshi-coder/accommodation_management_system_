
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.employee import Employee
from app.models.enums import (
    AllocationStatus,
    BedStatus,
    EmploymentStatus,
    RoomStatus,
    UserRole,
)
from app.models.user import User
from app.schemas.allocation import (
    AllocationCancel,
    AllocationCheckIn,
    AllocationCheckOut,
    AllocationCreate,
    AllocationResponse,
    AllocationTransfer,
    AllocationUpdate,
)


router = APIRouter(prefix="/allocations", tags=["Allocations"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)

ACTIVE_ALLOCATION_STATUSES = (
    AllocationStatus.RESERVED.value,
    AllocationStatus.ACTIVE.value,
)


# ---------------------------------------------------------------------
# HTTP error helpers
# ---------------------------------------------------------------------

def raise_not_found(code: str, message: str) -> None:
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": code, "message": message},
    )


def raise_conflict(code: str, message: str) -> None:
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": code, "message": message},
    )


def raise_invalid(code: str, message: str) -> None:
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": code, "message": message},
    )


# ---------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------

def get_employee_for_user(
    db: Session,
    user: User,
) -> Employee:
    employee = db.scalar(
        select(Employee).where(Employee.user_id == user.id)
    )

    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "EMPLOYEE_PROFILE_NOT_LINKED",
                "message": (
                    "Your account is not linked to an employee profile."
                ),
            },
        )

    return employee


def lock_employee(
    db: Session,
    employee_id: UUID,
) -> Employee:
    employee = db.scalar(
        select(Employee)
        .where(Employee.id == employee_id)
        .with_for_update()
    )

    if employee is None:
        raise_not_found(
            "EMPLOYEE_NOT_FOUND",
            "The specified employee was not found.",
        )

    return employee


def lock_bed(
    db: Session,
    bed_id: UUID,
) -> Bed:
    # Lock only the bed row. Related objects are loaded lazily
    # when required, avoiding PostgreSQL FOR UPDATE outer-join issues.
    bed = db.scalar(
        select(Bed)
        .where(Bed.id == bed_id)
        .with_for_update()
    )

    if bed is None:
        raise_not_found(
            "BED_NOT_FOUND",
            "The specified bed was not found.",
        )

    return bed


def get_allocation_or_404(
    db: Session,
    allocation_id: UUID,
) -> Allocation:
    allocation = db.scalar(
        select(Allocation)
        .where(Allocation.id == allocation_id)
        .with_for_update()
    )

    if allocation is None:
        raise_not_found(
            "ALLOCATION_NOT_FOUND",
            "The specified allocation was not found.",
        )

    return allocation


def handle_database_error(
    db: Session,
    exc: SQLAlchemyError,
    code: str,
    message: str,
) -> None:
    db.rollback()

    if isinstance(exc, IntegrityError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ALLOCATION_CONSTRAINT_VIOLATION",
                "message": (
                    "The allocation conflicts with an existing allocation "
                    "or database constraint."
                ),
            },
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail={
            "code": code,
            "message": message,
        },
    ) from exc


# ---------------------------------------------------------------------
# Business validation
# ---------------------------------------------------------------------

def ensure_employee_eligible(
    employee: Employee,
    start_date: date,
    end_date: date | None,
) -> None:
    if employee.employment_status != EmploymentStatus.ACTIVE:
        raise_conflict(
            "EMPLOYEE_NOT_ACTIVE",
            "Only active employees can receive accommodation allocations.",
        )

    if start_date < employee.contract_start_date:
        raise_invalid(
            "ALLOCATION_BEFORE_CONTRACT",
            "Allocation cannot start before the employee's contract.",
        )

    if (
        employee.contract_end_date is not None
        and start_date > employee.contract_end_date
    ):
        raise_invalid(
            "ALLOCATION_AFTER_CONTRACT",
            "Allocation cannot start after the employee's contract ends.",
        )

    if (
        end_date is not None
        and employee.contract_end_date is not None
        and end_date > employee.contract_end_date
    ):
        raise_invalid(
            "ALLOCATION_EXCEEDS_CONTRACT",
            "Allocation cannot extend beyond the employee's contract.",
        )

    if end_date is not None and end_date < start_date:
        raise_invalid(
            "INVALID_ALLOCATION_DATE_RANGE",
            "Allocation end date cannot be before its start date.",
        )


def validate_bed_eligibility(
    bed: Bed,
    employee: Employee,
) -> None:
    room = bed.room
    floor = room.floor
    building = floor.building

    if not building.is_active:
        raise_conflict(
            "BUILDING_INACTIVE",
            "Cannot allocate a bed in an inactive building.",
        )

    if room.status in (
        RoomStatus.UNDER_MAINTENANCE,
        RoomStatus.INACTIVE,
    ):
        raise_conflict(
            "ROOM_UNAVAILABLE",
            "Cannot allocate a bed in a room under maintenance or inactive.",
        )

    if bed.status in (
        BedStatus.UNDER_MAINTENANCE,
        BedStatus.INACTIVE,
    ):
        raise_conflict(
            "BED_UNAVAILABLE",
            "The selected bed is under maintenance or inactive.",
        )

    building_policy = str(getattr(building, "gender_policy", "mixed")).lower()
    gender_policy = str(room.gender_policy).lower()

    employee_gender = getattr(
        employee.gender,
        "value",
        employee.gender,
    )
    employee_gender = str(employee_gender).lower()

    if building_policy == "male" and employee_gender != "male":
        raise_conflict(
            "BUILDING_GENDER_POLICY_MISMATCH",
            "This building is restricted to male employees.",
        )

    if building_policy == "female" and employee_gender != "female":
        raise_conflict(
            "BUILDING_GENDER_POLICY_MISMATCH",
            "This building is restricted to female employees.",
        )

    if building_policy not in ("male", "female", "mixed"):
        raise_conflict(
            "INVALID_BUILDING_GENDER_POLICY",
            "The building has an unsupported gender policy.",
        )

    if gender_policy == "male" and employee_gender != "male":
        raise_conflict(
            "ROOM_GENDER_POLICY_MISMATCH",
            "This room is restricted to male employees.",
        )

    if gender_policy == "female" and employee_gender != "female":
        raise_conflict(
            "ROOM_GENDER_POLICY_MISMATCH",
            "This room is restricted to female employees.",
        )

    if gender_policy not in ("male", "female", "mixed"):
        raise_conflict(
            "INVALID_ROOM_GENDER_POLICY",
            "The room has an unsupported gender policy.",
        )


def ensure_allocation_access(
    allocation: Allocation,
    user: User,
) -> None:
    if user.role not in MANAGEMENT_ROLES:
        employee = allocation.employee

        if employee.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "ALLOCATION_ACCESS_DENIED",
                    "message": (
                        "You cannot access another employee's allocation."
                    ),
                },
            )


def ensure_room_has_capacity(
    db: Session,
    bed: Bed,
    start_date: date,
    end_date: date | None,
    *,
    exclude_allocation_id: UUID | None = None,
) -> None:
    from sqlalchemy import func, or_

    window_end = end_date if end_date is not None else date.max
    query = (
        select(func.count(Allocation.id))
        .join(Bed, Allocation.bed_id == Bed.id)
        .where(
            Bed.room_id == bed.room_id,
            Allocation.status.in_(ACTIVE_ALLOCATION_STATUSES),
            Allocation.start_date <= window_end,
            or_(
                Allocation.end_date.is_(None),
                Allocation.end_date >= start_date,
            ),
        )
    )
    if exclude_allocation_id is not None:
        query = query.where(Allocation.id != exclude_allocation_id)

    overlapping_count = db.scalar(query) or 0
    if overlapping_count >= bed.room.capacity:
        raise_conflict(
            "ROOM_CAPACITY_EXCEEDED",
            "The room has reached its maximum occupancy capacity for these dates.",
        )


# ---------------------------------------------------------------------
# Bed and room status synchronization
# ---------------------------------------------------------------------

def synchronize_bed_status(
    db: Session,
    bed: Bed,
) -> None:
    if bed.status in (
        BedStatus.UNDER_MAINTENANCE,
        BedStatus.INACTIVE,
    ):
        return

    # Ensure pending allocation status changes are written before
    # querying the database. The session uses autoflush=False.
    db.flush()

    allocation_statuses = db.scalars(
        select(Allocation.status).where(
            Allocation.bed_id == bed.id,
            Allocation.status.in_(ACTIVE_ALLOCATION_STATUSES),
        )
    ).all()

    if AllocationStatus.ACTIVE.value in allocation_statuses:
        bed.status = BedStatus.OCCUPIED

    elif AllocationStatus.RESERVED.value in allocation_statuses:
        bed.status = BedStatus.RESERVED

    else:
        bed.status = BedStatus.AVAILABLE



def synchronize_room_status(
    db: Session,
    bed: Bed,
) -> None:
    room = bed.room

    if room.status in (
        RoomStatus.UNDER_MAINTENANCE,
        RoomStatus.INACTIVE,
    ):
        return

    active_allocation_exists = db.scalar(
        select(Allocation.id)
        .join(Bed, Allocation.bed_id == Bed.id)
        .where(
            Bed.room_id == room.id,
            Allocation.status == AllocationStatus.ACTIVE.value,
        )
        .limit(1)
    )

    room.status = (
        RoomStatus.OCCUPIED
        if active_allocation_exists
        else RoomStatus.AVAILABLE
    )


# ---------------------------------------------------------------------
# Create allocation
# ---------------------------------------------------------------------

@router.post(
    "",
    response_model=AllocationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_allocation(
    allocation_data: AllocationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    if allocation_data.start_date < date.today():
        raise_invalid(
            "ALLOCATION_START_DATE_IN_PAST",
            "A new allocation cannot start in the past.",
        )

    try:
        employee = lock_employee(
            db,
            allocation_data.employee_id,
        )

        bed = lock_bed(
            db,
            allocation_data.bed_id,
        )

        ensure_employee_eligible(
            employee,
            allocation_data.start_date,
            allocation_data.end_date,
        )

        validate_bed_eligibility(
            bed,
            employee,
        )

        if bed.status != BedStatus.AVAILABLE:
            raise_conflict(
                "BED_NOT_AVAILABLE",
                "The selected bed is not available for allocation.",
            )

        ensure_room_has_capacity(
            db,
            bed,
            allocation_data.start_date,
            allocation_data.end_date,
        )

        if (
            allocation_data.monthly_rent is not None
            and allocation_data.monthly_rent != Decimal(bed.monthly_rent)
        ):
            raise_invalid(
                "ALLOCATION_RENT_MISMATCH",
                "Allocation rent must match the bed's configured monthly rent.",
            )

        allocation = Allocation(
            employee_id=employee.id,
            bed_id=bed.id,
            start_date=allocation_data.start_date,
            end_date=allocation_data.end_date,
            monthly_rent=bed.monthly_rent,
            status=AllocationStatus.RESERVED.value,
            notes=allocation_data.notes,
            created_by=current_user.id,
            updated_by=current_user.id,
        )

        db.add(allocation)
        db.flush()

        bed.status = BedStatus.RESERVED

        db.commit()
        db.refresh(allocation)

        return allocation

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        handle_database_error(
            db,
            exc,
            "ALLOCATION_CREATE_FAILED",
            "Unable to create the allocation.",
        )


# ---------------------------------------------------------------------
# List allocations
# ---------------------------------------------------------------------

@router.get(
    "",
    response_model=list[AllocationResponse],
)
def list_allocations(
    employee_id: UUID | None = Query(default=None),
    bed_id: UUID | None = Query(default=None),
    allocation_status: AllocationStatus | None = Query(
        default=None,
        alias="status",
    ),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if (
        start_date is not None
        and end_date is not None
        and end_date < start_date
    ):
        raise_invalid(
            "INVALID_FILTER_DATE_RANGE",
            "Filter end date cannot be before filter start date.",
        )

    query = select(Allocation).options(
        joinedload(Allocation.employee),
        joinedload(Allocation.bed),
    )

    if current_user.role not in MANAGEMENT_ROLES:
        employee = get_employee_for_user(
            db,
            current_user,
        )
        query = query.where(
            Allocation.employee_id == employee.id
        )

    elif employee_id is not None:
        query = query.where(
            Allocation.employee_id == employee_id
        )

    if bed_id is not None:
        query = query.where(
            Allocation.bed_id == bed_id
        )

    if allocation_status is not None:
        query = query.where(
            Allocation.status == allocation_status.value
        )

    # Return allocations overlapping the requested date range.
    if start_date is not None:
        query = query.where(
            (Allocation.end_date.is_(None))
            | (Allocation.end_date >= start_date)
        )

    if end_date is not None:
        query = query.where(
            Allocation.start_date <= end_date
        )

    query = (
        query
        .order_by(Allocation.start_date.desc())
        .offset(skip)
        .limit(limit)
    )

    return list(
        db.scalars(query).unique().all()
    )


# ---------------------------------------------------------------------
# Get allocation
# ---------------------------------------------------------------------

@router.get(
    "/{allocation_id}",
    response_model=AllocationResponse,
)
def get_allocation(
    allocation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    allocation = db.scalar(
        select(Allocation)
        .options(
            joinedload(Allocation.employee),
            joinedload(Allocation.bed),
        )
        .where(Allocation.id == allocation_id)
    )

    if allocation is None:
        raise_not_found(
            "ALLOCATION_NOT_FOUND",
            "The specified allocation was not found.",
        )

    ensure_allocation_access(
        allocation,
        current_user,
    )

    return allocation


# ---------------------------------------------------------------------
# Update reserved allocation
# ---------------------------------------------------------------------

@router.patch(
    "/{allocation_id}",
    response_model=AllocationResponse,
)
def update_allocation(
    allocation_id: UUID,
    allocation_data: AllocationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    try:
        allocation = get_allocation_or_404(
            db,
            allocation_id,
        )

        if allocation.status != AllocationStatus.RESERVED.value:
            raise_conflict(
                "ALLOCATION_NOT_EDITABLE",
                "Only reserved allocations can be edited.",
            )

        updates = allocation_data.model_dump(
            exclude_unset=True,
        )

        if not updates:
            raise_invalid(
                "EMPTY_ALLOCATION_UPDATE",
                "At least one field must be provided.",
            )

        if "end_date" in updates:
            new_end_date = updates["end_date"]

            if new_end_date is not None:
                if new_end_date < allocation.start_date:
                    raise_invalid(
                        "INVALID_ALLOCATION_DATE_RANGE",
                        "Allocation end date cannot be before its start date.",
                    )

                if (
                    allocation.employee.contract_end_date is not None
                    and new_end_date > allocation.employee.contract_end_date
                ):
                    raise_invalid(
                        "ALLOCATION_EXCEEDS_CONTRACT",
                        "Allocation cannot extend beyond the employee's contract.",
                    )

        if "monthly_rent" in updates:
            new_rent = updates["monthly_rent"]

            if new_rent is None:
                raise_invalid(
                    "INVALID_MONTHLY_RENT",
                    "Monthly rent cannot be null.",
                )

            if new_rent != allocation.bed.monthly_rent:
                raise_invalid(
                    "ALLOCATION_RENT_MISMATCH",
                    "Allocation rent must match the bed's configured monthly rent.",
                )

        for field, value in updates.items():
            setattr(allocation, field, value)

        allocation.updated_by = current_user.id

        db.commit()
        db.refresh(allocation)

        return allocation

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        handle_database_error(
            db,
            exc,
            "ALLOCATION_UPDATE_FAILED",
            "Unable to update the allocation.",
        )


# ---------------------------------------------------------------------
# Check in
# ---------------------------------------------------------------------

@router.post(
    "/{allocation_id}/check-in",
    response_model=AllocationResponse,
)
def check_in(
    allocation_id: UUID,
    check_in_data: AllocationCheckIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    try:
        allocation = get_allocation_or_404(
            db,
            allocation_id,
        )

        if allocation.status != AllocationStatus.RESERVED.value:
            raise_conflict(
                "ALLOCATION_NOT_RESERVED",
                "Only reserved allocations can be checked in.",
            )

        today = date.today()

        if today < allocation.start_date:
            raise_conflict(
                "CHECK_IN_TOO_EARLY",
                "The allocation start date has not been reached.",
            )

        if (
            allocation.end_date is not None
            and today > allocation.end_date
        ):
            raise_conflict(
                "ALLOCATION_EXPIRED",
                "The allocation end date has already passed.",
            )

        employee = lock_employee(
            db,
            allocation.employee_id,
        )

        bed = lock_bed(
            db,
            allocation.bed_id,
        )

        ensure_employee_eligible(
            employee,
            allocation.start_date,
            allocation.end_date,
        )

        validate_bed_eligibility(
            bed,
            employee,
        )

        if bed.status not in (
            BedStatus.AVAILABLE,
            BedStatus.RESERVED,
        ):
            raise_conflict(
                "BED_NOT_AVAILABLE",
                "The bed is not available for check-in.",
            )

        allocation.status = AllocationStatus.ACTIVE.value
        allocation.actual_check_in = datetime.now(timezone.utc)
        allocation.updated_by = current_user.id

        if check_in_data.notes:
            allocation.notes = (
                f"{allocation.notes}\n{check_in_data.notes}"
                if allocation.notes
                else check_in_data.notes
            )

        bed.status = BedStatus.OCCUPIED
        bed.room.status = RoomStatus.OCCUPIED

        db.commit()
        db.refresh(allocation)

        return allocation

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        handle_database_error(
            db,
            exc,
            "ALLOCATION_CHECK_IN_FAILED",
            "Unable to check in the allocation.",
        )


# ---------------------------------------------------------------------
# Check out
# ---------------------------------------------------------------------

@router.post(
    "/{allocation_id}/check-out",
    response_model=AllocationResponse,
)
def check_out(
    allocation_id: UUID,
    check_out_data: AllocationCheckOut,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    try:
        allocation = get_allocation_or_404(
            db,
            allocation_id,
        )

        if allocation.status != AllocationStatus.ACTIVE.value:
            raise_conflict(
                "ALLOCATION_NOT_ACTIVE",
                "Only active allocations can be checked out.",
            )

        now = datetime.now(timezone.utc)
        checkout_date = now.date()

        if checkout_date < allocation.start_date:
            raise_conflict(
                "INVALID_CHECK_OUT_DATE",
                "Check-out cannot occur before the allocation start date.",
            )

        if (
            allocation.actual_check_in is not None
            and now < allocation.actual_check_in
        ):
            raise_conflict(
                "INVALID_CHECK_OUT_DATE",
                "Check-out cannot occur before check-in.",
            )

        if (
            allocation.end_date is not None
            and checkout_date > allocation.end_date
        ):
            raise_conflict(
                "ALLOCATION_ALREADY_EXPIRED",
                "The allocation's scheduled end date has passed.",
            )

        bed = lock_bed(
            db,
            allocation.bed_id,
        )

        allocation.status = AllocationStatus.CHECKED_OUT.value
        allocation.actual_check_out = now
        allocation.end_date = checkout_date
        allocation.updated_by = current_user.id

        if check_out_data.notes:
            allocation.notes = (
                f"{allocation.notes}\n{check_out_data.notes}"
                if allocation.notes
                else check_out_data.notes
            )

        synchronize_bed_status(
            db,
            bed,
        )

        synchronize_room_status(
            db,
            bed,
        )

        db.commit()
        db.refresh(allocation)

        return allocation

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        handle_database_error(
            db,
            exc,
            "ALLOCATION_CHECK_OUT_FAILED",
            "Unable to check out the allocation.",
        )


# ---------------------------------------------------------------------
# Transfer active allocation
# ---------------------------------------------------------------------

@router.post(
    "/{allocation_id}/transfer",
    response_model=AllocationResponse,
    status_code=status.HTTP_201_CREATED,
)
def transfer_allocation(
    allocation_id: UUID,
    transfer_data: AllocationTransfer,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    try:
        allocation = get_allocation_or_404(
            db,
            allocation_id,
        )

        if allocation.status != AllocationStatus.ACTIVE.value:
            raise_conflict(
                "ALLOCATION_NOT_ACTIVE",
                "Only active allocations can be transferred.",
            )

        today = date.today()
        transfer_date = today + timedelta(days=1)

        if allocation.start_date >= today:
            raise_conflict(
                "INVALID_TRANSFER_DATE",
                "The current allocation must have started before today to transfer it.",
            )

        if (
            allocation.end_date is not None
            and allocation.end_date < transfer_date
        ):
            raise_conflict(
                "ALLOCATION_ALREADY_EXPIRED",
                "The current allocation cannot be transferred because its scheduled end date has passed.",
            )

        employee = lock_employee(
            db,
            allocation.employee_id,
        )

        new_bed = lock_bed(
            db,
            transfer_data.new_bed_id,
        )

        if new_bed.id == allocation.bed_id:
            raise_invalid(
                "SAME_BED_TRANSFER",
                "The destination bed must be different from the current bed.",
            )

        ensure_employee_eligible(
            employee,
            transfer_date,
            None,
        )

        validate_bed_eligibility(
            new_bed,
            employee,
        )

        if new_bed.status != BedStatus.AVAILABLE:
            raise_conflict(
                "DESTINATION_BED_NOT_AVAILABLE",
                "The destination bed is not available.",
            )

        ensure_room_has_capacity(
            db,
            new_bed,
            transfer_date,
            None,
            exclude_allocation_id=allocation.id,
        )

        new_allocation = Allocation(
            employee_id=allocation.employee_id,
            bed_id=new_bed.id,
            start_date=transfer_date,
            end_date=None,
            actual_check_in=None,
            actual_check_out=None,
            monthly_rent=new_bed.monthly_rent,
            status=AllocationStatus.RESERVED.value,
            transfer_reason=transfer_data.transfer_reason,
            notes=transfer_data.notes,
            created_by=current_user.id,
            updated_by=current_user.id,
        )

        # The existing allocation remains valid through today.
        # The replacement reservation starts tomorrow.
        # This prevents overlap under the inclusive PostgreSQL daterange.
        allocation.end_date = today
        allocation.actual_check_out = datetime.now(timezone.utc)
        allocation.status = AllocationStatus.TRANSFERRED.value
        allocation.updated_by = current_user.id

        db.add(new_allocation)
        db.flush()

        old_bed = lock_bed(
            db,
            allocation.bed_id,
        )

        synchronize_bed_status(
            db,
            old_bed,
        )

        synchronize_room_status(
            db,
            old_bed,
        )

        new_bed.status = BedStatus.RESERVED

        db.commit()
        db.refresh(new_allocation)

        return new_allocation

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        handle_database_error(
            db,
            exc,
            "ALLOCATION_TRANSFER_FAILED",
            "Unable to transfer the allocation.",
        )


# ---------------------------------------------------------------------
# Cancel reserved allocation
# ---------------------------------------------------------------------

@router.post(
    "/{allocation_id}/cancel",
    response_model=AllocationResponse,
)
def cancel_allocation(
    allocation_id: UUID,
    cancel_data: AllocationCancel,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    try:
        allocation = get_allocation_or_404(
            db,
            allocation_id,
        )

        if allocation.status != AllocationStatus.RESERVED.value:
            raise_conflict(
                "ALLOCATION_NOT_CANCELLABLE",
                "Only reserved allocations can be cancelled.",
            )

        bed = lock_bed(
            db,
            allocation.bed_id,
        )

        allocation.status = AllocationStatus.CANCELLED.value
        allocation.updated_by = current_user.id

        cancellation_note = (
            f"Cancellation reason: {cancel_data.reason}"
        )

        allocation.notes = (
            f"{allocation.notes}\n{cancellation_note}"
            if allocation.notes
            else cancellation_note
        )

        synchronize_bed_status(
            db,
            bed,
        )

        synchronize_room_status(
            db,
            bed,
        )

        db.commit()
        db.refresh(allocation)

        return allocation

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError as exc:
        handle_database_error(
            db,
            exc,
            "ALLOCATION_CANCEL_FAILED",
            "Unable to cancel the allocation.",
        )
