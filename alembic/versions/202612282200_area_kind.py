"""Areas say whether they are a city, a district or a country.

Revision ID: 0011_area_kind
Revises: 0010_worker_secret
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_area_kind"
down_revision: str | None = "0010_worker_secret"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column. It stays empty until the borders are reloaded."""
    op.add_column("areas", sa.Column("kind", sa.String(), nullable=False, server_default=""))


def downgrade() -> None:
    """Remove the column."""
    op.drop_column("areas", "kind")
