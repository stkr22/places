"""Types shared by several schemas."""

from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from places.services.text import clean_list, clean_tags

Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Stars = Annotated[int, Field(ge=1, le=5)]
# The amounts are also in frontend/src/lib/money.ts.
PRICE_SCALE = "Per person: 1 is under 15 euros, 2 up to 30, 3 up to 60 and 4 above that."
PriceLevel = Annotated[int, Field(ge=1, le=4)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$", examples=["EUR"])]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# What a form adds to the size of the file in it.
FORM_OVERHEAD = 64 * 1024

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]
Tags = Annotated[list[ShortText], AfterValidator(clean_tags), Field(max_length=50)]
People = Annotated[list[ShortText], AfterValidator(clean_list), Field(max_length=50)]


def _web_address(value: str) -> str:
    """Accept only http(s): the address becomes a link, where "javascript:" would run code."""
    value = value.strip()
    if not value:
        return ""
    if "://" not in value and not value.lower().startswith(("javascript:", "data:", "mailto:", "tel:")):
        value = f"https://{value}"
    parts = urlsplit(value)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname or any(c.isspace() for c in value):
        raise ValueError("must be a web address such as https://example.com")
    return value


WebAddress = Annotated[str, AfterValidator(_web_address), Field(max_length=2000)]


def _with_room(value: datetime) -> datetime:
    """Refuse the first and last years there are: converting to another time zone would leave the calendar."""
    if not 1 < value.year < 9999:  # noqa: PLR2004
        raise ValueError("must be a realistic date")
    return value


Moment = Annotated[datetime, AfterValidator(_with_room)]


class Schema(BaseModel):
    """Base for request bodies: a misspelt field is an error instead of being ignored."""

    model_config = ConfigDict(extra="forbid")


def _padded(value: object) -> object:
    """Accept "9:00" as "09:00"."""
    return f"0{value}" if isinstance(value, str) and len(value) == len("9:00") else value


ClockTime = Annotated[
    str, BeforeValidator(_padded), Field(pattern=r"^(([01]\d|2[0-3]):[0-5]\d|24:00)$", examples=["18:00"])
]


class OpenRange(Schema):
    """One stretch of opening hours. A close that is not after the open means the next day."""

    open: ClockTime
    close: ClockTime


Ranges = Annotated[list[OpenRange], Field(max_length=6)]


class OpeningHours(Schema):
    """Opening hours per weekday. A weekday without ranges is closed."""

    mon: Ranges = []
    tue: Ranges = []
    wed: Ranges = []
    thu: Ranges = []
    fri: Ranges = []
    sat: Ranges = []
    sun: Ranges = []


class MapLinks(BaseModel):
    """Links to map apps."""

    google: str
    google_directions: str
    apple: str
    apple_directions: str


TravelMode = Literal["transit", "walk", "bike", "car"]
