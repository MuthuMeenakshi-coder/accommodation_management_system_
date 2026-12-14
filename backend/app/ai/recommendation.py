
"""
Rule-based bed recommendation engine.

Eligibility is always enforced by the availability service and the
allocation endpoint. This module only ranks eligible beds.
"""

from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.employee import Employee
from app.models.enums import AllocationStatus
from app.services.availability_service import find_available_beds


SCORE_DEPARTMENT_MATCH = 30
SCORE_SHIFT_MATCH = 20
SCORE_WORKSITE_PROXIMITY = 20
SCORE_PREFERRED_BUILDING = 30
SCORE_EMPTY_ROOM = 15

WORKSITE_PROXIMITY_KM = 15


@dataclass
class BedRecommendation:
    bed_id: UUID
    room_id: UUID
    bed_number: str
    building_code: str
    building_name: str
    floor_number: int
    room_number: str
    monthly_rent: float | None
    score: int
    reasons: list[str] = field(default_factory=list)


def _enum_value(value: object) -> str:
    return str(getattr(value, "value", value)).strip().lower()


def _room_occupants(
    db: Session,
    room_ids: list[UUID],
    *,
    employee_id: UUID,
    start_date: date,
    end_date: date | None,
) -> dict[UUID, list[Employee]]:
    """
    Return current and reserved occupants per room for the date window,
    excluding the employee being placed.
    """

    if not room_ids:
        return {}

    window_end = end_date if end_date is not None else date.max

    rows = db.execute(
        select(Bed.room_id, Employee)
        .join(Allocation, Allocation.bed_id == Bed.id)
        .join(Employee, Allocation.employee_id == Employee.id)
        .where(
            Bed.room_id.in_(room_ids),
            Allocation.status.in_(
                [AllocationStatus.RESERVED, AllocationStatus.ACTIVE]
            ),
            Allocation.employee_id != employee_id,
            Allocation.start_date <= window_end,
            or_(
                Allocation.end_date.is_(None),
                Allocation.end_date >= start_date,
            ),
        )
    ).all()

    occupants: dict[UUID, list[Employee]] = {}

    for room_id, employee in rows:
        occupants.setdefault(room_id, []).append(employee)

    return occupants


def recommend_beds(
    db: Session,
    employee: Employee,
    *,
    start_date: date,
    end_date: date | None = None,
    preferred_building_id: UUID | None = None,
    limit: int = 10,
) -> list[BedRecommendation]:
    """
    Rank available beds for an employee using explainable rules.

    Mandatory eligibility (availability, gender policy, maintenance,
    allocation conflicts) is resolved by the availability service
    before any scoring happens.
    """

    employee_gender = _enum_value(employee.gender)

    beds = find_available_beds(
        db,
        start_date=start_date,
        end_date=end_date,
        gender=employee_gender if employee_gender in ("male", "female") else None,
        gender_must_be_mixed=employee_gender not in ("male", "female"),
        limit=200,
    )

    if not beds:
        return []

    occupants_by_room = _room_occupants(
        db,
        [bed.room_id for bed in beds],
        employee_id=employee.id,
        start_date=start_date,
        end_date=end_date,
    )

    employee_department = (employee.department or "").strip().lower()

    recommendations: list[BedRecommendation] = []

    for bed in beds:
        room = bed.room
        floor = room.floor
        building = floor.building

        occupants = occupants_by_room.get(room.id, [])
        reasons: list[str] = []
        score = 0

        same_department = any(
            (occupant.department or "").strip().lower()
            == employee_department
            for occupant in occupants
        )

        if not occupants:
            score += SCORE_EMPTY_ROOM
            reasons.append("Empty room")
        elif same_department:
            score += SCORE_DEPARTMENT_MATCH
            reasons.append("Same department roommates")

        shift_matches = bool(
            employee.shift_start_time is not None
            and occupants
            and all(
                occupant.shift_start_time == employee.shift_start_time
                for occupant in occupants
            )
        )

        if shift_matches or not occupants:
            score += SCORE_SHIFT_MATCH
            reasons.append("Compatible shift")

        if (
            building.worksite_distance_km is not None
            and building.worksite_distance_km <= WORKSITE_PROXIMITY_KM
        ):
            score += SCORE_WORKSITE_PROXIMITY
            reasons.append("Nearby worksite")

        if (
            preferred_building_id is not None
            and building.id == preferred_building_id
        ):
            score += SCORE_PREFERRED_BUILDING
            reasons.append("Preferred building")

        recommendations.append(
            BedRecommendation(
                bed_id=bed.id,
                room_id=room.id,
                bed_number=bed.bed_number,
                building_code=building.code,
                building_name=building.name,
                floor_number=floor.floor_number,
                room_number=room.room_number,
                monthly_rent=(
                    float(bed.monthly_rent)
                    if bed.monthly_rent is not None
                    else None
                ),
                score=min(score, 100),
                reasons=reasons,
            )
        )

    recommendations.sort(
        key=lambda item: (-item.score, item.building_code, item.floor_number)
    )

    return recommendations[:limit]
