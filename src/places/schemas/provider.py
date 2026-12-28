"""Schemas for what outside sources say about places."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from places.models import MatchStatus
from places.schemas.common import LongText, Moment, OpeningHours, Schema, ShortText, Tags, WebAddress

ProviderName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]{0,29}$")]


class ProviderHours(Schema):
    """Opening hours as the source writes them, and as a plain week if one can express them."""

    text: LongText = ""
    week: OpeningHours | None = None


class Description(Schema):
    """A text about a place that someone else wrote, with its author."""

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]
    author: ShortText = Field(default="", description='Such as "Wikipedia".')
    url: WebAddress = ""


class ProviderValues(Schema):
    """What a provider knows about a place. What is left out is unknown there, and an earlier value is dropped."""

    opening_hours: ProviderHours | None = None
    website: WebAddress = ""
    phone: ShortText = ""
    tags: Tags = Field(default=[])
    closed_permanently: bool = False
    description: Description | None = None
    reviews_url: WebAddress = ""
    names: Annotated[list[ShortText], Field(max_length=20)] = Field(
        default=[], description="Other names, such as the one in the local language."
    )


class MatchCandidate(Schema):
    """An entry at a provider that may be the place."""

    external_id: Annotated[str, Field(min_length=1, max_length=200)]
    name: ShortText
    detail: ShortText = ""
    distance_m: Annotated[int, Field(ge=0)]


class ProviderReport(Schema):
    """The worker's answer about one place."""

    status: Literal["linked", "unclear", "not_found"]
    external_id: Annotated[str, Field(max_length=200)] = Field(
        default="", description="The entry found; with not_found, the linked one that was looked up."
    )
    candidates: Annotated[list[MatchCandidate], Field(max_length=10)] = Field(default=[])
    values: ProviderValues = ProviderValues()
    source_url: WebAddress = ""
    source_date: Moment | None = None


class DuePlace(BaseModel):
    """A place the worker should check."""

    id: uuid.UUID
    name: str
    other_names: list[str] = Field(default=[], description="From other providers.")
    lat: float
    lon: float
    external_id: str = Field(description="The linked entry; empty means that it has to be found first.")


class HoursVersion(BaseModel):
    """Opening hours from one source."""

    source: str = Field(description='"manual", "website", or the name of a provider such as "osm".')
    week: OpeningHours | None = Field(description="Null if only the text is known.")
    text: str
    source_url: str
    as_of: datetime | None = Field(description="When the source last checked them, or else when they were fetched.")


class HoursInUse(HoursVersion):
    """The opening hours that count for a place."""

    disputed: bool = Field(description="Whether another source clearly disagrees; suggest checking them.")
    others: list[HoursVersion]


class MatchRead(BaseModel):
    """How a place is linked to a provider."""

    provider: str
    status: MatchStatus
    external_id: str
    candidates: list[MatchCandidate]
    checked_at: datetime | None


class UnclearMatch(BaseModel):
    """A place waiting for a decision about its entry at a provider."""

    place_id: uuid.UUID
    name: str
    address: str
    provider: str
    candidates: list[MatchCandidate]


class MatchDecision(Schema):
    """A person's choice; null means that none of the entries is this place."""

    external_id: Annotated[str, Field(min_length=1, max_length=200)] | None
