import io
import uuid
from datetime import date, timedelta

import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.employee import Employee
from app.models.maintenance import MaintenanceRequest
from app.models.user import User


def _admin_headers(client: TestClient, helpers) -> dict:
    admin = helpers.make_user(role="admin")
    return helpers.login_headers(admin, client)

def test_room_qr_generation_and_permissions(client: TestClient, helpers):
    chain = helpers.make_property_chain(bed_count=1)
    manager = helpers.make_user(role="accommodation_manager")
    mgr_headers = helpers.login_headers(manager, client)
    resident = helpers.make_user(role="resident")
    res_headers = helpers.login_headers(resident, client)
    employee = helpers.make_user(role="employee")
    emp_headers = helpers.login_headers(employee, client)

    # Management can list all room QRs & hierarchy; resident and employee get 403
    for blocked_headers in (res_headers, emp_headers):
        assert client.get("/api/v1/room-qr", headers=blocked_headers).status_code == 403
        assert client.get("/api/v1/room-qr/hierarchy", headers=blocked_headers).status_code == 403
        assert client.get("/api/v1/room-qr/download-zip", headers=blocked_headers).status_code == 403

    qr_list = client.get("/api/v1/room-qr", headers=mgr_headers)
    assert qr_list.status_code == 200
    assert any(item["room_id"] == str(chain["room_id"]) for item in qr_list.json())

    tree = client.get("/api/v1/room-qr/hierarchy", headers=mgr_headers)
    assert tree.status_code == 200
    tree_data = tree.json()
    assert any(
        b["building_id"] == str(chain["building_id"])
        and any(
            f["floor_id"] == str(chain["floor_id"])
            and any(r["room_id"] == str(chain["room_id"]) for r in f["rooms"])
            for f in b["floors"]
        )
        for b in tree_data
    )

    zip_resp = client.get(
        f"/api/v1/room-qr/download-zip?floor_id={chain['floor_id']}",
        headers=mgr_headers,
    )
    assert zip_resp.status_code == 200
    assert zip_resp.headers["content-type"] == "application/zip"

    # Authenticated user can view QR details & SVG for a room
    detail = client.get(f"/api/v1/room-qr/{chain['room_id']}", headers=res_headers)
    assert detail.status_code == 200
    body = detail.json()
    assert f"/quick-maintenance/{chain['room_id']}" in body["target_url"]
    assert "<svg" in body["svg"]

    svg_resp = client.get(f"/api/v1/room-qr/{chain['room_id']}/svg", headers=res_headers)
    assert svg_resp.status_code == 200
    assert "image/svg+xml" in svg_resp.headers["content-type"]
    assert "<svg" in svg_resp.text

    assert client.get(f"/api/v1/room-qr/{uuid.uuid4()}", headers=res_headers).status_code == 404

    # Resident sees only their own allocated room in /my-room, and complaints show up for admin/manager
    emp = helpers.make_employee()
    helpers.link_employee_user(emp["id"], resident["id"])
    helpers.make_allocation(
        employee_id=emp["id"],
        bed_id=chain["bed_ids"][0],
        start_date=date.today() - timedelta(days=1),
        end_date=None,
        status="active",
        checked_in=True,
    )
    my_qr = client.get("/api/v1/room-qr/my-room", headers=res_headers)
    assert my_qr.status_code == 200
    assert [r["room_id"] for r in my_qr.json()] == [str(chain["room_id"])]

    created = client.post(
        "/api/v1/maintenance",
        headers=res_headers,
        json={"room_id": str(chain["room_id"]), "title": "Leaking tap", "description": "Bathroom tap drips", "priority": "high"},
    )
    assert created.status_code == 201
    created_id = created.json()["id"]
    try:
        mgr_list = client.get("/api/v1/maintenance", headers=mgr_headers)
        assert mgr_list.status_code == 200
        match = next(item for item in mgr_list.json() if item["id"] == created_id)
        with SessionLocal() as db:
            resident_user = db.get(User, resident["id"])
            assert resident_user is not None
            expected_name = resident_user.full_name
        assert match["reporter_name"] == expected_name
        assert match["reporter_email"] == resident["email"]
    finally:
        with SessionLocal() as db:
            req = db.get(MaintenanceRequest, uuid.UUID(created_id))
            if req is not None:
                db.delete(req)
                db.commit()


def test_excel_bulk_import_template_dry_run_and_commit(client: TestClient, helpers):
    admin_headers = _admin_headers(client, helpers)
    manager = helpers.make_user(role="accommodation_manager")
    mgr_headers = helpers.login_headers(manager, client)

    # Permissions
    assert client.get("/api/v1/import/residents/template", headers=mgr_headers).status_code == 403
    tpl = client.get("/api/v1/import/residents/template", headers=admin_headers)
    assert tpl.status_code == 200
    assert "spreadsheetml" in tpl.headers["content-type"]

    # Reject non-xlsx file
    bad_fmt = client.post(
        "/api/v1/import/residents",
        files={"file": ("residents.csv", b"a,b,c\n1,2,3\n", "text/csv")},
        headers=admin_headers,
    )
    assert bad_fmt.status_code == 422

    suffix = uuid.uuid4().hex[:8].upper()
    code1 = f"XLS-{suffix}1"
    code2 = f"XLS-{suffix}2"
    email1 = f"xls1_{suffix.lower()}@example.com"
    email2 = f"xls2_{suffix.lower()}@example.com"

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([
        "employee_code", "first_name", "last_name", "email", "phone_number",
        "department", "nationality", "gender", "contract_start_date",
        "contract_end_date", "create_resident_login", "password",
    ])
    ws.append([
        code1, "Kiran", "Das", email1, "+919000000001",
        "Engineering", "Indian", "male", date.today().isoformat(),
        "", "true", "BulkResident@123",
    ])
    ws.append([
        code2, "Neha", "Roy", email2, "",
        "Finance", "Indian", "female", date.today().isoformat(),
        "", "false", "",
    ])
    # Invalid row (weak password + bad gender)
    ws.append([
        f"XLS-{suffix}3", "Bad", "Row", f"bad_{suffix.lower()}@example.com", "",
        "HR", "Indian", "invalid_gender", date.today().isoformat(),
        "", "false", "",
    ])

    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    try:
        # Dry run validates without inserting
        dry = client.post(
            "/api/v1/import/residents?dry_run=true",
            files={"file": ("import.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=admin_headers,
        )
        assert dry.status_code == 200, dry.text
        assert dry.json()["imported_count"] == 2
        assert dry.json()["error_count"] == 1

        with SessionLocal() as db:
            assert db.scalar(select(Employee).where(Employee.employee_code == code1)) is None

        # Actual import commits valid rows and reports row error
        real = client.post(
            "/api/v1/import/residents",
            files={"file": ("import.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=admin_headers,
        )
        assert real.status_code == 200, real.text
        assert real.json()["imported_count"] == 2
        assert real.json()["error_count"] == 1

        # Resident created by Excel import can log in
        login = client.post("/api/v1/auth/login", json={"email": email1, "password": "BulkResident@123"})
        assert login.status_code == 200
        assert login.json()["user"]["role"] == "resident"
    finally:
        with SessionLocal() as db:
            for code in (code1, code2):
                emp = db.scalar(select(Employee).where(Employee.employee_code == code))
                if emp is not None:
                    db.delete(emp)
            db.commit()
            for em in (email1, email2):
                usr = db.scalar(select(User).where(User.email == em))
                if usr is not None:
                    db.delete(usr)
            db.commit()
