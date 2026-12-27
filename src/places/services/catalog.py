"""All places with what belongs to them, loaded at once.

A personal collection is hundreds of places, so reading everything takes milliseconds. In return every filter
is plain Python, and ratings, accents and opening hours have a single implementation.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from statistics import fmean
from typing import Any

from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.config import get_settings
from places.db import begin_read
from places.models import Category, Collection, CollectionEntry, Dish, Photo, Place, Rating, User, Visit
from places.models.base import utcnow
from places.schemas.category import CategoryRef
from places.schemas.place import CollectionRef, PhotoRead, PlaceRead, PlaceSummary
from places.schemas.visit import DishRead, RatingRead, VisitRead
from places.services.errors import NotFoundError
from places.services.hours import is_open
from places.services.links import map_links
from places.services.text import fold


@dataclass
class VisitEntry:
    """A visit with everything that belongs to it."""

    visit: Visit
    ratings: list[Rating] = field(default_factory=list)
    dishes: list[Dish] = field(default_factory=list)
    photo_ids: list[uuid.UUID] = field(default_factory=list)

    def stars_by(self, user_id: uuid.UUID) -> int | None:
        """Return this person's rating."""
        return next((rating.stars for rating in self.ratings if rating.user_id == user_id), None)

    def text(self) -> str:
        """Return everything a text search looks at, folded."""
        visit = self.visit
        dishes = (f"{dish.name} {dish.remark}" for dish in self.dishes)
        return fold(" ".join((visit.notes, *visit.companions, *dishes)))


@dataclass
class PlaceEntry:
    """A place with its visits (newest first, unknown dates last), photos and collections."""

    place: Place
    category: Category
    user_id: uuid.UUID
    visits: list[VisitEntry] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)
    collections: list[Collection] = field(default_factory=list)

    @property
    def rating_average(self) -> float | None:
        """Mean of all ratings by everyone."""
        stars = [rating.stars for entry in self.visits for rating in entry.ratings]
        return round(fmean(stars), 2) if stars else None

    @property
    def rating_last(self) -> float | None:
        """Mean of the ratings on the newest visit that has any."""
        newest = next((entry.ratings for entry in self.visits if entry.ratings), None)
        return round(fmean(rating.stars for rating in newest), 2) if newest else None

    @property
    def rating_mine(self) -> int | None:
        """The current user's rating on their newest rated visit."""
        return next((stars for entry in self.visits if (stars := entry.stars_by(self.user_id)) is not None), None)

    @property
    def liked(self) -> bool:
        """Whether the current user liked it."""
        return self.rating_mine is not None and self.rating_mine >= get_settings().LIKED_THRESHOLD

    @property
    def last_visit(self) -> date | None:
        """Date of the newest visit; unknown dates sort last, so the first entry decides."""
        return self.visits[0].visit.visited_on if self.visits else None

    @property
    def liked_dishes(self) -> list[str]:
        """Dishes whose newest verdict is good."""
        verdicts: dict[str, tuple[str, bool]] = {}
        for entry in self.visits:
            for dish in entry.dishes:
                if dish.liked is not None:
                    verdicts.setdefault(fold(dish.name), (dish.name, dish.liked))
        return [name for name, liked in verdicts.values() if liked]

    def text(self) -> str:
        """Return everything a text search looks at, folded."""
        place = self.place
        own = fold(" ".join((place.name, place.address, self.category.name, *place.tags, place.notes)))
        return " ".join((own, *(entry.text() for entry in self.visits)))

    def open_at(self, moment: datetime) -> bool | None:
        """Tell whether the place is open; None if its hours are unknown."""
        return is_open(self.place.opening_hours, moment, self.place.timezone)


@dataclass
class Catalog:
    """Everything that is stored, seen by one user."""

    user_id: uuid.UUID
    places: dict[uuid.UUID, PlaceEntry]
    categories: list[Category]
    collections: list[Collection]
    # Place ids per collection, in order.
    collection_places: dict[uuid.UUID, list[uuid.UUID]]
    user_names: dict[uuid.UUID, str]

    def place(self, place_id: uuid.UUID) -> PlaceEntry:
        """Return a place, or raise NotFoundError."""
        entry = self.places.get(place_id)
        if entry is None:
            raise NotFoundError("Place not found")
        return entry

    def visit_read(self, entry: VisitEntry) -> VisitRead:
        """Convert a visit for output."""
        visit = entry.visit
        ratings = [
            RatingRead(
                user_id=rating.user_id,
                user_name=self.user_names.get(rating.user_id, "?"),
                stars=rating.stars,
                mine=rating.user_id == self.user_id,
            )
            for rating in entry.ratings
        ]
        return VisitRead(
            id=visit.id,
            place_id=visit.place_id,
            visited_on=visit.visited_on,
            notes=visit.notes,
            companions=visit.companions,
            dishes=[DishRead(name=d.name, liked=d.liked, remark=d.remark) for d in entry.dishes],
            ratings=sorted(ratings, key=lambda rating: (not rating.mine, rating.user_name)),
            my_rating=entry.stars_by(self.user_id),
            photo_ids=entry.photo_ids,
        )

    def summary(self, entry: PlaceEntry) -> PlaceSummary:
        """Convert a place for lists."""
        return PlaceSummary(**self._summary_fields(entry))

    def place_read(self, entry: PlaceEntry) -> PlaceRead:
        """Convert a place with all details."""
        place = entry.place
        return PlaceRead(
            **self._summary_fields(entry),
            **place.model_dump(
                include={
                    "notes",
                    "website",
                    "phone",
                    "opening_hours",
                    "opening_hours_note",
                    "timezone",
                    "reservation_url",
                    "reservation_hint",
                    "google_place_id",
                    "created_at",
                }
            ),
            visits=[self.visit_read(visit) for visit in entry.visits],
            photos=[PhotoRead.model_validate(photo, from_attributes=True) for photo in entry.photos],
            collections=[CollectionRef(id=c.id, name=c.name) for c in entry.collections],
        )

    @staticmethod
    def _summary_fields(entry: PlaceEntry) -> dict[str, Any]:
        place = entry.place
        cover = next((photo for photo in entry.photos if photo.is_cover), None)
        return {
            "id": place.id,
            "name": place.name,
            "lat": place.lat,
            "lon": place.lon,
            "address": place.address,
            "category": CategoryRef.model_validate(entry.category, from_attributes=True),
            "tags": place.tags,
            "rating_average": entry.rating_average,
            "rating_last": entry.rating_last,
            "rating_mine": entry.rating_mine,
            "rating_count": sum(len(visit.ratings) for visit in entry.visits),
            "liked": entry.liked,
            "visit_count": len(entry.visits),
            "last_visit": entry.last_visit,
            "liked_dishes": entry.liked_dishes,
            "cover_photo_id": cover.id if cover else None,
            "open_now": entry.open_at(utcnow()),
            "links": map_links(place),
        }


async def _all[T: SQLModel](session: AsyncSession, model: type[T]) -> Sequence[T]:
    # Objects read earlier in this request are brought up to date as well.
    return (await session.exec(select(model).execution_options(populate_existing=True))).all()


async def load_catalog(session: AsyncSession, user_id: uuid.UUID) -> Catalog:
    """Load everything, seen by the given user."""
    # One snapshot for all tables: a rating must not turn up whose visit was added in between.
    own_transaction = await begin_read(session)
    catalog = await _load(session, user_id)
    if own_transaction:
        # Callers may go on to wait for other services, or to write, which a read transaction can't turn into.
        await session.commit()
    return catalog


async def _load(session: AsyncSession, user_id: uuid.UUID) -> Catalog:
    categories = sorted(await _all(session, Category), key=lambda category: fold(category.name))
    by_category = {category.id: category for category in categories}
    places = {
        place.id: PlaceEntry(place=place, category=by_category[place.category_id], user_id=user_id)
        for place in await _all(session, Place)
    }
    visits = {visit.id: VisitEntry(visit=visit) for visit in await _all(session, Visit)}
    for rating in await _all(session, Rating):
        visits[rating.visit_id].ratings.append(rating)
    for dish in sorted(await _all(session, Dish), key=lambda dish: dish.position):
        visits[dish.visit_id].dishes.append(dish)
    for photo in sorted(await _all(session, Photo), key=lambda photo: (not photo.is_cover, photo.created_at)):
        places[photo.place_id].photos.append(photo)
        if photo.visit_id is not None:
            visits[photo.visit_id].photo_ids.append(photo.id)
    newest_first = sorted(
        visits.values(), key=lambda entry: (entry.visit.visited_on or date.min, entry.visit.created_at), reverse=True
    )
    for entry in newest_first:
        places[entry.visit.place_id].visits.append(entry)

    collections = sorted(await _all(session, Collection), key=lambda collection: fold(collection.name))
    by_collection = {collection.id: collection for collection in collections}
    content: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for link in sorted(await _all(session, CollectionEntry), key=lambda link: link.position):
        content[link.collection_id].append(link.place_id)
        places[link.place_id].collections.append(by_collection[link.collection_id])
    return Catalog(
        user_id=user_id,
        places=places,
        categories=categories,
        collections=collections,
        collection_places=content,
        user_names={user.id: user.display_name for user in await _all(session, User)},
    )
