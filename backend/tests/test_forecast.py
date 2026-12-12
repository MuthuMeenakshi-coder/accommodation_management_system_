
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.main import app
from app.models.enums import UserRole


FORECAST_START = date(2026, 12, 12)
FORECAST_END = date(2026, 12, 13)

ADMIN_USER = SimpleNamespace(
    id="admin-test-id",
    role=UserRole.ADMIN,
    is_active=True,
)

RESIDENT_USER = SimpleNamespace(
    id="resident-test-id",
    role=UserRole.RESIDENT,
    is_active=True,
)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def mock_db():
    return Mock()


@pytest.fixture
def admin_client(client, mock_db):
    app.dependency_overrides[get_current_user] = lambda: ADMIN_USER
    app.dependency_overrides[get_db] = lambda: mock_db
    return client


@pytest.fixture
def resident_client(client, mock_db):
    app.dependency_overrides[get_current_user] = lambda: RESIDENT_USER
    app.dependency_overrides[get_db] = lambda: mock_db
    return client


@pytest.fixture
def successful_forecast_result():
    daily_forecast = SimpleNamespace(
        forecast_date=FORECAST_START,
        existing_occupancy=1,
        planned_hiring_demand=2,
        projected_demand=3,
        usable_bed_capacity=2,
        available_beds=1,
        shortage=1,
        occupancy_percentage=Decimal("150.00"),
    )

    second_daily_forecast = SimpleNamespace(
        forecast_date=FORECAST_END,
        existing_occupancy=1,
        planned_hiring_demand=2,
        projected_demand=3,
        usable_bed_capacity=2,
        available_beds=1,
        shortage=1,
        occupancy_percentage=Decimal("150.00"),
    )

    return SimpleNamespace(
        forecast_start_date=FORECAST_START,
        forecast_end_date=FORECAST_END,
        total_usable_beds=2,
        peak_projected_demand=3,
        peak_occupancy_percentage=Decimal("150.00"),
        maximum_shortage=1,
        daily_forecasts=[
            daily_forecast,
            second_daily_forecast,
        ],
    )


def test_occupancy_forecast_success(
    admin_client,
    mock_db,
    successful_forecast_result,
    monkeypatch,
):
    mock_service = Mock(return_value=successful_forecast_result)

    monkeypatch.setattr(
        "app.api.v1.forecast.generate_database_occupancy_forecast",
        mock_service,
    )

    response = admin_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": FORECAST_START.isoformat(),
            "end_date": FORECAST_END.isoformat(),
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["forecast_start_date"] == "2026-12-12"
    assert data["forecast_end_date"] == "2026-12-13"
    assert data["total_usable_beds"] == 2
    assert data["peak_projected_demand"] == 3
    assert data["peak_occupancy_percentage"] == "150.00"
    assert data["maximum_shortage"] == 1

    assert len(data["daily_forecasts"]) == 2

    first_day = data["daily_forecasts"][0]

    assert first_day["existing_occupancy"] == 1
    assert first_day["planned_hiring_demand"] == 2
    assert first_day["projected_demand"] == 3
    assert first_day["usable_bed_capacity"] == 2
    assert first_day["available_beds"] == 1
    assert first_day["shortage"] == 1

    mock_service.assert_called_once_with(
        db=mock_db,
        forecast_start_date=FORECAST_START,
        forecast_end_date=FORECAST_END,
    )


def test_occupancy_forecast_requires_authentication(client):
    response = client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": FORECAST_START.isoformat(),
            "end_date": FORECAST_END.isoformat(),
        },
    )

    assert response.status_code == 401


def test_resident_cannot_access_occupancy_forecast(resident_client):
    response = resident_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": FORECAST_START.isoformat(),
            "end_date": FORECAST_END.isoformat(),
        },
    )

    assert response.status_code == 403


def test_end_date_before_start_date_returns_422(admin_client):
    response = admin_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": "2026-12-20",
            "end_date": "2026-12-12",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "End date cannot be earlier than start date."
    )


def test_forecast_range_exceeding_367_days_returns_422(admin_client):
    response = admin_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": "2026-01-01",
            "end_date": "2027-01-03",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Forecast range cannot exceed 367 calendar days."
    )


def test_invalid_forecast_data_returns_422(
    admin_client,
    monkeypatch,
):
    from app.ai.occupancy_forecast import OccupancyForecastError

    def raise_forecast_error(**kwargs):
        raise OccupancyForecastError(
            "Invalid occupancy forecast data."
        )

    monkeypatch.setattr(
        "app.api.v1.forecast.generate_database_occupancy_forecast",
        raise_forecast_error,
    )

    response = admin_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": FORECAST_START.isoformat(),
            "end_date": FORECAST_END.isoformat(),
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Invalid occupancy forecast data."
    )


def test_database_failure_returns_500(
    admin_client,
    monkeypatch,
):
    from app.ai.forecasting_service import ForecastDataAccessError

    def raise_database_error(**kwargs):
        raise ForecastDataAccessError(
            "Database connection failed."
        )

    monkeypatch.setattr(
        "app.api.v1.forecast.generate_database_occupancy_forecast",
        raise_database_error,
    )

    response = admin_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": FORECAST_START.isoformat(),
            "end_date": FORECAST_END.isoformat(),
        },
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unable to generate the occupancy forecast."
    )


def test_missing_start_date_returns_422(admin_client):
    response = admin_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "end_date": FORECAST_END.isoformat(),
        },
    )

    assert response.status_code == 422


def test_invalid_date_format_returns_422(admin_client):
    response = admin_client.get(
        "/api/v1/forecast/occupancy",
        params={
            "start_date": "invalid-date",
            "end_date": FORECAST_END.isoformat(),
        },
    )

    assert response.status_code == 422
