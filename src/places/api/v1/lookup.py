"""Address lookup."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from places.auth import CurrentUser, SessionDep
from places.schemas.common import Latitude, Longitude
from places.schemas.lookup import AreaRead, Candidate
from places.services.borders import area_around
from places.services.catalog import load_catalog
from places.services.geocode import GeocoderUnavailableError, get_geocoder
from places.services.search import lookup_bias

router = APIRouter(tags=["lookup"])


@router.get("/lookup")
async def lookup(
    text: Annotated[str, Query(min_length=2, max_length=200)],
    user: CurrentUser,
    session: SessionDep,
    lat: Annotated[Latitude | None, Query()] = None,
    lon: Annotated[Longitude | None, Query()] = None,
) -> list[Candidate]:
    """Return places and addresses with this name, preferring those near lat and lon or the stored places."""
    near = (lat, lon) if lat is not None and lon is not None else lookup_bias(await load_catalog(session, user.id))
    try:
        return await get_geocoder().lookup(text, near=near)
    except GeocoderUnavailableError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error


@router.get("/lookup/area")
async def lookup_area(
    name: Annotated[str, Query(min_length=2, max_length=200)],
    lat: Annotated[Latitude, Query()],
    lon: Annotated[Longitude, Query()],
    _user: CurrentUser,
    session: SessionDep,
) -> AreaRead | None:
    """Return the city or region with this name around the point, or null if it has no borders."""
    try:
        area = await area_around(session, name, lat, lon)
    except GeocoderUnavailableError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
    return AreaRead(id=area.id, name=area.name) if area else None
