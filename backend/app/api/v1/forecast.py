
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.ai.forecasting_service import (
    ForecastDataAccessError,
    generate_database_occupancy_forecast,
)
from app.ai.occupancy_forecast import OccupancyForecastError
from app.api.dependencies import require_roles
from app.api.v1.ai import build_occupancy_forecast_response
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.forecast import OccupancyForecastResponse

router = APIRouter(
    prefix="/forecast",
    tags=["Occupancy Forecast"],
)

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)


@router.get(
    "/occupancy",
    response_model=OccupancyForecastResponse,
    status_code=status.HTTP_200_OK,
)
def get_occupancy_forecast(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*MANAGEMENT_ROLES)),
):
    """Generate a daily occupancy forecast from database records."""

    if end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="End date cannot be earlier than start date.",
        )

    if (end_date - start_date).days > 366:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Forecast range cannot exceed 367 calendar days.",
        )

    try:
        result = generate_database_occupancy_forecast(
            db=db,
            forecast_start_date=start_date,
            forecast_end_date=end_date,
        )

        return build_occupancy_forecast_response(result)

    except OccupancyForecastError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except ForecastDataAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to generate the occupancy forecast.",
        ) from exc
