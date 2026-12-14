
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.enums import AllocationStatus, BedStatus, Gender, RoomStatus, UserRole
from app.models.floor import Floor
from app.models.room import Room
from app.models.user import User
from app.schemas.bed import BedCreate, BedResponse, BedUpdate
from app.services.availability_service import find_available_beds


router = APIRouter(prefix="/beds", tags=["Beds"])


@router.post(
    "",
    response_model=BedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_bed(
    bed_data: BedCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    room = db.get(Room, bed_data.room_id)

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "ROOM_NOT_FOUND",
                "message": "The specified room was not found.",
            },
        )

    if not room.floor.building.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_INACTIVE",
                "message": "Cannot add a bed to an inactive building.",
            },
        )

    if room.status == RoomStatus.INACTIVE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROOM_INACTIVE",
                "message": "Cannot add a bed to an inactive room.",
            },
        )

    existing_bed = db.scalar(
        select(Bed).where(
            Bed.room_id == bed_data.room_id,
            func.lower(Bed.bed_number) == bed_data.bed_number.lower(),
        )
    )

    if existing_bed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BED_NUMBER_EXISTS",
                "message": "This bed number already exists in the room.",
            },
        )

    bed_count = db.scalar(
        select(func.count(Bed.id)).where(
            Bed.room_id == bed_data.room_id
        )
    ) or 0

    if bed_count >= room.capacity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROOM_CAPACITY_REACHED",
                "message": "The room has reached its maximum bed capacity.",
            },
        )

    if bed_data.status in (BedStatus.OCCUPIED, BedStatus.RESERVED):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_INITIAL_BED_STATUS",
                "message": (
                    "A new bed cannot be marked occupied or reserved without "
                    "an allocation."
                ),
            },
        )

    bed = Bed(**bed_data.model_dump())

    try:
        db.add(bed)
        db.commit()
        db.refresh(bed)
        return bed

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BED_CONFLICT",
                "message": "The bed conflicts with an existing record.",
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "BED_CREATE_FAILED",
                "message": "Unable to create the bed.",
            },
        ) from exc


@router.get("", response_model=list[BedResponse])
def list_beds(
    building_id: UUID | None = Query(default=None),
    floor_id: UUID | None = Query(default=None),
    room_id: UUID | None = Query(default=None),
    bed_status: BedStatus | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Bed)

    if building_id is not None or floor_id is not None:
        query = query.join(Room, Bed.room_id == Room.id)
        if floor_id is not None:
            query = query.where(Room.floor_id == floor_id)
        if building_id is not None:
            query = query.join(Floor, Room.floor_id == Floor.id).where(
                Floor.building_id == building_id
            )

    if room_id is not None:
        query = query.where(Bed.room_id == room_id)

    if bed_status is not None:
        query = query.where(Bed.status == bed_status)

    query = (
        query.order_by(Bed.room_id, Bed.bed_number)
        .offset(skip)
        .limit(limit)
    )

    return list(db.scalars(query).all())


@router.get(
    "/available",
    response_model=list[BedResponse],
)
def list_available_beds(
    start_date: date = Query(default=None),
    end_date: date | None = Query(default=None),
    gender: Gender | None = Query(default=None),
    room_type: str | None = Query(default=None, min_length=1, max_length=50),
    building_id: UUID | None = Query(default=None),
    floor_id: UUID | None = Query(default=None),
    room_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Search beds that are allocatable for the requested date window."""

    if start_date is None:
        start_date = date.today()

    if end_date is not None and end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_AVAILABILITY_DATE_RANGE",
                "message": (
                    "Availability end date cannot be before "
                    "the start date."
                ),
            },
        )

    gender_value = getattr(
        gender,
        "value",
        gender,
    )

    return find_available_beds(
        db,
        start_date=start_date,
        end_date=end_date,
        gender=gender_value,
        gender_must_be_mixed=(gender == Gender.OTHER or gender == Gender.PREFER_NOT_TO_SAY),
        room_type=room_type,
        building_id=building_id,
        floor_id=floor_id,
        room_id=room_id,
        limit=limit,
    )


@router.get("/{bed_id}", response_model=BedResponse)
def get_bed(
    bed_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    bed = db.get(Bed, bed_id)

    if bed is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "BED_NOT_FOUND",
                "message": "Bed not found.",
            },
        )

    return bed


@router.patch("/{bed_id}", response_model=BedResponse)
def update_bed(
    bed_id: UUID,
    bed_data: BedUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    bed = db.get(Bed, bed_id)

    if bed is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "BED_NOT_FOUND",
                "message": "Bed not found.",
            },
        )

    updates = bed_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "EMPTY_BED_UPDATE",
                "message": "At least one field must be provided.",
            },
        )

    if "bed_number" in updates:
        duplicate = db.scalar(
            select(Bed).where(
                Bed.room_id == bed.room_id,
                func.lower(Bed.bed_number) == updates["bed_number"].lower(),
                Bed.id != bed_id,
            )
        )

        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BED_NUMBER_EXISTS",
                    "message": "This bed number already exists in the room.",
                },
            )

    if "status" in updates:
        new_status = updates["status"]

        active_allocations = db.scalar(
            select(func.count(Allocation.id)).where(
                Allocation.bed_id == bed_id,
                Allocation.status.in_([
                    AllocationStatus.ACTIVE,
                    AllocationStatus.RESERVED,
                ]),
            )
        ) or 0

        if new_status == BedStatus.AVAILABLE and active_allocations:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BED_HAS_ALLOCATIONS",
                    "message": (
                        "Cannot mark a bed available while active "
                        "or reserved allocations exist."
                    ),
                },
            )

        if new_status in (BedStatus.OCCUPIED, BedStatus.RESERVED) and not active_allocations:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BED_REQUIRES_ALLOCATION",
                    "message": (
                        "A bed can only be marked occupied or reserved when "
                        "an active or reserved allocation exists."
                    ),
                },
            )

        if new_status in (BedStatus.UNDER_MAINTENANCE, BedStatus.INACTIVE) and active_allocations:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BED_HAS_ALLOCATIONS",
                    "message": (
                        "Cannot place a bed under maintenance or inactive while "
                        "active or reserved allocations exist."
                    ),
                },
            )

    for field, value in updates.items():
        setattr(bed, field, value)

    try:
        db.commit()
        db.refresh(bed)
        return bed

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BED_CONFLICT",
                "message": "The bed conflicts with an existing record.",
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "BED_UPDATE_FAILED",
                "message": "Unable to update the bed.",
            },
        ) from exc


@router.delete(
    "/{bed_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_bed(
    bed_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    bed = db.get(Bed, bed_id)

    if bed is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "BED_NOT_FOUND",
                "message": "Bed not found.",
            },
        )

    allocation_count = db.scalar(
        select(func.count(Allocation.id)).where(
            Allocation.bed_id == bed_id
        )
    ) or 0

    if allocation_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BED_HAS_ALLOCATION_HISTORY",
                "message": (
                    "Cannot delete a bed that has allocation records. "
                    "Change its status instead."
                ),
            },
        )

    try:
        db.delete(bed)
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "BED_DELETE_FAILED",
                "message": "Unable to delete the bed.",
            },
        ) from exc
