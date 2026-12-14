
from datetime import date, timedelta

from fastapi.testclient import TestClient


def test_available_beds_exclude_allocated_window(client, helpers):
    chain = helpers.make_property_chain(bed_count=2)
    employee = helpers.make_employee()
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    today = date.today()
    helpers.make_allocation(
        employee_id=employee["id"],
        bed_id=chain["bed_ids"][0],
        start_date=today,
        end_date=today + timedelta(days=10),
    )

    response = client.get(
        "/api/v1/beds/available",
        params={
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=10)).isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    returned_ids = {row["id"] for row in response.json()}

    assert str(chain["bed_ids"][1]) in returned_ids
    assert str(chain["bed_ids"][0]) not in returned_ids


def test_available_beds_include_bed_after_allocation_ends(
    client,
    helpers,
):
    chain = helpers.make_property_chain(bed_count=1)
    employee = helpers.make_employee()
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    today = date.today()
    helpers.make_allocation(
        employee_id=employee["id"],
        bed_id=chain["bed_ids"][0],
        start_date=today,
        end_date=today + timedelta(days=10),
    )

    response = client.get(
        "/api/v1/beds/available",
        params={
            "start_date": (
                today + timedelta(days=11)
            ).isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert str(chain["bed_ids"][0]) in {
        row["id"] for row in response.json()
    }


def test_available_beds_respect_room_gender_policy(client, helpers):
    chain = helpers.make_property_chain(
        gender_policy="male",
        bed_count=1,
    )
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    female_response = client.get(
        "/api/v1/beds/available",
        params={
            "start_date": date.today().isoformat(),
            "gender": "female",
        },
        headers=headers,
    )

    male_response = client.get(
        "/api/v1/beds/available",
        params={
            "start_date": date.today().isoformat(),
            "gender": "male",
        },
        headers=headers,
    )

    assert female_response.status_code == 200
    assert str(chain["bed_ids"][0]) not in {
        row["id"] for row in female_response.json()
    }

    assert male_response.status_code == 200
    assert str(chain["bed_ids"][0]) in {
        row["id"] for row in male_response.json()
    }


def test_available_beds_exclude_maintenance_rooms(client, helpers):
    chain = helpers.make_property_chain(
        room_status="under_maintenance",
        bed_count=1,
    )
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    response = client.get(
        "/api/v1/beds/available",
        params={"start_date": date.today().isoformat()},
        headers=headers,
    )

    assert response.status_code == 200
    assert str(chain["bed_ids"][0]) not in {
        row["id"] for row in response.json()
    }


def test_available_beds_reject_invalid_date_range(client, helpers):
    user = helpers.make_user(role="resident")
    headers = helpers.login_headers(user, client)

    response = client.get(
        "/api/v1/beds/available",
        params={
            "start_date": date.today().isoformat(),
            "end_date": (date.today() - timedelta(days=1)).isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 422


def test_available_beds_filter_by_room_type(client, helpers):
    admin = helpers.make_user(role="admin")
    admin_headers = helpers.login_headers(admin, client)

    chain = helpers.make_property_chain(bed_count=1)
    # Default room_type in make_property_chain is double; create a single room on the same floor.
    single_room_resp = client.post(
        "/api/v1/rooms",
        json={
            "floor_id": str(chain["floor_id"]),
            "room_number": "S-901",
            "room_type": "single",
            "capacity": 1,
            "gender_policy": "mixed",
            "amenities": "WiFi, AC",
        },
        headers=admin_headers,
    )
    assert single_room_resp.status_code == 201
    single_room = single_room_resp.json()
    assert single_room["amenities"] == "WiFi, AC"

    single_bed_resp = client.post(
        "/api/v1/beds",
        json={
            "room_id": single_room["id"],
            "bed_number": "B1",
            "monthly_rent": "8500.00",
        },
        headers=admin_headers,
    )
    assert single_bed_resp.status_code == 201
    single_bed_id = single_bed_resp.json()["id"]

    res = client.get(
        "/api/v1/beds/available",
        params={
            "start_date": date.today().isoformat(),
            "building_id": str(chain["building_id"]),
            "room_type": "single",
        },
        headers=admin_headers,
    )
    assert res.status_code == 200
    returned_ids = {row["id"] for row in res.json()}
    assert single_bed_id in returned_ids
    assert str(chain["bed_ids"][0]) not in returned_ids


def test_available_beds_and_allocations_enforce_building_gender_policy(client, helpers):
    admin = helpers.make_user(role="admin")
    admin_headers = helpers.login_headers(admin, client)

    b_resp = client.post(
        "/api/v1/buildings",
        json={
            "code": f"FEM-{date.today().strftime('%m%d')}-1",
            "name": "Women Wing",
            "address": "Campus North Wing",
            "gender_policy": "female",
        },
        headers=admin_headers,
    )
    assert b_resp.status_code == 201
    building_id = b_resp.json()["id"]

    f_resp = client.post(
        "/api/v1/floors",
        json={"building_id": building_id, "floor_number": 1, "name": "First"},
        headers=admin_headers,
    )
    assert f_resp.status_code == 201
    floor_id = f_resp.json()["id"]

    # Reject creating a mixed or male room inside a female-only building.
    bad_room = client.post(
        "/api/v1/rooms",
        json={
            "floor_id": floor_id,
            "room_number": "101",
            "room_type": "double",
            "capacity": 2,
            "gender_policy": "mixed",
        },
        headers=admin_headers,
    )
    assert bad_room.status_code == 409
    assert bad_room.json()["detail"]["code"] == "BUILDING_GENDER_POLICY_MISMATCH"

    good_room = client.post(
        "/api/v1/rooms",
        json={
            "floor_id": floor_id,
            "room_number": "102",
            "room_type": "double",
            "capacity": 2,
            "gender_policy": "female",
            "amenities": "WiFi, Wardrobe",
        },
        headers=admin_headers,
    )
    assert good_room.status_code == 201

    bed_resp = client.post(
        "/api/v1/beds",
        json={
            "room_id": good_room.json()["id"],
            "bed_number": "B1",
            "monthly_rent": "6500.00",
        },
        headers=admin_headers,
    )
    assert bed_resp.status_code == 201
    bed_id = bed_resp.json()["id"]

    male_search = client.get(
        "/api/v1/beds/available",
        params={"building_id": building_id, "gender": "male"},
        headers=admin_headers,
    )
    assert male_search.status_code == 200
    assert bed_id not in {row["id"] for row in male_search.json()}

    female_search = client.get(
        "/api/v1/beds/available",
        params={"building_id": building_id, "gender": "female"},
        headers=admin_headers,
    )
    assert female_search.status_code == 200
    assert bed_id in {row["id"] for row in female_search.json()}

