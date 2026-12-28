"""What outside sources say: the worker's narrow access, and people's decisions about unclear matches."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from places.auth import CurrentUser, SessionDep, require_worker
from places.schemas.provider import DuePlace, MatchDecision, ProviderName, ProviderReport, UnclearMatch
from places.services import providers
from places.services.catalog import load_catalog

router = APIRouter(tags=["providers"])

Provider = Annotated[ProviderName, Path()]


@router.get("/worker/{provider}/due", dependencies=[Depends(require_worker)])
async def due(
    provider: Provider,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[DuePlace]:
    """Return places the worker should check now."""
    return await providers.due_places(session, provider, limit)


@router.put(
    "/worker/{provider}/places/{place_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_worker)],
)
async def report(provider: Provider, place_id: uuid.UUID, data: ProviderReport, session: SessionDep) -> None:
    """Store what a provider says about a place. A person's decision made in the meantime wins."""
    await providers.store_report(session, provider, place_id, data)


@router.get("/matches/unclear")
async def unclear(user: CurrentUser, session: SessionDep) -> list[UnclearMatch]:
    """Return places whose entry at a provider needs a decision."""
    return (await load_catalog(session, user.id)).unclear_matches()


@router.put("/places/{place_id}/matches/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def decide(
    place_id: uuid.UUID, provider: Provider, data: MatchDecision, _user: CurrentUser, session: SessionDep
) -> None:
    """Settle an unclear match."""
    await providers.decide(session, place_id, provider, data.external_id)


@router.post("/places/{place_id}/refresh", status_code=status.HTTP_204_NO_CONTENT)
async def refresh(place_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Ask the providers about a place again."""
    await providers.request_refresh(session, place_id)
