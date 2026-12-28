"""When a person last checked the hours, what they doubt, and the borders of areas.

Revision ID: 0007_upkeep
Revises: 0006_prices
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_upkeep"
down_revision: str | None = "0006_prices"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns and the table."""
    op.add_column("places", sa.Column("hours_checked_on", sa.Date(), nullable=True))
    op.add_column("places", sa.Column("flag", sa.String(), nullable=True))
    op.create_table(
        "areas",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("full_name", sa.String(), nullable=False),
        sa.Column("aliases", sa.JSON(), nullable=False),
        sa.Column("rings", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Remove the columns and the table."""
    op.drop_table("areas")
    op.drop_column("places", "flag")
    op.drop_column("places", "hours_checked_on")
