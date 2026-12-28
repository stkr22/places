"""Photos of places. The image files live in PHOTO_DIR, named after the id."""

import uuid
from datetime import datetime

from sqlalchemy import Column
from sqlmodel import Field, SQLModel

from places.models.base import utc_datetime_type, utcnow


class Photo(SQLModel, table=True):
    """A photo of a place, optionally from a certain visit."""

    __tablename__ = "photos"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    place_id: uuid.UUID = Field(foreign_key="places.id", ondelete="CASCADE", index=True)
    visit_id: uuid.UUID | None = Field(default=None, foreign_key="visits.id", ondelete="SET NULL")
    caption: str = ""
    # The first photo of a place is its cover. Deleting one leaves a gap, so only the order means anything.
    position: int = 0
    width: int
    height: int
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(utc_datetime_type(), nullable=False))
