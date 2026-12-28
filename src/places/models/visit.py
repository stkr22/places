"""Visits to places, with each person's rating and the dishes."""

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

from places.models.base import utc_datetime_type, utcnow


class Visit(SQLModel, table=True):
    """One visit to a place."""

    __tablename__ = "visits"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    place_id: uuid.UUID = Field(foreign_key="places.id", ondelete="CASCADE", index=True)
    # Null is "some time ago": old favourites can be rated without inventing a date.
    visited_on: date | None = None
    notes: str = ""
    companions: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    # The whole bill. Only shown and never added up, so a float is exact enough.
    spent: float | None = None
    currency: str = Field(default="EUR", sa_column_kwargs={"server_default": "EUR"})
    created_by: uuid.UUID | None = Field(default=None, foreign_key="users.id", ondelete="SET NULL")
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(utc_datetime_type(), nullable=False))


class Rating(SQLModel, table=True):
    """How one person liked one visit."""

    __tablename__ = "ratings"
    __table_args__ = (UniqueConstraint("visit_id", "user_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    visit_id: uuid.UUID = Field(foreign_key="visits.id", ondelete="CASCADE", index=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", ondelete="CASCADE")
    stars: int


class Dish(SQLModel, table=True):
    """Something from the menu, or anything else worth remembering by name."""

    __tablename__ = "dishes"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    visit_id: uuid.UUID = Field(foreign_key="visits.id", ondelete="CASCADE", index=True)
    position: int = 0
    name: str
    # Null means that nobody said.
    liked: bool | None = None
    remark: str = ""
