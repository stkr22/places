"""Schemas for categories and tags."""

import uuid
from typing import Annotated

from pydantic import BaseModel, Field

from places.schemas.common import Name, Schema

Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Icon = Annotated[str, Field(pattern=r"^[a-z0-9-]{1,50}$")]


class CategoryCreate(Schema):
    """A new category."""

    name: Name
    icon: Icon = "map-pin"
    color: Color = "#5b6b7f"


class CategoryUpdate(Schema):
    """Changes to a category; fields left out stay."""

    name: Name = ""
    icon: Icon = ""
    color: Color = ""


class CategoryRef(BaseModel):
    """What a place shows about its category."""

    id: uuid.UUID
    name: str
    icon: str
    color: str


class CategoryRead(CategoryRef):
    """A category with the number of its places."""

    place_count: int


class TagRead(BaseModel):
    """A tag with the number of its places."""

    name: str
    place_count: int
