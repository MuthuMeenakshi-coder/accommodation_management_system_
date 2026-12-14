
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import StatementStatus


class RentStatement(Base):
    __tablename__ = "rent_statements"

    __table_args__ = (
        UniqueConstraint(
            "allocation_id",
            "billing_period_start",
            "billing_period_end",
            name="uq_rent_statement_allocation_period",
        ),
        CheckConstraint(
            "billing_period_end >= billing_period_start",
            name="ck_rent_statement_valid_period",
        ),
        CheckConstraint(
            "total_days > 0",
            name="ck_rent_statement_positive_days",
        ),
        CheckConstraint(
            "charged_days >= 0 AND charged_days <= total_days",
            name="ck_rent_statement_valid_charged_days",
        ),
        CheckConstraint(
            "monthly_rent >= 0 AND amount_due >= 0",
            name="ck_rent_statement_non_negative_amounts",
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

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("employees.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    billing_period_start: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    billing_period_end: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    monthly_rent: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    total_days: Mapped[int] = mapped_column(
        nullable=False,
    )

    charged_days: Mapped[int] = mapped_column(
        nullable=False,
    )

    amount_due: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    status: Mapped[StatementStatus] = mapped_column(
        SQLAlchemyEnum(
            StatementStatus,
            name="statement_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum_cls: [
                member.value for member in enum_cls
            ],
        ),
        nullable=False,
        default=StatementStatus.DRAFT,
        index=True,
    )

    generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    allocation: Mapped["Allocation"] = relationship("Allocation")

    employee: Mapped["Employee"] = relationship("Employee")
