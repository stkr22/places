"""Borders of cities, regions and countries, from OpenStreetMap by way of Nominatim."""

import logging
import re
from collections import OrderedDict
from collections.abc import Iterable, Iterator
from itertools import pairwise
from typing import Literal

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from places import metrics
from places.config import get_settings
from places.services.geocode import GeocoderUnavailableError, user_agent

logger = logging.getLogger(__name__)

_CACHE_SIZE = 200
_MAX_RESULTS = 10
_TIMEOUT_SECONDS = 8
# In degrees, about 50 metres: nobody notices, and a city's border shrinks to some kilobytes.
_SIMPLIFY = 0.0005
# How far around the point results are preferred, in degrees.
_BIAS = 1
_BANDS = 500
_ID = re.compile(r"(relation|way)/(\d{1,19})")

type _Position = tuple[float, float]
type _Ring = list[_Position]


class _Polygon(BaseModel):
    type: Literal["Polygon"]
    coordinates: list[_Ring]

    def rings(self) -> Iterable[_Ring]:
        return self.coordinates


class _MultiPolygon(BaseModel):
    type: Literal["MultiPolygon"]
    coordinates: list[list[_Ring]]

    def rings(self) -> Iterable[_Ring]:
        return (ring for polygon in self.coordinates for ring in polygon)


class _Other(BaseModel):
    """A point or a line, which has no inside."""

    type: Literal["Point", "LineString", "MultiLineString", "MultiPoint", "GeometryCollection"]


class _Result(BaseModel):
    osm_type: str
    osm_id: int
    category: str
    name: str
    display_name: str
    geojson: _Polygon | _MultiPolygon | _Other


_RESULTS = TypeAdapter(list[_Result])


class Area:
    """A city, region or country with its borders."""

    def __init__(self, area_id: str, name: str, full_name: str, rings: Iterable[_Ring]) -> None:
        """Sort the edges by latitude: a country has tens of thousands, and every place is checked against them."""
        self.id = area_id
        self.name = name
        self.full_name = full_name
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


class BorderLookup:
    """Finds areas and remembers them, as the public server asks for as few requests as possible."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        """Create the client; ``transport`` replaces the network in tests."""
        self._transport = transport
        self._cache: OrderedDict[str, Area | None] = OrderedDict()

    async def around(self, name: str, lat: float, lon: float) -> Area | None:
        """Return the area with this name that the point lies in. A street or a restaurant has none."""
        key = f"{name.casefold()} {lat:.2f} {lon:.2f}"
        if key not in self._cache:
            box = f"{lon - _BIAS},{lat - _BIAS},{lon + _BIAS},{lat + _BIAS}"
            areas = await self._search(name, {"viewbox": box})
            self._remember(key, next((area for area in areas if area.contains(lat, lon)), None))
        return self._cache[key]

    async def find(self, area: str) -> Area | None:
        """Return an area by its id, or else the best known one with this name."""
        key = " ".join(area.split()).casefold()
        if key not in self._cache:
            if match := _ID.fullmatch(key):
                areas = await self._request("lookup", {"osm_ids": f"{match[1][0].upper()}{match[2]}"})
            else:
                areas = await self._search(area, {})
            self._remember(key, next(areas, None))
        return self._cache[key]

    def _remember(self, key: str, area: Area | None) -> None:
        self._cache[key] = area
        if area:
            # The search that follows a choice asks for the id.
            self._cache[area.id] = area
        while len(self._cache) > _CACHE_SIZE:
            self._cache.popitem(last=False)

    async def _search(self, name: str, params: dict[str, str]) -> Iterator[Area]:
        return await self._request("search", {"q": name, "limit": str(_MAX_RESULTS), **params})

    async def _request(self, path: str, params: dict[str, str]) -> Iterator[Area]:
        params |= {"format": "jsonv2", "polygon_geojson": "1", "polygon_threshold": f"{_SIMPLIFY}"}
        url = f"{get_settings().BORDERS_URL.rstrip('/')}/{path}"
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=_TIMEOUT_SECONDS) as client:
                response = await client.get(url, params=params, headers={"User-Agent": user_agent()})
                response.raise_for_status()
            results = _RESULTS.validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as error:
            metrics.DEPENDENCY_FAILURES.labels("borders").inc()
            logger.warning("Lookup of borders failed: %s", type(error).__name__)
            raise GeocoderUnavailableError("The lookup of borders doesn't answer right now") from error
        return (
            Area(f"{result.osm_type}/{result.osm_id}", result.name, result.display_name, result.geojson.rings())
            for result in results
            # Buildings and parks have an outline as well, but nobody means those by "in".
            if result.category in {"boundary", "place"} and not isinstance(result.geojson, _Other)
        )


_lookup: BorderLookup | None = None


def get_border_lookup() -> BorderLookup:
    """Return the process-wide lookup."""
    global _lookup  # noqa: PLW0603 - intentional lazy singleton
    if _lookup is None:
        _lookup = BorderLookup()
    return _lookup
