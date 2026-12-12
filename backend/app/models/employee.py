
import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    String,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import EmploymentStatus, Gender


class Employee(Base):
    __tablename__ = "employees"

    __table_args__ = (
        UniqueConstraint(
            "employee_code",
            name="uq_employee_code",
        ),
        UniqueConstraint(
            "user_id",
            name="uq_employee_user_id",
        ),
        CheckConstraint(
            "contract_end_date IS NULL OR contract_end_date >= contract_start_date",
            name="ck_employee_valid_contract_dates",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    employee_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    first_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    last_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    phone_number: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    department: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    nationality: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    gender: Mapped[Gender] = mapped_column(
        SQLAlchemyEnum(
            Gender,
            name="employee_gender",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_cls: [
                member.value for member in enum_cls
            ],
        ),
        nullable=False,
    )

    contract_start_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    contract_end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
        index=True,
    )

    shift_start_time: Mapped[time | None] = mapped_column(
        Time,
        nullable=True,
    )

    shift_end_time: Mapped[time | None] = mapped_column(
        Time,
        nullable=True,
    )

    employment_status: Mapped[EmploymentStatus] = mapped_column(
        SQLAlchemyEnum(
            EmploymentStatus,
            name="employment_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_cls: [
                member.value for member in enum_cls
            ],
        ),
        nullable=False,
        default=EmploymentStatus.ACTIVE,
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

    user: Mapped["User | None"] = relationship("User")

    allocations: Mapped[list["Allocation"]] = relationship(
        "Allocation",
        back_populates="employee",
    )
