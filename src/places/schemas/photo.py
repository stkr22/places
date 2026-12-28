"""Schemas for photos."""

import uuid

from places.schemas.common import Schema, ShortText


class PhotoUpdate(Schema):
    """Changes to a photo; fields left out stay."""

    caption: ShortText = ""
    visit_id: uuid.UUID | None = None


class PhotoOrder(Schema):
    """Photos of a place in order. The first one is the cover."""

    photo_ids: list[uuid.UUID]
