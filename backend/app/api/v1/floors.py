
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.building import Building
from app.models.enums import UserRole
from app.models.floor import Floor
from app.models.user import User
from app.schemas.floor import FloorCreate, FloorResponse, FloorUpdate


router = APIRouter(prefix="/floors", tags=["Floors"])


@router.post(
    "",
    response_model=FloorResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_floor(
    floor_data: FloorCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    building = db.get(Building, floor_data.building_id)

    if building is None or not building.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "ACTIVE_BUILDING_NOT_FOUND",
                "message": "The active building was not found.",
            },
        )

    existing_floor = db.scalar(
        select(Floor).where(
            Floor.building_id == floor_data.building_id,
            Floor.floor_number == floor_data.floor_number,
        )
    )

    if existing_floor:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "FLOOR_NUMBER_EXISTS",
                "message": "This floor number already exists in the building.",
            },
        )

    floor = Floor(**floor_data.model_dump())

    try:
        db.add(floor)
        db.commit()
        db.refresh(floor)
        return floor
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "FLOOR_CONFLICT",
                "message": "The floor conflicts with an existing record.",
            },
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "FLOOR_CREATE_FAILED",
                "message": "Unable to create the floor.",
            },
        ) from exc


@router.get("", response_model=list[FloorResponse])
def list_floors(
    building_id: UUID | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Floor)

    if building_id is not None:
        query = query.where(Floor.building_id == building_id)

    query = query.order_by(
        Floor.building_id,
        Floor.floor_number,
    ).offset(skip).limit(limit)

    return list(db.scalars(query).all())


@router.get("/{floor_id}", response_model=FloorResponse)
def get_floor(
    floor_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    floor = db.get(Floor, floor_id)

    if floor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "FLOOR_NOT_FOUND",
                "message": "Floor not found.",
            },
        )

    return floor


@router.patch("/{floor_id}", response_model=FloorResponse)
def update_floor(
    floor_id: UUID,
    floor_data: FloorUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    floor = db.get(Floor, floor_id)

    if floor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "FLOOR_NOT_FOUND",
                "message": "Floor not found.",
            },
        )

    if not floor.building.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "BUILDING_INACTIVE",
                "message": "Cannot modify a floor in an inactive building.",
            },
        )

    updates = floor_data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "EMPTY_FLOOR_UPDATE",
                "message": "At least one field must be provided.",
            },
        )

    if (
        "floor_number" in updates
        and updates["floor_number"] != floor.floor_number
    ):
        duplicate = db.scalar(
            select(Floor).where(
                Floor.building_id == floor.building_id,
                Floor.floor_number == updates["floor_number"],
                Floor.id != floor_id,
            )
        )

        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "FLOOR_NUMBER_EXISTS",
                    "message": "This floor number already exists in the building.",
                },
            )

    for field, value in updates.items():
        setattr(floor, field, value)

    try:
        db.commit()
        db.refresh(floor)
        return floor
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "FLOOR_CONFLICT",
                "message": "The floor conflicts with an existing record.",
            },
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "FLOOR_UPDATE_FAILED",
                "message": "Unable to update the floor.",
            },
        ) from exc


@router.delete(
    "/{floor_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_floor(
    floor_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    floor = db.get(Floor, floor_id)

    if floor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "FLOOR_NOT_FOUND",
                "message": "Floor not found.",
            },
        )

    if floor.rooms:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "FLOOR_HAS_ROOMS",
                "message": "Cannot delete a floor that contains rooms.",
            },
        )

    try:
        db.delete(floor)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "FLOOR_DELETE_FAILED",
                "message": "Unable to delete the floor.",
            },
        ) from exc
