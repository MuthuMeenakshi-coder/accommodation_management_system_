"""add room amenities and building gender policy

Revision ID: d4e5f6a7b8c9
Revises: c3b4d2e1f890
Create Date: 2026-12-13 21:50:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c3b4d2e1f890"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "buildings",
        sa.Column(
            "gender_policy",
            sa.String(length=20),
            nullable=False,
            server_default="mixed",
        ),
    )
    op.create_check_constraint(
        "ck_building_valid_gender_policy",
        "buildings",
        "gender_policy IN ('male', 'female', 'mixed')",
    )

    op.add_column(
        "rooms",
        sa.Column(
            "amenities",
            sa.String(length=500),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("rooms", "amenities")
    op.drop_constraint("ck_building_valid_gender_policy", "buildings", type_="check")
    op.drop_column("buildings", "gender_policy")
