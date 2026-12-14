import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class JournalTransaction(Base):
    __tablename__ = "journal_transactions"

    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('deposit', 'withdrawal', 'transfer', 'reversal')",
            name="ck_journal_transactions_type"
        ),
        CheckConstraint(
            "status IN ('posted')",
            name="ck_journal_transactions_status"
        ),
        UniqueConstraint(
            "created_by",
            "idempotency_key",
            name="uq_journal_transactions_user_idempotency_key",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    reference: Mapped[str] = mapped_column(
        String(36), unique=True, nullable=False
    )
    transaction_type: Mapped[
        Literal["deposit", "withdrawal", "transfer", "reversal"]
    ] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="posted", server_default="posted"
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    request_fingerprint: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    reversal_of_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("journal_transactions.id", ondelete="RESTRICT"),
        unique=True,
        nullable=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )