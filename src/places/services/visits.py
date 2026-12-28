"""Logging, changing and deleting visits."""

import uuid
from collections.abc import Sequence
from datetime import date
from zoneinfo import ZoneInfo

from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.db import begin_write
from places.models import Dish, Rating, Visit
from places.models.base import utcnow
from places.schemas.visit import DishInput, VisitCreate, VisitMatch, VisitUpdate
from places.services.catalog import Catalog, VisitEntry
from places.services.errors import NotFoundError
from places.services.places import get_place
from places.services.text import clean_list, contains_all_words, fold


async def get_visit(session: AsyncSession, visit_id: uuid.UUID) -> Visit:
    """Return a visit, or raise NotFoundError."""
    visit = await session.get(Visit, visit_id)
    if visit is None:
        raise NotFoundError("Visit not found")
    return visit


async def log_visit(
    session: AsyncSession, user_id: uuid.UUID, place_id: uuid.UUID, data: VisitCreate
) -> tuple[Visit, bool]:
    """Add a visit. Returns it, and whether it was merged into the one already logged for that day."""
    await begin_write(session)
    result = await store_visit(session, user_id, place_id, data)
    await session.commit()
    return result


async def store_visit(
    session: AsyncSession, user_id: uuid.UUID, place_id: uuid.UUID, data: VisitCreate
) -> tuple[Visit, bool]:
    """Do the work of ``log_visit`` within the caller's transaction.

    Two people telling about the same evening should end up with one visit and two ratings.
    """
    place = await get_place(session, place_id)
    today = utcnow().astimezone(ZoneInfo(place.timezone)).date()
    visited_on = data.visited_on if "visited_on" in data.model_fields_set else today
    if visited_on is not None and not data.separate:
        same_day = select(Visit).where(Visit.place_id == place_id, Visit.visited_on == visited_on)
        existing = (await session.exec(same_day.order_by(col(Visit.created_at)))).first()
        if existing is not None:
            await _merge(session, user_id, existing, data)
            return existing, True
    visit = Visit(
        place_id=place_id,
        visited_on=visited_on,
        notes=data.notes,
        companions=data.companions,
        spent=data.spent,
        currency=data.currency,
        created_by=user_id,
    )
    session.add(visit)
    await session.flush()
    _add_dishes(session, visit.id, data.dishes)
    await _rate(session, visit.id, user_id, data.my_rating)
    await session.flush()
    return visit, False


async def update_visit(session: AsyncSession, user_id: uuid.UUID, visit_id: uuid.UUID, data: VisitUpdate) -> Visit:
    """Change the given fields of a visit; the rating is the user's own."""
    await begin_write(session)
    visit = await get_visit(session, visit_id)
    changes = data.model_dump(exclude_unset=True, include={"visited_on", "notes", "companions", "spent", "currency"})
    visit.sqlmodel_update(changes)
    session.add(visit)
    if "dishes" in data.model_fields_set:
        await session.exec(delete(Dish).where(col(Dish.visit_id) == visit_id))
        _add_dishes(session, visit_id, data.dishes)
    if "my_rating" in data.model_fields_set:
        await _rate(session, visit_id, user_id, data.my_rating)
    await session.commit()
    return visit


async def delete_visit(session: AsyncSession, visit_id: uuid.UUID) -> None:
    """Delete a visit. Its photos stay with the place."""
    await session.delete(await get_visit(session, visit_id))
    await session.commit()


def find_visits(  # noqa: PLR0913 - independent optional filters
    catalog: Catalog,
    *,
    text: str = "",
    dish: str = "",
    companion: str = "",
    place_id: uuid.UUID | None = None,
    after: date | None = None,
    before: date | None = None,
) -> list[VisitMatch]:
    """Return matching visits across all places, newest first and unknown dates last."""

    def matches(entry: VisitEntry, place_text: str) -> bool:
        visit = entry.visit
        if after and (visit.visited_on is None or visit.visited_on < after):
            return False
        if before and (visit.visited_on is None or visit.visited_on > before):
            return False
        if companion and not any(contains_all_words(fold(name), companion) for name in visit.companions):
            return False
        if dish and not any(contains_all_words(fold(d.name), dish) for d in entry.dishes):
            return False
        return contains_all_words(f"{place_text} {entry.text()}", text)

    found = [
        VisitMatch(**catalog.visit_read(entry).model_dump(), place_name=place.place.name)
        for place in catalog.places.values()
        if place_id is None or place.place.id == place_id
        for entry in place.visits
        if matches(entry, fold(place.place.name))
    ]
    return sorted(found, key=lambda match: match.visited_on or date.min, reverse=True)


async def _merge(session: AsyncSession, user_id: uuid.UUID, visit: Visit, data: VisitCreate) -> None:
    if data.notes and fold(data.notes) not in fold(visit.notes):
        visit.notes = f"{visit.notes}\n{data.notes}".strip()
    visit.companions = clean_list([*visit.companions, *data.companions])
    if data.spent is not None:
        # Both saw the same bill, so the newer figure corrects the older one.
        visit.spent, visit.currency = data.spent, data.currency
    session.add(visit)
    known = {fold(dish.name): dish for dish in await _dishes(session, visit.id)}
    new = [dish for dish in data.dishes if fold(dish.name) not in known]
    for dish in data.dishes:
        if (stored := known.get(fold(dish.name))) is not None:
            stored.liked = stored.liked if dish.liked is None else dish.liked
            stored.remark = dish.remark or stored.remark
            session.add(stored)
    _add_dishes(session, visit.id, new, start=len(known))
    if data.my_rating is not None:
        await _rate(session, visit.id, user_id, data.my_rating)
    await session.flush()


async def _dishes(session: AsyncSession, visit_id: uuid.UUID) -> Sequence[Dish]:
    return (await session.exec(select(Dish).where(Dish.visit_id == visit_id))).all()


def _add_dishes(session: AsyncSession, visit_id: uuid.UUID, dishes: Sequence[DishInput], start: int = 0) -> None:
    session.add_all(
        Dish(visit_id=visit_id, position=position, **dish.model_dump()) for position, dish in enumerate(dishes, start)
    )


async def _rate(session: AsyncSession, visit_id: uuid.UUID, user_id: uuid.UUID, stars: int | None) -> None:
    """Set or, with None, remove one person's rating."""
    query = select(Rating).where(Rating.visit_id == visit_id, Rating.user_id == user_id)
    rating = (await session.exec(query)).first()
    if stars is None:
        if rating is not None:
            await session.delete(rating)
        return
    if rating is None:
        rating = Rating(visit_id=visit_id, user_id=user_id, stars=stars)
    rating.stars = stars
    session.add(rating)
