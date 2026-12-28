"""Places can be closed, for good or for now.

Revision ID: 0009_closures
Revises: 0008_photo_order
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_closures"
down_revision: str | None = "0008_photo_order"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns."""
    op.add_column("places", sa.Column("closed", sa.String(), nullable=True))
    op.add_column("places", sa.Column("reopens_on", sa.Date(), nullable=True))


def downgrade() -> None:
    """Remove the columns."""
    op.drop_column("places", "reopens_on")
    op.drop_column("places", "closed")
