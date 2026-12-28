"""Request/response schemas for users and the /auth/me endpoints."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import StringConstraints
from sqlmodel import SQLModel

from places.models import AuthKind


class UserRead(SQLModel):
    """Public profile of the current user."""

    id: uuid.UUID
    email: str
    display_name: str
    created_at: datetime


class MapStart(SQLModel):
    """What the map shows until there are places or an earlier view."""

    lat: float
    lon: float
    zoom: float


class MeRead(UserRead):
    """The current user, with the settings the web app needs before its first page."""

    map_start: MapStart


class AuthSessionRead(SQLModel):
    """A signed-in browser or an API token."""

    id: uuid.UUID
    kind: AuthKind
    label: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    # The browser making this request.
    current: bool


class ApiTokenCreate(SQLModel):
    """Request for a new API token."""

    # Required: a list of anonymous tokens would leave you guessing which to revoke.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    # "worker" may only report what outside sources say about places.
    kind: Literal["api", "worker"] = "api"


class ApiTokenRead(SQLModel):
    """A freshly minted API token. Shown once; the server keeps no copy."""

    token: str
