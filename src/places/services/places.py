"""Adding, changing and deleting places."""

import uuid
from datetime import date
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo

from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.config import get_settings
from places.db import begin_write
from places.models import Category, MatchStatus, Photo, Place, ProviderMatch, ProviderValue
from places.models.base import utcnow
from places.schemas.place import PlaceCreate, PlaceUpdate, SimilarPlace
from places.services import photo_files
from places.services.catalog import Catalog
from places.services.errors import InvalidRequestError, NotFoundError
from places.services.geo import distance_m
from places.services.text import fold

SIMILAR_WITHIN_M = 100
_OSM = "osm"
_SIMILAR_NAME = 0.75


async def get_place(session: AsyncSession, place_id: uuid.UUID) -> Place:
    """Return a place, or raise NotFoundError."""
    place = await session.get(Place, place_id)
    if place is None:
        raise NotFoundError("Place not found")
    return place


async def create_place(session: AsyncSession, data: PlaceCreate) -> Place:
    """Add a place."""
    await begin_write(session)
    place = await store_place(session, data)
    await session.commit()
    return place


async def store_place(session: AsyncSession, data: PlaceCreate) -> Place:
    """Do the work of ``create_place`` within the caller's transaction."""
    await _require_category(session, data.category_id)
    place = Place(**data.model_dump(exclude={"osm_id"}))
    place.timezone = place.timezone or get_settings().DEFAULT_TIMEZONE
    if place.opening_hours is not None and place.hours_checked_on is None:
        place.hours_checked_on = _today(place)
    if place.closed != "for_now":
        place.reopens_on = None
    session.add(place)
    await session.flush()
    if data.osm_id:
        await _link_osm(session, place.id, data.osm_id)
    return place


async def update_place(session: AsyncSession, place_id: uuid.UUID, data: PlaceUpdate) -> Place:
    """Change the given fields of a place."""
    await begin_write(session)
    place = await get_place(session, place_id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await _require_category(session, changes["category_id"])
    if changes.get("timezone") == "":
        changes["timezone"] = get_settings().DEFAULT_TIMEZONE
    if "osm_id" in changes:
        await _link_osm(session, place_id, changes.pop("osm_id"))
    # The form always sends the hours, so only a change of them says that someone looked.
    if changes.get("opening_hours", place.opening_hours) != place.opening_hours:
        changes = {"hours_checked_on": _today(place), **changes}
    place.sqlmodel_update(changes)
    if place.opening_hours is None:
        place.hours_checked_on = None
    if place.closed != "for_now":
        place.reopens_on = None
    place.updated_at = utcnow()
    session.add(place)
    await session.commit()
    return place


async def delete_place(session: AsyncSession, place_id: uuid.UUID) -> None:
    """Delete a place with its visits and photos."""
    await begin_write(session)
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


def _today(place: Place) -> date:
    return utcnow().astimezone(ZoneInfo(place.timezone)).date()


async def _link_osm(session: AsyncSession, place_id: uuid.UUID, external_id: str) -> None:
    """Take a person's word for the entry in OpenStreetMap; the worker then fetches its values."""
    match = await session.get(ProviderMatch, (place_id, _OSM), populate_existing=True)
    present = match.external_id if match is not None and match.status == MatchStatus.LINKED else ""
    if external_id == present:
        return
    match = match or ProviderMatch(place_id=place_id, provider=_OSM, status=MatchStatus.LINKED)
    # Taking the entry away means that it was wrong, so the worker must not find it again.
    match.status = MatchStatus.LINKED if external_id else MatchStatus.REJECTED
    match.external_id = external_id
    match.candidates = []
    match.checked_at = None
    session.add(match)
    values = delete(ProviderValue).where(col(ProviderValue.place_id) == place_id, col(ProviderValue.provider) == _OSM)
    await session.exec(values)


async def _require_category(session: AsyncSession, category_id: uuid.UUID) -> None:
    if await session.get(Category, category_id) is None:
        raise InvalidRequestError("This category doesn't exist")
