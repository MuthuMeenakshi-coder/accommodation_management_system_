
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import RoomStatus


class Room(Base):
    __tablename__ = "rooms"

    __table_args__ = (
        UniqueConstraint(
            "floor_id",
            "room_number",
            name="uq_room_floor_number",
        ),
        CheckConstraint(
            "capacity > 0",
            name="ck_room_positive_capacity",
        ),
        CheckConstraint(
            "gender_policy IN ('male', 'female', 'mixed')",
            name="ck_room_valid_gender_policy",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    floor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("floors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    room_number: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    room_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    capacity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    gender_policy: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    amenities: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    status: Mapped[RoomStatus] = mapped_column(
        SQLAlchemyEnum(
            RoomStatus,
            name="room_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_cls: [
                member.value for member in enum_cls
            ],
        ),
        nullable=False,
        default=RoomStatus.AVAILABLE,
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

    floor: Mapped["Floor"] = relationship(
        "Floor",
        back_populates="rooms",
    )

    beds: Mapped[list["Bed"]] = relationship(
        "Bed",
        back_populates="room",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
