"""Address lookup."""

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, status

from places.auth import CurrentUser, SessionDep
from places.schemas.lookup import AreaRead, Candidate
from places.services.borders import search_areas
from places.services.catalog import load_catalog
from places.services.geocode import GeocoderUnavailableError, get_geocoder
from places.services.search import lookup_bias

router = APIRouter(tags=["lookup"])

# What the browser asks for, passed on so that names come back as this person knows them.
Languages = Annotated[str, Header(alias="Accept-Language", pattern=r"^[ -~]*$")]


@router.get("/lookup")
async def lookup(
    text: Annotated[str, Query(min_length=2, max_length=200)],
    user: CurrentUser,
    session: SessionDep,
) -> list[Candidate]:
    """Return places and addresses with this name, preferring those near the stored places."""
    near = lookup_bias(await load_catalog(session, user.id))
    try:
        return await get_geocoder().lookup(text, near=near)
    except GeocoderUnavailableError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error


@router.get("/lookup/areas")
async def lookup_areas(
    text: Annotated[str, Query(min_length=2, max_length=200)],
    _user: CurrentUser,
    accept_language: Languages = "",
) -> list[AreaRead]:
    """Return cities, regions and countries with this name. Not for use while typing, which the server forbids."""
    try:
        areas = await search_areas(text, accept_language)
    except GeocoderUnavailableError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
    return [AreaRead.model_validate(area, from_attributes=True) for area in areas]
