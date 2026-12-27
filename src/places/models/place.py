"""Favourite places."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from places.models.base import utc_datetime_type, utcnow


class Place(SQLModel, table=True):
    """A place worth remembering. Its rating is never stored: it follows from the visits."""

    __tablename__ = "places"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str
    lat: float
    lon: float
    address: str = ""
    category_id: uuid.UUID = Field(foreign_key="categories.id", index=True)
    tags: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    notes: str = ""
    website: str = ""
    phone: str = ""
    # {"mon": [{"open": "12:00", "close": "22:00"}], ...}; null means unknown, not closed.
    opening_hours: dict[str, list[dict[str, str]]] | None = Field(
        default=None, sa_column=Column(JSON(none_as_null=True), nullable=True)
    )
    opening_hours_note: str = ""
    timezone: str
    reservation_url: str = ""
    reservation_hint: str = ""
    google_place_id: str = ""
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(utc_datetime_type(), nullable=False))
    updated_at: datetime = Field(default_factory=utcnow, sa_column=Column(utc_datetime_type(), nullable=False))
