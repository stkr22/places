"""Schemas for the address lookup."""

from datetime import datetime

from pydantic import BaseModel, Field


class AreaRead(BaseModel):
    """A city, region or country whose borders are known."""

    id: str = Field(description="Its entry in OpenStreetMap; the search takes it as area.")
    name: str


class AreaListing(AreaRead):
    """A stored area."""

    full_name: str
    fetched_at: datetime


class Candidate(BaseModel):
    """A possible match for a name or an address."""

    name: str
    address: str
    lat: float
    lon: float
    timezone: str
