
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.building import Building
from app.models.employee import Employee
from app.models.enums import AllocationStatus, UserRole
from app.models.floor import Floor
from app.models.room import Room
from app.models.user import User
from app.schemas.building import BuildingCreate, BuildingResponse, BuildingUpdate


router = APIRouter(prefix="/buildings", tags=["Buildings"])


def _has_active_allocations_in_building(db: Session, building_id: UUID) -> bool:
    return (
        db.scalar(
            select(Allocation.id)
            .join(Bed, Allocation.bed_id == Bed.id)
            .join(Room, Bed.room_id == Room.id)
            .join(Floor, Room.floor_id == Floor.id)
            .where(
                Floor.building_id == building_id,
                Allocation.status.in_(
                    [AllocationStatus.ACTIVE, AllocationStatus.RESERVED]
                ),
            )
            .limit(1)
        )
        is not None
    )


@router.post(
    "",
    response_model=BuildingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_building(
    building_data: BuildingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    existing_building = db.scalar(
        select(Building).where(
            func.lower(Building.code) == building_data.code.lower()
        )
    )

    if existing_building:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_CODE_EXISTS",
                "message": "A building with this code already exists.",
            },
        )

    building = Building(**building_data.model_dump())

    try:
        db.add(building)
        db.commit()
        db.refresh(building)
        return building
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_CONFLICT",
                "message": "The building conflicts with an existing record.",
            },
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "BUILDING_CREATE_FAILED",
                "message": "Unable to create the building.",
            },
        ) from exc


@router.get("", response_model=list[BuildingResponse])
def list_buildings(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    include_inactive: bool = Query(default=False),
    search: str | None = Query(default=None, min_length=1, max_length=150),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Building)

    if not include_inactive:
        query = query.where(Building.is_active.is_(True))

    if search is not None:
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Building.code.ilike(term),
                Building.name.ilike(term),
                Building.address.ilike(term),
            )
        )

    query = query.order_by(Building.name).offset(skip).limit(limit)

    return list(db.scalars(query).all())


@router.get("/{building_id}", response_model=BuildingResponse)
def get_building(
    building_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    building = db.get(Building, building_id)

    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "BUILDING_NOT_FOUND",
                "message": "Building not found.",
            },
        )

    return building


@router.patch("/{building_id}", response_model=BuildingResponse)
def update_building(
    building_id: UUID,
    building_data: BuildingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    building = db.get(Building, building_id)

    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "BUILDING_NOT_FOUND",
                "message": "Building not found.",
            },
        )

    updates = building_data.model_dump(exclude_unset=True)

    if "code" in updates:
        duplicate = db.scalar(
            select(Building).where(
                func.lower(Building.code) == updates["code"].lower(),
                Building.id != building_id,
            )
        )

        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BUILDING_CODE_EXISTS",
                    "message": "A building with this code already exists.",
                },
            )

    if updates.get("is_active") is False and building.is_active:
        if _has_active_allocations_in_building(db, building_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "BUILDING_HAS_ACTIVE_ALLOCATIONS",
                    "message": (
                        "Cannot deactivate a building that has active "
                        "or reserved allocations."
                    ),
                },
            )

    if "gender_policy" in updates:
        new_policy = updates["gender_policy"]
        if new_policy in ("male", "female"):
            conflicting_room = db.scalar(
                select(Room.id)
                .join(Floor, Room.floor_id == Floor.id)
                .where(
                    Floor.building_id == building_id,
                    func.lower(Room.gender_policy) != new_policy,
                )
                .limit(1)
            )
            if conflicting_room is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "BUILDING_GENDER_POLICY_CONFLICT",
                        "message": (
                            f"Cannot set building gender policy to '{new_policy}' "
                            "while rooms with another gender policy exist."
                        ),
                    },
                )
            occupant_genders = db.scalars(
                select(Employee.gender)
                .join(Allocation, Allocation.employee_id == Employee.id)
                .join(Bed, Allocation.bed_id == Bed.id)
                .join(Room, Bed.room_id == Room.id)
                .join(Floor, Room.floor_id == Floor.id)
                .where(
                    Floor.building_id == building_id,
                    Allocation.status.in_(
                        [AllocationStatus.ACTIVE, AllocationStatus.RESERVED]
                    ),
                )
            ).all()
            for g in occupant_genders:
                if str(getattr(g, "value", g)).lower() != new_policy:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail={
                            "code": "BUILDING_GENDER_POLICY_CONFLICT",
                            "message": (
                                f"Cannot set building gender policy to '{new_policy}' "
                                "while an active or reserved occupant does not match."
                            ),
                        },
                    )

    for field, value in updates.items():
        setattr(building, field, value)

    try:
        db.commit()
        db.refresh(building)
        return building
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_CONFLICT",
                "message": "The building conflicts with an existing record.",
            },
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "BUILDING_UPDATE_FAILED",
                "message": "Unable to update the building.",
            },
        ) from exc


@router.delete("/{building_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_building(
    building_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    building = db.get(Building, building_id)

    if building is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "BUILDING_NOT_FOUND",
                "message": "Building not found.",
            },
        )

    if not building.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_ALREADY_INACTIVE",
                "message": "The building is already inactive.",
            },
        )

    if _has_active_allocations_in_building(db, building_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_HAS_ACTIVE_ALLOCATIONS",
                "message": (
                    "Cannot deactivate a building that has active "
                    "or reserved allocations."
                ),
            },
        )

    building.is_active = False

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "BUILDING_DEACTIVATION_FAILED",
                "message": "Unable to deactivate the building.",
            },
        ) from exc
