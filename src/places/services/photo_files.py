"""Photo files on disk."""

import asyncio
import uuid
from collections.abc import Iterable
from pathlib import Path

from places.config import get_settings


def image_path(photo_id: uuid.UUID) -> Path:
    """Return the file of the full-size version."""
    return Path(get_settings().PHOTO_DIR) / f"{photo_id}.jpg"


def thumbnail_path(photo_id: uuid.UUID) -> Path:
    """Return the file of the thumbnail."""
    return Path(get_settings().PHOTO_DIR) / f"{photo_id}_thumb.jpg"


async def remove(photo_ids: Iterable[uuid.UUID]) -> None:
    """Delete the files of these photos; missing ones are fine."""

    def _remove(ids: list[uuid.UUID]) -> None:
        for photo_id in ids:
            image_path(photo_id).unlink(missing_ok=True)
            thumbnail_path(photo_id).unlink(missing_ok=True)

    await asyncio.to_thread(_remove, list(photo_ids))
