"""Areas whose borders are stored."""

from fastapi import APIRouter, HTTPException, status

from places.api.v1.lookup import Languages
from places.auth import CurrentUser, SessionDep
from places.schemas.lookup import AreaListing
from places.services import borders
from places.services.geocode import GeocoderUnavailableError

router = APIRouter(prefix="/areas", tags=["areas"])


@router.get("")
async def list_areas(_user: CurrentUser, session: SessionDep) -> list[AreaListing]:
    """Return the stored areas by name."""
    return [AreaListing.model_validate(area, from_attributes=True) for area in await borders.list_areas(session)]


@router.post("/reload")
async def reload_areas(_user: CurrentUser, session: SessionDep, accept_language: Languages = "") -> list[AreaListing]:
    """Fetch the borders of all stored areas again."""
    try:
        areas = await borders.reload_areas(session, accept_language)
    except GeocoderUnavailableError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
    return [AreaListing.model_validate(area, from_attributes=True) for area in areas]
