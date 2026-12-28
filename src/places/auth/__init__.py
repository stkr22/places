"""OIDC authentication: login flow, session cookies, and the current-user dependency."""

from places.auth.dependencies import CurrentUser, SessionDep, get_current_user, require_worker
from places.auth.routes import router

__all__ = ["CurrentUser", "SessionDep", "get_current_user", "require_worker", "router"]
