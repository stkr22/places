"""Collections of places."""

import uuid

from fastapi import APIRouter, status

from places.auth import CurrentUser, SessionDep
from places.schemas.collection import (
    CollectionCreate,
    CollectionPlaces,
    CollectionRead,
    CollectionSummary,
    CollectionUpdate,
)
from places.services import collections
from places.services.catalog import load_catalog

router = APIRouter(prefix="/collections", tags=["collections"])


@router.get("")
async def list_collections(user: CurrentUser, session: SessionDep) -> list[CollectionSummary]:
    """Return all collections."""
    return collections.list_collections(await load_catalog(session, user.id))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create(data: CollectionCreate, user: CurrentUser, session: SessionDep) -> CollectionRead:
    """Add an empty collection."""
    return await _read(session, user.id, (await collections.create_collection(session, data)).id)


@router.get("/{collection_id}")
async def read(collection_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> CollectionRead:
    """Return a collection with its places in order."""
    return await _read(session, user.id, collection_id)


@router.patch("/{collection_id}")
async def update(
    collection_id: uuid.UUID, data: CollectionUpdate, user: CurrentUser, session: SessionDep
) -> CollectionRead:
    """Rename or describe a collection."""
    await collections.update_collection(session, collection_id, data)
    return await _read(session, user.id, collection_id)


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(collection_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Delete a collection; its places stay."""
    await collections.delete_collection(session, collection_id)


@router.put("/{collection_id}/places")
async def set_places(
    collection_id: uuid.UUID, data: CollectionPlaces, user: CurrentUser, session: SessionDep
) -> CollectionRead:
    """Replace the content of a collection, in the given order."""
    await collections.set_places(session, collection_id, data.place_ids)
    return await _read(session, user.id, collection_id)


@router.put("/{collection_id}/places/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
async def add_place(collection_id: uuid.UUID, place_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Append a place."""
    await collections.add_place(session, collection_id, place_id)


@router.delete("/{collection_id}/places/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_place(collection_id: uuid.UUID, place_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Take a place out of a collection."""
    await collections.remove_place(session, collection_id, place_id)


async def _read(session: SessionDep, user_id: uuid.UUID, collection_id: uuid.UUID) -> CollectionRead:
    return collections.read_collection(await load_catalog(session, user_id), collection_id)
