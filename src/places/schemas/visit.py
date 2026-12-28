"""Schemas for visits."""

import uuid
from datetime import date

from pydantic import BaseModel, Field

from places.schemas.common import Currency, LongText, Name, People, Schema, ShortText, Stars


class DishInput(Schema):
    """Something from the menu."""

    name: Name
    liked: bool | None = None
    remark: ShortText = ""


class DishRead(BaseModel):
    """A stored dish."""

    name: str
    liked: bool | None
    remark: str


class VisitUpdate(Schema):
    """Changes to a visit; fields left out stay. ``my_rating`` is only ever the current user's."""

    visited_on: date | None = None
    notes: LongText = ""
    companions: People = Field(default=[])
    spent: float | None = Field(
        default=None, ge=0, le=1_000_000_000, description="The whole bill, for everyone together. Null if unknown."
    )
    currency: Currency = "EUR"
    dishes: list[DishInput] = Field(default=[], max_length=100)
    my_rating: Stars | None = None


class VisitCreate(VisitUpdate):
    """A new visit. Without ``visited_on`` it was today; null means that the date is unknown."""

    # Keep it apart from a visit already logged for that day.
    separate: bool = False


class RatingRead(BaseModel):
    """One person's rating."""

    user_id: uuid.UUID
    user_name: str
    stars: int
    mine: bool


class VisitRead(BaseModel):
    """A visit with everything that belongs to it."""

    id: uuid.UUID
    place_id: uuid.UUID
    visited_on: date | None
    notes: str
    companions: list[str]
    spent: float | None
    currency: str = Field(description="Of what was spent; means nothing without it.")
    dishes: list[DishRead]
    ratings: list[RatingRead]
    my_rating: int | None
    photo_ids: list[uuid.UUID]


class VisitLogged(VisitRead):
    """The answer to logging a visit."""

    # The details were added to the visit already logged for that day.
    merged: bool


class VisitMatch(VisitRead):
    """A visit found by a search across all places."""

    place_name: str
