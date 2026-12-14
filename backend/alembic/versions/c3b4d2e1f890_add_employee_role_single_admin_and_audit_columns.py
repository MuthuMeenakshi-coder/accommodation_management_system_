"""add employee role, single admin constraint, and audit columns

Revision ID: c3b4d2e1f890
Revises: 90226d474b56
Create Date: 2026-12-13 11:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3b4d2e1f890"
down_revision: Union[str, Sequence[str], None] = "90226d474b56"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Expand user_role check constraint to include 'employee'.
    op.drop_constraint("user_role", "users", type_="check")
    op.create_check_constraint(
        "user_role",
        "users",
        "role IN ('admin', 'accommodation_manager', 'employee', 'resident')",
    )

    # 2. Enforce at most one primary admin account at the database level.
    op.create_index(
        "uq_users_single_admin",
        "users",
        ["role"],
        unique=True,
        postgresql_where=sa.text("role = 'admin'"),
    )

    # 3. Add audit columns (created_by, updated_by) to allocations, rent_statements, hiring_plans.
    for table_name in ("allocations", "rent_statements", "hiring_plans"):
        op.add_column(
            table_name,
            sa.Column("created_by", sa.UUID(), nullable=True),
        )
        op.add_column(
            table_name,
            sa.Column("updated_by", sa.UUID(), nullable=True),
        )
        op.create_foreign_key(
            f"fk_{table_name}_created_by_users",
            table_name,
            "users",
            ["created_by"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_foreign_key(
            f"fk_{table_name}_updated_by_users",
            table_name,
            "users",
            ["updated_by"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    for table_name in ("hiring_plans", "rent_statements", "allocations"):
        op.drop_constraint(f"fk_{table_name}_updated_by_users", table_name, type_="foreignkey")
        op.drop_constraint(f"fk_{table_name}_created_by_users", table_name, type_="foreignkey")
        op.drop_column(table_name, "updated_by")
        op.drop_column(table_name, "created_by")

    op.drop_index("uq_users_single_admin", table_name="users")

    op.drop_constraint("user_role", "users", type_="check")
    op.create_check_constraint(
        "user_role",
        "users",
        "role IN ('admin', 'accommodation_manager', 'resident')",
    )
