"""Named, ordered groups of places."""

import uuid
from datetime import datetime

from sqlalchemy import Column
from sqlmodel import Field, SQLModel

from places.models.base import utc_datetime_type, utcnow


class Collection(SQLModel, table=True):
    """A list such as "Summer terraces"."""

    __tablename__ = "collections"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(unique=True)
    description: str = ""
    # One level only: a collection with a parent has none below it.
    parent_id: uuid.UUID | None = Field(default=None, foreign_key="collections.id", ondelete="SET NULL")
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(utc_datetime_type(), nullable=False))


class CollectionEntry(SQLModel, table=True):
    """A place in a collection. The primary key keeps a place from being listed twice."""

    __tablename__ = "collection_entries"

    collection_id: uuid.UUID = Field(foreign_key="collections.id", ondelete="CASCADE", primary_key=True)
    place_id: uuid.UUID = Field(foreign_key="places.id", ondelete="CASCADE", primary_key=True, index=True)
    position: int
