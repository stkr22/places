"""Schemas for collections."""

import uuid

from pydantic import BaseModel, Field

from places.schemas.common import LongText, Name, Schema
from places.schemas.place import CollectionRef, PlaceSummary


class CollectionCreate(Schema):
    """A new collection."""

    name: Name
    description: LongText = ""
    parent_id: uuid.UUID | None = None


class CollectionUpdate(Schema):
    """Changes to a collection; fields left out stay."""

    name: Name = ""
    description: LongText = ""
    parent_id: uuid.UUID | None = None


class CollectionPlaces(Schema):
    """The complete content of a collection, in order."""

    place_ids: list[uuid.UUID]


class CollectionSummary(BaseModel):
    """A collection in the overview."""

    id: uuid.UUID
    name: str
    description: str
    parent_id: uuid.UUID | None
    place_count: int = Field(description="Including the places of the collections in it.")
    # Up to four covers for a preview.
    cover_photo_ids: list[uuid.UUID]


class CollectionRead(BaseModel):
    """A collection with its places in order."""

    id: uuid.UUID
    name: str
    description: str
    parent: CollectionRef | None
    children: list[CollectionSummary]
    places: list[PlaceSummary]
    places_in_children: list[PlaceSummary] = Field(description="Those that are not in places as well.")
