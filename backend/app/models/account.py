import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Account(Base):
    __tablename__="accounts"

    __table_args__=(
        CheckConstraint(
            "account_type IN ('savings', 'current')",
            name="ck_accounts_account_type"
        ),
        
        CheckConstraint(
            "status IN ('active', 'closed')",
            name="ck_accounts_status"
        ),

        CheckConstraint(
            "balance >= 0",
            name="ck_accounts_balance_non_negative"
        ),

        CheckConstraint(
            "(status = 'active' AND closed_at IS NULL AND closure_reason IS NULL) OR "
            "(status = 'closed' AND closed_at IS NOT NULL AND closure_reason IS NOT NULL)",
            name="ck_accounts_closure_audit",
        ),

        Index("ix_accounts_user_id", "user_id")
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    account_number: Mapped[str] = mapped_column(
        String(16),
        unique=True,
        nullable=False,
        index=True
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    account_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    account_name:  Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="INR",
        server_default="INR"
    )

    balance: Mapped[Decimal] = mapped_column(
        Numeric(15,2),
        nullable=False,
        default=Decimal("0.00"),
        server_default="0.00"
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="active",
        server_default="active"
    )

    created_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True),
    server_default=func.now(),
    nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    closure_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )