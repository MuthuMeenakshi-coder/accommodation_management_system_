
"""add case insensitive building code index

Revision ID: 90226d474b56
Revises: aced9daf95ef
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "90226d474b56"
down_revision: Union[str, Sequence[str], None] = "aced9daf95ef"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_buildings_code_lower",
        "buildings",
        [sa.text("lower(code)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_buildings_code_lower",
        table_name="buildings",
    )
