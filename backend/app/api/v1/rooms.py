
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.employee import Employee
from app.models.enums import AllocationStatus, RoomStatus, UserRole
from app.models.floor import Floor
from app.models.room import Room
from app.models.user import User
from app.schemas.room import RoomCreate, RoomResponse, RoomUpdate


router = APIRouter(prefix="/rooms", tags=["Rooms"])


@router.post(
    "",
    response_model=RoomResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_room(
    room_data: RoomCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    floor = db.get(Floor, room_data.floor_id)

    if floor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "FLOOR_NOT_FOUND",
                "message": "The specified floor was not found.",
            },
        )

    if not floor.building.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_INACTIVE",
                "message": "Cannot create a room in an inactive building.",
            },
        )

    existing_room = db.scalar(
        select(Room).where(
            Room.floor_id == room_data.floor_id,
            func.lower(Room.room_number) == room_data.room_number.lower(),
        )
    )

    if existing_room:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROOM_NUMBER_EXISTS",
                "message": "This room number already exists on the floor.",
            },
        )

    if room_data.status == RoomStatus.OCCUPIED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_INITIAL_ROOM_STATUS",
                "message": "A new room cannot be marked occupied without active allocations.",
            },
        )

    building_policy = str(getattr(floor.building, "gender_policy", "mixed")).lower()
    if building_policy in ("male", "female") and room_data.gender_policy != building_policy:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_GENDER_POLICY_MISMATCH",
                "message": (
                    f"Rooms inside a {building_policy}-only building must have "
                    f"gender_policy='{building_policy}'."
                ),
            },
        )

    room = Room(**room_data.model_dump())

    try:
        db.add(room)
        db.commit()
        db.refresh(room)
        return room

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROOM_CONFLICT",
                "message": "The room conflicts with an existing record.",
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "ROOM_CREATE_FAILED",
                "message": "Unable to create the room.",
            },
        ) from exc


@router.get("", response_model=list[RoomResponse])
def list_rooms(
    building_id: UUID | None = Query(default=None),
    floor_id: UUID | None = Query(default=None),
    room_status: RoomStatus | None = Query(default=None, alias="status"),
    gender_policy: str | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Room)

    if building_id is not None:
        query = query.join(Floor, Room.floor_id == Floor.id).where(
            Floor.building_id == building_id
        )

    if floor_id is not None:
        query = query.where(Room.floor_id == floor_id)

    if room_status is not None:
        query = query.where(Room.status == room_status)

    if gender_policy is not None:
        query = query.where(
            func.lower(Room.gender_policy) == gender_policy.strip().lower()
        )

    if search is not None:
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Room.room_number.ilike(term),
                Room.room_type.ilike(term),
            )
        )

    query = query.order_by(
        Room.floor_id,
        Room.room_number,
    ).offset(skip).limit(limit)

    return list(db.scalars(query).all())


@router.get("/{room_id}", response_model=RoomResponse)
def get_room(
    room_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    room = db.get(Room, room_id)

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "ROOM_NOT_FOUND",
                "message": "Room not found.",
            },
        )

    return room


@router.patch("/{room_id}", response_model=RoomResponse)
def update_room(
    room_id: UUID,
    room_data: RoomUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    room = db.get(Room, room_id)

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "ROOM_NOT_FOUND",
                "message": "Room not found.",
            },
        )

    if not room.floor.building.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_INACTIVE",
                "message": "Cannot modify a room in an inactive building.",
            },
        )

    updates = room_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "EMPTY_ROOM_UPDATE",
                "message": "At least one field must be provided.",
            },
        )

    if "room_number" in updates:
        duplicate = db.scalar(
            select(Room).where(
                Room.floor_id == room.floor_id,
                func.lower(Room.room_number) == updates["room_number"].lower(),
                Room.id != room_id,
            )
        )

        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "ROOM_NUMBER_EXISTS",
                    "message": "This room number already exists on the floor.",
                },
            )

    active_allocations_count = db.scalar(
        select(func.count(Allocation.id))
        .join(Bed, Allocation.bed_id == Bed.id)
        .where(
            Bed.room_id == room_id,
            Allocation.status == AllocationStatus.ACTIVE,
        )
    ) or 0

    occupied_or_reserved_count = db.scalar(
        select(func.count(Allocation.id))
        .join(Bed, Allocation.bed_id == Bed.id)
        .where(
            Bed.room_id == room_id,
            Allocation.status.in_([
                AllocationStatus.ACTIVE,
                AllocationStatus.RESERVED,
            ]),
        )
    ) or 0

    if "capacity" in updates:
        new_capacity = updates["capacity"]

        bed_count = db.scalar(
            select(func.count(Bed.id)).where(
                Bed.room_id == room_id
            )
        ) or 0

        if new_capacity < bed_count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CAPACITY_BELOW_BED_COUNT",
                    "message": "Room capacity cannot be lower than its bed count.",
                },
            )

        if new_capacity < occupied_or_reserved_count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CAPACITY_BELOW_OCCUPANCY",
                    "message": (
                        "Room capacity cannot be lower than "
                        "its active or reserved allocations."
                    ),
                },
            )

    if "status" in updates:
        new_status = updates["status"]
        if (
            new_status in (RoomStatus.UNDER_MAINTENANCE, RoomStatus.INACTIVE)
            and occupied_or_reserved_count > 0
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "ROOM_HAS_ALLOCATIONS",
                    "message": (
                        "Cannot place a room under maintenance or inactive "
                        "while active or reserved allocations exist."
                    ),
                },
            )
        if new_status == RoomStatus.AVAILABLE and active_allocations_count > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "ROOM_HAS_ALLOCATIONS",
                    "message": "Cannot mark a room available while active allocations exist.",
                },
            )
        if new_status == RoomStatus.OCCUPIED and active_allocations_count == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "ROOM_REQUIRES_ALLOCATION",
                    "message": "A room can only be marked occupied when an active allocation exists.",
                },
            )

    if "gender_policy" in updates:
        new_policy = updates["gender_policy"]
        building_policy = str(getattr(room.floor.building, "gender_policy", "mixed")).lower()
        if building_policy in ("male", "female") and new_policy != building_policy:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BUILDING_GENDER_POLICY_MISMATCH",
                    "message": (
                        f"Rooms inside a {building_policy}-only building must have "
                        f"gender_policy='{building_policy}'."
                    ),
                },
            )
        if new_policy in ("male", "female"):
            occupant_genders = db.scalars(
                select(Employee.gender)
                .join(Allocation, Allocation.employee_id == Employee.id)
                .join(Bed, Allocation.bed_id == Bed.id)
                .where(
                    Bed.room_id == room_id,
                    Allocation.status.in_([
                        AllocationStatus.ACTIVE,
                        AllocationStatus.RESERVED,
                    ]),
                )
            ).all()
            for g in occupant_genders:
                g_val = str(getattr(g, "value", g)).lower()
                if g_val != new_policy:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail={
                            "code": "ROOM_GENDER_POLICY_CONFLICT",
                            "message": (
                                "Cannot change room gender policy while an "
                                "occupant or reservation does not match."
                            ),
                        },
                    )

    for field, value in updates.items():
        setattr(room, field, value)

    try:
        db.commit()
        db.refresh(room)
        return room

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROOM_CONFLICT",
                "message": "The room conflicts with an existing record.",
            },
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "ROOM_UPDATE_FAILED",
                "message": "Unable to update the room.",
            },
        ) from exc


@router.delete(
    "/{room_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_room(
    room_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    room = db.get(Room, room_id)

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "ROOM_NOT_FOUND",
                "message": "Room not found.",
            },
        )

    if room.beds:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROOM_HAS_BEDS",
                "message": "Cannot delete a room that contains beds.",
            },
        )

    try:
        db.delete(room)
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "ROOM_DELETE_FAILED",
                "message": "Unable to delete the room.",
            },
        ) from exc
