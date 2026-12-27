"""Schemas for collections."""

import uuid

from pydantic import BaseModel

from places.schemas.common import LongText, Name, Schema
from places.schemas.place import PlaceSummary


class CollectionCreate(Schema):
    """A new collection."""

    name: Name
    description: LongText = ""


class CollectionUpdate(Schema):
    """Changes to a collection; fields left out stay."""

    name: Name = ""
    description: LongText = ""


class CollectionPlaces(Schema):
    """The complete content of a collection, in order."""

    place_ids: list[uuid.UUID]


class CollectionSummary(BaseModel):
    """A collection in the overview."""

    id: uuid.UUID
    name: str
    description: str
    place_count: int
    # Up to four covers for a preview.
    cover_photo_ids: list[uuid.UUID]


class CollectionRead(BaseModel):
    """A collection with its places in order."""

    id: uuid.UUID
    name: str
    description: str
    places: list[PlaceSummary]
