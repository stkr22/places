"""Adding, changing and deleting places."""

import uuid
from difflib import SequenceMatcher

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.config import get_settings
from places.models import Category, Photo, Place
from places.models.base import utcnow
from places.schemas.place import PlaceCreate, PlaceUpdate, SimilarPlace
from places.services import photo_files
from places.services.catalog import Catalog
from places.services.errors import InvalidRequestError, NotFoundError
from places.services.geo import distance_m
from places.services.text import fold

SIMILAR_WITHIN_M = 100
_SIMILAR_NAME = 0.75


async def get_place(session: AsyncSession, place_id: uuid.UUID) -> Place:
    """Return a place, or raise NotFoundError."""
    place = await session.get(Place, place_id)
    if place is None:
        raise NotFoundError("Place not found")
    return place


async def create_place(session: AsyncSession, data: PlaceCreate) -> Place:
    """Add a place."""
    place = await store_place(session, data)
    await session.commit()
    return place


async def store_place(session: AsyncSession, data: PlaceCreate) -> Place:
    """Do the work of ``create_place`` within the caller's transaction."""
    await _require_category(session, data.category_id)
    place = Place(**data.model_dump())
    place.timezone = place.timezone or get_settings().DEFAULT_TIMEZONE
    session.add(place)
    await session.flush()
    return place


async def update_place(session: AsyncSession, place_id: uuid.UUID, data: PlaceUpdate) -> Place:
    """Change the given fields of a place."""
    place = await get_place(session, place_id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await _require_category(session, changes["category_id"])
    if changes.get("timezone") == "":
        changes["timezone"] = get_settings().DEFAULT_TIMEZONE
    place.sqlmodel_update(changes)
    place.updated_at = utcnow()
    session.add(place)
    await session.commit()
    return place


async def delete_place(session: AsyncSession, place_id: uuid.UUID) -> None:
    """Delete a place with its visits and photos."""
    place = await get_place(session, place_id)
    photo_ids = (await session.exec(select(Photo.id).where(Photo.place_id == place_id))).all()
    await session.delete(place)
    await session.commit()
    # After the commit: a file without a record is harmless, a record without its file is not.
    await photo_files.remove(photo_ids)


def find_similar(catalog: Catalog, name: str, lat: float, lon: float) -> list[SimilarPlace]:
    """Return stored places close by with nearly the same name, nearest first."""
    wanted = fold(name)
    found = []
    for entry in catalog.places.values():
        place = entry.place
        distance = distance_m(lat, lon, place.lat, place.lon)
        if distance <= SIMILAR_WITHIN_M and _similar(wanted, fold(place.name)):
            found.append(SimilarPlace(id=place.id, name=place.name, address=place.address, distance_m=round(distance)))
    return sorted(found, key=lambda similar: similar.distance_m)


def _similar(first: str, second: str) -> bool:
    return first in second or second in first or SequenceMatcher(None, first, second).ratio() >= _SIMILAR_NAME


async def _require_category(session: AsyncSession, category_id: uuid.UUID) -> None:
    if await session.get(Category, category_id) is None:
        raise InvalidRequestError("This category doesn't exist")
