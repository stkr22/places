"""Schemas for the MCP tools. They leave out what only the UI needs, to keep the agent's context small."""

import uuid
from datetime import date

from pydantic import BaseModel, Field

from places.schemas.common import PRICE_SCALE
from places.schemas.place import Closure, PlaceFields, PlaceRead, ReviewReason, SimilarPlace
from places.schemas.search import OriginUsed, PlaceResult, TravelInfo


class FoundPlace(BaseModel):
    """A place in a search result."""

    id: uuid.UUID
    name: str
    address: str
    lat: float
    lon: float
    category: str
    tags: list[str]
    provider_tags: list[str]
    price_level: int | None = Field(description=f"{PRICE_SCALE} Null if unknown.")
    rating_average: float | None
    rating_last: float | None
    rating_mine: int | None
    liked: bool
    visit_count: int
    last_visit: date | None
    liked_dishes: list[str]
    open_now: bool | None
    hours_source: str | None = Field(description="Who says when it is open; null if unknown.")
    hours_as_of: date | None = Field(description="How old the hours are; mention it if months have passed.")
    hours_disputed: bool = Field(description="Sources disagree about the hours: suggest checking them.")
    closed_permanently: bool = Field(description="A source reports it closed for good: say so.")
    closed: Closure | None = Field(description="The user says it is closed: for_good or for_now. Don't suggest it.")
    reopens_on: date | None = Field(description="With closed for_now: the day it opens again, if known.")
    flag: str | None = Field(description="What a person doubts about the entry; null if nothing.")
    review: list[ReviewReason]
    open_at_requested_time: bool | None
    google_maps: str
    apple_maps: str
    distance_m: int | None
    travel: TravelInfo | None
    within_radius: bool | None

    @classmethod
    def from_result(cls, result: PlaceResult) -> FoundPlace:
        """Shorten a search result."""
        fields = result.model_dump(include=set(cls.model_fields) - {"category"})
        return cls(
            **fields, category=result.category.name, google_maps=result.links.google, apple_maps=result.links.apple
        )


class FoundPlaces(BaseModel):
    """The answer to a search."""

    places: list[FoundPlace]
    total: int = Field(description="Number of matches; places holds only the first ones up to the limit.")
    origin: OriginUsed | None = Field(description="Check that this is the origin the user meant.")
    notes: list[str]
    attribution: str | None


class AgentPlaceFields(PlaceFields):
    """What can be set on a place."""

    category: str = Field(default="", description="Name of an existing category.")
    add_tags: list[str] = Field(default=[], description="Tags to add to the present ones; tags replaces them all.")


class SavedPlace(BaseModel):
    """The answer to saving a place."""

    saved: bool
    place: PlaceRead | None = None
    similar: list[SimilarPlace] = Field(
        default=[], description="Places that this one might duplicate. Nothing was saved if there are any."
    )


class Vocabulary(BaseModel):
    """Categories and tags in use, with the number of places."""

    categories: dict[str, int]
    tags: dict[str, int]


class CollectionPlace(BaseModel):
    """A place in a collection."""

    id: uuid.UUID
    name: str


class CollectionListing(BaseModel):
    """A collection with its places in order."""

    id: uuid.UUID
    name: str
    description: str
    parent: str | None = Field(description="The collection it is part of; that one then covers these places too.")
    places: list[CollectionPlace]
