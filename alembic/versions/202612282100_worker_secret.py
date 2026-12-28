"""The worker signs in with a shared secret instead of a user's token.

Revision ID: 0010_worker_secret
Revises: 0009_closures
Create Date: 2026-12-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_worker_secret"
down_revision: str | None = "0009_closures"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Remove the worker's tokens: nothing accepts them any more, and the app no longer knows their kind."""
    op.execute("DELETE FROM auth_sessions WHERE kind = 'worker'")


def downgrade() -> None:
    """Do nothing: the removed tokens can't be restored, but new ones can be created."""
