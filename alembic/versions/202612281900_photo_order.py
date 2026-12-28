"""Photos have an order, and the first one is the cover.

Revision ID: 0008_photo_order
Revises: 0007_upkeep
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_photo_order"
down_revision: str | None = "0007_upkeep"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Keep the order shown so far: the cover, then by age."""
    op.add_column("photos", sa.Column("position", sa.Integer(), nullable=False, server_default="0"))
    op.execute(
        "UPDATE photos SET position = ranked.position FROM (SELECT id, row_number() OVER "
        "(PARTITION BY place_id ORDER BY is_cover DESC, created_at) - 1 AS position FROM photos) AS ranked "
        "WHERE photos.id = ranked.id"
    )
    op.drop_column("photos", "is_cover")


def downgrade() -> None:
    """Mark the first photo of each place as its cover."""
    op.add_column("photos", sa.Column("is_cover", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute(
        "UPDATE photos SET is_cover = NOT EXISTS (SELECT 1 FROM photos AS other "
        "WHERE other.place_id = photos.place_id AND other.position < photos.position)"
    )
    op.drop_column("photos", "position")
