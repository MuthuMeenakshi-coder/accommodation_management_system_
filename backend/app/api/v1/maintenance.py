
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models import Building, Floor, Room, User
from app.models.enums import (
    MaintenancePriority,
    MaintenanceStatus,
    RoomStatus,
    UserRole,
)
from app.models.maintenance import MaintenanceRequest
from app.schemas.maintenance import (
    MaintenanceAssignment,
    MaintenanceCreate,
    MaintenanceResponse,
    MaintenanceStatusUpdate,
)

router = APIRouter(prefix="/maintenance", tags=["Maintenance"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)

# Allowed status transitions.
ALLOWED_TRANSITIONS = {
    MaintenanceStatus.OPEN: {
        MaintenanceStatus.ASSIGNED,
        MaintenanceStatus.REJECTED,
    },
    MaintenanceStatus.ASSIGNED: {
        MaintenanceStatus.OPEN,
        MaintenanceStatus.IN_PROGRESS,
        MaintenanceStatus.REJECTED,
    },
    MaintenanceStatus.IN_PROGRESS: {
        MaintenanceStatus.ASSIGNED,
        MaintenanceStatus.RESOLVED,
        MaintenanceStatus.REJECTED,
    },
    MaintenanceStatus.RESOLVED: {
        MaintenanceStatus.IN_PROGRESS,
        MaintenanceStatus.CLOSED,
    },
    MaintenanceStatus.CLOSED: set(),
    MaintenanceStatus.REJECTED: set(),
}


def get_request_or_404(
    db: Session,
    request_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> MaintenanceRequest:
    query = (
        db.query(MaintenanceRequest)
        .options(selectinload(MaintenanceRequest.reporter))
        .filter(MaintenanceRequest.id == request_id)
    )

    if for_update:
        query = query.with_for_update(of=MaintenanceRequest)

    maintenance_request = query.first()

    if maintenance_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Maintenance request not found.",
        )

    return maintenance_request


def ensure_request_access(
    maintenance_request: MaintenanceRequest,
    current_user: User,
) -> None:
    is_manager = current_user.role in MANAGEMENT_ROLES
    is_reporter = maintenance_request.reported_by == current_user.id

    if not is_manager and not is_reporter:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this request.",
        )


def validate_room(
    db: Session,
    room_id: uuid.UUID,
) -> Room:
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

    if room.status == RoomStatus.INACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maintenance requests cannot be created for inactive rooms.",
        )

    return room


def validate_assignee(
    db: Session,
    assigned_to: uuid.UUID,
) -> User:
    technician = (
        db.query(User)
        .filter(User.id == assigned_to)
        .first()
    )

    if technician is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assigned user not found.",
        )

    if not technician.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign a request to an inactive user.",
        )

    if technician.role not in MANAGEMENT_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The assigned user must have an Admin or Accommodation Manager role.",
        )

    return technician


def commit_request(
    db: Session,
    maintenance_request: MaintenanceRequest,
) -> MaintenanceRequest:
    try:
        db.commit()
        db.refresh(maintenance_request)
        return maintenance_request

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The maintenance request conflicts with existing data.",
        ) from exc

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save the maintenance request.",
        ) from exc


@router.post(
    "",
    response_model=MaintenanceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_maintenance_request(
    payload: MaintenanceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    validate_room(db, payload.room_id)

    maintenance_request = MaintenanceRequest(
        room_id=payload.room_id,
        reported_by=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        priority=payload.priority,
        status=MaintenanceStatus.OPEN,
    )

    db.add(maintenance_request)

    return commit_request(db, maintenance_request)


@router.get(
    "",
    response_model=list[MaintenanceResponse],
)
def list_maintenance_requests(
    request_status: MaintenanceStatus | None = Query(
        default=None,
        alias="status",
    ),
    priority: MaintenancePriority | None = Query(default=None),
    room_id: uuid.UUID | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(MaintenanceRequest).options(
        selectinload(MaintenanceRequest.reporter)
    )

    # Residents can only see requests they reported.
    if current_user.role not in MANAGEMENT_ROLES:
        query = query.filter(
            MaintenanceRequest.reported_by == current_user.id
        )

    if request_status is not None:
        query = query.filter(
            MaintenanceRequest.status == request_status
        )

    if priority is not None:
        query = query.filter(
            MaintenanceRequest.priority == priority
        )

    if room_id is not None:
        query = query.filter(
            MaintenanceRequest.room_id == room_id
        )

    return (
        query.order_by(desc(MaintenanceRequest.reported_at))
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/assignees")
def list_maintenance_assignees(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """List active Admin and Accommodation Manager users eligible for assignment."""
    users = (
        db.query(User)
        .filter(
            User.is_active.is_(True),
            User.role.in_(MANAGEMENT_ROLES),
        )
        .order_by(User.full_name.asc())
        .all()
    )
    return [
        {
            "id": str(u.id),
            "full_name": u.full_name,
            "email": u.email,
            "role": u.role.value if hasattr(u.role, "value") else str(u.role),
        }
        for u in users
    ]


@router.get(
    "/{request_id}",
    response_model=MaintenanceResponse,
)
def get_maintenance_request(
    request_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Read-only endpoint: no row lock required.
    maintenance_request = get_request_or_404(db, request_id)

    ensure_request_access(
        maintenance_request,
        current_user,
    )

    return maintenance_request


@router.patch(
    "/{request_id}/assign",
    response_model=MaintenanceResponse,
)
def assign_maintenance_request(
    request_id: uuid.UUID,
    payload: MaintenanceAssignment,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    # Lock the request row to prevent concurrent assignment updates.
    maintenance_request = get_request_or_404(
        db,
        request_id,
        for_update=True,
    )

    if maintenance_request.status not in {
        MaintenanceStatus.OPEN,
        MaintenanceStatus.ASSIGNED,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Requests can only be assigned or reassigned while open or assigned.",
        )

    validate_assignee(db, payload.assigned_to)

    maintenance_request.assigned_to = payload.assigned_to
    maintenance_request.assigned_at = datetime.now(timezone.utc)
    maintenance_request.status = MaintenanceStatus.ASSIGNED

    return commit_request(db, maintenance_request)


@router.patch(
    "/{request_id}/status",
    response_model=MaintenanceResponse,
)
def update_maintenance_status(
    request_id: uuid.UUID,
    payload: MaintenanceStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    # Lock the request row before checking and changing its status.
    maintenance_request = get_request_or_404(
        db,
        request_id,
        for_update=True,
    )

    current_status = maintenance_request.status
    new_status = payload.status

    if new_status == current_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The request already has this status.",
        )

    allowed = ALLOWED_TRANSITIONS.get(current_status, set())

    if new_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot change status from {current_status.value} "
                f"to {new_status.value}."
            ),
        )

    if new_status == MaintenanceStatus.IN_PROGRESS:
        if maintenance_request.assigned_to is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assign a technician before starting the maintenance work.",
            )

    if new_status in {
        MaintenanceStatus.RESOLVED,
        MaintenanceStatus.REJECTED,
    }:
        if (
            not payload.resolution_notes
            or not payload.resolution_notes.strip()
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Resolution notes are required for this status.",
            )

        maintenance_request.resolution_notes = (
            payload.resolution_notes.strip()
        )

    elif payload.resolution_notes is not None:
        maintenance_request.resolution_notes = (
            payload.resolution_notes.strip() or None
        )

    now = datetime.now(timezone.utc)

    # Clear the previous technician assignment when reopening
    # an assigned request.
    if (
        current_status == MaintenanceStatus.ASSIGNED
        and new_status == MaintenanceStatus.OPEN
    ):
        maintenance_request.assigned_to = None
        maintenance_request.assigned_at = None

    maintenance_request.status = new_status

    if new_status == MaintenanceStatus.RESOLVED:
        maintenance_request.resolved_at = now

    elif new_status == MaintenanceStatus.CLOSED:
        maintenance_request.closed_at = now

    elif new_status == MaintenanceStatus.IN_PROGRESS:
        # Reopened work is no longer considered resolved.
        maintenance_request.resolved_at = None
        maintenance_request.closed_at = None

    return commit_request(db, maintenance_request)
