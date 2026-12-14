
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.main import app


DEFAULT_PASSWORD = "TestPassword@123"


def unique_suffix() -> str:
    return uuid.uuid4().hex[:12]


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def helpers():
    from types import SimpleNamespace

    from sqlalchemy import select
    from sqlalchemy.exc import SQLAlchemyError

    from app.core.security import hash_password
    from app.database.session import SessionLocal
    from app.models.finance import RentStatement
    from app.models.allocation import Allocation
    from app.models.bed import Bed
    from app.models.building import Building
    from app.models.employee import Employee
    from app.models.enums import EmploymentStatus, Gender, UserRole
    from app.models.floor import Floor
    from app.models.room import Room
    from app.models.user import User

    created = {
        "allocations": [],
        "beds": [],
        "rooms": [],
        "floors": [],
        "buildings": [],
        "employees": [],
        "users": [],
    }

    def make_property_chain(
        *,
        gender_policy: str = "mixed",
        room_status: str = "available",
        bed_count: int = 2,
        rent: str = "6000.00",
    ) -> dict:
        suffix = unique_suffix()

        with SessionLocal() as db:
            building = Building(
                code=f"TB{suffix}",
                name=f"Test Building {suffix}",
                address="1 Test Street",
                worksite_distance_km=5.0,
                is_active=True,
            )
            db.add(building)
            db.flush()

            floor = Floor(
                building_id=building.id,
                floor_number=1,
                name="Ground floor",
            )
            db.add(floor)
            db.flush()

            room = Room(
                floor_id=floor.id,
                room_number=f"R{suffix}",
                room_type="shared",
                capacity=max(bed_count, 4),
                gender_policy=gender_policy,
                status=room_status,
            )
            db.add(room)
            db.flush()

            beds = []

            for index in range(bed_count):
                bed = Bed(
                    room_id=room.id,
                    bed_number=f"B{index + 1}",
                    monthly_rent=Decimal(rent),
                    status="available",
                )
                db.add(bed)
                db.flush()
                beds.append(bed)

            db.commit()

            chain = {
                "building_id": building.id,
                "building_code": building.code,
                "floor_id": floor.id,
                "room_id": room.id,
                "bed_ids": [bed.id for bed in beds],
            }

        created["buildings"].append(chain["building_id"])
        created["floors"].append(chain["floor_id"])
        created["rooms"].append(chain["room_id"])
        created["beds"].extend(chain["bed_ids"])

        return chain

    def make_employee(
        *,
        gender: str = "male",
        department: str = "Engineering",
        email: str | None = None,
        shift_start: time | None = time(9, 0),
        contract_end: date | None = None,
    ) -> dict:
        suffix = unique_suffix()
        email = email or f"emp_{suffix}@example.com"

        with SessionLocal() as db:
            employee = Employee(
                employee_code=f"EMP-{suffix}",
                first_name="Test",
                last_name="Employee",
                email=email,
                department=department,
                nationality="Indian",
                gender=gender,
                contract_start_date=date.today() - timedelta(days=30),
                contract_end_date=contract_end,
                shift_start_time=shift_start,
                shift_end_time=None,
                employment_status="active",
            )
            db.add(employee)
            db.commit()

            record = {
                "id": employee.id,
                "employee_code": employee.employee_code,
                "email": employee.email,
                "department": employee.department,
            }

        created["employees"].append(record["id"])
        return record

    def make_allocation(
        *,
        employee_id,
        bed_id,
        start_date: date,
        end_date: date | None,
        status: str = "reserved",
        monthly_rent: str = "6000.00",
        checked_in: bool = False,
    ):
        with SessionLocal() as db:
            allocation = Allocation(
                employee_id=employee_id,
                bed_id=bed_id,
                start_date=start_date,
                end_date=end_date,
                actual_check_in=(
                    datetime.now(timezone.utc) if checked_in else None
                ),
                monthly_rent=Decimal(monthly_rent),
                status=status,
            )
            db.add(allocation)
            db.commit()

            created["allocations"].append(allocation.id)
            return allocation.id

    def make_user(
        *,
        role: str = "resident",
        email: str | None = None,
    ) -> dict:
        suffix = unique_suffix()
        email = email or f"usr_{suffix}@example.com"

        with SessionLocal() as db:
            if role == "admin":
                existing_admin = db.scalar(
                    select(User).where(User.role == UserRole.ADMIN)
                )
                if existing_admin is not None:
                    return {
                        "id": existing_admin.id,
                        "email": existing_admin.email,
                        "password": None,
                        "role": role,
                    }

            user = User(
                email=email,
                full_name=f"User {suffix}",
                password_hash=hash_password(DEFAULT_PASSWORD),
                role=role,
                is_active=True,
            )
            db.add(user)
            db.commit()

            record = {
                "id": user.id,
                "email": user.email,
                "password": DEFAULT_PASSWORD,
                "role": role,
            }

        created["users"].append(record["id"])
        return record

    def link_employee_user(employee_id, user_id) -> None:
        with SessionLocal() as db:
            employee = db.get(Employee, employee_id)
            employee.user_id = user_id
            db.commit()

    def login_headers(user_record: dict, client) -> dict:
        if user_record.get("password") is None:
            from app.core.security import create_access_token

            return {
                "Authorization": f"Bearer {create_access_token(user_record['id'])}"
            }

        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": user_record["email"],
                "password": user_record["password"],
            },
        )

        assert response.status_code == 200, response.text

        return {
            "Authorization": f"Bearer {response.json()['access_token']}"
        }

    yield SimpleNamespace(
        make_property_chain=make_property_chain,
        make_employee=make_employee,
        make_allocation=make_allocation,
        make_user=make_user,
        link_employee_user=link_employee_user,
        login_headers=login_headers,
        unique_suffix=unique_suffix,
    )

    # Teardown in reverse dependency order.
    with SessionLocal() as db:
        try:
            for statement in db.scalars(
                select(RentStatement).where(
                    RentStatement.allocation_id.in_(
                        created["allocations"]
                    )
                )
            ).all():
                db.delete(statement)

            for statement in db.scalars(
                select(RentStatement).where(
                    RentStatement.employee_id.in_(
                        created["employees"]
                    )
                )
            ).all():
                db.delete(statement)

            db.commit()

        except SQLAlchemyError:
            db.rollback()

        for allocation_id in created["allocations"]:
            try:
                allocation = db.get(Allocation, allocation_id)
                if allocation is not None:
                    db.delete(allocation)
                    db.commit()
            except SQLAlchemyError:
                db.rollback()

        for employee_id in created["employees"]:
            try:
                employee = db.get(Employee, employee_id)
                if employee is not None:
                    employee.user_id = None
                    db.delete(employee)
                    db.commit()
            except SQLAlchemyError:
                db.rollback()

        for user_id in created["users"]:
            try:
                user = db.get(User, user_id)
                if user is not None:
                    db.delete(user)
                    db.commit()
            except SQLAlchemyError:
                db.rollback()

        for building_id in created["buildings"]:
            try:
                building = db.get(Building, building_id)
                if building is not None:
                    db.delete(building)
                    db.commit()
            except SQLAlchemyError:
                db.rollback()
