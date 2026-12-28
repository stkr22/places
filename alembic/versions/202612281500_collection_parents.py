"""Collections that belong to another one.

Revision ID: 0004_collection_parents
Revises: 0003_providers
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_collection_parents"
down_revision: str | None = "0003_providers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the parent of a collection."""
    # This recreates the table. Nothing cascades, because foreign keys are off while migrations run.
    with op.batch_alter_table("collections") as batch:
        batch.add_column(sa.Column("parent_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_collections_parent", "collections", ["parent_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    """Remove the parent."""
    with op.batch_alter_table("collections") as batch:
        batch.drop_constraint("fk_collections_parent", type_="foreignkey")
        batch.drop_column("parent_id")
