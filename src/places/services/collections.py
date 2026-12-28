"""Named, ordered groups of places."""

import uuid
from collections.abc import Collection as AnyOf
from collections.abc import Sequence

from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.db import begin_write
from places.models import Collection, CollectionEntry, Place
from places.schemas.collection import CollectionCreate, CollectionRead, CollectionSummary, CollectionUpdate
from places.schemas.place import CollectionRef
from places.services.catalog import Catalog
from places.services.errors import ConflictError, InvalidRequestError, NotFoundError
from places.services.text import fold

_PREVIEW_COVERS = 4


def list_collections(catalog: Catalog) -> list[CollectionSummary]:
    """Return all collections by name."""
    return [_summary(catalog, collection) for collection in catalog.collections]


def _summary(catalog: Catalog, collection: Collection) -> CollectionSummary:
    place_ids = catalog.places_within(collection.id)
    covers = [photo.id for place_id in place_ids for photo in catalog.places[place_id].photos if photo.is_cover]
    return CollectionSummary(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        parent_id=collection.parent_id,
        place_count=len(place_ids),
        cover_photo_ids=covers[:_PREVIEW_COVERS],
    )


def read_collection(catalog: Catalog, collection_id: uuid.UUID) -> CollectionRead:
    """Return a collection with its places in order."""
    by_id = {collection.id: collection for collection in catalog.collections}
    collection = by_id.get(collection_id)
    if collection is None:
        raise NotFoundError("Collection not found")
    parent = by_id[collection.parent_id] if collection.parent_id else None
    own = catalog.collection_places.get(collection_id, [])
    below = catalog.places_within(collection_id)[len(own) :]
    return CollectionRead(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        parent=CollectionRef(id=parent.id, name=parent.name) if parent else None,
        children=[_summary(catalog, child) for child in catalog.children(collection_id)],
        places=[catalog.summary(catalog.places[i]) for i in own],
        places_in_children=[catalog.summary(catalog.places[i]) for i in below],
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
    await _require_parent(session, data.parent_id)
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
    if "parent_id" in changes:
        await _require_parent(session, changes["parent_id"], of=collection_id)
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


async def _require_parent(session: AsyncSession, parent_id: uuid.UUID | None, of: uuid.UUID | None = None) -> None:
    """Keep it at one level, which also rules out circles."""
    if parent_id is None:
        return
    parent = await session.get(Collection, parent_id)
    if parent is None:
        raise InvalidRequestError("The collection to put it in doesn't exist (any more)")
    if parent.parent_id is not None:
        raise InvalidRequestError(f'"{parent.name}" is itself part of a collection, so it can\'t hold others')
    if parent_id == of or (of and (await session.exec(select(Collection).where(Collection.parent_id == of))).first()):
        raise InvalidRequestError("A collection that holds others can't be part of one")


async def _require_free_name(session: AsyncSession, name: str, but: uuid.UUID | None = None) -> None:
    for collection in (await session.exec(select(Collection))).all():
        if collection.id != but and fold(collection.name) == fold(name):
            raise ConflictError(f'There is already a collection "{collection.name}"')
