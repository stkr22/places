"""What outside sources say about places. Kept apart from the places, whose own fields are always edits by a person."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from places.models.base import utc_datetime_type


class MatchStatus(StrEnum):
    """How sure it is which entry at a provider is the place."""

    LINKED = "linked"
    # Several entries, or a doubtful one: a person decides.
    UNCLEAR = "unclear"
    NOT_FOUND = "not_found"
    # A person said that none of the entries is this place, so the worker stops proposing.
    REJECTED = "rejected"


class ProviderMatch(SQLModel, table=True):
    """The entry at a provider that belongs to a place."""

    __tablename__ = "provider_matches"

    place_id: uuid.UUID = Field(foreign_key="places.id", ondelete="CASCADE", primary_key=True)
    provider: str = Field(primary_key=True)
    # Plain string column, not a SQL enum: SQLite would need a table rebuild to add a value.
    status: str
    external_id: str = ""
    # The entries to choose from while the match is unclear.
    candidates: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    # Null asks the worker to look again soon.
    checked_at: datetime | None = Field(default=None, sa_column=Column(utc_datetime_type(), nullable=True))


class ProviderValue(SQLModel, table=True):
    """One value from a provider, with its origin."""

    __tablename__ = "provider_values"

    place_id: uuid.UUID = Field(foreign_key="places.id", ondelete="CASCADE", primary_key=True)
    provider: str = Field(primary_key=True)
    field: str = Field(primary_key=True)
    value: Any = Field(sa_column=Column(JSON, nullable=False))
    source_url: str = ""
    fetched_at: datetime = Field(sa_column=Column(utc_datetime_type(), nullable=False))
    # When the source itself last checked or changed it, if it says so.
    source_date: datetime | None = Field(default=None, sa_column=Column(utc_datetime_type(), nullable=True))
