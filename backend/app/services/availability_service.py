
from datetime import date
from uuid import UUID

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.building import Building
from app.models.enums import AllocationStatus, BedStatus, RoomStatus
from app.models.floor import Floor
from app.models.room import Room


ACTIVE_ALLOCATION_STATUSES = (
    AllocationStatus.RESERVED,
    AllocationStatus.ACTIVE,
)

UNAVAILABLE_ROOM_STATUSES = (
    RoomStatus.UNDER_MAINTENANCE,
    RoomStatus.INACTIVE,
)


def find_available_beds(
    db: Session,
    *,
    start_date: date,
    end_date: date | None = None,
    gender: str | None = None,
    gender_must_be_mixed: bool = False,
    room_type: str | None = None,
    building_id: UUID | None = None,
    floor_id: UUID | None = None,
    room_id: UUID | None = None,
    limit: int = 100,
) -> list[Bed]:
    """
    Return beds that can be allocated for the requested date window.

    A bed is available when:
    - Its building is active.
    - Its room is not under maintenance or inactive.
    - The bed itself is marked available.
    - Both building and room gender policies accept the requested gender.
    - Optional room_type matches (case-insensitive).
    - No reserved or active allocation overlaps the date window.
    """

    if end_date is not None and end_date < start_date:
        raise ValueError(
            "Availability end date cannot be before start date."
        )

    window_end = end_date if end_date is not None else date.max

    overlap_filter = exists(
        select(Allocation.id).where(
            Allocation.bed_id == Bed.id,
            Allocation.status.in_(ACTIVE_ALLOCATION_STATUSES),
            Allocation.start_date <= window_end,
            or_(
                Allocation.end_date.is_(None),
                Allocation.end_date >= start_date,
            ),
        )
    )

    query = (
        select(Bed)
        .join(Room, Bed.room_id == Room.id)
        .join(Floor, Room.floor_id == Floor.id)
        .join(Building, Floor.building_id == Building.id)
        .where(
            Building.is_active.is_(True),
            Room.status.notin_(UNAVAILABLE_ROOM_STATUSES),
            Bed.status == BedStatus.AVAILABLE,
            ~overlap_filter,
        )
    )

    if gender_must_be_mixed:
        query = query.where(
            Building.gender_policy == "mixed",
            Room.gender_policy == "mixed",
        )

    elif gender in ("male", "female"):
        query = query.where(
            Building.gender_policy.in_(("mixed", gender)),
            Room.gender_policy.in_(("mixed", gender)),
        )

    if room_type is not None and room_type.strip():
        query = query.where(
            func.lower(Room.room_type) == room_type.strip().lower()
        )

    if building_id is not None:
        query = query.where(Building.id == building_id)

    if floor_id is not None:
        query = query.where(Floor.id == floor_id)

    if room_id is not None:
        query = query.where(Room.id == room_id)

    query = query.order_by(
        Building.code,
        Floor.floor_number,
        Room.room_number,
        Bed.bed_number,
    ).limit(limit)

    return list(db.scalars(query).unique().all())
