from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router
from app.api.v1.buildings import router as buildings_router
from app.api.v1.floors import router as floors_router
from app.api.v1.rooms import router as rooms_router
from app.api.v1.beds import router as beds_router
from app.api.v1.employees import router as employees_router
from app.api.v1.maintenance import router as maintenance_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.finance import router as finance_router
from app.api.v1 import hiring_plans
from app.api.v1 import forecast
from app.api.v1.allocations import router as allocations_router
from app.api.v1.ai import router as ai_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.room_qr import router as room_qr_router
from app.api.v1.bulk_import import router as bulk_import_router
from app.core.config import settings
from app.database.session import engine


OPENAPI_TAGS = [
    {"name": "Authentication", "description": "JWT login, public resident registration, and active session inspection."},
    {"name": "Users", "description": "Admin-only account management with single-Admin enforcement."},
    {"name": "Buildings", "description": "Top-level housing blocks with activation status and building-level gender policies."},
    {"name": "Floors", "description": "Building floors with unique floor numbering per building."},
    {"name": "Rooms", "description": "Rooms with capacity, room type, gender policy, amenities, and maintenance status."},
    {"name": "Beds", "description": "Individual beds and date-window vacant bed search (/beds/available)."},
    {"name": "Employees", "description": "Staff directory linked to contracts, shifts, and resident accounts."},
    {"name": "Allocations", "description": "Concurrency-safe reservations, check-ins, room transfers, check-outs, and cancellations."},
    {"name": "Maintenance", "description": "Resident maintenance requests, manager/technician assignment, and resolution tracking."},
    {"name": "Room QR Codes", "description": "Vector SVG QR codes per room for rapid resident maintenance reporting."},
    {"name": "Inventory", "description": "Room asset catalog and allocation issue/return handovers."},
    {"name": "Finance", "description": "Inclusive-day prorated monthly rent statements and settlement workflow."},
    {"name": "Hiring Plans", "description": "Planned staffing demand feeding occupancy forecasts."},
    {"name": "Occupancy Forecast", "description": "Projected occupancy and bed shortages over a 90-day horizon."},
    {"name": "AI Services", "description": "Hybrid Gemini/OpenAI + deterministic NL bed search, bed recommendations, and forecast insights."},
    {"name": "Dashboard", "description": "Building occupancy %, vacant beds, upcoming 14-day check-outs, and open maintenance KPIs."},
    {"name": "Bulk Excel Import", "description": "Admin Excel (.xlsx) template download and dry-run/commit resident onboarding."},
]


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Enterprise staff accommodation platform managing buildings, floors, rooms, "
        "beds, concurrency-safe allocations, QR-based maintenance, prorated monthly billing, "
        "inventory handovers, Excel bulk onboarding, and hybrid AI matching/forecasting.\n\n"
        "- **Auth:** Bearer JWT (`Authorization: Bearer <token>`) paired with DB active-user checks.\n"
        "- **Roles:** `admin` (single primary account), `accommodation_manager`, `resident`.\n"
        "- **Concurrency:** `FOR UPDATE` row locks + PostgreSQL GiST exclusion constraints."
    ),
    openapi_tags=OPENAPI_TAGS,
    docs_url="/docs",
    redoc_url="/redoc",
)


# API routes
app.include_router(
    auth_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    users_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    buildings_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    floors_router, 
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    rooms_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    beds_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    employees_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    maintenance_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    inventory_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    finance_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    hiring_plans.router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    forecast.router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    allocations_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    ai_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    dashboard_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    room_qr_router,
    prefix=settings.API_V1_PREFIX,
)

app.include_router(
    bulk_import_router,
    prefix=settings.API_V1_PREFIX,
)


# Root status
@app.get("/", tags=["Health"])
def root():
    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "docs": "/docs",
        "redoc": "/redoc",
        "health": "/health/ready",
    }


# Health checks
@app.get("/health/live", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
    }


@app.get("/health/ready", tags=["Health"])
def readiness_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected",
        }

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "DATABASE_UNAVAILABLE",
                "message": "Database connection is unavailable.",
            },
        ) from exc
