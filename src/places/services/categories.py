"""Categories and tags."""

import uuid
from collections import Counter

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.db import begin_write
from places.models import Category, Place
from places.schemas.category import CategoryCreate, CategoryRead, CategoryUpdate, TagRead
from places.services.catalog import Catalog
from places.services.errors import ConflictError, NotFoundError
from places.services.text import fold


def list_categories(catalog: Catalog) -> list[CategoryRead]:
    """Return all categories with the number of places in each."""
    counts = Counter(entry.place.category_id for entry in catalog.places.values())
    return [CategoryRead(**c.model_dump(), place_count=counts[c.id]) for c in catalog.categories]


def list_tags(catalog: Catalog) -> list[TagRead]:
    """Return all tags in use, also those from outside sources, the most common first."""
    counts = Counter(tag for entry in catalog.places.values() for tag in entry.all_tags)
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [TagRead(name=name, place_count=count) for name, count in ordered]


async def create_category(session: AsyncSession, data: CategoryCreate) -> Category:
    """Add a category."""
    await begin_write(session)
    await _require_free_name(session, data.name)
    category = Category(**data.model_dump())
    session.add(category)
    await session.commit()
    return category


async def update_category(session: AsyncSession, category_id: uuid.UUID, data: CategoryUpdate) -> Category:
    """Change the given fields of a category."""
    await begin_write(session)
    category = await _get(session, category_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes:
        await _require_free_name(session, changes["name"], but=category_id)
    category.sqlmodel_update(changes)
    session.add(category)
    await session.commit()
    return category


async def delete_category(session: AsyncSession, category_id: uuid.UUID) -> None:
    """Delete a category that no place uses."""
    await begin_write(session)
    category = await _get(session, category_id)
    if (await session.exec(select(Place.id).where(Place.category_id == category_id).limit(1))).first():
        raise ConflictError("Places still use this category. Move them to another one first.")
    await session.delete(category)
    await session.commit()


async def _get(session: AsyncSession, category_id: uuid.UUID) -> Category:
    category = await session.get(Category, category_id)
    if category is None:
        raise NotFoundError("Category not found")
    return category


async def _require_free_name(session: AsyncSession, name: str, but: uuid.UUID | None = None) -> None:
    for category in (await session.exec(select(Category))).all():
        if category.id != but and fold(category.name) == fold(name):
            raise ConflictError(f'There is already a category "{category.name}"')
