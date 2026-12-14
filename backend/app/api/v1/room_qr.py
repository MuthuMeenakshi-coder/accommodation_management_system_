import io
import re
import zipfile
from uuid import UUID

import segno
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.core.config import settings
from app.database.session import get_db
from app.models.building import Building
from app.models.enums import RoomStatus, UserRole
from app.models.floor import Floor
from app.models.room import Room
from app.models.user import User


router = APIRouter(prefix="/room-qr", tags=["Room QR Codes"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)


def _resolve_base_url(base_url: str | None, request: Request | None = None) -> str:
    if base_url is not None and base_url.strip():
        return base_url.strip()
    if settings.FRONTEND_BASE_URL.strip():
        return settings.FRONTEND_BASE_URL.strip()
    if request is not None:
        return str(request.base_url).rstrip("/")
    return ""


def _safe_segment(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return cleaned.strip("_") or "item"


def _build_qr_svg(target_url: str) -> str:
    qr = segno.make(target_url, error="m")
    buffer = io.BytesIO()
    qr.save(
        buffer,
        kind="svg",
        xmldecl=False,
        scale=5,
        border=4,
        dark="#000000",
        light="#ffffff",
    )
    return buffer.getvalue().decode("utf-8")


def _room_payload(room: Room, base_url: str) -> dict:
    floor = room.floor
    building = floor.building
    clean_base = base_url.rstrip("/")
    target_path = f"/quick-maintenance/{room.id}"
    target_url = f"{clean_base}{target_path}" if clean_base else target_path
    return {
        "room_id": str(room.id),
        "building_id": str(building.id),
        "building_code": building.code,
        "building_name": building.name,
        "floor_id": str(floor.id),
        "floor_number": floor.floor_number,
        "floor_name": floor.name,
        "room_number": room.room_number,
        "room_type": room.room_type,
        "gender_policy": room.gender_policy,
        "capacity": room.capacity,
        "status": room.status.value if hasattr(room.status, "value") else str(room.status),
        "target_url": target_url,
        "svg": _build_qr_svg(target_url),
    }


def _active_rooms_query(building_id: UUID | None = None, floor_id: UUID | None = None):
    query = (
        select(Room)
        .join(Floor, Room.floor_id == Floor.id)
        .join(Building, Floor.building_id == Building.id)
        .options(joinedload(Room.floor).joinedload(Floor.building))
        .where(
            Building.is_active.is_(True),
            Room.status != RoomStatus.INACTIVE,
        )
        .order_by(Building.code, Floor.floor_number, Room.room_number)
    )
    if building_id is not None:
        query = query.where(Building.id == building_id)
    if floor_id is not None:
        query = query.where(Floor.id == floor_id)
    return query


@router.get("")
def list_room_qr_codes(
    request: Request,
    base_url: str | None = Query(default=None, max_length=255),
    building_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """List QR codes for active rooms so managers/admins can print room maintenance posters."""

    resolved_base = _resolve_base_url(base_url, request)
    rooms = list(db.scalars(_active_rooms_query(building_id=building_id)).unique().all())
    return [_room_payload(room, resolved_base) for room in rooms]


@router.get("/hierarchy")
def list_room_qr_hierarchy(
    request: Request,
    base_url: str | None = Query(default=None, max_length=255),
    building_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Return room QR codes grouped hierarchically as Building -> Floors -> Rooms."""

    resolved_base = _resolve_base_url(base_url, request)
    rooms = list(db.scalars(_active_rooms_query(building_id=building_id)).unique().all())
    buildings_map: dict[str, dict] = {}
    floors_map: dict[str, dict] = {}

    for room in rooms:
        payload = _room_payload(room, resolved_base)
        b_id = payload["building_id"]
        f_id = payload["floor_id"]

        if b_id not in buildings_map:
            buildings_map[b_id] = {
                "building_id": b_id,
                "building_code": payload["building_code"],
                "building_name": payload["building_name"],
                "room_count": 0,
                "floors": [],
            }

        if f_id not in floors_map:
            floor_entry = {
                "floor_id": f_id,
                "floor_number": payload["floor_number"],
                "floor_name": payload["floor_name"],
                "room_count": 0,
                "rooms": [],
            }
            floors_map[f_id] = floor_entry
            buildings_map[b_id]["floors"].append(floor_entry)

        floors_map[f_id]["rooms"].append(payload)
        floors_map[f_id]["room_count"] += 1
        buildings_map[b_id]["room_count"] += 1

    return list(buildings_map.values())


@router.get("/download-zip")
def download_room_qr_zip(
    request: Request,
    base_url: str | None = Query(default=None, max_length=255),
    building_id: UUID | None = Query(default=None),
    floor_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Download room QR SVGs organized in hierarchical Building/Floor folders inside a ZIP archive."""

    resolved_base = _resolve_base_url(base_url, request)
    rooms = list(
        db.scalars(_active_rooms_query(building_id=building_id, floor_id=floor_id)).unique().all()
    )
    if not rooms:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NO_ROOMS_FOUND", "message": "No active rooms found for QR export."},
        )

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for room in rooms:
            payload = _room_payload(room, resolved_base)
            b_folder = f"{_safe_segment(payload['building_code'])}_{_safe_segment(payload['building_name'])}"
            f_label = payload["floor_name"] or f"Floor_{payload['floor_number']}"
            f_folder = f"Floor_{payload['floor_number']}_{_safe_segment(f_label)}"
            filename = (
                f"Room_{_safe_segment(payload['room_number'])}"
                f"_{_safe_segment(payload['room_type'])}"
                f"_{_safe_segment(payload['gender_policy'])}_qr.svg"
            )
            zf.writestr(f"{b_folder}/{f_folder}/{filename}", payload["svg"])

    zip_name = "room-qr-codes.zip"
    if floor_id is not None and rooms:
        first = rooms[0].floor
        zip_name = f"floor-{first.floor_number}-room-qr-codes.zip"

    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_name}"'},
    )


@router.get("/my-room")
def get_my_room_qr_codes(
    request: Request,
    base_url: str | None = Query(default=None, max_length=255),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return room QR code(s) for the current user's active or reserved room allocation."""
    from app.models.allocation import Allocation
    from app.models.bed import Bed
    from app.models.employee import Employee
    from app.models.enums import AllocationStatus

    resolved_base = _resolve_base_url(base_url, request)
    rooms = list(
        db.scalars(
            select(Room)
            .join(Bed, Bed.room_id == Room.id)
            .join(Allocation, Allocation.bed_id == Bed.id)
            .join(Employee, Allocation.employee_id == Employee.id)
            .join(Floor, Room.floor_id == Floor.id)
            .join(Building, Floor.building_id == Building.id)
            .options(joinedload(Room.floor).joinedload(Floor.building))
            .where(
                Employee.user_id == current_user.id,
                Allocation.status.in_([AllocationStatus.ACTIVE, AllocationStatus.RESERVED]),
                Building.is_active.is_(True),
                Room.status != RoomStatus.INACTIVE,
            )
            .order_by(Building.code, Floor.floor_number, Room.room_number)
        ).unique().all()
    )
    return [_room_payload(room, resolved_base) for room in rooms]


@router.get("/{room_id}")
def get_room_qr_details(
    room_id: UUID,
    request: Request,
    base_url: str | None = Query(default=None, max_length=255),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get room details and maintenance QR code SVG for a specific room."""

    room = db.scalar(
        select(Room)
        .options(joinedload(Room.floor).joinedload(Floor.building))
        .where(Room.id == room_id)
    )
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Room not found."},
        )

    return _room_payload(room, _resolve_base_url(base_url, request))


@router.get("/{room_id}/svg")
def download_room_qr_svg(
    room_id: UUID,
    request: Request,
    base_url: str | None = Query(default=None, max_length=255),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Download an SVG QR code image linking to the mobile maintenance request page for a room."""

    room = db.scalar(
        select(Room)
        .options(joinedload(Room.floor).joinedload(Floor.building))
        .where(Room.id == room_id)
    )
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Room not found."},
        )

    payload = _room_payload(room, _resolve_base_url(base_url, request))
    filename = f"room-{payload['building_code']}-{payload['room_number']}-qr.svg"
    return Response(
        content=payload["svg"],
        media_type="image/svg+xml",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
