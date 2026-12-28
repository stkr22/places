"""Borders of cities, regions and countries, from OpenStreetMap by way of Nominatim."""

import logging
import re
from collections.abc import Iterable
from datetime import datetime
from itertools import batched, pairwise
from typing import Literal

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy.orm import defer
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places import metrics
from places.config import get_settings
from places.db import begin_write
from places.models import Area
from places.models.base import utcnow
from places.services import kinds
from places.services.geocode import GeocoderUnavailableError, user_agent
from places.services.text import fold

logger = logging.getLogger(__name__)

# Areas that were found and not stored yet.
_MAX_FOUND = 50
_MAX_SHAPES = 50
_MAX_RESULTS = 10
# The most that Nominatim takes at once.
_MAX_IDS = 50
# Reloading asks for many borders at once.
_TIMEOUT_SECONDS = 20
# In degrees, about 50 metres: nobody notices, and a city's border shrinks to some kilobytes.
_SIMPLIFY = 0.0005
_BANDS = 500
_ID = re.compile(r"(relation|way)/\d{1,19}")

type _Position = tuple[float, float]
type _Ring = list[_Position]


class _Polygon(BaseModel):
    type: Literal["Polygon"]
    coordinates: list[_Ring]

    def rings(self) -> list[_Ring]:
        return self.coordinates


class _MultiPolygon(BaseModel):
    type: Literal["MultiPolygon"]
    coordinates: list[list[_Ring]]

    def rings(self) -> list[_Ring]:
        return [ring for polygon in self.coordinates for ring in polygon]


class _Other(BaseModel):
    """A point or a line, which has no inside."""

    type: Literal["Point", "LineString", "MultiLineString", "MultiPoint", "GeometryCollection"]


class _Result(BaseModel):
    osm_type: str
    osm_id: int
    category: str
    name: str
    display_name: str
    addresstype: str = ""
    geojson: _Polygon | _MultiPolygon | _Other


_RESULTS = TypeAdapter(list[_Result])


class Shape:
    """Tells what lies within borders."""

    def __init__(self, rings: Iterable[_Ring]) -> None:
        """Sort the edges by latitude: a country has tens of thousands, and every place is checked against them."""
        edges = [edge for ring in rings for edge in pairwise(ring)]
        lats = [lat for (_, lat), _ in edges]
        self._south = min(lats, default=0)
        self._north = max(lats, default=0)
        self._bands: dict[int, list[tuple[_Position, _Position]]] = {}
        for edge in edges:
            (_, lat1), (_, lat2) = edge
            for band in range(self._band(min(lat1, lat2)), self._band(max(lat1, lat2)) + 1):
                self._bands.setdefault(band, []).append(edge)

    def contains(self, lat: float, lon: float) -> bool:
        """Count the borders to the east of the point: an odd number means inside, also with holes and islands."""
        if not self._south <= lat <= self._north:
            return False
        inside = False
        for (lon1, lat1), (lon2, lat2) in self._bands.get(self._band(lat), []):
            if (lat1 > lat) != (lat2 > lat) and lon < lon1 + (lat - lat1) / (lat2 - lat1) * (lon2 - lon1):
                inside = not inside
        return inside

    def _band(self, lat: float) -> int:
        height = self._north - self._south
        return int((lat - self._south) / height * _BANDS) if height else 0


class BorderClient:
    """Asks the public server, which wants as few requests as possible."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        """Create the client; ``transport`` replaces the network in tests."""
        self._transport = transport
        # What a search offered, so that the choice needs no second request.
        self._found: dict[str, Area] = {}

    async def search(self, name: str, languages: str = "") -> list[Area]:
        """Return areas with this name, best known first."""
        areas = await self._request("search", {"q": name, "limit": str(_MAX_RESULTS)}, languages)
        if len(self._found) + len(areas) > _MAX_FOUND:
            self._found.clear()
        self._found |= {area.id: area for area in areas}
        return areas

    async def by_id(self, area_id: str) -> Area | None:
        """Return the area with this id, from the last searches if possible."""
        if area_id in self._found:
            # A copy, because storing it ties the object to a database session.
            return Area(**self._found[area_id].model_dump())
        return next(iter(await self.by_ids([area_id])), None)

    async def by_ids(self, ids: Iterable[str], languages: str = "") -> list[Area]:
        """Return the areas with these ids that still exist."""
        found: list[Area] = []
        for some in batched(ids, _MAX_IDS, strict=False):
            short = ",".join(f"{kind[0].upper()}{number}" for kind, number in (area_id.split("/") for area_id in some))
            found += await self._request("lookup", {"osm_ids": short}, languages)
        return found

    async def _request(self, path: str, params: dict[str, str], languages: str) -> list[Area]:
        params |= {"format": "jsonv2", "polygon_geojson": "1", "polygon_threshold": f"{_SIMPLIFY}"}
        headers = {"User-Agent": user_agent()}
        if languages:
            # Otherwise every area has the name that is used there.
            headers["Accept-Language"] = languages
        url = f"{get_settings().BORDERS_URL.rstrip('/')}/{path}"
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=_TIMEOUT_SECONDS) as client:
                response = await client.get(url, params=params, headers=headers)
                response.raise_for_status()
            results = _RESULTS.validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as error:
            metrics.DEPENDENCY_FAILURES.labels("borders").inc()
            logger.warning("Lookup of borders failed: %s", type(error).__name__)
            raise GeocoderUnavailableError("The lookup of borders doesn't answer right now") from error
        return [
            Area(
                id=f"{result.osm_type}/{result.osm_id}",
                name=result.name,
                full_name=result.display_name,
                kind=kinds.label(result.addresstype),
                rings=result.geojson.rings(),
                fetched_at=utcnow(),
            )
            for result in results
            # Buildings and parks have an outline as well, but nobody means those by "in".
            if result.category in {"boundary", "place"} and not isinstance(result.geojson, _Other)
        ]


_client: BorderClient | None = None
_shapes: dict[tuple[str, datetime], Shape] = {}


def get_border_client() -> BorderClient:
    """Return the process-wide client."""
    global _client  # noqa: PLW0603 - intentional lazy singleton
    if _client is None:
        _client = BorderClient()
    return _client


def shape_of(area: Area) -> Shape:
    """Return the shape of an area; it is kept, because preparing a country takes longer than searching in it."""
    key = (area.id, area.fetched_at)
    if key not in _shapes:
        if len(_shapes) >= _MAX_SHAPES:
            _shapes.clear()
        _shapes[key] = Shape(area.rings)
    return _shapes[key]


async def search_areas(text: str, languages: str = "") -> list[Area]:
    """Return areas with this name to choose from. Only the one that is then used gets stored."""
    return await get_border_client().search(text, languages)


async def find_area(session: AsyncSession, text: str) -> Area | None:
    """Return an area by its id, or else by name: the one that was used before, or the best known."""
    text = text.strip()
    if _ID.fullmatch(text):
        stored = await session.get(Area, text)
        if stored is not None:
            return stored
        found = await get_border_client().by_id(text)
        # Chosen by hand, so from now on the name alone means this one.
        return await _store(session, found, alias=found.name) if found else None
    known = await _known_as(session, text)
    if len(known) == 1:
        return known[0]
    found = await get_border_client().search(text)
    return await _store(session, found[0], alias=text) if found else None


async def list_areas(session: AsyncSession) -> list[Area]:
    """Return the stored areas by name."""
    # Without the rings, which can be megabytes and are not part of any list.
    rows = await session.exec(select(Area).options(defer(col(Area.rings))))  # ty: ignore[invalid-argument-type]
    return sorted(rows.all(), key=lambda area: fold(area.full_name))


async def reload_areas(session: AsyncSession, languages: str = "") -> list[Area]:
    """Fetch the borders of all stored areas again. One that no longer exists keeps its old ones."""
    ids = (await session.exec(select(Area.id))).all()
    # Ends the reading: no transaction stays open while the server thinks.
    await session.commit()
    if ids:
        for area in await get_border_client().by_ids(ids, languages):
            await _store(session, area)
    return await list_areas(session)


async def _known_as(session: AsyncSession, name: str) -> list[Area]:
    # The rings of all areas are too much to read for a comparison of names.
    names = (await session.exec(select(Area.id, Area.aliases))).all()
    ids = [area_id for area_id, aliases in names if fold(name) in aliases]
    if not ids:
        return []
    return list((await session.exec(select(Area).where(col(Area.id).in_(ids)))).all())


async def _store(session: AsyncSession, area: Area, alias: str = "") -> Area:
    await session.commit()
    await begin_write(session)
    stored = await session.get(Area, area.id, populate_existing=True) or area
    stored.name, stored.full_name, stored.kind = area.name, area.full_name, area.kind
    stored.rings, stored.fetched_at = area.rings, area.fetched_at
    if alias and fold(alias) not in stored.aliases:
        stored.aliases = [*stored.aliases, fold(alias)]
    session.add(stored)
    await session.commit()
    return stored
