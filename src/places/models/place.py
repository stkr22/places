"""Favourite places."""

import uuid
from datetime import date, datetime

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
    # The person's word stands until a source with a newer date clearly disagrees.
    hours_checked_on: date | None = None
    opening_hours_note: str = ""
    timezone: str
    # From 1 (cheap) to 4 (very expensive); null means that nobody said.
    price_level: int | None = None
    reservation_url: str = ""
    reservation_hint: str = ""
    google_place_id: str = ""
    # As shared by the map apps. They open the very entry, where a search by name may find another one.
    google_maps_url: str = Field(default="", sa_column_kwargs={"server_default": ""})
    apple_maps_url: str = Field(default="", sa_column_kwargs={"server_default": ""})
    # What a person doubts about this entry. Null is no doubt, and empty one without a reason.
    flag: str | None = None
    # A person's word: "for_good" or "for_now"; null is open. Only the latter has a day of reopening, if it is known.
    closed: str | None = None
    reopens_on: date | None = None
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(utc_datetime_type(), nullable=False))
    updated_at: datetime = Field(default_factory=utcnow, sa_column=Column(utc_datetime_type(), nullable=False))
