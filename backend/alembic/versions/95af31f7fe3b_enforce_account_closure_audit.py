"""enforce account closure audit

Revision ID: 95af31f7fe3b
Revises: a74471c261b5
Create Date: 2026-12-16 18:50:19.424527

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "95af31f7fe3b"
down_revision: str | Sequence[str] | None = "a74471c261b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        """
        UPDATE accounts
        SET
            closed_at = COALESCE(closed_at, updated_at),
            closure_reason = COALESCE(
                closure_reason,
                'Legacy closure reason not recorded'
            )
        WHERE status = 'closed'
          AND (closed_at IS NULL OR closure_reason IS NULL)
        """
    )
    op.create_check_constraint(
        "ck_accounts_closure_audit",
        "accounts",
        "(status = 'active' AND closed_at IS NULL AND closure_reason IS NULL) "
        "OR (status = 'closed' AND closed_at IS NOT NULL "
        "AND closure_reason IS NOT NULL)",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "ck_accounts_closure_audit",
        "accounts",
        type_="check",
    )
