
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import InventoryCondition


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    __table_args__ = (
        UniqueConstraint(
            "asset_tag",
            name="uq_inventory_asset_tag",
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_inventory_positive_quantity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    asset_tag: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    item_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        index=True,
    )

    category: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    room_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    room: Mapped["Room | None"] = relationship("Room")


# Case-insensitive unique constraint on asset_tag.
# Matches the existing PostgreSQL migration.
Index(
    "uq_inventory_asset_tag_lower",
    func.lower(InventoryItem.asset_tag),
    unique=True,
)


class InventoryHandover(Base):
    __tablename__ = "inventory_handovers"

    __table_args__ = (
        CheckConstraint(
            "handover_type IN ('check_in', 'check_out')",
            name="ck_inventory_handover_valid_type",
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_inventory_handover_positive_quantity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    allocation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("allocations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    inventory_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("inventory_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    recorded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    handover_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    condition: Mapped[InventoryCondition] = mapped_column(
        SQLAlchemyEnum(
            InventoryCondition,
            name="inventory_condition",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_cls: [
                member.value for member in enum_cls
            ],
        ),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    handed_over_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    allocation: Mapped["Allocation"] = relationship("Allocation")

    inventory_item: Mapped["InventoryItem"] = relationship(
        "InventoryItem",
    )

    recorder: Mapped["User"] = relationship("User")
