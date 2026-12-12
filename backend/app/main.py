from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.auth import router as auth_router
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
from app.core.config import settings
from app.database.session import engine


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Employee Accommodation Management API",
    docs_url="/docs",
    redoc_url="/redoc",
)


# API routes
app.include_router(
    auth_router,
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
