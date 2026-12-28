"""Price level of a place and what a visit cost.

Revision ID: 0006_prices
Revises: 0005_place_map_urls
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_prices"
down_revision: str | None = "0005_place_map_urls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns."""
    op.add_column("places", sa.Column("price_level", sa.Integer(), nullable=True))
    op.add_column("visits", sa.Column("spent", sa.Float(), nullable=True))
    op.add_column("visits", sa.Column("currency", sa.String(), nullable=False, server_default="EUR"))


def downgrade() -> None:
    """Remove the columns."""
    op.drop_column("visits", "currency")
    op.drop_column("visits", "spent")
    op.drop_column("places", "price_level")
