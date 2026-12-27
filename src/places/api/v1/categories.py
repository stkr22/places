"""Categories and tags."""

import uuid

from fastapi import APIRouter, status

from places.auth import CurrentUser, SessionDep
from places.schemas.category import CategoryCreate, CategoryRead, CategoryRef, CategoryUpdate, TagRead
from places.services import categories
from places.services.catalog import load_catalog

router = APIRouter(tags=["categories"])


@router.get("/categories")
async def list_categories(user: CurrentUser, session: SessionDep) -> list[CategoryRead]:
    """Return all categories."""
    return categories.list_categories(await load_catalog(session, user.id))


@router.post("/categories", status_code=status.HTTP_201_CREATED)
async def create(data: CategoryCreate, _user: CurrentUser, session: SessionDep) -> CategoryRef:
    """Add a category."""
    return CategoryRef(**(await categories.create_category(session, data)).model_dump())


@router.patch("/categories/{category_id}")
async def update(category_id: uuid.UUID, data: CategoryUpdate, _user: CurrentUser, session: SessionDep) -> CategoryRef:
    """Change the given fields of a category."""
    return CategoryRef(**(await categories.update_category(session, category_id, data)).model_dump())


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(category_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Delete a category that no place uses."""
    await categories.delete_category(session, category_id)


@router.get("/tags")
async def list_tags(user: CurrentUser, session: SessionDep) -> list[TagRead]:
    """Return all tags in use, the most common first."""
    return categories.list_tags(await load_catalog(session, user.id))
