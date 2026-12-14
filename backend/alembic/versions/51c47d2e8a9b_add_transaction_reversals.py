"""Add immutable transaction reversals

Revision ID: 51c47d2e8a9b
Revises: d834d5f7a543
Create Date: 2026-12-14

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "51c47d2e8a9b"
down_revision: str | Sequence[str] | None = "d834d5f7a543"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_journal_transactions_type",
        "journal_transactions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_journal_transactions_type",
        "journal_transactions",
        "transaction_type IN ('deposit', 'withdrawal', 'transfer', 'reversal')",
    )
    op.add_column(
        "journal_transactions",
        sa.Column("reversal_of_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_journal_transactions_reversal_of_id",
        "journal_transactions",
        "journal_transactions",
        ["reversal_of_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_journal_transactions_reversal_of_id",
        "journal_transactions",
        ["reversal_of_id"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    has_reversals = connection.scalar(
        sa.select(sa.literal(True))
        .select_from(
            sa.table(
                "journal_transactions",
                sa.column("transaction_type", sa.String()),
            )
        )
        .where(sa.column("transaction_type") == "reversal")
        .limit(1)
    )
    if has_reversals:
        raise RuntimeError("Cannot downgrade while reversal transactions exist.")

    op.drop_constraint(
        "uq_journal_transactions_reversal_of_id",
        "journal_transactions",
        type_="unique",
    )
    op.drop_constraint(
        "fk_journal_transactions_reversal_of_id",
        "journal_transactions",
        type_="foreignkey",
    )
    op.drop_column("journal_transactions", "reversal_of_id")
    op.drop_constraint(
        "ck_journal_transactions_type",
        "journal_transactions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_journal_transactions_type",
        "journal_transactions",
        "transaction_type IN ('deposit', 'withdrawal', 'transfer')",
    )
