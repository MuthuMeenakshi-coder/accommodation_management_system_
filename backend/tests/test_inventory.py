
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.core.security import create_access_token, hash_password
from app.database.session import SessionLocal
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.building import Building
from app.models.employee import Employee
from app.models.enums import (
    AllocationStatus,
    BedStatus,
    EmploymentStatus,
    Gender,
    InventoryCondition,
    RoomStatus,
    UserRole,
)
from app.models.floor import Floor
from app.models.inventory import InventoryHandover, InventoryItem
from app.models.room import Room
from app.models.user import User


TEST_PASSWORD = "TestPassword@123"
MONTHLY_RENT = Decimal("500.00")


def unique_email() -> str:
    return f"inventory_{uuid.uuid4().hex[:12]}@example.com"


def unique_asset_tag() -> str:
    return f"INV-{uuid.uuid4().hex[:12]}"


def login_headers(client: TestClient, email: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return {
        "Authorization": f"Bearer {response.json()['access_token']}"
    }


@pytest.fixture
def inventory_context(client: TestClient):
    admin_email = unique_email()
    manager_email = unique_email()
    resident_email = unique_email()
    created_admin = False

    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == UserRole.ADMIN))
        if admin is None:
            admin = User(
                email=admin_email,
                password_hash=hash_password(TEST_PASSWORD),
                full_name="Inventory Test Admin",
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            created_admin = True
        else:
            admin_email = admin.email

        manager = User(
            email=manager_email,
            password_hash=hash_password(TEST_PASSWORD),
            full_name="Inventory Test Manager",
            role=UserRole.ACCOMMODATION_MANAGER,
            is_active=True,
        )

        resident = User(
            email=resident_email,
            password_hash=hash_password(TEST_PASSWORD),
            full_name="Inventory Test Resident",
            role=UserRole.RESIDENT,
            is_active=True,
        )

        db.add_all([manager, resident])
        db.flush()

        employee_one = Employee(
            user_id=resident.id,
            employee_code=f"INV-{uuid.uuid4().hex[:10]}",
            first_name="Inventory",
            last_name="Resident",
            email=unique_email(),
            department="Engineering",
            nationality="Indian",
            gender=Gender.MALE,
            contract_start_date=date.today() - timedelta(days=365),
            employment_status=EmploymentStatus.ACTIVE,
        )

        employee_two = Employee(
            employee_code=f"INV-{uuid.uuid4().hex[:10]}",
            first_name="Other",
            last_name="Employee",
            email=unique_email(),
            department="Engineering",
            nationality="Indian",
            gender=Gender.MALE,
            contract_start_date=date.today() - timedelta(days=365),
            employment_status=EmploymentStatus.ACTIVE,
        )

        db.add_all([employee_one, employee_two])
        db.flush()

        building = Building(
            code=f"INV-{uuid.uuid4().hex[:8]}",
            name="Inventory Test Building",
            address="Inventory Test Address",
            is_active=True,
        )
        db.add(building)
        db.flush()

        floor = Floor(
            building_id=building.id,
            floor_number=0,
            name="Ground Floor",
        )
        db.add(floor)
        db.flush()

        room = Room(
            floor_id=floor.id,
            room_number=f"INV-{uuid.uuid4().hex[:6]}",
            room_type="Standard",
            capacity=3,
            gender_policy="mixed",
            status=RoomStatus.AVAILABLE,
        )
        db.add(room)
        db.flush()

        bed_one = Bed(
            room_id=room.id,
            bed_number="B1",
            monthly_rent=MONTHLY_RENT,
            status=BedStatus.AVAILABLE,
        )
        bed_two = Bed(
            room_id=room.id,
            bed_number="B2",
            monthly_rent=MONTHLY_RENT,
            status=BedStatus.AVAILABLE,
        )

        db.add_all([bed_one, bed_two])
        db.commit()

        context = {
            "admin_id": admin.id,
            "manager_id": manager.id,
            "resident_id": resident.id,
            "employee_one_id": employee_one.id,
            "employee_two_id": employee_two.id,
            "building_id": building.id,
            "floor_id": floor.id,
            "room_id": room.id,
            "bed_one_id": bed_one.id,
            "bed_two_id": bed_two.id,
            "admin_email": admin_email,
            "manager_email": manager_email,
            "resident_email": resident_email,
            "item_ids": [],
            "allocation_ids": [],
        }

    context["admin_headers"] = {
        "Authorization": f"Bearer {create_access_token(context['admin_id'])}"
    }
    context["manager_headers"] = login_headers(client, manager_email)
    context["resident_headers"] = login_headers(client, resident_email)

    yield context

    with SessionLocal() as db:
        if context["allocation_ids"]:
            db.execute(
                delete(InventoryHandover).where(
                    InventoryHandover.allocation_id.in_(
                        context["allocation_ids"]
                    )
                )
            )

            db.execute(
                delete(Allocation).where(
                    Allocation.id.in_(context["allocation_ids"])
                )
            )

        if context["item_ids"]:
            db.execute(
                delete(InventoryHandover).where(
                    InventoryHandover.inventory_item_id.in_(
                        context["item_ids"]
                    )
                )
            )

            db.execute(
                delete(InventoryItem).where(
                    InventoryItem.id.in_(context["item_ids"])
                )
            )

        employee_ids = [
            context["employee_one_id"],
            context["employee_two_id"],
        ]

        db.execute(
            delete(Allocation).where(
                Allocation.employee_id.in_(employee_ids)
            )
        )
        db.execute(
            delete(Employee).where(Employee.id.in_(employee_ids))
        )
        db.execute(
            delete(Bed).where(
                Bed.id.in_(
                    [
                        context["bed_one_id"],
                        context["bed_two_id"],
                    ]
                )
            )
        )
        db.execute(
            delete(Room).where(Room.id == context["room_id"])
        )
        db.execute(
            delete(Floor).where(Floor.id == context["floor_id"])
        )
        db.execute(
            delete(Building).where(
                Building.id == context["building_id"]
            )
        )
        user_ids_to_delete = [
            context["manager_id"],
            context["resident_id"],
        ]
        if created_admin:
            user_ids_to_delete.append(context["admin_id"])

        db.execute(
            delete(User).where(
                User.id.in_(user_ids_to_delete)
            )
        )
        db.commit()


def create_inventory_item(
    client: TestClient,
    context: dict,
    *,
    asset_tag: str | None = None,
    item_name: str = "Office Chair",
    category: str = "Furniture",
    quantity: int = 10,
    room_id=None,
    headers=None,
):
    response = client.post(
        "/api/v1/inventory",
        json={
            "asset_tag": asset_tag or unique_asset_tag(),
            "item_name": item_name,
            "category": category,
            "quantity": quantity,
            "room_id": str(room_id) if room_id else None,
        },
        headers=headers or context["admin_headers"],
    )

    if response.status_code == 201:
        context["item_ids"].append(response.json()["id"])

    return response


def create_allocation(
    client: TestClient,
    context: dict,
    *,
    employee_id=None,
    bed_id=None,
    check_in: bool = True,
):
    response = client.post(
        "/api/v1/allocations",
        json={
            "employee_id": str(
                employee_id or context["employee_one_id"]
            ),
            "bed_id": str(bed_id or context["bed_one_id"]),
            "start_date": date.today().isoformat(),
            "monthly_rent": "500.00",
        },
        headers=context["admin_headers"],
    )

    assert response.status_code == 201, response.text

    allocation_id = response.json()["id"]
    context["allocation_ids"].append(allocation_id)

    if check_in:
        check_in_response = client.post(
            f"/api/v1/allocations/{allocation_id}/check-in",
            json={},
            headers=context["admin_headers"],
        )
        assert check_in_response.status_code == 200, check_in_response.text

    return allocation_id


def create_handover(
    client: TestClient,
    context: dict,
    *,
    allocation_id: str,
    item_id: str,
    handover_type: str = "check_in",
    quantity: int = 1,
    headers=None,
):
    return client.post(
        "/api/v1/inventory/handovers",
        json={
            "allocation_id": allocation_id,
            "inventory_item_id": item_id,
            "handover_type": handover_type,
            "quantity": quantity,
            "condition": InventoryCondition.GOOD.value,
        },
        headers=headers or context["manager_headers"],
    )


# ---------------------------------------------------------------------
# Inventory item creation and authorization
# ---------------------------------------------------------------------

def test_admin_can_create_inventory_item(client, inventory_context):
    response = create_inventory_item(
        client,
        inventory_context,
        room_id=inventory_context["room_id"],
    )

    assert response.status_code == 201, response.text

    data = response.json()
    assert data["asset_tag"].startswith("INV-")
    assert data["item_name"] == "Office Chair"
    assert data["category"] == "Furniture"
    assert data["quantity"] == 10
    assert data["room_id"] == str(inventory_context["room_id"])


def test_manager_can_create_inventory_item(client, inventory_context):
    response = create_inventory_item(
        client,
        inventory_context,
        headers=inventory_context["manager_headers"],
    )

    assert response.status_code == 201, response.text


def test_resident_cannot_create_inventory_item(client, inventory_context):
    response = create_inventory_item(
        client,
        inventory_context,
        headers=inventory_context["resident_headers"],
    )

    assert response.status_code == 403


def test_create_inventory_item_without_authentication_returns_401(
    client,
    inventory_context,
):
    response = client.post(
        "/api/v1/inventory",
        json={
            "asset_tag": unique_asset_tag(),
            "item_name": "Office Chair",
            "category": "Furniture",
            "quantity": 5,
        },
    )

    assert response.status_code == 401


def test_create_inventory_item_rejects_duplicate_asset_tag(
    client,
    inventory_context,
):
    asset_tag = unique_asset_tag()

    first = create_inventory_item(
        client,
        inventory_context,
        asset_tag=asset_tag,
    )
    assert first.status_code == 201

    second = create_inventory_item(
        client,
        inventory_context,
        asset_tag=asset_tag,
    )

    assert second.status_code == 409


def test_create_inventory_item_rejects_case_insensitive_duplicate_asset_tag(
    client,
    inventory_context,
):
    asset_tag = unique_asset_tag()

    first = create_inventory_item(
        client,
        inventory_context,
        asset_tag=asset_tag,
    )
    assert first.status_code == 201

    second = create_inventory_item(
        client,
        inventory_context,
        asset_tag=asset_tag.lower(),
    )

    assert second.status_code == 409


def test_create_inventory_item_rejects_unknown_room(
    client,
    inventory_context,
):
    response = create_inventory_item(
        client,
        inventory_context,
        room_id=uuid.uuid4(),
    )

    assert response.status_code == 404


def test_create_inventory_item_rejects_inactive_building(
    client,
    inventory_context,
):
    with SessionLocal() as db:
        building = db.get(
            Building,
            inventory_context["building_id"],
        )
        building.is_active = False
        db.commit()

    response = create_inventory_item(
        client,
        inventory_context,
        room_id=inventory_context["room_id"],
    )

    assert response.status_code == 409


def test_create_inventory_item_rejects_maintenance_room(
    client,
    inventory_context,
):
    with SessionLocal() as db:
        room = db.get(Room, inventory_context["room_id"])
        room.status = RoomStatus.UNDER_MAINTENANCE
        db.commit()

    response = create_inventory_item(
        client,
        inventory_context,
        room_id=inventory_context["room_id"],
    )

    assert response.status_code == 409


def test_create_inventory_item_rejects_invalid_quantity(
    client,
    inventory_context,
):
    response = client.post(
        "/api/v1/inventory",
        json={
            "asset_tag": unique_asset_tag(),
            "item_name": "Office Chair",
            "category": "Furniture",
            "quantity": 0,
        },
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------
# Inventory item listing and retrieval
# ---------------------------------------------------------------------

def test_list_inventory_items(client, inventory_context):
    created = create_inventory_item(
        client,
        inventory_context,
    )
    assert created.status_code == 201

    response = client.get(
        "/api/v1/inventory",
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 200
    assert any(
        item["id"] == created.json()["id"]
        for item in response.json()
    )


def test_list_inventory_items_supports_search(client, inventory_context):
    created = create_inventory_item(
        client,
        inventory_context,
        item_name="Ergonomic Office Chair",
    )
    assert created.status_code == 201

    response = client.get(
        "/api/v1/inventory",
        params={"search": "Ergonomic"},
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 200
    assert any(
        item["id"] == created.json()["id"]
        for item in response.json()
    )


def test_list_inventory_items_supports_category_filter(
    client,
    inventory_context,
):
    created = create_inventory_item(
        client,
        inventory_context,
        category="Electronics",
    )
    assert created.status_code == 201

    response = client.get(
        "/api/v1/inventory",
        params={"category": "electronics"},
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 200
    assert all(
        item["category"].lower() == "electronics"
        for item in response.json()
    )
    assert any(
        item["id"] == created.json()["id"]
        for item in response.json()
    )


def test_get_inventory_item_success(client, inventory_context):
    created = create_inventory_item(
        client,
        inventory_context,
    )
    item_id = created.json()["id"]

    response = client.get(
        f"/api/v1/inventory/{item_id}",
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 200
    assert response.json()["id"] == item_id


def test_get_unknown_inventory_item_returns_404(
    client,
    inventory_context,
):
    response = client.get(
        f"/api/v1/inventory/{uuid.uuid4()}",
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 404


# ---------------------------------------------------------------------
# Inventory item updates
# ---------------------------------------------------------------------

def test_update_inventory_item_success(client, inventory_context):
    created = create_inventory_item(
        client,
        inventory_context,
    )
    item_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/inventory/{item_id}",
        json={
            "item_name": "Updated Office Chair",
            "category": "Furniture",
            "quantity": 15,
            "notes": "Updated inventory record",
        },
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 200, response.text
    assert response.json()["item_name"] == "Updated Office Chair"
    assert response.json()["quantity"] == 15
    assert response.json()["notes"] == "Updated inventory record"


def test_update_inventory_item_rejects_empty_payload(
    client,
    inventory_context,
):
    created = create_inventory_item(
        client,
        inventory_context,
    )
    item_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/inventory/{item_id}",
        json={},
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 422


def test_update_inventory_item_rejects_null_required_field(
    client,
    inventory_context,
):
    created = create_inventory_item(
        client,
        inventory_context,
    )
    item_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/inventory/{item_id}",
        json={"item_name": None},
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 422


def test_update_inventory_quantity_cannot_be_lower_than_outstanding(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=5,
    )
    item_id = created.json()["id"]

    issue_response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=item_id,
        quantity=3,
    )
    assert issue_response.status_code == 201, issue_response.text

    response = client.patch(
        f"/api/v1/inventory/{item_id}",
        json={"quantity": 2},
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 409


def test_resident_cannot_update_inventory_item(
    client,
    inventory_context,
):
    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = client.patch(
        f"/api/v1/inventory/{created.json()['id']}",
        json={"item_name": "Unauthorized Update"},
        headers=inventory_context["resident_headers"],
    )

    assert response.status_code == 403


# ---------------------------------------------------------------------
# Inventory item deletion
# ---------------------------------------------------------------------

def test_admin_can_delete_inventory_item(client, inventory_context):
    created = create_inventory_item(
        client,
        inventory_context,
    )
    item_id = created.json()["id"]

    response = client.delete(
        f"/api/v1/inventory/{item_id}",
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 204

    with SessionLocal() as db:
        assert db.get(InventoryItem, uuid.UUID(item_id)) is None

    inventory_context["item_ids"].remove(item_id)


def test_manager_cannot_delete_inventory_item(
    client,
    inventory_context,
):
    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = client.delete(
        f"/api/v1/inventory/{created.json()['id']}",
        headers=inventory_context["manager_headers"],
    )

    assert response.status_code == 403


def test_inventory_item_with_handover_history_cannot_be_deleted(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
    )
    item_id = created.json()["id"]

    handover = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=item_id,
        quantity=1,
    )
    assert handover.status_code == 201, handover.text

    response = client.delete(
        f"/api/v1/inventory/{item_id}",
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 409


# ---------------------------------------------------------------------
# Inventory handover creation and validation
# ---------------------------------------------------------------------

def test_manager_can_issue_inventory_to_active_allocation(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=5,
    )

    response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=created.json()["id"],
        quantity=2,
    )

    assert response.status_code == 201, response.text
    assert response.json()["handover_type"] == "check_in"
    assert response.json()["quantity"] == 2


def test_admin_can_issue_inventory_to_active_allocation(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=5,
    )

    response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=created.json()["id"],
        quantity=1,
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 201, response.text


def test_resident_cannot_create_inventory_handover(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=created.json()["id"],
        headers=inventory_context["resident_headers"],
    )

    assert response.status_code == 403


def test_handover_rejects_unknown_allocation(
    client,
    inventory_context,
):
    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = create_handover(
        client,
        inventory_context,
        allocation_id=str(uuid.uuid4()),
        item_id=created.json()["id"],
    )

    assert response.status_code == 404


def test_handover_rejects_unknown_inventory_item(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=str(uuid.uuid4()),
    )

    assert response.status_code == 404


def test_handover_rejects_reserved_allocation(
    client,
    inventory_context,
):
    allocation_id = create_allocation(
        client,
        inventory_context,
        check_in=False,
    )

    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=created.json()["id"],
    )

    assert response.status_code == 409


def test_handover_rejects_insufficient_stock(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=2,
    )

    response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=created.json()["id"],
        quantity=3,
    )

    assert response.status_code == 409


def test_handover_rejects_return_without_prior_issue(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=created.json()["id"],
        handover_type="check_out",
        quantity=1,
    )

    assert response.status_code == 409


def test_handover_rejects_return_exceeding_allocation_quantity(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=5,
    )
    item_id = created.json()["id"]

    issue = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=item_id,
        quantity=2,
    )
    assert issue.status_code == 201, issue.text

    returned = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=item_id,
        handover_type="check_out",
        quantity=3,
    )

    assert returned.status_code == 409


def test_return_quantity_is_scoped_to_its_allocation(
    client,
    inventory_context,
):
    first_allocation = create_allocation(
        client,
        inventory_context,
        employee_id=inventory_context["employee_one_id"],
        bed_id=inventory_context["bed_one_id"],
    )

    second_allocation = create_allocation(
        client,
        inventory_context,
        employee_id=inventory_context["employee_two_id"],
        bed_id=inventory_context["bed_two_id"],
    )

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=5,
    )
    item_id = created.json()["id"]

    issue = create_handover(
        client,
        inventory_context,
        allocation_id=first_allocation,
        item_id=item_id,
        quantity=2,
    )
    assert issue.status_code == 201, issue.text

    invalid_return = create_handover(
        client,
        inventory_context,
        allocation_id=second_allocation,
        item_id=item_id,
        handover_type="check_out",
        quantity=1,
    )

    assert invalid_return.status_code == 409


def test_handover_rejects_invalid_handover_type(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = client.post(
        "/api/v1/inventory/handovers",
        json={
            "allocation_id": allocation_id,
            "inventory_item_id": created.json()["id"],
            "handover_type": "invalid",
            "quantity": 1,
            "condition": InventoryCondition.GOOD.value,
        },
        headers=inventory_context["manager_headers"],
    )

    assert response.status_code == 422


def test_handover_rejects_zero_quantity(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
    )

    response = client.post(
        "/api/v1/inventory/handovers",
        json={
            "allocation_id": allocation_id,
            "inventory_item_id": created.json()["id"],
            "handover_type": "check_in",
            "quantity": 0,
            "condition": InventoryCondition.GOOD.value,
        },
        headers=inventory_context["manager_headers"],
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------
# Inventory handover listing and resident access
# ---------------------------------------------------------------------

def test_management_can_list_inventory_handovers(
    client,
    inventory_context,
):
    allocation_id = create_allocation(client, inventory_context)

    created = create_inventory_item(
        client,
        inventory_context,
    )

    handover = create_handover(
        client,
        inventory_context,
        allocation_id=allocation_id,
        item_id=created.json()["id"],
    )
    assert handover.status_code == 201

    response = client.get(
        "/api/v1/inventory/handovers",
        headers=inventory_context["admin_headers"],
    )

    assert response.status_code == 200
    assert any(
        item["id"] == handover.json()["id"]
        for item in response.json()
    )


def test_resident_can_only_list_own_inventory_handovers(
    client,
    inventory_context,
):
    own_allocation = create_allocation(
        client,
        inventory_context,
        employee_id=inventory_context["employee_one_id"],
        bed_id=inventory_context["bed_one_id"],
    )

    other_allocation = create_allocation(
        client,
        inventory_context,
        employee_id=inventory_context["employee_two_id"],
        bed_id=inventory_context["bed_two_id"],
    )

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=5,
    )
    item_id = created.json()["id"]

    own_handover = create_handover(
        client,
        inventory_context,
        allocation_id=own_allocation,
        item_id=item_id,
    )

    other_handover = create_handover(
        client,
        inventory_context,
        allocation_id=other_allocation,
        item_id=item_id,
    )

    assert own_handover.status_code == 201
    assert other_handover.status_code == 201

    response = client.get(
        "/api/v1/inventory/handovers",
        headers=inventory_context["resident_headers"],
    )

    assert response.status_code == 200

    returned_ids = {
        item["id"] for item in response.json()
    }

    assert own_handover.json()["id"] in returned_ids
    assert other_handover.json()["id"] not in returned_ids


def test_resident_cannot_create_handover_without_authentication(
    client,
    inventory_context,
):
    response = client.get("/api/v1/inventory/handovers")
    assert response.status_code == 401


def test_concurrent_inventory_issues_cannot_oversell_stock(
    client,
    inventory_context,
):
    allocation_one = create_allocation(
        client,
        inventory_context,
        employee_id=inventory_context["employee_one_id"],
        bed_id=inventory_context["bed_one_id"],
    )

    allocation_two = create_allocation(
        client,
        inventory_context,
        employee_id=inventory_context["employee_two_id"],
        bed_id=inventory_context["bed_two_id"],
    )

    created = create_inventory_item(
        client,
        inventory_context,
        quantity=1,
    )

    item_id = created.json()["id"]

    barrier = Barrier(2)

    def issue_inventory(allocation_id: str):
        barrier.wait(timeout=10)

        return client.post(
            "/api/v1/inventory/handovers",
            json={
                "allocation_id": allocation_id,
                "inventory_item_id": item_id,
                "handover_type": "check_in",
                "quantity": 1,
                "condition": InventoryCondition.GOOD.value,
            },
            headers=inventory_context["manager_headers"],
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_one = executor.submit(
            issue_inventory,
            allocation_one,
        )
        future_two = executor.submit(
            issue_inventory,
            allocation_two,
        )

        response_one = future_one.result(timeout=30)
        response_two = future_two.result(timeout=30)

    status_codes = sorted(
        [response_one.status_code, response_two.status_code]
    )

    assert status_codes == [201, 409], (
        response_one.text,
        response_two.text,
    )

    handovers = client.get(
        "/api/v1/inventory/handovers",
        headers=inventory_context["admin_headers"],
    )

    assert handovers.status_code == 200

    matching_handovers = [
        handover
        for handover in handovers.json()
        if handover["inventory_item_id"] == item_id
    ]

    assert len(matching_handovers) == 1
    assert matching_handovers[0]["handover_type"] == "check_in"
    assert matching_handovers[0]["quantity"] == 1
