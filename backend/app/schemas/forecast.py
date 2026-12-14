
from datetime import date
from decimal import Decimal

from pydantic import Field

from app.schemas.base import APIBaseSchema


class DailyOccupancyForecastResponse(APIBaseSchema):
    forecast_date: date
    existing_occupancy: int = Field(ge=0)
    planned_hiring_demand: int = Field(ge=0)
    projected_demand: int = Field(ge=0)
    usable_bed_capacity: int = Field(ge=0)
    available_beds: int = Field(ge=0)
    shortage: int = Field(ge=0)
    occupancy_percentage: Decimal = Field(ge=0)


class OccupancyForecastResponse(APIBaseSchema):
    forecast_start_date: date
    forecast_end_date: date
    total_usable_beds: int = Field(ge=0)
    peak_projected_demand: int = Field(ge=0)
    peak_occupancy_percentage: Decimal = Field(ge=0)
    maximum_shortage: int = Field(ge=0)
    ai_mode: str = "deterministic"
    model_used: str | None = None
    ai_summary: str | None = None
    daily_forecasts: list[DailyOccupancyForecastResponse]
