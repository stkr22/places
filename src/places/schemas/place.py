"""Schemas for places."""

import re
import uuid
from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, Field

from places.schemas.category import CategoryRef
from places.schemas.common import (
    PRICE_SCALE,
    Latitude,
    Longitude,
    LongText,
    MapLinks,
    Name,
    OpeningHours,
    PriceLevel,
    Schema,
    ShortText,
    Tags,
    WebAddress,
)
from places.schemas.provider import Description, HoursInUse, MatchRead
from places.schemas.visit import VisitRead


def _known_timezone(value: str) -> str:
    if value and value not in available_timezones():
        raise ValueError("unknown time zone")
    return value


# "flag": a person doubts the entry. "hours": a source with a newer date has clearly different hours.
# "match": it is unclear which entry of an outside source is the place. "reopening": it should be open again by now.
ReviewReason = Literal["flag", "hours", "match", "reopening"]
Closure = Literal["for_good", "for_now"]
Timezone = Annotated[str, AfterValidator(_known_timezone)]


_GOOGLE_HOST = re.compile(r"(maps\.app\.goo\.gl|goo\.gl|g\.co|((www|maps)\.)?google\.[a-z]{2,3}(\.[a-z]{2})?)")
_APPLE_HOST = re.compile(r"maps\.apple(\.com)?")
_OSM_ID = re.compile(r"(?:https?://(?:www\.)?(?:openstreetmap|osm)\.org/)?(node|way|relation)/(\d{1,19})(?:[/?#].*)?")


def _on(host: re.Pattern[str], app: str) -> Callable[[str], str]:
    def check(value: str) -> str:
        if value and not host.fullmatch(urlsplit(value).hostname or ""):
            raise ValueError(f"must be a link from {app}")
        return value

    return check


def _osm_id(value: str) -> str:
    value = value.strip()
    match = _OSM_ID.fullmatch(value)
    if value and not match:
        raise ValueError("must be a link such as https://www.openstreetmap.org/node/123")
    return f"{match[1]}/{match[2]}" if match else ""


GoogleMapsUrl = Annotated[WebAddress, AfterValidator(_on(_GOOGLE_HOST, "Google Maps"))]
AppleMapsUrl = Annotated[WebAddress, AfterValidator(_on(_APPLE_HOST, "Apple Maps"))]
OsmId = Annotated[str, Field(max_length=500), AfterValidator(_osm_id)]


class PlaceFields(Schema):
    """What can be set on a place, apart from its category; fields left out stay."""

    name: Name = ""
    lat: Latitude = 0
    lon: Longitude = 0
    address: ShortText = ""
    tags: Tags = Field(default=[])
    notes: LongText = ""
    website: WebAddress = ""
    phone: Annotated[str, Field(max_length=50, pattern=r"^[0-9+()/.\-\s]*$")] = ""
    opening_hours: OpeningHours | None = None
    hours_checked_on: date | None = Field(
        default=None,
        description="When the opening_hours were last known to be right. Set by itself when they change; "
        "give today's date to confirm them.",
    )
    flag: ShortText | None = Field(
        default=None,
        description="What may be wrong about this entry; an empty text gives no reason. Null once it is settled.",
    )
    closed: Closure | None = Field(
        default=None, description='"for_good", "for_now" such as during a renovation, or null if it is not closed.'
    )
    reopens_on: date | None = Field(
        default=None, description="With closed for_now: the first day it is open again. Null if unknown."
    )
    opening_hours_note: ShortText = ""
    # Empty means the default of this server.
    timezone: Timezone = ""
    price_level: PriceLevel | None = Field(default=None, description=PRICE_SCALE)
    reservation_url: WebAddress = ""
    reservation_hint: ShortText = ""
    google_place_id: Annotated[str, Field(max_length=300, pattern=r"^[\w-]*$")] = ""
    google_maps_url: GoogleMapsUrl = ""
    apple_maps_url: AppleMapsUrl = ""
    osm_id: OsmId = Field(default="", description="The entry in OpenStreetMap, as link or id. Empty: found by itself.")


class PlaceUpdate(PlaceFields):
    """Changes to a place; fields left out stay."""

    category_id: uuid.UUID = uuid.UUID(int=0)


class PlaceCreate(PlaceUpdate):
    """A new place."""

    name: Name
    lat: Latitude
    lon: Longitude
    category_id: uuid.UUID


class PlaceSummary(BaseModel):
    """What lists and the map show about a place."""

    id: uuid.UUID
    name: str
    lat: float
    lon: float
    address: str
    category: CategoryRef
    tags: list[str]
    price_level: int | None = Field(description=f"{PRICE_SCALE} Null if unknown.")
    rating_average: float | None = Field(description="Mean of all ratings by everyone.")
    rating_last: float | None = Field(description="Mean of the ratings on the newest rated visit.")
    rating_mine: int | None = Field(description="The current user's rating on their newest rated visit.")
    rating_count: int
    liked: bool = Field(description="Whether the current user liked it, going by rating_mine.")
    visit_count: int
    last_visit: date | None = Field(description="Null if never visited or if no visit has a date.")
    liked_dishes: list[str]
    cover_photo_id: uuid.UUID | None
    open_now: bool | None = Field(description="Null if the opening hours are unknown.")
    hours_source: str | None = Field(description="Where the opening hours in use come from.")
    hours_as_of: date | None
    hours_disputed: bool
    provider_tags: list[str] = Field(description="Tags from outside sources, such as the cuisine.")
    closed_permanently: bool = Field(description="Whether an outside source reports the place closed for good.")
    closed: Closure | None = Field(
        description="Whether it is closed today, going by a person. Null as well once the day of reopening has come."
    )
    reopens_on: date | None = Field(description="The day it opens again after being closed for_now; null if unknown.")
    flag: str | None = Field(description="What a person doubts about the entry; null if nothing.")
    review: list[ReviewReason] = Field(
        description='What needs a look: "flag", "hours" (a newer source disagrees), "match" (several entries fit) or '
        '"reopening" (the day it should open again has come: ask whether it did).'
    )
    links: MapLinks


class PhotoRead(BaseModel):
    """A photo. The files are at /api/v1/photos/{id}/image and /thumbnail."""

    id: uuid.UUID
    place_id: uuid.UUID
    visit_id: uuid.UUID | None
    caption: str
    width: int
    height: int


class CollectionRef(BaseModel):
    """What a place shows about a collection it is in."""

    id: uuid.UUID
    name: str


class PlaceRead(PlaceSummary):
    """Everything about a place."""

    notes: str
    # What a person entered; empty fields are filled from outside sources below.
    website: str
    phone: str
    opening_hours: OpeningHours | None
    hours_checked_on: date | None
    opening_hours_note: str
    timezone: str
    reservation_url: str
    reservation_hint: str
    google_place_id: str
    google_maps_url: str
    apple_maps_url: str
    created_at: datetime
    visits: list[VisitRead]
    photos: list[PhotoRead]
    collections: list[CollectionRef]
    suggested_collections: list[CollectionRef] = Field(description="Others that likely fit, going by places close by.")
    hours_in_use: HoursInUse | None = Field(description="The opening hours that count, with their source and date.")
    website_in_use: str = Field(description="As entered, or else from an outside source.")
    phone_in_use: str = Field(description="As entered, or else from an outside source.")
    description: Description | None = Field(description="From an outside source; the person's own words are in notes.")
    reviews_url: str = Field(description="A page with other people's reviews.")
    matches: list[MatchRead]


class SimilarPlace(BaseModel):
    """A stored place that a new one might duplicate."""

    id: uuid.UUID
    name: str
    address: str
    distance_m: int
