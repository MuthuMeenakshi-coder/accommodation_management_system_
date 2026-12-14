
import uuid
from datetime import date
from typing import Any

from pydantic import Field

from app.schemas.base import APIBaseSchema


class BedRecommendationRequest(APIBaseSchema):
    employee_id: uuid.UUID
    start_date: date
    end_date: date | None = None
    preferred_building_id: uuid.UUID | None = None
    limit: int = Field(default=10, ge=1, le=50)


class BedRecommendationItem(APIBaseSchema):
    bed_id: uuid.UUID
    room_id: uuid.UUID
    bed_number: str
    building_code: str
    building_name: str
    floor_number: int
    room_number: str
    monthly_rent: float | None
    score: int = Field(ge=0, le=100)
    reasons: list[str]


class BedRecommendationResponse(APIBaseSchema):
    employee_id: uuid.UUID
    start_date: date
    end_date: date | None
    count: int = Field(ge=0)
    ai_mode: str = "rule_based"
    model_used: str | None = None
    ai_summary: str | None = None
    recommendations: list[BedRecommendationItem]


class NaturalLanguageSearchRequest(APIBaseSchema):
    query: str = Field(min_length=5, max_length=300)
    start_date: date | None = None
    end_date: date | None = None


class NaturalLanguageSearchResultItem(APIBaseSchema):
    bed_id: uuid.UUID
    room_id: uuid.UUID
    bed_number: str
    building_code: str
    building_name: str
    floor_number: int
    room_number: str
    monthly_rent: float | None


class NaturalLanguageSearchResponse(APIBaseSchema):
    query: str
    filters_applied: dict[str, Any]
    count: int = Field(ge=0)
    ai_mode: str = "rule_based"
    model_used: str | None = None
    ai_summary: str | None = None
    results: list[NaturalLanguageSearchResultItem]
