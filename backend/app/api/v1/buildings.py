
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.building import Building
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.building import BuildingCreate, BuildingResponse, BuildingUpdate


router = APIRouter(prefix="/buildings", tags=["Buildings"])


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
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Building)

    if not include_inactive:
        query = query.where(Building.is_active.is_(True))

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
