"""All places with what belongs to them, loaded at once.

A personal collection is hundreds of places, so reading everything takes milliseconds. In return every filter
is plain Python, and ratings, accents and opening hours have a single implementation.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from functools import cached_property
from statistics import fmean
from typing import Any, cast
from zoneinfo import ZoneInfo

from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.config import get_settings
from places.db import begin_read
from places.models import (
    Category,
    Collection,
    CollectionEntry,
    Dish,
    MatchStatus,
    Photo,
    Place,
    ProviderMatch,
    ProviderValue,
    Rating,
    User,
    Visit,
)
from places.models.base import utcnow
from places.schemas.category import CategoryRef
from places.schemas.place import Closure, CollectionRef, PhotoRead, PlaceRead, PlaceSummary, ReviewReason
from places.schemas.provider import Description, HoursInUse, HoursVersion, MatchCandidate, MatchRead, UnclearMatch
from places.schemas.visit import DishRead, RatingRead, VisitRead
from places.services.errors import NotFoundError
from places.services.geo import distance_m
from places.services.hours import clearly_differ, is_open
from places.services.links import map_links
from places.services.text import clean_tags, fold

MANUAL = "manual"
# About a city.
_NEIGHBOUR_M = 25_000
_NEIGHBOUR_DEGREES = 0.25
_SUGGESTIONS = 3
# Whom to believe first, after a person. Hours read on the place's own website beat everyone else's.
_PROVIDER_ORDER = ("website", "osm")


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
    matches: list[ProviderMatch] = field(default_factory=list)
    # Most trusted provider first.
    values: list[ProviderValue] = field(default_factory=list)

    def provided(self, name: str) -> list[ProviderValue]:
        """Return what the providers say about a field, most trusted first."""
        return [value for value in self.values if value.field == name]

    def provided_text(self, name: str) -> str:
        """Return the most trusted provider's text for a field."""
        return next((value.value for value in self.provided(name)), "")

    @property
    def provider_tags(self) -> list[str]:
        """Tags from the providers that nobody entered by hand."""
        own = {fold(tag) for tag in self.place.tags}
        tags = clean_tags([tag for value in self.provided("tags") for tag in value.value])
        return [tag for tag in tags if fold(tag) not in own]

    @property
    def all_tags(self) -> list[str]:
        """Tags entered by hand, then those from the providers."""
        return [*self.place.tags, *self.provider_tags]

    @cached_property
    def week(self) -> dict[str, list[dict[str, str]]] | None:
        """The opening hours that count; None if unknown."""
        if self.place.opening_hours is not None:
            return self.place.opening_hours
        return next((value.value["week"] for value in self.provided("opening_hours") if value.value["week"]), None)

    @cached_property
    def hours_in_use(self) -> HoursInUse | None:
        """Return the opening hours that count, with their source and what the other sources say."""
        versions = [
            HoursVersion(
                source=value.provider,
                week=value.value["week"],
                text=value.value["text"],
                source_url=value.source_url,
                as_of=value.source_date or value.fetched_at,
            )
            # Hours that a week can express come first; the text of the others is still worth showing.
            for value in sorted(self.provided("opening_hours"), key=lambda value: not value.value["week"])
        ]
        if self.place.opening_hours is not None:
            checked = self.place.hours_checked_on
            own = HoursVersion.model_validate(
                {
                    "source": MANUAL,
                    "week": self.place.opening_hours,
                    "text": "",
                    "source_url": "",
                    # Noon is the same day nearly everywhere.
                    "as_of": datetime.combine(checked, time(12), UTC) if checked else None,
                }
            )
            versions.insert(0, own)
        if not versions:
            return None
        used, *others = versions
        # What a person checked has settled the question, until a source has something newer to say.
        rivals = others if used.source != MANUAL else [other for other in others if _is_newer(other, used)]
        disputed = used.week is not None and any(
            clearly_differ(used.week.model_dump(), other.week.model_dump()) for other in rivals if other.week
        )
        return HoursInUse(**used.model_dump(), disputed=disputed, others=others)

    def closed_at(self, moment: datetime) -> Closure | None:
        """Tell whether a person said that it is closed at this time, for good or for now."""
        place = self.place
        if place.reopens_on and moment.astimezone(ZoneInfo(place.timezone)).date() >= place.reopens_on:
            return None
        return cast("Closure | None", place.closed)

    @property
    def review(self) -> list[ReviewReason]:
        """What about this entry needs a person's look."""
        reasons: dict[ReviewReason, bool] = {
            "flag": self.place.flag is not None,
            "hours": bool(self.hours_in_use and self.hours_in_use.disputed),
            "match": any(match.status == MatchStatus.UNCLEAR for match in self.matches),
            # Renovations take longer than planned, so nobody should rely on the date.
            "reopening": self.place.closed is not None and self.closed_at(utcnow()) is None,
        }
        return [reason for reason, applies in reasons.items() if applies]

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
        names = (name for value in self.provided("names") for name in value.value)
        own = fold(" ".join((place.name, *names, place.address, self.category.name, *self.all_tags, place.notes)))
        return " ".join((own, *(entry.text() for entry in self.visits)))

    def open_at(self, moment: datetime) -> bool | None:
        """Tell whether the place is open; None if its hours are unknown."""
        if self.closed_at(moment):
            return False
        return is_open(self.week, moment, self.place.timezone)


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

    def children(self, collection_id: uuid.UUID) -> list[Collection]:
        """Return the collections in a collection, by name."""
        return [collection for collection in self.collections if collection.parent_id == collection_id]

    def places_within(self, collection_id: uuid.UUID) -> list[uuid.UUID]:
        """Return the places of a collection in order, followed by those of the collections in it."""
        ids = [collection_id, *(child.id for child in self.children(collection_id))]
        return list(dict.fromkeys(place_id for i in ids for place_id in self.collection_places.get(i, [])))

    def unclear_matches(self) -> list[UnclearMatch]:
        """Return the matches that wait for a decision, by name of the place."""
        found = [
            UnclearMatch(
                place_id=entry.place.id,
                name=entry.place.name,
                address=entry.place.address,
                provider=match.provider,
                candidates=[MatchCandidate.model_validate(candidate) for candidate in match.candidates],
            )
            for entry in self.places.values()
            for match in entry.matches
            if match.status == MatchStatus.UNCLEAR
        ]
        return sorted(found, key=lambda match: fold(match.name))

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
            spent=visit.spent,
            currency=visit.currency,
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
                    "hours_checked_on",
                    "opening_hours_note",
                    "timezone",
                    "reservation_url",
                    "reservation_hint",
                    "google_place_id",
                    "google_maps_url",
                    "apple_maps_url",
                    "created_at",
                }
            ),
            visits=[self.visit_read(visit) for visit in entry.visits],
            photos=[PhotoRead.model_validate(photo, from_attributes=True) for photo in entry.photos],
            collections=[CollectionRef(id=c.id, name=c.name) for c in entry.collections],
            suggested_collections=self._suggest_collections(entry),
            hours_in_use=entry.hours_in_use,
            website_in_use=place.website or entry.provided_text("website"),
            phone_in_use=place.phone or entry.provided_text("phone"),
            description=next(
                (Description.model_validate(value.value) for value in entry.provided("description")), None
            ),
            reviews_url=entry.provided_text("reviews_url"),
            matches=[MatchRead.model_validate(match, from_attributes=True) for match in entry.matches],
        )

    def _suggest_collections(self, entry: PlaceEntry) -> list[CollectionRef]:
        """Return the collections that places close by are in; those of the same category count more."""
        present = {collection.id for collection in entry.collections}
        place = entry.place
        scores: Counter[uuid.UUID] = Counter()
        for other in self.places.values():
            # The cheap check first: an export asks this for every place.
            if other is entry or not other.collections or abs(other.place.lat - place.lat) > _NEIGHBOUR_DEGREES:
                continue
            if distance_m(place.lat, place.lon, other.place.lat, other.place.lon) <= _NEIGHBOUR_M:
                weight = 3 if other.place.category_id == place.category_id else 1
                scores.update({c.id: weight for c in other.collections if c.id not in present})
        best = sorted(self.collections, key=lambda c: -scores[c.id])[:_SUGGESTIONS]
        return [CollectionRef(id=c.id, name=c.name) for c in best if scores[c.id]]

    @staticmethod
    def _summary_fields(entry: PlaceEntry) -> dict[str, Any]:
        place = entry.place
        hours = entry.hours_in_use
        cover = next(iter(entry.photos), None)
        return {
            "id": place.id,
            "name": place.name,
            "lat": place.lat,
            "lon": place.lon,
            "address": place.address,
            "category": CategoryRef.model_validate(entry.category, from_attributes=True),
            "tags": place.tags,
            "price_level": place.price_level,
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
            "hours_source": hours.source if hours else None,
            "hours_as_of": hours.as_of.date() if hours and hours.as_of else None,
            "hours_disputed": bool(hours and hours.disputed),
            "provider_tags": entry.provider_tags,
            "closed_permanently": bool(entry.provided("closed_permanently")),
            "closed": entry.closed_at(utcnow()),
            "reopens_on": place.reopens_on,
            "flag": place.flag,
            "review": entry.review,
            "links": map_links(place),
        }


def _is_newer(other: HoursVersion, own: HoursVersion) -> bool:
    return bool(own.as_of and other.as_of and other.as_of.date() > own.as_of.date())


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
    for photo in sorted(await _all(session, Photo), key=lambda photo: photo.position):
        places[photo.place_id].photos.append(photo)
        if photo.visit_id is not None:
            visits[photo.visit_id].photo_ids.append(photo.id)
    newest_first = sorted(
        visits.values(), key=lambda entry: (entry.visit.visited_on or date.min, entry.visit.created_at), reverse=True
    )
    for entry in newest_first:
        places[entry.visit.place_id].visits.append(entry)

    for match in await _all(session, ProviderMatch):
        places[match.place_id].matches.append(match)
    rank = {provider: position for position, provider in enumerate(_PROVIDER_ORDER)}
    for value in sorted(
        await _all(session, ProviderValue), key=lambda v: (rank.get(v.provider, len(rank)), v.provider)
    ):
        places[value.place_id].values.append(value)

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
