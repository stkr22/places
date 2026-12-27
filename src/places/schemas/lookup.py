"""Schemas for the address lookup."""

from pydantic import BaseModel


class Candidate(BaseModel):
    """A possible match for a name or an address."""

    name: str
    address: str
    lat: float
    lon: float
    timezone: str
