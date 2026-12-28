"""Schemas for the address lookup."""

from datetime import datetime

from pydantic import BaseModel, Field


class AreaRead(BaseModel):
    """A city, region or country whose borders are known."""

    id: str = Field(description="Its entry in OpenStreetMap; the search takes it as area.")
    name: str
    full_name: str = Field(description="With what it is part of, to tell namesakes apart.")


class AreaListing(AreaRead):
    """A stored area."""

    aliases: list[str] = Field(description="What it was looked up as, in lower case and without accents.")
    fetched_at: datetime


class Candidate(BaseModel):
    """A possible match for a name or an address."""

    name: str
    address: str
    lat: float
    lon: float
    timezone: str
