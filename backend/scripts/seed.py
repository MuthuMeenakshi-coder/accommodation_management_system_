
"""
Idempotent demo seed for the Accommodation Management System.

Reads credentials from environment variables (SEED_ADMIN_EMAIL, SEED_ADMIN_PASSWORD,
SEED_MANAGER_PASSWORD, SEED_RESIDENT_PASSWORD, SEED_EMAIL_DOMAIN) without
hardcoding passwords in source code.
Run inside the backend container: python scripts/seed.py
"""

import calendar
import os
import secrets
import string
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select

from app.api.v1.finance import calculate_rent
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.allocation import Allocation
from app.models.bed import Bed
from app.models.building import Building
from app.models.employee import Employee
from app.models.enums import AllocationStatus, StatementStatus, UserRole
from app.models.finance import RentStatement
from app.models.floor import Floor
from app.models.hiring_plan import HiringPlan
from app.models.inventory import InventoryItem
from app.models.room import Room
from app.models.user import User


# ── Accounts ────────────────────────────────────────────────────────────────

SEED_EMAIL_DOMAIN = (
    os.getenv("SEED_USER_DOMAIN") or os.getenv("SEED_EMAIL_DOMAIN") or "accommo.io"
).strip().lower()

ADMIN_SPEC = {
    "email": os.getenv("SEED_ADMIN_EMAIL", "").strip().lower(),
    "full_name": os.getenv("SEED_ADMIN_NAME", "System Admin").strip(),
    "password": os.getenv("SEED_ADMIN_PASSWORD", ""),
}

MANAGER_SPECS = [
    {"email": f"manager1@{SEED_EMAIL_DOMAIN}", "full_name": "Arjun Nair"},
    {"email": f"manager2@{SEED_EMAIL_DOMAIN}", "full_name": "Deepa Krishnan"},
    {"email": f"manager3@{SEED_EMAIL_DOMAIN}", "full_name": "Rohan Kulkarni"},
]

EMPLOYEE_USER_SPECS = [
    {
        "email": f"employee1@{SEED_EMAIL_DOMAIN}",
        "full_name": "Meera Iyer",
        "employee_code": "EMP-0009",
        "first_name": "Meera",
        "last_name": "Iyer",
        "gender": "female",
        "department": "Engineering",
        "nationality": "Indian",
        "allocation": None,
    },
]

RESIDENT_SPECS = [
    {
        "email": f"resident1@{SEED_EMAIL_DOMAIN}",
        "full_name": "Rahul Sharma",
        "employee_code": "EMP-0001",
        "first_name": "Rahul",
        "last_name": "Sharma",
        "gender": "male",
        "department": "Engineering",
        "nationality": "Indian",
        "allocation": "active",
    },
    {
        "email": f"resident2@{SEED_EMAIL_DOMAIN}",
        "full_name": "Priya Verma",
        "employee_code": "EMP-0002",
        "first_name": "Priya",
        "last_name": "Verma",
        "gender": "female",
        "department": "Engineering",
        "nationality": "Indian",
        "allocation": "active",
    },
    {
        "email": f"resident3@{SEED_EMAIL_DOMAIN}",
        "full_name": "Sneha Nair",
        "employee_code": "EMP-0003",
        "first_name": "Sneha",
        "last_name": "Nair",
        "gender": "female",
        "department": "Finance",
        "nationality": "Indian",
        "allocation": "active",
    },
    {
        "email": f"resident4@{SEED_EMAIL_DOMAIN}",
        "full_name": "Karthik Suresh",
        "employee_code": "EMP-0004",
        "first_name": "Karthik",
        "last_name": "Suresh",
        "gender": "male",
        "department": "Operations",
        "nationality": "Indian",
        "allocation": "reserved",
    },
    {
        "email": f"resident5@{SEED_EMAIL_DOMAIN}",
        "full_name": "Anjali Menon",
        "employee_code": "EMP-0005",
        "first_name": "Anjali",
        "last_name": "Menon",
        "gender": "female",
        "department": "HR",
        "nationality": "Indian",
        "allocation": "active",
    },
    {
        "email": f"resident6@{SEED_EMAIL_DOMAIN}",
        "full_name": "Vijay Kumar",
        "employee_code": "EMP-0006",
        "first_name": "Vijay",
        "last_name": "Kumar",
        "gender": "male",
        "department": "Engineering",
        "nationality": "Indian",
        "allocation": "active",
    },
    {
        "email": f"resident7@{SEED_EMAIL_DOMAIN}",
        "full_name": "Lakshmi Patel",
        "employee_code": "EMP-0007",
        "first_name": "Lakshmi",
        "last_name": "Patel",
        "gender": "female",
        "department": "Finance",
        "nationality": "Indian",
        "allocation": None,
    },
    {
        "email": f"resident8@{SEED_EMAIL_DOMAIN}",
        "full_name": "Suresh Babu",
        "employee_code": "EMP-0008",
        "first_name": "Suresh",
        "last_name": "Babu",
        "gender": "male",
        "department": "Operations",
        "nationality": "Indian",
        "allocation": None,
    },
]


# ── Helpers ──────────────────────────────────────────────────────────────────

def _generate_strong_password(length: int = 16) -> str:
    required = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%^&*"),
    ]
    pool = string.ascii_letters + string.digits + "!@#$%^&*"
    rest = [secrets.choice(pool) for _ in range(max(length - len(required), 8))]
    chars = required + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _resolve_password(role: UserRole, spec: dict) -> str:
    if spec.get("password"):
        return spec["password"]
    if role == UserRole.ACCOMMODATION_MANAGER:
        env_pw = os.getenv("SEED_MANAGER_PASSWORD", "").strip()
    elif role == UserRole.ADMIN:
        env_pw = os.getenv("SEED_ADMIN_PASSWORD", "").strip()
    else:
        env_pw = os.getenv("SEED_RESIDENT_PASSWORD", "").strip()
    return env_pw or _generate_strong_password()


def ensure_single_admin(db, spec: dict) -> User | None:
    existing_admin = db.scalar(
        select(User).where(User.role == UserRole.ADMIN)
    )
    if existing_admin is not None:
        return existing_admin
    if not spec.get("email") or not spec.get("password"):
        print(
            "Warning: No Admin account exists and SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD "
            "are not set. Provision Admin with scripts/create_admin.py or set those env vars."
        )
        return None
    return ensure_user(db, spec, UserRole.ADMIN)


def ensure_user(db, spec: dict, role: UserRole) -> User:
    user = db.scalar(
        select(User).where(func.lower(User.email) == spec["email"].lower())
    )
    if user is None:
        user = User(
            email=spec["email"].lower(),
            full_name=spec["full_name"],
            password_hash=hash_password(_resolve_password(role, spec)),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        user.full_name = spec["full_name"]
        user.role = role
        user.is_active = True
        db.flush()
    return user


# ── Building / property ───────────────────────────────────────────────────────

def seed_property(db) -> list[Bed]:
    """Ensure only BLOCK A exists as a 5-floor building with floor-wise single, double, and mixed rooms and beds."""

    def ensure_building(code, name, address, distance):
        b = db.scalar(select(Building).where(Building.code == code))
        if b is None:
            b = Building(code=code, name=name, address=address,
                         worksite_distance_km=distance, is_active=True)
            db.add(b); db.flush()
        return b

    def ensure_floor(building_id, number, name):
        f = db.scalar(select(Floor).where(Floor.building_id == building_id,
                                           Floor.floor_number == number))
        if f is None:
            f = Floor(building_id=building_id, floor_number=number, name=name)
            db.add(f); db.flush()
        return f

    default_amenities = {
        "single": "WiFi, AC, Study Desk, Attached Bath",
        "double": "WiFi, AC, Wardrobe, Balcony",
        "shared": "WiFi, Fan, Lockers, Shared Bath",
    }

    def ensure_room(floor_id, number, room_type, capacity, gender_policy):
        amenities = default_amenities.get(room_type.lower(), "WiFi, Wardrobe")
        r = db.scalar(select(Room).where(Room.floor_id == floor_id,
                                          Room.room_number == number))
        if r is None:
            r = Room(floor_id=floor_id, room_number=number, room_type=room_type,
                     capacity=capacity, gender_policy=gender_policy,
                     amenities=amenities, status="available")
            db.add(r); db.flush()
        elif not r.amenities:
            r.amenities = amenities
            db.flush()
        return r

    def ensure_room_beds(room: Room, rent: str = "6000.00") -> list[Bed]:
        existing = list(
            db.scalars(select(Bed).where(Bed.room_id == room.id).order_by(Bed.bed_number)).all()
        )
        for bed_idx in range(1, room.capacity + 1):
            if len(existing) >= room.capacity:
                break
            bed_num = f"B{bed_idx}"
            if not any(b.bed_number == bed_num for b in existing):
                b = Bed(room_id=room.id, bed_number=bed_num,
                        monthly_rent=Decimal(rent), status="available")
                db.add(b); db.flush()
                existing.append(b)
        return existing

    def ensure_inventory(tag, name, room_id):
        item = db.scalar(select(InventoryItem).where(InventoryItem.asset_tag == tag))
        if item is None:
            db.add(InventoryItem(asset_tag=tag, item_name=name, category="Access",
                                 quantity=2, room_id=room_id))
            db.flush()

    def ensure_specs(building_tag: str, floor: Floor, start_num: int, specs: list[tuple[str, int, str, str]]) -> list[Bed]:
        created: list[Bed] = []
        for offset, (room_type, capacity, gender_policy, rent) in enumerate(specs):
            room_number = str(start_num + offset)
            room = ensure_room(floor.id, room_number, room_type, capacity, gender_policy)
            created.extend(ensure_room_beds(room, rent))
            ensure_inventory(f"{building_tag}-{room_number}-KEYS", "Room keys", room.id)
        return created

    floor_names = [
        (0, "Ground floor"),
        (1, "First floor"),
        (2, "Second floor"),
        (3, "Third floor"),
        (4, "Fourth floor"),
    ]

    # Single active building: BLOCK A — Alpha Residence (5 floors)
    block_a = ensure_building("BLOCK A", "Alpha Residence", "12 Accommodation Avenue, Coimbatore", 4.5)
    floors = {num: ensure_floor(block_a.id, num, name) for num, name in floor_names}

    # Floor 0 (101..108): preserve 101 (4 mixed beds) & 102 (4 mixed beds) + single/double M/F/Mixed
    r101 = ensure_room(floors[0].id, "101", "shared", 4, "mixed")
    mixed_beds = ensure_room_beds(r101, "6000.00")
    ensure_inventory("BLOCK-A-101-KEYS", "Room keys", r101.id)

    r102 = ensure_room(floors[0].id, "102", "shared", 4, "mixed")
    additional_beds = ensure_room_beds(r102, "6000.00")
    ensure_inventory("BLOCK-A-102-KEYS", "Room keys", r102.id)

    # Floor 1 (201..208): preserve 201 (4 male beds) & 202 (4 female beds) + single/double M/F/Mixed
    r201 = ensure_room(floors[1].id, "201", "shared", 4, "male")
    male_beds = ensure_room_beds(r201, "6000.00")
    ensure_inventory("BLOCK-A-201-KEYS", "Room keys", r201.id)

    r202 = ensure_room(floors[1].id, "202", "shared", 4, "female")
    female_beds = ensure_room_beds(r202, "6000.00")
    ensure_inventory("BLOCK-A-202-KEYS", "Room keys", r202.id)

    full_specs = [
        ("single", 1, "male", "8500.00"),
        ("single", 1, "female", "8500.00"),
        ("single", 1, "mixed", "8500.00"),
        ("double", 2, "male", "7000.00"),
        ("double", 2, "female", "7000.00"),
        ("double", 2, "mixed", "6500.00"),
    ]

    additional_beds.extend(ensure_specs("BLOCK-A", floors[0], 103, full_specs))
    additional_beds.extend(ensure_specs("BLOCK-A", floors[1], 203, full_specs))

    # Floor 2 (301..307): 301 & 302 double male + single M/F/Mixed + double female/mixed
    r301 = ensure_room(floors[2].id, "301", "double", 2, "male")
    additional_beds.extend(ensure_room_beds(r301, "7000.00"))
    ensure_inventory("BLOCK-A-301-KEYS", "Room keys", r301.id)

    r302 = ensure_room(floors[2].id, "302", "double", 2, "male")
    additional_beds.extend(ensure_room_beds(r302, "7000.00"))
    ensure_inventory("BLOCK-A-302-KEYS", "Room keys", r302.id)

    additional_beds.extend(ensure_specs("BLOCK-A", floors[2], 303, [
        ("single", 1, "male", "8500.00"),
        ("single", 1, "female", "8500.00"),
        ("single", 1, "mixed", "8500.00"),
        ("double", 2, "female", "7000.00"),
        ("double", 2, "mixed", "6500.00"),
    ]))

    # Floors 3 & 4 (401..406, 501..506)
    additional_beds.extend(ensure_specs("BLOCK-A", floors[3], 401, full_specs))
    additional_beds.extend(ensure_specs("BLOCK-A", floors[4], 501, full_specs))

    # Preserve indices: mixed (0..3), male (4..7), female (8..11), then remaining floor beds
    return mixed_beds + male_beds + female_beds + additional_beds


# ── Employees + allocations ───────────────────────────────────────────────────

def seed_employees_and_allocations(
    db,
    resident_users: list[User],
    employee_users: list[User],
    all_beds: list[Bed],
) -> None:
    # Beds assignment plan
    # mixed room (all_beds[0..3]): EMP-0001 (m), EMP-0002 (f OK mixed), EMP-0005 (f), EMP-0006 (m)
    # male room  (all_beds[4..7]): EMP-0004 (reserved)
    # female room(all_beds[8..11]):EMP-0003 (f)
    # EMP-0007, EMP-0008, EMP-0009 — no allocation yet

    allocation_plan = {
        "EMP-0001": (all_beds[0], "active"),
        "EMP-0002": (all_beds[1], "active"),
        "EMP-0003": (all_beds[8], "active"),
        "EMP-0004": (all_beds[4], "reserved"),
        "EMP-0005": (all_beds[2], "active"),
        "EMP-0006": (all_beds[3], "active"),
    }

    combined = list(zip(RESIDENT_SPECS, resident_users)) + list(
        zip(EMPLOYEE_USER_SPECS, employee_users)
    )

    for spec, user in combined:
        # Ensure employee
        employee = db.scalar(
            select(Employee).where(Employee.employee_code == spec["employee_code"])
        )
        if employee is None:
            employee = Employee(
                user_id=user.id,
                employee_code=spec["employee_code"],
                first_name=spec["first_name"],
                last_name=spec["last_name"],
                email=spec["email"].lower(),
                department=spec["department"],
                nationality=spec["nationality"],
                gender=spec["gender"],
                contract_start_date=date.today() - timedelta(days=90),
                contract_end_date=date.today() + timedelta(days=365),
                employment_status="active",
            )
            db.add(employee)
            db.flush()
        else:
            employee.user_id = user.id
            employee.first_name = spec["first_name"]
            employee.last_name = spec["last_name"]
            employee.email = spec["email"].lower()
            employee.department = spec["department"]
            employee.gender = spec["gender"]
            employee.employment_status = "active"
            db.flush()

        # Allocate if planned and not already allocated
        if spec["employee_code"] not in allocation_plan:
            continue

        bed, alloc_status = allocation_plan[spec["employee_code"]]

        existing = db.scalar(
            select(Allocation).where(
                Allocation.employee_id == employee.id,
                Allocation.status != "cancelled",
            )
        )
        if existing is not None:
            continue

        bed_taken = db.scalar(
            select(Allocation).where(
                Allocation.bed_id == bed.id,
                Allocation.status.in_(["reserved", "active"]),
            )
        )
        if bed_taken is not None:
            continue

        allocation = Allocation(
            employee_id=employee.id,
            bed_id=bed.id,
            start_date=date.today() - timedelta(days=5),
            end_date=None,
            actual_check_in=(
                datetime.now(timezone.utc) if alloc_status == "active" else None
            ),
            monthly_rent=bed.monthly_rent,
            status=alloc_status,
        )
        db.add(allocation)
        db.flush()

        if alloc_status == "active":
            bed.status = "occupied"
            if bed.room.status == "available":
                bed.room.status = "occupied"
        else:
            bed.status = "reserved"


# ── Hiring plans ──────────────────────────────────────────────────────────────

def seed_hiring_plans(db) -> None:
    plans = [
        ("Engineering", 5, date.today() + timedelta(days=30), "Main campus"),
        ("Operations",  3, date.today() + timedelta(days=45), "Main campus"),
        ("Finance",     2, date.today() + timedelta(days=60), "Branch office"),
    ]
    for dept, headcount, start, worksite in plans:
        exists = db.scalar(
            select(HiringPlan).where(
                HiringPlan.department == dept,
                HiringPlan.expected_start_date == start,
            )
        )
        if exists is None:
            db.add(HiringPlan(
                department=dept,
                planned_headcount=headcount,
                expected_start_date=start,
                worksite=worksite,
                notes="Seeded demo plan",
            ))


# ── Finance / rent statements ─────────────────────────────────────────────────

def seed_rent_statements(db, actor_id) -> None:
    """Ensure current-month prorated rent statements exist for checked-in allocations."""
    today = date.today()
    last_day = calendar.monthrange(today.year, today.month)[1]
    period_start = date(today.year, today.month, 1)
    period_end = date(today.year, today.month, last_day)

    allocations = list(
        db.scalars(
            select(Allocation)
            .where(
                Allocation.status.in_([
                    AllocationStatus.ACTIVE,
                    AllocationStatus.CHECKED_OUT,
                    AllocationStatus.TRANSFERRED,
                ]),
                Allocation.actual_check_in.is_not(None),
            )
            .order_by(Allocation.created_at.asc())
        ).all()
    )

    now = datetime.now(timezone.utc)
    for idx, alloc in enumerate(allocations):
        if period_end < alloc.start_date:
            continue
        if alloc.end_date is not None and period_start > alloc.end_date:
            continue

        existing = db.scalar(
            select(RentStatement).where(
                RentStatement.allocation_id == alloc.id,
                RentStatement.billing_period_start == period_start,
                RentStatement.billing_period_end == period_end,
            )
        )
        if existing is not None:
            continue

        total_days, charged_days, amount_due = calculate_rent(
            alloc, period_start, period_end, alloc.monthly_rent
        )

        if alloc.status == AllocationStatus.CHECKED_OUT:
            stmt_status = StatementStatus.PAID
            gen_at = now
            paid_at = now
        elif idx % 2 == 0:
            stmt_status = StatementStatus.GENERATED
            gen_at = now
            paid_at = None
        else:
            stmt_status = StatementStatus.DRAFT
            gen_at = None
            paid_at = None

        db.add(
            RentStatement(
                allocation_id=alloc.id,
                employee_id=alloc.employee_id,
                billing_period_start=period_start,
                billing_period_end=period_end,
                monthly_rent=alloc.monthly_rent,
                total_days=total_days,
                charged_days=charged_days,
                amount_due=amount_due,
                status=stmt_status,
                generated_at=gen_at,
                paid_at=paid_at,
                created_by=actor_id,
            )
        )


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    if "--force" not in sys.argv and os.getenv("RUN_SEED", "true").strip().lower() not in ("1", "true", "yes"):
        print("RUN_SEED is disabled; skipping demo data seeding.")
        return

    print("\n=== Accommodation Management: Seeding demo data ===\n")

    with SessionLocal() as db:
        # Single Admin
        admin = ensure_single_admin(db, ADMIN_SPEC)

        # Managers
        managers = [ensure_user(db, spec, UserRole.ACCOMMODATION_MANAGER)
                    for spec in MANAGER_SPECS]

        # Seeded staff/residents (unified as Resident role)
        employee_users = [ensure_user(db, spec, UserRole.RESIDENT)
                          for spec in EMPLOYEE_USER_SPECS]

        # Residents
        residents = [ensure_user(db, spec, UserRole.RESIDENT)
                     for spec in RESIDENT_SPECS]

        # Property
        all_beds = seed_property(db)

        # Employees + allocations
        seed_employees_and_allocations(db, residents, employee_users, all_beds)

        # Hiring plans
        seed_hiring_plans(db)

        # Monthly rent statements
        actor_id = admin.id if admin is not None else (managers[0].id if managers else None)
        seed_rent_statements(db, actor_id)

        admin_email = admin.email if admin is not None else "(not provisioned yet)"
        db.commit()

    print("Admin (single primary account):")
    print(f"  {admin_email}")
    print(f"\nManagers ({len(MANAGER_SPECS)} accounts):")
    for m in MANAGER_SPECS:
        print(f"  {m['email']:30s}  {m['full_name']}")
    print(f"\nResidents ({len(RESIDENT_SPECS) + len(EMPLOYEE_USER_SPECS)} accounts):")
    for emp in EMPLOYEE_USER_SPECS:
        print(f"  {emp['email']:30s}  [{emp['employee_code']} · {emp['department']} · alloc=none]")
    for r in RESIDENT_SPECS:
        alloc = r.get("allocation") or "none"
        print(f"  {r['email']:30s}  [{r['employee_code']} · {r['department']} · alloc={alloc}]")
    print("\nSeed completed.\n")


if __name__ == "__main__":
    main()
