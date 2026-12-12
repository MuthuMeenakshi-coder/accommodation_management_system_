
"""create initial database schema

Revision ID: eba8b03121e0
Revises:
Create Date: 2026-12-12 06:11:09.658841
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Revision identifiers, used by Alembic.
revision: str = "eba8b03121e0"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the initial database schema."""

    # Required for UUID equality operators in GiST exclusion constraints.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    # Buildings
    op.create_table(
        "buildings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("worksite_distance_km", sa.Float(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_buildings_code", "buildings", ["code"], unique=True)

    # Hiring plans
    op.create_table(
        "hiring_plans",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("department", sa.String(length=100), nullable=False),
        sa.Column("planned_headcount", sa.Integer(), nullable=False),
        sa.Column("expected_start_date", sa.Date(), nullable=False),
        sa.Column("worksite", sa.String(length=150), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "planned_headcount > 0",
            name="ck_hiring_plan_positive_headcount",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_hiring_plans_department", "hiring_plans", ["department"])
    op.create_index("ix_hiring_plans_expected_start_date", "hiring_plans", ["expected_start_date"])

    # Users
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "admin",
                "accommodation_manager",
                "resident",
                name="user_role",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # Employees
    op.create_table(
        "employees",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("employee_code", sa.String(length=50), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone_number", sa.String(length=20), nullable=True),
        sa.Column("department", sa.String(length=100), nullable=False),
        sa.Column("nationality", sa.String(length=100), nullable=False),
        sa.Column(
            "gender",
            sa.Enum(
                "male",
                "female",
                "other",
                "prefer_not_to_say",
                name="employee_gender",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("contract_start_date", sa.Date(), nullable=False),
        sa.Column("contract_end_date", sa.Date(), nullable=True),
        sa.Column("shift_start_time", sa.Time(), nullable=True),
        sa.Column("shift_end_time", sa.Time(), nullable=True),
        sa.Column(
            "employment_status",
            sa.Enum(
                "active",
                "on_leave",
                "resigned",
                "terminated",
                name="employment_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "contract_end_date IS NULL OR contract_end_date >= contract_start_date",
            name="ck_employee_valid_contract_dates",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("employee_code", name="uq_employee_code"),
        sa.UniqueConstraint("user_id", name="uq_employee_user_id"),
    )
    op.create_index("ix_employees_contract_end_date", "employees", ["contract_end_date"])
    op.create_index("ix_employees_department", "employees", ["department"])
    op.create_index("ix_employees_email", "employees", ["email"], unique=True)

    # Floors
    op.create_table(
        "floors",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("building_id", sa.UUID(), nullable=False),
        sa.Column("floor_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["building_id"], ["buildings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("building_id", "floor_number", name="uq_floor_building_number"),
    )
    op.create_index("ix_floors_building_id", "floors", ["building_id"])

    # Rooms
    op.create_table(
        "rooms",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("floor_id", sa.UUID(), nullable=False),
        sa.Column("room_number", sa.String(length=30), nullable=False),
        sa.Column("room_type", sa.String(length=50), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("gender_policy", sa.String(length=20), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "available",
                "occupied",
                "under_maintenance",
                "inactive",
                name="room_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "gender_policy IN ('male', 'female', 'mixed')",
            name="ck_room_valid_gender_policy",
        ),
        sa.CheckConstraint("capacity > 0", name="ck_room_positive_capacity"),
        sa.ForeignKeyConstraint(["floor_id"], ["floors.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("floor_id", "room_number", name="uq_room_floor_number"),
    )
    op.create_index("ix_rooms_floor_id", "rooms", ["floor_id"])

    # Beds
    op.create_table(
        "beds",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("room_id", sa.UUID(), nullable=False),
        sa.Column("bed_number", sa.String(length=30), nullable=False),
        sa.Column("monthly_rent", sa.Numeric(precision=10, scale=2), server_default="0.00", nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "available",
                "occupied",
                "reserved",
                "under_maintenance",
                "inactive",
                name="bed_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("monthly_rent >= 0", name="ck_bed_non_negative_rent"),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("room_id", "bed_number", name="uq_bed_room_number"),
    )
    op.create_index("ix_beds_room_id", "beds", ["room_id"])

    # Inventory items
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("asset_tag", sa.String(length=100), nullable=False),
        sa.Column("item_name", sa.String(length=150), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("quantity", sa.Integer(), server_default="1", nullable=False),
        sa.Column("room_id", sa.UUID(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_positive_quantity"),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_tag", name="uq_inventory_asset_tag"),
    )
    op.create_index("ix_inventory_items_item_name", "inventory_items", ["item_name"])
    op.create_index("ix_inventory_items_room_id", "inventory_items", ["room_id"])

    # Maintenance requests
    op.create_table(
        "maintenance_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("room_id", sa.UUID(), nullable=False),
        sa.Column("reported_by", sa.UUID(), nullable=False),
        sa.Column("assigned_to", sa.UUID(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "priority",
            sa.Enum(
                "low",
                "medium",
                "high",
                "urgent",
                name="maintenance_priority",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "open",
                "assigned",
                "in_progress",
                "resolved",
                "closed",
                "rejected",
                name="maintenance_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column("reported_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reported_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_maintenance_requests_room_id", "maintenance_requests", ["room_id"])
    op.create_index("ix_maintenance_requests_status", "maintenance_requests", ["status"])

    # Allocations
    op.create_table(
        "allocations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("bed_id", sa.UUID(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("actual_check_in", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_check_out", sa.DateTime(timezone=True), nullable=True),
        sa.Column("monthly_rent", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "reserved",
                "active",
                "transferred",
                "checked_out",
                "cancelled",
                name="allocation_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("transfer_reason", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "actual_check_out IS NULL OR actual_check_in IS NOT NULL",
            name="ck_allocation_checkout_requires_checkin",
        ),
        sa.CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name="ck_allocation_valid_dates",
        ),
        sa.CheckConstraint(
            "monthly_rent >= 0",
            name="ck_allocation_non_negative_rent",
        ),
        sa.ForeignKeyConstraint(["bed_id"], ["beds.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index("ix_allocations_bed_id", "allocations", ["bed_id"])
    op.create_index("ix_allocations_employee_id", "allocations", ["employee_id"])
    op.create_index("ix_allocations_end_date", "allocations", ["end_date"])
    op.create_index("ix_allocations_start_date", "allocations", ["start_date"])
    op.create_index("ix_allocations_status", "allocations", ["status"])

        # Prevent overlapping allocations for the same bed.
    op.execute("""
        ALTER TABLE allocations
        ADD CONSTRAINT excl_allocation_bed_date_overlap
        EXCLUDE USING gist (
            bed_id WITH =,
            (
                daterange(
                    start_date,
                    COALESCE(end_date, 'infinity'::date),
                    '[]'
                )
            ) WITH &&
        )
        WHERE (status <> 'cancelled');
    """)

    # Prevent overlapping allocations for the same employee.
    op.execute("""
        ALTER TABLE allocations
        ADD CONSTRAINT excl_allocation_employee_date_overlap
        EXCLUDE USING gist (
            employee_id WITH =,
            (
                daterange(
                    start_date,
                    COALESCE(end_date, 'infinity'::date),
                    '[]'
                )
            ) WITH &&
        )
        WHERE (status <> 'cancelled')
    """)

    # Inventory handovers
    op.create_table(
        "inventory_handovers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("allocation_id", sa.UUID(), nullable=False),
        sa.Column("inventory_item_id", sa.UUID(), nullable=False),
        sa.Column("recorded_by", sa.UUID(), nullable=False),
        sa.Column("handover_type", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "condition",
            sa.Enum(
                "new",
                "good",
                "damaged",
                "missing",
                name="inventory_condition",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("handed_over_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "handover_type IN ('check_in', 'check_out')",
            name="ck_inventory_handover_valid_type",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_handover_positive_quantity"),
        sa.ForeignKeyConstraint(["allocation_id"], ["allocations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["inventory_item_id"], ["inventory_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inventory_handovers_allocation_id", "inventory_handovers", ["allocation_id"])
    op.create_index("ix_inventory_handovers_inventory_item_id", "inventory_handovers", ["inventory_item_id"])

    # Rent statements
    op.create_table(
        "rent_statements",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("allocation_id", sa.UUID(), nullable=False),
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("billing_period_start", sa.Date(), nullable=False),
        sa.Column("billing_period_end", sa.Date(), nullable=False),
        sa.Column("monthly_rent", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("total_days", sa.Integer(), nullable=False),
        sa.Column("charged_days", sa.Integer(), nullable=False),
        sa.Column("amount_due", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "generated",
                "paid",
                "cancelled",
                name="statement_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "billing_period_end >= billing_period_start",
            name="ck_rent_statement_valid_period",
        ),
        sa.CheckConstraint(
            "charged_days >= 0 AND charged_days <= total_days",
            name="ck_rent_statement_valid_charged_days",
        ),
        sa.CheckConstraint(
            "monthly_rent >= 0 AND amount_due >= 0",
            name="ck_rent_statement_non_negative_amounts",
        ),
        sa.CheckConstraint("total_days > 0", name="ck_rent_statement_positive_days"),
        sa.ForeignKeyConstraint(["allocation_id"], ["allocations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "allocation_id",
            "billing_period_start",
            "billing_period_end",
            name="uq_rent_statement_allocation_period",
        ),
    )
    op.create_index("ix_rent_statements_allocation_id", "rent_statements", ["allocation_id"])
    op.create_index("ix_rent_statements_employee_id", "rent_statements", ["employee_id"])
    op.create_index("ix_rent_statements_status", "rent_statements", ["status"])


def downgrade() -> None:
    """Drop the initial database schema."""

    # Drop dependent tables first.
    op.drop_index("ix_rent_statements_status", table_name="rent_statements")
    op.drop_index("ix_rent_statements_employee_id", table_name="rent_statements")
    op.drop_index("ix_rent_statements_allocation_id", table_name="rent_statements")
    op.drop_table("rent_statements")

    op.drop_index("ix_inventory_handovers_inventory_item_id", table_name="inventory_handovers")
    op.drop_index("ix_inventory_handovers_allocation_id", table_name="inventory_handovers")
    op.drop_table("inventory_handovers")

    op.drop_constraint(
        "excl_allocation_employee_date_overlap",
        "allocations",
        type_="exclude",
    )
    op.drop_constraint(
        "excl_allocation_bed_date_overlap",
        "allocations",
        type_="exclude",
    )
    op.drop_index("ix_allocations_status", table_name="allocations")
    op.drop_index("ix_allocations_start_date", table_name="allocations")
    op.drop_index("ix_allocations_end_date", table_name="allocations")
    op.drop_index("ix_allocations_employee_id", table_name="allocations")
    op.drop_index("ix_allocations_bed_id", table_name="allocations")
    op.drop_table("allocations")

    op.drop_index("ix_maintenance_requests_status", table_name="maintenance_requests")
    op.drop_index("ix_maintenance_requests_room_id", table_name="maintenance_requests")
    op.drop_table("maintenance_requests")

    op.drop_index("ix_inventory_items_room_id", table_name="inventory_items")
    op.drop_index("ix_inventory_items_item_name", table_name="inventory_items")
    op.drop_table("inventory_items")

    op.drop_index("ix_beds_room_id", table_name="beds")
    op.drop_table("beds")

    op.drop_index("ix_rooms_floor_id", table_name="rooms")
    op.drop_table("rooms")

    op.drop_index("ix_floors_building_id", table_name="floors")
    op.drop_table("floors")

    op.drop_index("ix_employees_email", table_name="employees")
    op.drop_index("ix_employees_department", table_name="employees")
    op.drop_index("ix_employees_contract_end_date", table_name="employees")
    op.drop_table("employees")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")

    op.drop_index("ix_hiring_plans_expected_start_date", table_name="hiring_plans")
    op.drop_index("ix_hiring_plans_department", table_name="hiring_plans")
    op.drop_table("hiring_plans")

    op.drop_index("ix_buildings_code", table_name="buildings")
    op.drop_table("buildings")
