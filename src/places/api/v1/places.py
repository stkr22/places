"""Places, their visits and the search."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from places.auth import CurrentUser, SessionDep
from places.schemas.common import Latitude, Longitude
from places.schemas.place import PlaceCreate, PlaceRead, PlaceUpdate, SimilarPlace
from places.schemas.search import SearchParams, SearchResponse
from places.schemas.visit import VisitCreate, VisitLogged
from places.services import places, visits
from places.services.catalog import load_catalog
from places.services.search import search_places

router = APIRouter(prefix="/places", tags=["places"])


class SearchQuery(SearchParams):
    """Search filters plus what only the UI needs."""

    # False answers at once without travel times, instead of waiting for the travel-time server.
    routed: bool = True
    # Also return the places that only miss the distance or time limit; the map fades them.
    include_outside: bool = False


@router.get("")
async def search(query: Annotated[SearchQuery, Query()], user: CurrentUser, session: SessionDep) -> SearchResponse:
    """Return matching places in order."""
    return await search_places(session, user.id, query, routed=query.routed, include_outside=query.include_outside)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create(data: PlaceCreate, user: CurrentUser, session: SessionDep) -> PlaceRead:
    """Add a place."""
    place = await places.create_place(session, data)
    return await _read(session, user.id, place.id)


@router.get("/similar")
async def similar(
    name: Annotated[str, Query(min_length=1, max_length=200)],
    lat: Annotated[Latitude, Query()],
    lon: Annotated[Longitude, Query()],
    user: CurrentUser,
    session: SessionDep,
) -> list[SimilarPlace]:
    """Return stored places that a new one might duplicate."""
    return places.find_similar(await load_catalog(session, user.id), name, lat, lon)


@router.get("/{place_id}")
async def read(place_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> PlaceRead:
    """Return everything about a place."""
    return await _read(session, user.id, place_id)


@router.patch("/{place_id}")
async def update(place_id: uuid.UUID, data: PlaceUpdate, user: CurrentUser, session: SessionDep) -> PlaceRead:
    """Change the given fields of a place."""
    await places.update_place(session, place_id, data)
    return await _read(session, user.id, place_id)


@router.delete("/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(place_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Delete a place with its visits and photos."""
    await places.delete_place(session, place_id)


@router.post("/{place_id}/visits", status_code=status.HTTP_201_CREATED)
async def log_visit(place_id: uuid.UUID, data: VisitCreate, user: CurrentUser, session: SessionDep) -> VisitLogged:
    """Log a visit, or add to the one already logged for that day."""
    visit, merged = await visits.log_visit(session, user.id, place_id, data)
    catalog = await load_catalog(session, user.id)
    entry = next(entry for entry in catalog.place(place_id).visits if entry.visit.id == visit.id)
    return VisitLogged(**catalog.visit_read(entry).model_dump(), merged=merged)


async def _read(session: SessionDep, user_id: uuid.UUID, place_id: uuid.UUID) -> PlaceRead:
    catalog = await load_catalog(session, user_id)
    return catalog.place_read(catalog.place(place_id))
