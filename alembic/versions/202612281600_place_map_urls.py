"""Links to the entries of a place in map apps.

Revision ID: 0005_place_map_urls
Revises: 0004_collection_parents
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_place_map_urls"
down_revision: str | None = "0004_collection_parents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = ("google_maps_url", "apple_maps_url")


def upgrade() -> None:
    """Add the columns."""
    for name in _COLUMNS:
        op.add_column("places", sa.Column(name, sa.String(), nullable=False, server_default=""))


def downgrade() -> None:
    """Remove the columns."""
    for name in _COLUMNS:
        op.drop_column("places", name)
