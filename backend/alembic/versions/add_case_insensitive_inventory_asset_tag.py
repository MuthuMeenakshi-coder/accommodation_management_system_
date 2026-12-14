
"""Add case-insensitive unique inventory asset tag index."""

from alembic import op


revision = "add_inventory_asset_tag_ci"
down_revision = "eba8b03121e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE UNIQUE INDEX uq_inventory_asset_tag_lower
        ON inventory_items (LOWER(asset_tag))
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS uq_inventory_asset_tag_lower
        """
    )
