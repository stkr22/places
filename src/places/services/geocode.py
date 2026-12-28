"""Address lookup with the Transitous geocoder."""

import logging
from collections import OrderedDict

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from places import metrics
from places.config import get_settings
from places.schemas.lookup import Candidate
from places.services import kinds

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


# Levels of OpenStreetMap's borders.
_COUNTRY = 2
_STATE = 4


class _Area(BaseModel):
    name: str
    level: float = Field(default=0, alias="adminLevel")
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
    category: str = ""
    modes: list[str] = []

    def kind(self) -> str:
        if self.type == "ADDRESS":
            return "Address" if self.house_number else "Street"
        return kinds.stop_label(self.modes) if self.type == "STOP" else kinds.label(self.category)

    def address(self) -> str:
        if self.type == "PLACE" and kinds.is_area(self.category):
            return self._surroundings()
        street = " ".join(filter(None, (self.street, self.house_number)))
        if not street and self.type == "ADDRESS":
            street = self.name
        city = next((area.name for area in self.areas if area.default), "")
        return ", ".join(filter(None, (street, " ".join(filter(None, (self.zip, city))))))

    def _surroundings(self) -> str:
        """Tell cities of the same name apart. The zip code would only be that of their centre."""
        own = [area.level for area in self.areas if area.name == self.name]
        # The middle of a state lies in some town, and the state itself may go by its local name.
        own = {"state": [_STATE], "country": [_COUNTRY]}.get(self.category, own)
        city = next((area.level for area in self.areas if area.default), 0)
        around = [area for area in self.areas if (area.level < max(own) if own else area.level <= city)]
        around.sort(key=lambda area: -area.level)
        # The closest one, the state and the country: some countries have six levels.
        names = [area.name for i, area in enumerate(around) if i == 0 or area.level in {_COUNTRY, _STATE}]
        return ", ".join(dict.fromkeys(names))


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
        unique: dict[tuple[str, str, str], Candidate] = {}
        for match in matches:
            candidate = Candidate(
                name=match.name,
                kind=match.kind(),
                address=match.address(),
                lat=match.lat,
                lon=match.lon,
                timezone=match.tz or "",
            )
            unique.setdefault((candidate.name, candidate.kind, candidate.address), candidate)
        return list(unique.values())[:_MAX_CANDIDATES]


_geocoder: Geocoder | None = None


def get_geocoder() -> Geocoder:
    """Return the process-wide geocoder."""
    global _geocoder  # noqa: PLW0603 - intentional lazy singleton
    if _geocoder is None:
        _geocoder = Geocoder()
    return _geocoder
