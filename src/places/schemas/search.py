"""Schemas for searching places. REST and MCP share them, so both have the same filters."""

from datetime import date
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from places.schemas.common import PRICE_SCALE, Latitude, Longitude, Moment, PriceLevel, TravelMode
from places.schemas.place import PlaceSummary

# The limits of the travel-time server.
MAX_MINUTES = {"transit": 60, "walk": 120, "bike": 120, "car": 120}


def _as_list(value: object) -> object:
    """Accept a single value where a list belongs. Agents often send it that way."""
    return [value] if isinstance(value, str | int) else value


_Loose = BeforeValidator(_as_list)


class SortBy(StrEnum):
    """Order of the results."""

    AUTO = "auto"
    TRAVEL_TIME = "travel_time"
    DISTANCE = "distance"
    RATING = "rating"
    LAST_VISIT = "last_visit"
    NAME = "name"
    COLLECTION = "collection"


class SearchParams(BaseModel):
    """Filters for places. All of them can be combined."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        str, Field(max_length=200, description="Words in names, addresses, tags, notes, visit notes or dishes.")
    ] = ""
    category: Annotated[list[str], _Loose] = Field(
        default=[], description="Category names or ids; any of them matches."
    )
    tags: Annotated[list[str], _Loose] = Field(default=[], description="All of them must match. A cuisine is a tag.")
    collection: str | None = Field(default=None, description="Name or id of a collection.")
    min_rating: float | None = Field(default=None, ge=1, le=5, description="Lowest average rating.")
    price: Annotated[list[PriceLevel], _Loose] = Field(
        default=[],
        description=f"{PRICE_SCALE} Any of them matches, unknown never.",
    )
    liked: bool | None = Field(default=None, description="Whether the current user liked it on their last rated visit.")
    visited: bool | None = Field(default=None, description="false gives the places to explore: those without a visit.")
    needs_review: bool | None = Field(
        default=None, description="Whether something about the entry is open: a doubt, other hours elsewhere, a match."
    )
    include_closed: bool = Field(
        default=False,
        description="Keep places that are closed for good. A text or needs_review also finds them.",
    )
    last_visit_before: date | None = None
    last_visit_after: date | None = None
    open_now: bool = Field(default=False, description="Only places that are open now, or at open_at if given.")
    open_at: Moment | None = Field(
        default=None, description="Only places open at this time; also the departure time for travel times."
    )
    include_unknown_hours: bool = Field(default=False, description="Keep places whose opening hours are unknown.")
    area: Annotated[
        str | None,
        Field(
            max_length=200,
            description="City, region or country: only places within its borders. A name, or an id like relation/123. "
            "Better than an origin with radius_m for questions such as what there is in a city.",
        ),
    ] = None
    lat: Latitude | None = Field(default=None, description="Origin latitude.")
    lon: Longitude | None = Field(default=None, description="Origin longitude.")
    origin: Annotated[
        str | None, Field(max_length=200, description="Origin as a name or address, instead of lat and lon.")
    ] = None
    radius_m: float | None = Field(
        default=None,
        gt=0,
        le=20_000_000,
        description="Straight-line radius in metres. With mode and max_minutes, being within either is enough.",
    )
    mode: TravelMode | None = Field(default=None, description="transit covers bus, train and ferry.")
    max_minutes: int | None = Field(default=None, ge=1, description="At most 60 for transit, 120 otherwise.")
    sort: SortBy = SortBy.AUTO

    @model_validator(mode="after")
    def _origin_is_complete(self) -> Self:
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon belong together")
        if self.lat is not None and self.origin:
            raise ValueError("give either lat and lon or origin, not both")
        if (self.mode is None) != (self.max_minutes is None):
            raise ValueError("mode and max_minutes belong together")
        needs_origin = self.radius_m or self.mode or self.sort in {SortBy.DISTANCE, SortBy.TRAVEL_TIME}
        if needs_origin and self.lat is None and not self.origin:
            raise ValueError("radius_m, mode and sorting by distance need an origin")
        if self.sort is SortBy.TRAVEL_TIME and not self.mode:
            raise ValueError("sorting by travel time needs mode and max_minutes")
        if self.sort is SortBy.COLLECTION and not self.collection:
            raise ValueError("sorting by collection order needs a collection")
        if self.mode and self.max_minutes and self.max_minutes > MAX_MINUTES[self.mode]:
            raise ValueError(f"max_minutes must be at most {MAX_MINUTES[self.mode]} for {self.mode}")
        return self


class TravelInfo(BaseModel):
    """Travel time to a place."""

    minutes: int
    borderline: bool = Field(description="Slightly over the limit, but within the error of a reused search.")


class PlaceResult(PlaceSummary):
    """A place found by a search."""

    open_at_requested_time: bool | None = Field(
        default=None, description="Only with open_at, while open_now is always about this moment."
    )
    distance_m: int | None = None
    travel: TravelInfo | None = None
    within_radius: bool | None = None
    within_minutes: bool | None = None
    time_unknown: bool = Field(default=False, description="Could be within max_minutes, but no route was calculated.")


class OriginUsed(BaseModel):
    """Where distances were measured from."""

    name: str | None
    lat: float
    lon: float
    alternatives: list[str] = Field(description="Other matches for the name, in case the first one is wrong.")


class SearchResponse(BaseModel):
    """Places that match, and how the answer came about."""

    results: list[PlaceResult]
    outside: list[PlaceResult] = Field(description="Match everything but the distance or time limit. On request only.")
    origin: OriginUsed | None = None
    unknown_hours: int = Field(
        default=0,
        description="How many more would match with include_unknown_hours. With max_minutes: known to be in reach.",
    )
    travel_unavailable: bool = Field(default=False, description="No travel time could be calculated at all.")
    notes: list[str] = []
    attribution: str | None = None
