"""Changing and deleting visits."""

import uuid

from fastapi import APIRouter, status

from places.auth import CurrentUser, SessionDep
from places.schemas.visit import VisitRead, VisitUpdate
from places.services import visits
from places.services.catalog import load_catalog

router = APIRouter(prefix="/visits", tags=["visits"])


@router.patch("/{visit_id}")
async def update(visit_id: uuid.UUID, data: VisitUpdate, user: CurrentUser, session: SessionDep) -> VisitRead:
    """Change the given fields of a visit."""
    visit = await visits.update_visit(session, user.id, visit_id, data)
    catalog = await load_catalog(session, user.id)
    entry = next(entry for entry in catalog.place(visit.place_id).visits if entry.visit.id == visit_id)
    return catalog.visit_read(entry)


@router.delete("/{visit_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(visit_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Delete a visit; its photos stay with the place."""
    await visits.delete_visit(session, visit_id)
