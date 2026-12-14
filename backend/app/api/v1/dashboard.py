
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.building import Building
from app.models.employee import Employee
from app.models.enums import (
    AllocationStatus,
    BedStatus,
    EmploymentStatus,
    MaintenancePriority,
    MaintenanceStatus,
    StatementStatus,
    UserRole,
)
from app.models.finance import RentStatement
from app.models.floor import Floor
from app.models.maintenance import MaintenanceRequest
from app.models.room import Room
from app.models.user import User
from app.schemas.dashboard import (
    BuildingOccupancyResponse,
    DashboardMaintenanceResponse,
    DashboardOccupancyResponse,
    DashboardOverviewResponse,
    DashboardUpcomingCheckoutsResponse,
    MaintenanceStatusCount,
    UpcomingCheckoutResponse,
)


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)

OPEN_MAINTENANCE_STATUSES = (
    MaintenanceStatus.OPEN,
    MaintenanceStatus.ASSIGNED,
    MaintenanceStatus.IN_PROGRESS,
)

UNPAID_STATEMENT_STATUSES = (
    StatementStatus.DRAFT,
    StatementStatus.GENERATED,
)


def _count(db: Session, statement) -> int:
    return db.scalar(statement) or 0


@router.get(
    "/overview",
    response_model=DashboardOverviewResponse,
)
def dashboard_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Return system-wide accommodation statistics."""

    unpaid_amount = db.scalar(
        select(func.coalesce(func.sum(RentStatement.amount_due), 0)).where(
            RentStatement.status.in_(UNPAID_STATEMENT_STATUSES)
        )
    ) or Decimal("0")

    return DashboardOverviewResponse(
        buildings=_count(
            db,
            select(func.count(Building.id)),
        ),
        active_buildings=_count(
            db,
            select(func.count(Building.id)).where(
                Building.is_active.is_(True)
            ),
        ),
        floors=_count(db, select(func.count(Floor.id))),
        rooms=_count(db, select(func.count(Room.id))),
        beds=_count(db, select(func.count(Bed.id))),
        available_beds=_count(
            db,
            select(func.count(Bed.id)).where(
                Bed.status == BedStatus.AVAILABLE
            ),
        ),
        active_employees=_count(
            db,
            select(func.count(Employee.id)).where(
                Employee.employment_status == EmploymentStatus.ACTIVE
            ),
        ),
        active_allocations=_count(
            db,
            select(func.count(Allocation.id)).where(
                Allocation.status == AllocationStatus.ACTIVE
            ),
        ),
        reserved_allocations=_count(
            db,
            select(func.count(Allocation.id)).where(
                Allocation.status == AllocationStatus.RESERVED
            ),
        ),
        open_maintenance_requests=_count(
            db,
            select(func.count(MaintenanceRequest.id)).where(
                MaintenanceRequest.status.in_(
                    OPEN_MAINTENANCE_STATUSES
                )
            ),
        ),
        unpaid_statement_amount=Decimal(unpaid_amount).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        ),
    )


@router.get(
    "/occupancy",
    response_model=DashboardOccupancyResponse,
)
def dashboard_occupancy(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Return occupancy statistics grouped by building."""

    buildings = db.scalars(
        select(Building).order_by(Building.code)
    ).all()

    rows: list[BuildingOccupancyResponse] = []

    for building in buildings:
        bed_rows = db.execute(
            select(
                Bed.status,
                func.count(Bed.id),
            )
            .join(Room, Bed.room_id == Room.id)
            .join(Floor, Room.floor_id == Floor.id)
            .where(Floor.building_id == building.id)
            .group_by(Bed.status)
        ).all()

        status_counts = {status: count for status, count in bed_rows}

        total_beds = sum(status_counts.values())
        occupied_beds = status_counts.get(BedStatus.OCCUPIED, 0)
        reserved_beds = status_counts.get(BedStatus.RESERVED, 0)
        available_beds = status_counts.get(BedStatus.AVAILABLE, 0)

        occupancy_percentage = (
            Decimal(occupied_beds) * Decimal(100) / Decimal(total_beds)
            if total_beds
            else Decimal(0)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        rows.append(
            BuildingOccupancyResponse(
                building_id=building.id,
                building_code=building.code,
                building_name=building.name,
                total_beds=total_beds,
                occupied_beds=occupied_beds,
                reserved_beds=reserved_beds,
                available_beds=available_beds,
                occupancy_percentage=occupancy_percentage,
            )
        )

    return DashboardOccupancyResponse(buildings=rows)


@router.get(
    "/upcoming-checkouts",
    response_model=DashboardUpcomingCheckoutsResponse,
)
def dashboard_upcoming_checkouts(
    within_days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """List active allocations ending within the requested window."""

    today = date.today()
    window_end = today + timedelta(days=within_days)

    allocations = db.scalars(
        select(Allocation)
        .options(
            joinedload(Allocation.employee),
            joinedload(Allocation.bed),
        )
        .where(
            Allocation.status == AllocationStatus.ACTIVE,
            Allocation.end_date.isnot(None),
            Allocation.end_date >= today,
            Allocation.end_date <= window_end,
        )
        .order_by(Allocation.end_date)
        .limit(100)
    ).unique().all()

    checkouts = [
        UpcomingCheckoutResponse(
            allocation_id=allocation.id,
            employee_id=allocation.employee_id,
            employee_name=(
                f"{allocation.employee.first_name} "
                f"{allocation.employee.last_name or ''}"
            ).strip(),
            bed_id=allocation.bed_id,
            room_number=allocation.bed.room.room_number,
            building_code=allocation.bed.room.floor.building.code,
            end_date=allocation.end_date,
        )
        for allocation in allocations
    ]

    return DashboardUpcomingCheckoutsResponse(
        within_days=within_days,
        checkouts=checkouts,
    )


@router.get(
    "/maintenance",
    response_model=DashboardMaintenanceResponse,
)
def dashboard_maintenance(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Return maintenance request statistics."""

    status_rows = db.execute(
        select(
            MaintenanceRequest.status,
            func.count(MaintenanceRequest.id),
        ).group_by(MaintenanceRequest.status)
    ).all()

    by_status = {
        status: count for status, count in status_rows
    }

    open_requests = sum(
        count
        for status, count in by_status.items()
        if status in OPEN_MAINTENANCE_STATUSES
    )

    urgent_open_requests = _count(
        db,
        select(func.count(MaintenanceRequest.id)).where(
            MaintenanceRequest.priority == MaintenancePriority.URGENT,
            MaintenanceRequest.status.in_(OPEN_MAINTENANCE_STATUSES),
        ),
    )

    return DashboardMaintenanceResponse(
        total_requests=sum(by_status.values()),
        open_requests=open_requests,
        urgent_open_requests=urgent_open_requests,
        by_status=[
            MaintenanceStatusCount(
                status=(
                    status.value if hasattr(status, "value") else str(status)
                ),
                count=count,
            )
            for status, count in sorted(
                by_status.items(),
                key=lambda item: str(
                    getattr(item[0], "value", item[0])
                ),
            )
        ],
    )
