"""Import of places saved in Google Maps, from the files of Google Takeout."""

import csv
import io
import json
import uuid
from collections import defaultdict
from datetime import date

from pydantic import BaseModel, ValidationError
from sqlmodel.ext.asyncio.session import AsyncSession

from places.db import begin_write
from places.models import Rating, Visit
from places.schemas.collection import CollectionCreate
from places.schemas.common import Latitude, Longitude
from places.schemas.place import PlaceCreate
from places.schemas.transfer import ImportEntry, ImportItem, ImportPreview, ImportRequest, ImportResult
from places.schemas.visit import VisitCreate
from places.services import collections, places, visits
from places.services.catalog import Catalog, PlaceEntry, VisitEntry, load_catalog
from places.services.errors import InvalidRequestError
from places.services.geo import distance_m
from places.services.text import fold

MAX_IMPORT_BYTES = 20 * 1024 * 1024
# Takeout translates the headers of saved lists into the language of the account.
_TITLE_HEADERS = {"title", "titel", "titre", "titolo", "titulo"}
_NOTE_HEADERS = {"note", "notiz", "nota"}
_COMMENT_HEADERS = {"comment", "kommentar", "commentaire", "commento", "comentario"}


class _Location(BaseModel):
    name: str = ""
    address: str = ""


class _Properties(BaseModel):
    location: _Location = _Location()
    date: str = ""
    five_star_rating_published: int | None = None
    review_text_published: str = ""


class _Geometry(BaseModel):
    coordinates: tuple[Longitude, Latitude]


class _Feature(BaseModel):
    geometry: _Geometry
    properties: _Properties


def preview(catalog: Catalog, content: bytes) -> ImportPreview:
    """Read a file from Google Takeout without storing anything."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InvalidRequestError("This is not a text file. Unpack the archive from Google first.") from error
    result = _read_geojson(text) if text.lstrip().startswith("{") else _read_list(text)
    for entry in result.entries:
        if entry.lat is not None and entry.lon is not None:
            similar = places.find_similar(catalog, entry.name, entry.lat, entry.lon)
            same = next((place.name for place in similar if fold(place.name) == fold(entry.name)), None)
            entry.existing_place = same
            entry.similar_place = similar[0].name if similar and not same else None
    return result


def _read_geojson(text: str) -> ImportPreview:
    try:
        features = json.loads(text)["features"]
        if not isinstance(features, list):
            raise TypeError
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise InvalidRequestError("This is not a places or reviews file from Google") from error
    entries = []
    for raw in features:
        try:
            feature = _Feature.model_validate(raw)
        except ValidationError:
            continue
        lon, lat = feature.geometry.coordinates
        location = feature.properties.location
        name = location.name.strip() or location.address.split(",")[0].strip()
        # Google writes 0, 0 where it has no position.
        if not name or (lat, lon) == (0, 0):
            continue
        stars = feature.properties.five_star_rating_published
        entries.append(
            ImportEntry(
                name=name,
                address=location.address.replace("\n", ", "),
                lat=lat,
                lon=lon,
                notes=feature.properties.review_text_published,
                stars=stars if stars in range(1, 6) else None,
                visited_on=_day(feature.properties.date) if stars else None,
            )
        )
    is_review = any(entry.stars for entry in entries)
    return ImportPreview(
        kind="reviews" if is_review else "starred", entries=entries, skipped=len(features) - len(entries)
    )


def _read_list(text: str) -> ImportPreview:
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as error:
        raise InvalidRequestError("This is not a saved list from Google") from error
    # The description of a list may precede the header.
    header_at = next((i for i, row in enumerate(rows) if row and fold(row[0]) in _TITLE_HEADERS), None)
    if header_at is None:
        raise InvalidRequestError("This is not a saved list from Google")
    header = [fold(name) for name in rows[header_at]]
    note_columns = [i for i, name in enumerate(header) if name in _NOTE_HEADERS | _COMMENT_HEADERS]
    entries = []
    skipped = 0
    for row in rows[header_at + 1 :]:
        if not any(cell.strip() for cell in row):
            continue
        if not row[0].strip():
            skipped += 1
            continue
        notes = "\n".join(row[i].strip() for i in note_columns if i < len(row) and row[i].strip())
        entries.append(
            ImportEntry(
                name=row[0].strip(),
                address="",
                lat=None,
                lon=None,
                notes=notes,
                stars=None,
                visited_on=None,
            )
        )
    return ImportPreview(kind="list", entries=entries, skipped=skipped)


def _day(timestamp: str) -> date | None:
    try:
        return date.fromisoformat(timestamp[:10])
    except ValueError:
        return None


async def apply(session: AsyncSession, user_id: uuid.UUID, request: ImportRequest) -> ImportResult:
    """Store confirmed entries, all or none. Those already there change nothing, so an import can be repeated.

    Only the same name at the same spot counts as already there. Merging merely similar ones would file the review of
    one restaurant under its neighbour; the preview points them out instead.
    """
    await begin_write(session)
    # Loaded once and kept up to date here, because loading it for every entry takes minutes for a large file.
    catalog = await load_catalog(session, user_id)
    by_name: dict[str, list[PlaceEntry]] = defaultdict(list)
    for entry in catalog.places.values():
        by_name[fold(entry.place.name)].append(entry)
    categories = {category.id: category for category in catalog.categories}

    result = ImportResult(places_added=0, visits_added=0, unchanged=0)
    place_ids = []
    for item in request.items:
        namesakes = by_name[fold(item.name)]
        entry = _same(namesakes, item.lat, item.lon)
        known = entry is not None
        if entry is None:
            place = await places.store_place(session, _new_place(item))
            entry = PlaceEntry(place=place, category=categories[item.category_id], user_id=user_id)
            namesakes.append(entry)
            result.places_added += 1
        place_ids.append(entry.place.id)
        if item.status == "visited" and not _is_known(entry, item):
            # Notes of a review belong to the visit; other notes are about the place.
            notes = item.notes if item.stars else ""
            data = VisitCreate(visited_on=item.visited_on, notes=notes, my_rating=item.stars)
            visit, merged = await visits.store_visit(session, user_id, entry.place.id, data)
            _remember(entry, visit, item.stars, merged=merged)
            result.visits_added += 1
        elif known:
            result.unchanged += 1
    if request.collection:
        await _collect(session, catalog, request.collection, place_ids)
    await session.commit()
    return result


def _same(namesakes: list[PlaceEntry], lat: float, lon: float) -> PlaceEntry | None:
    near = [(distance_m(lat, lon, entry.place.lat, entry.place.lon), i) for i, entry in enumerate(namesakes)]
    distance, index = min(near, default=(float("inf"), 0))
    return namesakes[index] if distance <= places.SIMILAR_WITHIN_M else None


def _remember(entry: PlaceEntry, visit: Visit, stars: int | None, *, merged: bool) -> None:
    """Add a visit just stored to the loaded data, so that later entries of the same file see it."""
    stored = next((v for v in entry.visits if v.visit.id == visit.id), None) if merged else None
    if stored is None:
        stored = VisitEntry(visit=visit)
        entry.visits.append(stored)
    if stars is not None:
        stored.ratings.append(Rating(visit_id=visit.id, user_id=entry.user_id, stars=stars))


def _new_place(item: ImportItem) -> PlaceCreate:
    return PlaceCreate(
        name=item.name,
        lat=item.lat,
        lon=item.lon,
        address=item.address,
        category_id=item.category_id,
        tags=item.tags,
        notes="" if item.stars else item.notes,
    )


def _is_known(entry: PlaceEntry, item: ImportItem) -> bool:
    """Tell whether the visit is stored already. "Been there" without details adds nothing to a visited place."""
    if item.stars is None and item.visited_on is None:
        return bool(entry.visits)
    return any(
        visit.visit.visited_on == item.visited_on and (item.stars is None or visit.stars_by(entry.user_id))
        for visit in entry.visits
    )


async def _collect(session: AsyncSession, catalog: Catalog, name: str, place_ids: list[uuid.UUID]) -> None:
    collection = next((c for c in catalog.collections if fold(c.name) == fold(name)), None)
    if collection is None:
        collection = await collections.store_collection(session, CollectionCreate(name=name))
    await collections.store_places(session, collection.id, add=place_ids)
