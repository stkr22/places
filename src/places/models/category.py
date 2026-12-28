"""Kinds of place, such as restaurant or museum."""

import uuid

from sqlmodel import Field, SQLModel


class Category(SQLModel, table=True):
    """A kind of place; its icon and colour make up the map pin."""

    __tablename__ = "categories"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(unique=True)
    # Name of a Lucide icon that the frontend knows; unknown ones fall back to a plain pin.
    icon: str
    # Hex colour, chosen by the user and therefore outside the design tokens.
    color: str
