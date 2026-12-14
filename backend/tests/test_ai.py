
from datetime import date, timedelta

from fastapi.testclient import TestClient


def _manager_headers(client, helpers):
    user = helpers.make_user(role="accommodation_manager")
    return helpers.login_headers(user, client)


def test_recommendations_only_include_eligible_beds(client, helpers):
    chain = helpers.make_property_chain(bed_count=2)
    occupant = helpers.make_employee(department="Engineering")
    employee = helpers.make_employee(department="Engineering")

    today = date.today()

    helpers.make_allocation(
        employee_id=occupant["id"],
        bed_id=chain["bed_ids"][1],
        start_date=today,
        end_date=today + timedelta(days=30),
    )

    response = client.post(
        "/api/v1/ai/recommend-beds",
        json={
            "employee_id": str(employee["id"]),
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
        },
        headers=_manager_headers(client, helpers),
    )

    assert response.status_code == 200

    data = response.json()
    recommended_ids = {
        item["bed_id"] for item in data["recommendations"]
    }

    assert str(chain["bed_ids"][0]) in recommended_ids
    assert str(chain["bed_ids"][1]) not in recommended_ids


def test_recommendations_include_score_and_reasons(client, helpers):
    chain = helpers.make_property_chain(bed_count=1)
    employee = helpers.make_employee()

    response = client.post(
        "/api/v1/ai/recommend-beds",
        json={
            "employee_id": str(employee["id"]),
            "start_date": date.today().isoformat(),
            "preferred_building_id": str(chain["building_id"]),
        },
        headers=_manager_headers(client, helpers),
    )

    assert response.status_code == 200

    item = response.json()["recommendations"][0]

    assert 0 <= item["score"] <= 100
    assert isinstance(item["reasons"], list)
    assert item["reasons"]
    assert "Preferred building" in item["reasons"]


def test_recommendations_reject_unknown_employee(client, helpers):
    response = client.post(
        "/api/v1/ai/recommend-beds",
        json={
            "employee_id": "00000000-0000-0000-0000-000000000000",
            "start_date": date.today().isoformat(),
        },
        headers=_manager_headers(client, helpers),
    )

    assert response.status_code == 404


def test_recommendations_forbidden_for_residents(client, helpers):
    employee = helpers.make_employee()
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    response = client.post(
        "/api/v1/ai/recommend-beds",
        json={
            "employee_id": str(employee["id"]),
            "start_date": date.today().isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 403


def test_nl_search_returns_real_available_beds(client, helpers):
    chain = helpers.make_property_chain(bed_count=2)
    headers = _manager_headers(client, helpers)

    response = client.post(
        "/api/v1/ai/search",
        json={
            "query": (
                "Find two available beds in building "
                f"{chain['building_code']}"
            ),
            "start_date": date.today().isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["filters_applied"]["building"]["code"] == (
        chain["building_code"]
    )
    assert len(data["results"]) == 2
    assert {row["bed_id"] for row in data["results"]} == {
        str(bed_id) for bed_id in chain["bed_ids"]
    }


def test_nl_search_rejects_unknown_building(client, helpers):
    response = client.post(
        "/api/v1/ai/search",
        json={
            "query": "Find beds in building Zeta-9",
            "start_date": date.today().isoformat(),
        },
        headers=_manager_headers(client, helpers),
    )

    assert response.status_code == 422
    assert (
        response.json()["detail"]["code"]
        == "INVALID_SEARCH_FILTERS"
    )


def test_nl_search_forbidden_for_residents(client, helpers):
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    response = client.post(
        "/api/v1/ai/search",
        json={"query": "Find one available bed"},
        headers=headers,
    )

    assert response.status_code == 403


def test_nl_search_uses_llm_when_configured_and_validates_against_db(
    client, helpers, monkeypatch
):
    import httpx
    from pydantic import SecretStr
    from app.ai import llm_client
    from app.core.config import settings

    chain = helpers.make_property_chain(bed_count=2)
    headers = _manager_headers(client, helpers)

    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("test-gemini-key"))
    monkeypatch.setattr(settings, "AI_MODEL", "")

    calls = {"count": 0}

    class FakeResponse:
        status_code = 200

        def __init__(self, payload: dict):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def fake_post(url, *args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            text = (
                '{"quantity": 2, "gender": null, '
                f'"building_reference": "{chain["building_code"]}", '
                '"floor_number": null, "room_type": null, "same_team": false}'
            )
        else:
            text = "Found 2 matching available beds in the requested block."
        return FakeResponse(
            {
                "candidates": [
                    {"content": {"parts": [{"text": text}]}}
                ]
            }
        )

    monkeypatch.setattr(llm_client.httpx, "post", fake_post)

    response = client.post(
        "/api/v1/ai/search",
        json={
            "query": f"Need spots in {chain['building_code']} for 2 staff",
            "start_date": date.today().isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ai_mode"] == "llm"
    assert data["model_used"] == "gemini-2.5-flash"
    assert data["ai_summary"]
    assert len(data["results"]) == 2
    assert httpx is not None


def test_nl_search_falls_back_gracefully_on_llm_timeout(
    client, helpers, monkeypatch
):
    import httpx
    from pydantic import SecretStr
    from app.ai import llm_client
    from app.core.config import settings

    chain = helpers.make_property_chain(bed_count=2)
    headers = _manager_headers(client, helpers)

    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("test-gemini-key"))

    def raise_timeout(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(llm_client.httpx, "post", raise_timeout)

    response = client.post(
        "/api/v1/ai/search",
        json={
            "query": f"Find two available beds in building {chain['building_code']}",
            "start_date": date.today().isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ai_mode"] == "rule_based_fallback"
    assert len(data["results"]) == 2


def test_recommendations_and_forecast_llm_and_fallback(
    client, helpers, monkeypatch
):
    import httpx
    from pydantic import SecretStr
    from app.ai import llm_client
    from app.core.config import settings

    chain = helpers.make_property_chain(bed_count=1)
    employee = helpers.make_employee()
    headers = _manager_headers(client, helpers)

    monkeypatch.setattr(settings, "AI_PROVIDER", "openai")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", SecretStr("test-openai-key"))
    monkeypatch.setattr(settings, "AI_MODEL", "gpt-4o-mini")

    class FakeOpenAIResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": "Concise AI summary for manager review."
                        }
                    }
                ]
            }

    monkeypatch.setattr(
        llm_client.httpx, "post", lambda *a, **kw: FakeOpenAIResponse()
    )

    rec_resp = client.post(
        "/api/v1/ai/recommend-beds",
        json={
            "employee_id": str(employee["id"]),
            "start_date": date.today().isoformat(),
            "preferred_building_id": str(chain["building_id"]),
        },
        headers=headers,
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    assert rec_data["ai_mode"] == "llm"
    assert rec_data["model_used"] == "gpt-4o-mini"
    assert rec_data["ai_summary"] == "Concise AI summary for manager review."
    assert rec_data["count"] >= 1

    def raise_connect_error(*args, **kwargs):
        raise httpx.ConnectError("upstream down")

    monkeypatch.setattr(llm_client.httpx, "post", raise_connect_error)

    fc_resp = client.get(
        "/api/v1/ai/occupancy-forecast?horizon_days=30",
        headers=headers,
    )
    assert fc_resp.status_code == 200
    fc_data = fc_resp.json()
    assert fc_data["ai_mode"] == "rule_based_fallback"
    assert fc_data["total_usable_beds"] >= 1

