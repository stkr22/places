"""Address lookup with the Transitous geocoder."""

import logging
from collections import OrderedDict

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from places import metrics
from places.config import get_settings
from places.schemas.lookup import Candidate

logger = logging.getLogger(__name__)

_CACHE_SIZE = 500
_MAX_CANDIDATES = 8
_TIMEOUT_SECONDS = 8
# How strongly results close to the user's places win over equally named ones elsewhere.
_BIAS = 5


class GeocoderUnavailableError(Exception):
    """The lookup service did not answer. The message is meant for the user."""


def user_agent() -> str:
    """Return how the app introduces itself to the lookup services."""
    contact = get_settings().GEOCODER_CONTACT
    return f"places (+{contact})" if contact else "places"


class _Area(BaseModel):
    name: str
    default: bool = False


class _Match(BaseModel):
    type: str
    name: str
    lat: float
    lon: float
    street: str | None = None
    house_number: str | None = Field(default=None, alias="houseNumber")
    zip: str | None = None
    tz: str | None = None
    areas: list[_Area] = []

    def address(self) -> str:
        street = " ".join(filter(None, (self.street, self.house_number)))
        if not street and self.type == "ADDRESS":
            street = self.name
        city = next((area.name for area in self.areas if area.default), "")
        return ", ".join(filter(None, (street, " ".join(filter(None, (self.zip, city))))))


_MATCHES = TypeAdapter(list[_Match])


class Geocoder:
    """Turns names and addresses into coordinates."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        """Create the client; ``transport`` replaces the network in tests."""
        self._transport = transport
        self._cache: OrderedDict[tuple[str, tuple[float, float] | None], list[Candidate]] = OrderedDict()

    async def lookup(self, text: str, near: tuple[float, float] | None = None) -> list[Candidate]:
        """Return matches, best first. ``near`` prefers those close to this point."""
        text = " ".join(text.split())
        # A rough position is enough for the preference, reveals less, and makes the cache useful.
        near = (round(near[0], 1), round(near[1], 1)) if near else None
        key = (text.casefold(), near)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        found = await self._request(text, near)
        self._cache[key] = found
        if len(self._cache) > _CACHE_SIZE:
            self._cache.popitem(last=False)
        return found

    async def _request(self, text: str, near: tuple[float, float] | None) -> list[Candidate]:
        params: dict[str, str | int] = {"text": text}
        if near:
            params |= {"place": f"{near[0]},{near[1]}", "placeBias": _BIAS}
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=_TIMEOUT_SECONDS) as client:
                response = await client.get(
                    get_settings().GEOCODER_URL, params=params, headers={"User-Agent": user_agent()}
                )
                response.raise_for_status()
            matches = _MATCHES.validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as error:
            metrics.DEPENDENCY_FAILURES.labels("geocoder").inc()
            logger.warning("Address lookup failed: %s", type(error).__name__)
            raise GeocoderUnavailableError("The address lookup doesn't answer right now") from error
        unique: dict[tuple[str, str], Candidate] = {}
        for match in matches:
            candidate = Candidate(
                name=match.name, address=match.address(), lat=match.lat, lon=match.lon, timezone=match.tz or ""
            )
            unique.setdefault((candidate.name, candidate.address), candidate)
        return list(unique.values())[:_MAX_CANDIDATES]


_geocoder: Geocoder | None = None


def get_geocoder() -> Geocoder:
    """Return the process-wide geocoder."""
    global _geocoder  # noqa: PLW0603 - intentional lazy singleton
    if _geocoder is None:
        _geocoder = Geocoder()
    return _geocoder
