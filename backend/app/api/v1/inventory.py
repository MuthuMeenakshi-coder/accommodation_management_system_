
import uuid

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.allocation import Allocation
from app.models.employee import Employee
from app.models.inventory import InventoryHandover, InventoryItem
from app.models.room import Room
from app.models.floor import Floor
from app.models.building import Building
from app.models.user import User
from app.schemas.inventory import (
    InventoryHandoverCreate,
    InventoryHandoverResponse,
    InventoryItemCreate,
    InventoryItemResponse,
    InventoryItemUpdate,
)

router = APIRouter(prefix="/inventory", tags=["Inventory"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)


def get_item_or_404(
    db: Session,
    item_id: uuid.UUID,
    *,
    lock: bool = False,
) -> InventoryItem:
    query = db.query(InventoryItem).filter(
        InventoryItem.id == item_id
    )

    if lock:
        query = query.with_for_update()

    item = query.first()

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory item not found.",
        )

    return item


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


def ensure_allocation_access(
    db: Session,
    allocation: Allocation,
    current_user: User,
) -> None:
    if current_user.role in MANAGEMENT_ROLES:
        return

    employee = (
        db.query(Employee)
        .filter(Employee.id == allocation.employee_id)
        .first()
    )

    if employee is None or employee.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this allocation.",
        )


def validate_room(
    db: Session,
    room_id: uuid.UUID | None,
) -> None:
    if room_id is None:
        return

    room = (
        db.query(Room)
        .join(Floor, Room.floor_id == Floor.id)
        .join(Building, Floor.building_id == Building.id)
        .filter(
            Room.id == room_id,
            Building.is_active.is_(True),
        )
        .first()
    )

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found or its building is inactive.",
        )


def get_outstanding_quantity(
    db: Session,
    item_id: uuid.UUID,
) -> int:
    """
    Net quantity currently issued to residents.

    check_in  = issued
    check_out = returned
    """
    net_quantity = (
        db.query(
            func.coalesce(
                func.sum(
                    case(
                        (
                            InventoryHandover.handover_type == "check_in",
                            InventoryHandover.quantity,
                        ),
                        else_=-InventoryHandover.quantity,
                    )
                ),
                0,
            )
        )
        .filter(
            InventoryHandover.inventory_item_id == item_id
        )
        .scalar()
    )

    return int(net_quantity or 0)


def commit_and_refresh(
    db: Session,
    record,
):
    try:
        db.commit()
        db.refresh(record)
        return record

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The operation conflicts with existing inventory data.",
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save the inventory record.",
        ) from exc


# ---------------------------------------------------------------------
# Inventory handovers
# Static handover routes are declared before /{item_id} routes.
# ---------------------------------------------------------------------

@router.post(
    "/handovers",
    response_model=InventoryHandoverResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inventory_handover(
    payload: InventoryHandoverCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    # Lock the inventory item so simultaneous handovers cannot
    # issue more units than the available stock.
    item = get_item_or_404(
        db,
        payload.inventory_item_id,
        lock=True,
    )

    allocation = get_allocation_or_404(
        db,
        payload.allocation_id,
        lock=True,
    )

    if allocation.actual_check_in is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inventory cannot be handed over before the employee checks in.",
        )

    outstanding = get_outstanding_quantity(
        db,
        item.id,
    )

    if payload.handover_type == "check_in":
        available_quantity = item.quantity - outstanding

        if payload.quantity > available_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Insufficient inventory. Available quantity: "
                    f"{available_quantity}."
                ),
            )

    elif payload.handover_type == "check_out":
        if payload.quantity > outstanding:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Return quantity exceeds the outstanding issued "
                    f"quantity of {outstanding}."
                ),
            )

    handover = InventoryHandover(
        allocation_id=allocation.id,
        inventory_item_id=item.id,
        recorded_by=current_user.id,
        handover_type=payload.handover_type,
        quantity=payload.quantity,
        condition=payload.condition,
        notes=payload.notes,
        handed_over_at=datetime.now(timezone.utc),
    )

    db.add(handover)

    return commit_and_refresh(db, handover)


@router.get(
    "/handovers",
    response_model=list[InventoryHandoverResponse],
)
def list_inventory_handovers(
    allocation_id: uuid.UUID | None = Query(default=None),
    inventory_item_id: uuid.UUID | None = Query(default=None),
    handover_type: str | None = Query(
        default=None,
        pattern="^(check_in|check_out)$",
    ),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(InventoryHandover)

    if current_user.role not in MANAGEMENT_ROLES:
        query = (
            query
            .join(
                Allocation,
                InventoryHandover.allocation_id == Allocation.id,
            )
            .join(
                Employee,
                Allocation.employee_id == Employee.id,
            )
            .filter(Employee.user_id == current_user.id)
        )

    if allocation_id is not None:
        query = query.filter(
            InventoryHandover.allocation_id == allocation_id
        )

    if inventory_item_id is not None:
        query = query.filter(
            InventoryHandover.inventory_item_id == inventory_item_id
        )

    if handover_type is not None:
        query = query.filter(
            InventoryHandover.handover_type == handover_type
        )

    return (
        query
        .order_by(InventoryHandover.handed_over_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------------------
# Inventory item CRUD
# ---------------------------------------------------------------------

@router.post(
    "",
    response_model=InventoryItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inventory_item(
    payload: InventoryItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    asset_tag = payload.asset_tag.strip()
    normalized_tag = asset_tag.lower()

    duplicate = (
        db.query(InventoryItem)
        .filter(
            func.lower(InventoryItem.asset_tag) == normalized_tag
        )
        .first()
    )

    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An inventory item with this asset tag already exists.",
        )

    validate_room(db, payload.room_id)

    item = InventoryItem(
        asset_tag=asset_tag,
        item_name=payload.item_name.strip(),
        category=payload.category.strip(),
        quantity=payload.quantity,
        room_id=payload.room_id,
        notes=payload.notes,
    )

    db.add(item)

    return commit_and_refresh(db, item)


@router.get(
    "",
    response_model=list[InventoryItemResponse],
)
def list_inventory_items(
    room_id: uuid.UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1, max_length=150),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(InventoryItem)

    if room_id is not None:
        query = query.filter(
            InventoryItem.room_id == room_id
        )

    if category is not None:
        query = query.filter(
            func.lower(InventoryItem.category)
            == category.strip().lower()
        )

    if search is not None:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                InventoryItem.asset_tag.ilike(search_term),
                InventoryItem.item_name.ilike(search_term),
                InventoryItem.category.ilike(search_term),
            )
        )

    return (
        query
        .order_by(InventoryItem.item_name.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/{item_id}",
    response_model=InventoryItemResponse,
)
def get_inventory_item(
    item_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_item_or_404(db, item_id)


@router.patch(
    "/{item_id}",
    response_model=InventoryItemResponse,
)
def update_inventory_item(
    item_id: uuid.UUID,
    payload: InventoryItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    item = get_item_or_404(
        db,
        item_id,
        lock=True,
    )

    update_data = payload.model_dump(exclude_unset=True)

    # Required database columns cannot be explicitly set to NULL.
    for field in ("item_name", "category", "quantity"):
        if field in update_data and update_data[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field} cannot be null.",
            )

    if "quantity" in update_data:
        outstanding = get_outstanding_quantity(
            db,
            item.id,
        )

        if update_data["quantity"] < outstanding:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Quantity cannot be lower than the "
                    f"{outstanding} units currently issued to residents."
                ),
            )

    if "room_id" in update_data:
        validate_room(db, update_data["room_id"])

    for field, value in update_data.items():
        if field in {"item_name", "category"} and value is not None:
            value = value.strip()

        if field == "notes" and value is not None:
            value = value.strip() or None

        setattr(item, field, value)

    return commit_and_refresh(db, item)


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_inventory_item(
    item_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN)
    ),
):
    item = get_item_or_404(
        db,
        item_id,
        lock=True,
    )

    handover_exists = (
        db.query(InventoryHandover.id)
        .filter(
            InventoryHandover.inventory_item_id == item.id
        )
        .first()
    )

    if handover_exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This inventory item has handover history and cannot be deleted."
            ),
        )

    try:
        db.delete(item)
        db.commit()

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete the inventory item.",
        ) from exc

    return None
