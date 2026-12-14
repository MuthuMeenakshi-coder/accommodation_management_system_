
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.forecasting_service import (
    ForecastDataAccessError,
    generate_database_occupancy_forecast,
)
from app.ai.llm_client import call_llm_text
from app.ai.natural_language_search import (
    NaturalLanguageSearchError,
    parse_search_query_with_ai,
    resolve_building_reference,
)
from app.ai.occupancy_forecast import OccupancyForecastError
from app.ai.recommendation import recommend_beds
from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models.building import Building
from app.models.employee import Employee
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.ai import (
    BedRecommendationItem,
    BedRecommendationRequest,
    BedRecommendationResponse,
    NaturalLanguageSearchRequest,
    NaturalLanguageSearchResponse,
    NaturalLanguageSearchResultItem,
)
from app.schemas.forecast import OccupancyForecastResponse
from app.services.availability_service import find_available_beds


router = APIRouter(prefix="/ai", tags=["AI Services"])

MANAGEMENT_ROLES = (
    UserRole.ADMIN,
    UserRole.ACCOMMODATION_MANAGER,
)


def _availability_dates(
    start_date: date | None,
    end_date: date | None,
) -> tuple[date, date | None]:
    resolved_start = start_date or date.today()

    if end_date is not None and end_date < resolved_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_SEARCH_DATE_RANGE",
                "message": "End date cannot be before start date.",
            },
        )

    return resolved_start, end_date


def build_occupancy_forecast_response(result) -> OccupancyForecastResponse:
    """Serialize forecast result and attach optional LLM insight with deterministic fallback."""
    fallback_summary = (
        f"Peak projected demand reaches {result.peak_projected_demand} of "
        f"{result.total_usable_beds} usable beds ({result.peak_occupancy_percentage}%), "
        + (
            f"with a maximum shortage of {result.maximum_shortage} bed(s)."
            if result.maximum_shortage > 0
            else "with zero projected bed shortages."
        )
    )
    llm_summary, model_used, ai_mode = call_llm_text(
        "You summarize staff housing occupancy forecasts in 1-2 crisp sentences for operations managers. Only cite numbers present in the input.",
        (
            f"Period: {result.forecast_start_date} to {result.forecast_end_date}. "
            f"Usable beds: {result.total_usable_beds}. "
            f"Peak projected demand: {result.peak_projected_demand} ({result.peak_occupancy_percentage}%). "
            f"Maximum shortage: {result.maximum_shortage}."
        ),
    )
    if llm_summary is None and ai_mode == "rule_based":
        ai_mode = "deterministic"

    return OccupancyForecastResponse(
        forecast_start_date=result.forecast_start_date,
        forecast_end_date=result.forecast_end_date,
        total_usable_beds=result.total_usable_beds,
        peak_projected_demand=result.peak_projected_demand,
        peak_occupancy_percentage=result.peak_occupancy_percentage,
        maximum_shortage=result.maximum_shortage,
        ai_mode=ai_mode,
        model_used=model_used,
        ai_summary=llm_summary or fallback_summary,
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


@router.post(
    "/recommend-beds",
    response_model=BedRecommendationResponse,
)
def recommend_suitable_beds(
    request: BedRecommendationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    """Rank eligible beds for an employee using explainable rules and optional LLM summary."""

    if request.end_date is not None and request.end_date < request.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_RECOMMENDATION_DATE_RANGE",
                "message": "End date cannot be before start date.",
            },
        )

    employee = db.get(Employee, request.employee_id)

    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "EMPLOYEE_NOT_FOUND",
                "message": "The specified employee was not found.",
            },
        )

    recommendations = recommend_beds(
        db,
        employee,
        start_date=request.start_date,
        end_date=request.end_date,
        preferred_building_id=request.preferred_building_id,
        limit=request.limit,
    )

    ai_mode = "rule_based"
    model_used = None
    ai_summary = None
    if recommendations:
        top = recommendations[0]
        fallback_summary = (
            f"Top match: {top.building_code} Floor {top.floor_number} Room {top.room_number} "
            f"Bed {top.bed_number} (score {top.score}/100: {', '.join(top.reasons)})."
        )
        top_lines = "; ".join(
            f"{r.building_code} F{r.floor_number} Rm{r.room_number} {r.bed_number} (score {r.score}, {', '.join(r.reasons)})"
            for r in recommendations[:3]
        )
        llm_summary, model_used, ai_mode = call_llm_text(
            "You advise an accommodation manager on the best ranked bed placement in 1-2 sentences. Do not invent beds or numbers.",
            (
                f"Employee dept={employee.department}, gender={employee.gender}. "
                f"Top ranked eligible beds: {top_lines}."
            ),
        )
        ai_summary = llm_summary or fallback_summary

    return BedRecommendationResponse(
        employee_id=request.employee_id,
        start_date=request.start_date,
        end_date=request.end_date,
        count=len(recommendations),
        ai_mode=ai_mode,
        model_used=model_used,
        ai_summary=ai_summary,
        recommendations=[
            BedRecommendationItem(
                bed_id=item.bed_id,
                room_id=item.room_id,
                bed_number=item.bed_number,
                building_code=item.building_code,
                building_name=item.building_name,
                floor_number=item.floor_number,
                room_number=item.room_number,
                monthly_rent=item.monthly_rent,
                score=item.score,
                reasons=item.reasons,
            )
            for item in recommendations
        ],
    )


@router.post(
    "/search",
    response_model=NaturalLanguageSearchResponse,
)
def natural_language_search(
    request: NaturalLanguageSearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    """Parse a natural-language query (with LLM when configured, else keyword parser) and return real available beds."""

    start_date, end_date = _availability_dates(
        request.start_date,
        request.end_date,
    )

    active_buildings = [
        (b.code, b.name)
        for b in db.scalars(
            select(Building).where(Building.is_active.is_(True)).order_by(Building.code)
        ).all()
    ]

    try:
        parsed, ai_mode, model_used = parse_search_query_with_ai(
            request.query, available_buildings=active_buildings
        )

        building = resolve_building_reference(
            db,
            parsed.building_reference,
        )

    except NaturalLanguageSearchError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_SEARCH_FILTERS",
                "message": str(exc),
            },
        ) from exc

    fetch_limit = 200 if parsed.quantity is None else max(parsed.quantity * 10, 50)

    beds = find_available_beds(
        db,
        start_date=start_date,
        end_date=end_date,
        gender=parsed.gender,
        room_type=parsed.room_type,
        floor_id=None,
        building_id=getattr(building, "id", None),
        limit=min(fetch_limit, 200),
    )

    if parsed.floor_number is not None:
        beds = [
            bed for bed in beds
            if bed.room.floor.floor_number == parsed.floor_number
        ]

    # Prefer grouping results into the same room, then the same floor.
    room_available_counts: dict[str, int] = {}

    for bed in beds:
        room_available_counts[bed.room_id] = (
            room_available_counts.get(bed.room_id, 0) + 1
        )

    def sort_key(bed):
        room = bed.room
        floor = room.floor
        building_ref = floor.building

        return (
            -(room_available_counts.get(room.id, 0) if parsed.same_team else 0),
            building_ref.code,
            floor.floor_number,
            room.room_number,
            bed.bed_number,
        )

    ordered = sorted(beds, key=sort_key)

    if parsed.quantity is not None:
        ordered = ordered[: parsed.quantity]

    filters_applied: dict[str, object] = {
        "quantity": parsed.quantity,
        "gender": parsed.gender,
        "room_type": parsed.room_type,
        "building": (
            {"id": str(building.id), "code": building.code}
            if building is not None
            else None
        ),
        "floor_number": parsed.floor_number,
        "start_date": start_date,
        "end_date": end_date,
    }

    ai_summary = (
        f"Matched {len(ordered)} real available bed(s)"
        + (f" on Floor {parsed.floor_number}" if parsed.floor_number is not None else "")
        + (f" ({parsed.room_type})" if parsed.room_type else "")
        + "."
    )

    return NaturalLanguageSearchResponse(
        query=request.query,
        filters_applied=filters_applied,
        count=len(ordered),
        ai_mode=ai_mode,
        model_used=model_used,
        ai_summary=ai_summary,
        results=[
            NaturalLanguageSearchResultItem(
                bed_id=bed.id,
                room_id=bed.room_id,
                bed_number=bed.bed_number,
                building_code=bed.room.floor.building.code,
                building_name=bed.room.floor.building.name,
                floor_number=bed.room.floor.floor_number,
                room_number=bed.room.room_number,
                monthly_rent=(
                    float(bed.monthly_rent)
                    if bed.monthly_rent is not None
                    else None
                ),
            )
            for bed in ordered
        ],
    )


@router.get(
    "/occupancy-forecast",
    response_model=OccupancyForecastResponse,
)
def occupancy_forecast(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*MANAGEMENT_ROLES)
    ),
):
    """Generate an occupancy forecast from live records with optional LLM insight."""

    if end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_FORECAST_DATE_RANGE",
                "message": "End date cannot be before start date.",
            },
        )

    if (end_date - start_date).days > 366:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "FORECAST_RANGE_TOO_LONG",
                "message": "Forecast range cannot exceed 367 days.",
            },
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
            detail={
                "code": "FORECAST_CALCULATION_ERROR",
                "message": str(exc),
            },
        ) from exc

    except ForecastDataAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "FORECAST_DATA_ERROR",
                "message": "Unable to generate the occupancy forecast.",
            },
        ) from exc
