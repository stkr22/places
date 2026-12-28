"""Cities, regions and countries that were searched within, with their borders."""

from datetime import datetime

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from places.models.base import utc_datetime_type


class Area(SQLModel, table=True):
    """An area from OpenStreetMap. Borders hardly ever change, so they stay until someone reloads them."""

    __tablename__ = "areas"

    # Such as "relation/123".
    id: str = Field(primary_key=True)
    name: str
    full_name: str
    # Such as "City"; empty for areas stored before this was kept.
    kind: str = Field(default="", sa_column_kwargs={"server_default": ""})
    # What it was looked up as, folded: the same city goes by "Kyoto" and by its local name.
    aliases: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    # Closed lines of [lon, lat]: outer borders, islands and holes alike.
    rings: list[list[tuple[float, float]]] = Field(sa_column=Column(JSON, nullable=False))
    fetched_at: datetime = Field(sa_column=Column(utc_datetime_type(), nullable=False))
