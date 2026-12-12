
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.ai.forecasting_service import (
    ForecastDataAccessError,
    generate_database_occupancy_forecast,
)
from app.ai.occupancy_forecast import OccupancyForecastError
from app.api.dependencies import require_roles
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

        return OccupancyForecastResponse(
            forecast_start_date=result.forecast_start_date,
            forecast_end_date=result.forecast_end_date,
            total_usable_beds=result.total_usable_beds,
            peak_projected_demand=result.peak_projected_demand,
            peak_occupancy_percentage=result.peak_occupancy_percentage,
            maximum_shortage=result.maximum_shortage,
            daily_forecasts=[
                {
                    "forecast_date": item.forecast_date,
                    "existing_occupancy": item.existing_occupancy,
                    "planned_hiring_demand": item.planned_hiring_demand,
                    "projected_demand": item.projected_demand,
                    "usable_bed_capacity": item.usable_bed_capacity,
                    "available_beds": item.available_beds,
                    "shortage": item.shortage,
                    "occupancy_percentage": item.occupancy_percentage,
                }
                for item in result.daily_forecasts
            ],
        )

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
