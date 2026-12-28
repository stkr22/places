"""Schemas for the MCP tools.

Every character of an answer takes up the agent's context, and small models lose track of long ones. So answers leave
out what is empty and what only the UI needs, ids are short, and lists say how to get the rest.
"""

import re
import uuid
from collections.abc import Mapping
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, SerializerFunctionWrapHandler, model_serializer

from places.schemas.common import OpeningHours, OpenRange, Schema
from places.schemas.place import Closure, PlaceFields, ReviewReason
from places.schemas.provider import HoursVersion
from places.schemas.search import OriginUsed, PlaceResult
from places.schemas.visit import DishRead, VisitRead
from places.services.catalog import PlaceEntry
from places.services.hours import WEEKDAYS

SHORT_ID = 8
_LATEST_VISITS = 5
_CLOSED = "closed"
_RANGE = re.compile(r"(\d{1,2}:\d{2})\s*[-\u2013]\s*(\d{1,2}:\d{2})")


def short(full: uuid.UUID) -> str:
    """Return the part of an id that agents see. It is enough to find the entry again."""
    return full.hex[:SHORT_ID]


class Lean(BaseModel):
    """An answer without its empty fields."""

    @model_serializer(mode="wrap")
    def _without_empty(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        # False and 0 say something, so they stay.
        return {name: value for name, value in handler(self).items() if value is not None and value not in ("", [], {})}


class FoundPlace(Lean):
    """A place in a search result."""

    id: str
    name: str
    category: str | None = None
    address: str | None = None
    tags: list[str] = []
    price_level: int | None = None
    rating: float | None = None
    my_rating: int | None = None
    visits: int | None = None
    last_visit: date | None = None
    liked_dishes: list[str] = []
    open_now: bool | None = None
    open_at_requested_time: bool | None = None
    closed: Closure | Literal["reported"] | None = None
    reopens_on: date | None = None
    flag: str | None = None
    review: list[ReviewReason] = []
    distance_m: int | None = None
    minutes: int | None = None
    time_is: Literal["borderline", "unknown"] | None = None

    @classmethod
    def from_result(cls, result: PlaceResult, *, brief: bool) -> Self:
        """Shorten a search result. A brief one is only good for telling the places apart."""
        travel = result.travel
        found = cls(
            id=short(result.id),
            name=result.name,
            closed=result.closed or ("reported" if result.closed_permanently else None),
            distance_m=result.distance_m,
            minutes=travel.minutes if travel else None,
            time_is="unknown" if result.time_unknown else "borderline" if travel and travel.borderline else None,
        )
        if brief:
            return found
        return found.model_copy(
            update={
                "category": result.category.name,
                "address": result.address,
                "tags": [*result.tags, *result.provider_tags],
                "price_level": result.price_level,
                "rating": result.rating_average,
                "my_rating": result.rating_mine,
                "visits": result.visit_count,
                "last_visit": result.last_visit,
                "liked_dishes": result.liked_dishes,
                "open_now": result.open_now,
                "open_at_requested_time": result.open_at_requested_time,
                "reopens_on": result.reopens_on,
                "flag": result.flag,
                "review": result.review,
            }
        )


class Origin(Lean):
    """Where distances were measured from."""

    name: str | None
    other_matches: list[str]

    @classmethod
    def from_used(cls, origin: OriginUsed) -> Self:
        """Leave out the coordinates."""
        return cls(name=origin.name, other_matches=origin.alternatives)


class FoundPlaces(Lean):
    """The answer to a search."""

    total: int
    places: list[FoundPlace]
    next_offset: int | None = None
    origin: Origin | None = None
    notes: list[str] = []
    attribution: str | None = None


class FoundVisit(Lean):
    """A visit. The place is left out where it is clear."""

    id: str
    place: str | None = None
    place_id: str | None = None
    date: str
    notes: str
    companions: list[str]
    dishes: list[LeanDish]
    spent: str | None
    my_rating: int | None
    other_ratings: dict[str, int]

    @classmethod
    def from_read(cls, visit: VisitRead, place: str | None = None) -> Self:
        """Shorten a visit."""
        return cls(
            id=short(visit.id),
            place=place,
            place_id=short(visit.place_id) if place else None,
            date=visit.visited_on.isoformat() if visit.visited_on else "unknown",
            notes=visit.notes,
            companions=visit.companions,
            dishes=[LeanDish(**dish.model_dump()) for dish in visit.dishes],
            spent=f"{visit.spent:g} {visit.currency}" if visit.spent is not None else None,
            my_rating=visit.my_rating,
            other_ratings={rating.user_name: rating.stars for rating in visit.ratings if not rating.mine},
        )


class LeanDish(DishRead, Lean):
    """A dish."""


class FoundVisits(Lean):
    """The answer to a search for visits."""

    total: int
    visits: list[FoundVisit]
    next_offset: int | None = None


class LoggedVisit(FoundVisit):
    """A visit after logging it."""

    merged: bool = False


class HoursView(Lean):
    """Opening hours from one source."""

    source: str
    checked: date | None
    week: dict[str, str]
    text: str
    page: str

    @classmethod
    def from_version(cls, version: HoursVersion) -> Self:
        """Shorten opening hours."""
        week = week_as_text(version.week.model_dump()) if version.week else {}
        return cls(
            source=version.source,
            checked=version.as_of.date() if version.as_of else None,
            week=week,
            text="" if week else version.text,
            page=version.source_url,
        )


class MatchChoice(Lean):
    """An entry in OpenStreetMap that may be the place."""

    osm_id: str
    name: str
    detail: str
    distance_m: int


class PlaceDetails(FoundPlace):
    """What an agent can use about one place."""

    lat: float
    lon: float
    timezone: str
    notes: str
    hours: HoursView | None
    hours_note: str
    # Only where they contradict the ones in use.
    other_hours: list[HoursView]
    osm_choices: list[MatchChoice]
    website: str
    phone: str
    reservation_url: str
    reservation_hint: str
    description: str
    collections: list[str]
    photos: int
    google_maps: str
    apple_maps: str
    reviews_url: str
    latest_visits: list[FoundVisit]


def latest(visits: list[VisitRead]) -> list[FoundVisit]:
    """Return the newest visits. Those without any detail are already in the count."""
    telling = [v for v in visits if v.visited_on or v.notes or v.dishes or v.ratings or v.companions]
    return [FoundVisit.from_read(visit) for visit in telling[:_LATEST_VISITS]]


def osm_choices(entry: PlaceEntry) -> list[MatchChoice]:
    """Return the entries to choose from, if the choice is open."""
    if "match" not in entry.review:
        return []
    return [
        MatchChoice(
            osm_id=candidate["external_id"],
            name=candidate["name"],
            detail=candidate.get("detail", ""),
            distance_m=candidate["distance_m"],
        )
        for match in entry.matches
        for candidate in match.candidates
    ]


def week_as_text(week: Mapping[str, list[dict[str, str]]]) -> dict[str, str]:
    """Write opening hours the way agents read and send them."""
    return {day: ", ".join(f"{r['open']}-{r['close']}" for r in week.get(day, [])) or _CLOSED for day in WEEKDAYS}


def _ranges(value: str) -> str:
    """Check the hours of a day."""
    parse_ranges(value)
    return value


def parse_ranges(value: str) -> list[OpenRange]:
    """Read the hours of a day."""
    if value.strip().lower() == _CLOSED:
        return []
    matches = [_RANGE.fullmatch(part.strip()) for part in value.split(",")]
    if not all(matches):
        raise ValueError('must look like "09:00-14:00, 18:00-23:00", or be "closed"')
    return [OpenRange(open=match[1], close=match[2]) for match in matches if match]


DayHours = Annotated[str, AfterValidator(_ranges)]


class AgentHours(Schema):
    """Opening hours per weekday, such as "09:00-14:00, 18:00-01:00" or "closed"."""

    mon: DayHours | None = None
    tue: DayHours | None = None
    wed: DayHours | None = None
    thu: DayHours | None = None
    fri: DayHours | None = None
    sat: DayHours | None = None
    sun: DayHours | None = None

    def given(self) -> dict[str, list[dict[str, str]]]:
        """Return the days that were given, as the API stores them."""
        days = self.model_dump(exclude_none=True)
        return {day: [entry.model_dump() for entry in parse_ranges(text)] for day, text in days.items()}

    def whole_week(self) -> OpeningHours:
        """Return all seven days. A forgotten one would otherwise be stored as closed."""
        missing = [day for day in WEEKDAYS if getattr(self, day) is None]
        if missing:
            raise ValueError(f'{", ".join(missing)} missing: give all seven days, "closed" where it is')
        return OpeningHours.model_validate(self.given())


class AgentPlaceFields(PlaceFields):
    """What can be set on a place."""

    # Not the format of the API: ranges as text are shorter and easier to get right.
    opening_hours: AgentHours | None = Field(  # ty: ignore[incompatible-attribute-override]
        default=None, description="Weekdays that are left out stay as they are. Null if unknown."
    )
    category: str = Field(default="", description="Name of an existing category.")
    add_tags: list[str] = Field(default=[], description="Tags to add to the present ones; tags replaces them all.")


class SimilarStored(Lean):
    """A stored place that a new one might duplicate."""

    id: str
    name: str
    address: str
    distance_m: int


class SavedPlace(Lean):
    """The answer to saving a place."""

    saved: bool
    id: str | None = None
    name: str | None = None
    # What still needs a look afterwards.
    review: list[ReviewReason] = []
    similar: list[SimilarStored] = []
    hint: str | None = None


class SavedHours(Lean):
    """The answer to saving hours from a website."""

    in_use: str
    disputed: bool


class Vocabulary(Lean):
    """Categories and tags in use, with the number of places."""

    categories: dict[str, int]
    tags: dict[str, int]
    more_tags: int | None


class CollectionListing(Lean):
    """A collection."""

    name: str
    description: str
    # The collection it is part of; that one then covers these places too.
    part_of: str | None
    places: int


class CollectionListings(Lean):
    """All collections."""

    collections: list[CollectionListing]


class LeanCandidate(Lean):
    """A possible match for an address."""

    name: str
    kind: str
    address: str
    lat: float
    lon: float


class Candidates(Lean):
    """The answer to an address lookup."""

    matches: list[LeanCandidate]
