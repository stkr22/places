"""Named, ordered groups of places."""

import uuid
from collections.abc import Collection as AnyOf
from collections.abc import Sequence

from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.db import begin_write
from places.models import Collection, CollectionEntry, Place
from places.schemas.collection import CollectionCreate, CollectionRead, CollectionSummary, CollectionUpdate
from places.services.catalog import Catalog
from places.services.errors import ConflictError, InvalidRequestError, NotFoundError
from places.services.text import fold

_PREVIEW_COVERS = 4


def list_collections(catalog: Catalog) -> list[CollectionSummary]:
    """Return all collections by name."""
    summaries = []
    for collection in catalog.collections:
        place_ids = catalog.collection_places.get(collection.id, [])
        covers = [photo.id for place_id in place_ids for photo in catalog.places[place_id].photos if photo.is_cover]
        summaries.append(
            CollectionSummary(
                id=collection.id,
                name=collection.name,
                description=collection.description,
                place_count=len(place_ids),
                cover_photo_ids=covers[:_PREVIEW_COVERS],
            )
        )
    return summaries


def read_collection(catalog: Catalog, collection_id: uuid.UUID) -> CollectionRead:
    """Return a collection with its places in order."""
    collection = next((c for c in catalog.collections if c.id == collection_id), None)
    if collection is None:
        raise NotFoundError("Collection not found")
    return CollectionRead(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        places=[catalog.summary(catalog.places[i]) for i in catalog.collection_places.get(collection_id, [])],
    )


async def create_collection(session: AsyncSession, data: CollectionCreate) -> Collection:
    """Add an empty collection."""
    await begin_write(session)
    collection = await store_collection(session, data)
    await session.commit()
    return collection


async def store_collection(session: AsyncSession, data: CollectionCreate) -> Collection:
    """Do the work of ``create_collection`` within the caller's transaction."""
    await _require_free_name(session, data.name)
    collection = Collection(**data.model_dump())
    session.add(collection)
    await session.flush()
    return collection


async def update_collection(session: AsyncSession, collection_id: uuid.UUID, data: CollectionUpdate) -> Collection:
    """Change the given fields of a collection."""
    await begin_write(session)
    collection = await store_changes(session, collection_id, data)
    await session.commit()
    return collection


async def store_changes(session: AsyncSession, collection_id: uuid.UUID, data: CollectionUpdate) -> Collection:
    """Do the work of ``update_collection`` within the caller's transaction."""
    collection = await get_collection(session, collection_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes:
        await _require_free_name(session, changes["name"], but=collection_id)
    collection.sqlmodel_update(changes)
    session.add(collection)
    await session.flush()
    return collection


async def delete_collection(session: AsyncSession, collection_id: uuid.UUID) -> None:
    """Delete a collection; its places stay."""
    await session.delete(await get_collection(session, collection_id))
    await session.commit()


async def set_places(session: AsyncSession, collection_id: uuid.UUID, place_ids: Sequence[uuid.UUID]) -> None:
    """Replace the content of a collection with these places, in this order."""
    await begin_write(session)
    await store_places(session, collection_id, content=place_ids)
    await session.commit()


async def store_places(
    session: AsyncSession,
    collection_id: uuid.UUID,
    *,
    content: Sequence[uuid.UUID] | None = None,
    add: Sequence[uuid.UUID] = (),
    remove: AnyOf[uuid.UUID] = (),
) -> None:
    """Change the content within the caller's transaction, starting from ``content`` or from what is stored."""
    await get_collection(session, collection_id)
    if content is None:
        content = await _place_ids(session, collection_id)
    wanted = [place_id for place_id in dict.fromkeys([*content, *add]) if place_id not in remove]
    known = set((await session.exec(select(Place.id))).all())
    if not known.issuperset(wanted):
        raise InvalidRequestError("One of these places doesn't exist (any more)")
    await session.exec(delete(CollectionEntry).where(col(CollectionEntry.collection_id) == collection_id))
    session.add_all(
        CollectionEntry(collection_id=collection_id, place_id=place_id, position=position)
        for position, place_id in enumerate(wanted)
    )
    await session.flush()


async def add_place(session: AsyncSession, collection_id: uuid.UUID, place_id: uuid.UUID) -> None:
    """Append a place; nothing happens if it is already listed."""
    await begin_write(session)
    await store_places(session, collection_id, add=[place_id])
    await session.commit()


async def remove_place(session: AsyncSession, collection_id: uuid.UUID, place_id: uuid.UUID) -> None:
    """Take a place out of a collection."""
    await begin_write(session)
    await store_places(session, collection_id, remove=[place_id])
    await session.commit()


async def get_collection(session: AsyncSession, collection_id: uuid.UUID) -> Collection:
    """Return a collection, or raise NotFoundError."""
    collection = await session.get(Collection, collection_id)
    if collection is None:
        raise NotFoundError("Collection not found")
    return collection


async def _place_ids(session: AsyncSession, collection_id: uuid.UUID) -> Sequence[uuid.UUID]:
    query = select(CollectionEntry.place_id).where(CollectionEntry.collection_id == collection_id)
    return (await session.exec(query.order_by(col(CollectionEntry.position)))).all()


async def _require_free_name(session: AsyncSession, name: str, but: uuid.UUID | None = None) -> None:
    for collection in (await session.exec(select(Collection))).all():
        if collection.id != but and fold(collection.name) == fold(name):
            raise ConflictError(f'There is already a collection "{collection.name}"')
