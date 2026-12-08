"""add updated_at to accounts

Revision ID: 3e5c79c1f8e9
Revises: 40893adcc770
Create Date: 2026-12-07 20:48:23.991519

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '3e5c79c1f8e9'
down_revision: str | Sequence[str] | None = '40893adcc770'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'accounts',
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('accounts', 'updated_at')
