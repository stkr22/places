"""OpenStreetMap as a provider, through an Overpass server."""

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from places.schemas.provider import DuePlace, ProviderHours, ProviderReport, ProviderValues
from places.services.geo import distance_m
from places.worker.matching import SEARCH_WITHIN_M, Entry, choose
from places.worker.osm_hours import parse_hours
from places.worker.provider import ProviderUnavailableError

# An entry is a place if it has one of these; streets and bus stops have names too.
_KINDS = ("amenity", "shop", "tourism", "leisure", "craft", "historic", "office", "club", "healthcare", "natural")
_GONE = ("disused", "abandoned", "was", "demolished", "razed", "removed")
_NAMES = ("name", "official_name", "short_name", "alt_name", "brand")
_ID = re.compile(r"(node|way|relation)/(\d+)")
_QUERY_SECONDS = 25
_MAX_TAGS = 10
_OSM_BEGAN = datetime(2004, 1, 1, tzinfo=UTC)


class _Point(BaseModel):
    lat: float
    lon: float


class _Element(BaseModel):
    type: str
    id: int
    lat: float | None = None
    lon: float | None = None
    center: _Point | None = None
    tags: dict[str, str] = {}
    # The last edit.
    timestamp: datetime | None = None

    @property
    def external_id(self) -> str:
        return f"{self.type}/{self.id}"

    def distance(self, place: DuePlace) -> float:
        if self.center:
            return distance_m(place.lat, place.lon, self.center.lat, self.center.lon)
        if self.lat is None or self.lon is None:
            return float("inf")
        return distance_m(place.lat, place.lon, self.lat, self.lon)


class _Answer(BaseModel):
    elements: list[_Element]
    # Overpass reports a timeout here, with status 200 and an incomplete list.
    remark: str = ""


class OsmProvider:
    """Finds places in OpenStreetMap."""

    name = "osm"

    def __init__(self, client: httpx.AsyncClient, url: str) -> None:
        """Use the given client, which names us to the server."""
        self._client = client
        self._url = url

    async def check(self, places: Sequence[DuePlace]) -> dict[uuid.UUID, ProviderReport]:
        """Find the entries of the places, and fetch their values."""
        elements = await self._query(places)
        return {place.id: _report(place, elements) for place in places}

    async def _query(self, places: Sequence[DuePlace]) -> list[_Element]:
        parts = []
        for place in places:
            linked = _ID.fullmatch(place.external_id)
            if linked:
                parts.append(f"{linked[1]}({linked[2]});")
            else:
                parts.append(f"nwr(around:{SEARCH_WITHIN_M},{place.lat:.6f},{place.lon:.6f})[name];")
        query = f"[out:json][timeout:{_QUERY_SECONDS}];({''.join(parts)});out meta center;"
        try:
            response = await self._client.post(self._url, data={"data": query}, timeout=_QUERY_SECONDS + 10)
        except httpx.HTTPError as error:
            raise ProviderUnavailableError(f"no answer: {type(error).__name__}") from error
        if response.status_code != httpx.codes.OK:
            wait = response.headers.get("retry-after", "")
            raise ProviderUnavailableError(f"status {response.status_code}", float(wait) if wait.isdecimal() else 0)
        try:
            answer = _Answer.model_validate_json(response.content)
        except ValidationError as error:
            raise ProviderUnavailableError("unreadable answer") from error
        if answer.remark:
            raise ProviderUnavailableError(answer.remark[:200])
        return answer.elements


def _report(place: DuePlace, elements: list[_Element]) -> ProviderReport:
    if place.external_id:
        element = next((e for e in elements if e.external_id == place.external_id), None)
        return _linked(element) if element else ProviderReport(status="not_found", external_id=place.external_id)
    known = {element.external_id: element for element in elements if _kind(element.tags) or _is_gone(element.tags)}
    entries = [
        Entry(external_id, _names(element.tags), _kind(element.tags), element.distance(place))
        for external_id, element in known.items()
    ]
    chosen, doubtful = choose((place.name, *place.other_names), entries)
    if chosen:
        return _linked(known[chosen.external_id])
    if doubtful:
        return ProviderReport(status="unclear", candidates=[entry.candidate() for entry in doubtful])
    return ProviderReport(status="not_found")


def _linked(element: _Element) -> ProviderReport:
    tags = element.tags
    values: dict[str, Any] = {
        "opening_hours": _hours(tags.get("opening_hours", "").strip()),
        "website": tags.get("website") or tags.get("contact:website") or "",
        "phone": (tags.get("phone") or tags.get("contact:phone") or "").split(";")[0],
        "tags": _tags(tags),
        "closed_permanently": _is_gone(tags),
    }
    try:
        checked = ProviderValues.model_validate(values)
    except ValidationError:
        # Anyone can edit OSM. The address is the only value that can be malformed; the rest is still good.
        checked = ProviderValues.model_validate({**values, "website": ""})
    return ProviderReport(
        status="linked",
        external_id=element.external_id,
        values=checked,
        source_url=f"https://www.openstreetmap.org/{element.external_id}",
        # Never the day of this request: the hours would look newer with every refresh.
        source_date=_checked_on(tags) or element.timestamp,
    )


def _hours(text: str) -> ProviderHours | None:
    if not text:
        return None
    try:
        return ProviderHours(text=text[:1000], week=parse_hours(text))
    except ValidationError:
        # More ranges on a day than a week can hold, such as the showings of a cinema.
        return ProviderHours(text=text[:1000])


def _names(tags: dict[str, str]) -> tuple[str, ...]:
    keys = [*_NAMES, *(key for key in tags if re.fullmatch(r"name:[a-zA-Z-]+", key))]
    found = [name.strip() for key in keys for name in tags.get(key, "").split(";") if name.strip()]
    return tuple(dict.fromkeys(found))


def _kind(tags: dict[str, str]) -> str:
    return next((tags[key].replace("_", " ") for key in _KINDS if key in tags), "")


def _is_gone(tags: dict[str, str]) -> bool:
    """Tell whether the entry is kept only as a reminder of a place that has closed."""
    return not _kind(tags) and any(f"{prefix}:{key}" in tags for prefix in _GONE for key in _KINDS)


def _tags(tags: dict[str, str]) -> list[str]:
    cuisines = [cuisine.strip().replace("_", " ") for cuisine in tags.get("cuisine", "").split(";")]
    diets = [diet for diet in ("vegan", "vegetarian") if tags.get(f"diet:{diet}") in {"yes", "only"}]
    return [tag[:100] for tag in (*cuisines, *diets) if tag][:_MAX_TAGS]


def _checked_on(tags: dict[str, str]) -> datetime | None:
    for key in ("check_date:opening_hours", "check_date"):
        try:
            day = datetime.strptime(tags.get(key, ""), "%Y-%m-%d").replace(tzinfo=UTC)
        except ValueError:
            continue
        # A typing error in the year would make the hours newer than anything a person says later.
        if _OSM_BEGAN <= day <= datetime.now(UTC):
            return day
    return None
