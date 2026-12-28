"""Schemas for import and export."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from places.schemas.common import Latitude, Longitude, LongText, Name, Schema, ShortText, Stars, Tags

ImportStatus = Literal["visited", "explore"]


class ImportEntry(BaseModel):
    """A place found in an export from Google."""

    name: str
    address: str
    # Saved lists come without coordinates.
    lat: float | None
    lon: float | None
    notes: str
    stars: int | None
    visited_on: date | None
    # The stored place that this entry would be added to.
    existing_place: str | None = None
    # One nearby with a similar name. Only the user can tell whether it is the same.
    similar_place: str | None = None


class ImportPreview(BaseModel):
    """What a file contains, before anything is stored."""

    kind: Literal["starred", "reviews", "list"]
    entries: list[ImportEntry]
    skipped: int = Field(description="Entries without a usable name or position.")


class ImportItem(Schema):
    """A confirmed entry."""

    name: Name
    address: ShortText = ""
    lat: Latitude
    lon: Longitude
    category_id: uuid.UUID
    tags: Tags = Field(default=[])
    notes: LongText = ""
    status: ImportStatus
    stars: Stars | None = None
    visited_on: date | None = None


class ImportRequest(Schema):
    """Confirmed entries, and optionally the collection to put them in."""

    items: Annotated[list[ImportItem], Field(min_length=1, max_length=2000)]
    collection: Annotated[ShortText, Field(max_length=200)] = ""


class ImportResult(BaseModel):
    """What an import changed."""

    places_added: int
    visits_added: int
    unchanged: int
