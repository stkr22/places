"""The one search behind the map, the list and the agent."""

import uuid
from collections.abc import Callable
from datetime import date, datetime
from difflib import get_close_matches
from statistics import median
from zoneinfo import ZoneInfo

from sqlmodel.ext.asyncio.session import AsyncSession

from places.config import get_settings
from places.models import Area
from places.models.base import utcnow
from places.schemas.search import OriginUsed, PlaceResult, SearchParams, SearchResponse, SortBy
from places.services.borders import find_area, shape_of
from places.services.catalog import Catalog, PlaceEntry, load_catalog
from places.services.errors import InvalidRequestError
from places.services.geo import distance_m
from places.services.geocode import GeocoderUnavailableError, get_geocoder
from places.services.text import contains_all_words, fold
from places.services.travel import TravelAnswer, get_travel_client, possible

_FAR = float("inf")


async def search_places(
    session: AsyncSession,
    user_id: uuid.UUID,
    params: SearchParams,
    *,
    routed: bool = True,
    include_outside: bool = False,
) -> SearchResponse:
    """Return matching places in order.

    ``routed=False`` leaves out the travel times, for an instant first answer with all places that could be in reach.
    ``include_outside`` also returns the places that only miss the distance or time limit.
    """
    catalog = await load_catalog(session, user_id)

    notes = _unknown_tags(catalog, params)
    moment = _moment(params)
    collection_order = _collection_order(catalog, params)
    area = await _area(session, params)
    if area and area.id != params.area:
        # Names are ambiguous, so say which one was meant.
        notes.append(f"Places within the borders of {area.full_name}.")
    entries = _filter(catalog, params, moment or utcnow(), collection_order, area)
    origin = await _origin(catalog, params)
    hidden: list[PlaceEntry] = []
    if (params.open_now or params.open_at) and not params.include_unknown_hours:
        params_with = params.model_copy(update={"include_unknown_hours": True})
        with_unknown = _filter(catalog, params_with, moment or utcnow(), collection_order, area)
        found = {entry.place.id for entry in entries}
        hidden = [entry for entry in with_unknown if entry.place.id not in found]

    results: list[PlaceResult] = []
    outside: list[PlaceResult] = []
    answer = await _travel(params, origin, entries + hidden, moment, routed=routed)
    for entry in entries:
        result = PlaceResult(**catalog.summary(entry).model_dump())
        if origin:
            distance = distance_m(origin.lat, origin.lon, entry.place.lat, entry.place.lon)
            result.distance_m = round(distance)
            result.within_radius = distance <= params.radius_m if params.radius_m else None
        if params.open_at is not None and moment:
            result.open_at_requested_time = entry.open_at(moment)
        if answer:
            result.travel = answer.times.get(entry.place.id)
            is_unknown = entry.place.id in answer.unknown
            result.within_minutes = None if is_unknown else result.travel is not None
            result.time_unknown = is_unknown and routed
        (outside if _is_within(params, origin, entry, answer) is False else results).append(result)

    order = _order(params, collection_order, {e.place.id: e.place.created_at for e in entries})
    return SearchResponse(
        results=sorted(results, key=order),
        outside=sorted(outside, key=order) if include_outside else [],
        origin=origin,
        unknown_hours=sum(_is_within(params, origin, entry, answer) is True for entry in hidden),
        travel_unavailable=routed and answer is not None and answer.unavailable,
        notes=notes + (answer.notes if answer else []),
        attribution=answer.attribution if answer else None,
    )


def _is_within(
    params: SearchParams, origin: OriginUsed | None, entry: PlaceEntry, answer: TravelAnswer | None
) -> bool | None:
    """Tell whether a place is within the distance or the time; None if its travel time is unknown."""
    if not origin or not (params.radius_m or answer):
        return True
    place = entry.place
    if params.radius_m and distance_m(origin.lat, origin.lon, place.lat, place.lon) <= params.radius_m:
        return True
    if answer and place.id in answer.unknown:
        return None
    return bool(answer) and place.id in answer.times


def lookup_bias(catalog: Catalog) -> tuple[float, float] | None:
    """Return the middle of the user's places; "Marktplatz" then means the one in their city."""
    places = [entry.place for entry in catalog.places.values()]
    if not places:
        return None
    return median(place.lat for place in places), median(place.lon for place in places)


def _moment(params: SearchParams) -> datetime | None:
    if params.open_at is None or params.open_at.tzinfo is not None:
        return params.open_at
    return params.open_at.replace(tzinfo=ZoneInfo(get_settings().DEFAULT_TIMEZONE))


def _collection_order(catalog: Catalog, params: SearchParams) -> dict[uuid.UUID, int] | None:
    if not params.collection:
        return None
    wanted = fold(params.collection)
    for collection in catalog.collections:
        if wanted in (str(collection.id), fold(collection.name)):
            return {place_id: i for i, place_id in enumerate(catalog.places_within(collection.id))}
    names = ", ".join(collection.name for collection in catalog.collections) or "none"
    raise InvalidRequestError(f'There is no collection "{params.collection}". Existing ones: {names}.')


def _category_ids(catalog: Catalog, params: SearchParams) -> set[uuid.UUID]:
    by_name = {fold(category.name): category.id for category in catalog.categories}
    by_name |= {str(category.id): category.id for category in catalog.categories}
    unknown = [name for name in params.category if fold(name) not in by_name]
    if unknown:
        names = ", ".join(category.name for category in catalog.categories)
        raise InvalidRequestError(f'There is no category "{unknown[0]}". Existing ones: {names}.')
    return {by_name[fold(name)] for name in params.category}


def _unknown_tags(catalog: Catalog, params: SearchParams) -> list[str]:
    """Explain an empty answer: agents guess tags in the wrong language or spelling."""
    known = {fold(tag): tag for entry in catalog.places.values() for tag in entry.all_tags}
    unknown = [tag for tag in params.tags if fold(tag) not in known]
    if not unknown:
        return []
    # Only what comes close: a collection has hundreds of tags.
    close = {
        name: None
        for tag in unknown
        for name in (*(n for n in known if fold(tag) in n or n in fold(tag)), *get_close_matches(fold(tag), known, n=5))
    }
    hint = f" Similar: {', '.join(known[name] for name in list(close)[:10])}." if close else ""
    return [f"No place has the tag {', '.join(unknown)}.{hint}"]


def _filter(
    catalog: Catalog,
    params: SearchParams,
    moment: datetime,
    collection_order: dict[uuid.UUID, int] | None,
    area: Area | None,
) -> list[PlaceEntry]:
    categories = _category_ids(catalog, params)
    shape = shape_of(area) if area else None
    tags = {fold(tag) for tag in params.tags}
    checks: list[tuple[bool, Callable[[PlaceEntry], bool]]] = [
        (collection_order is not None, lambda e: e.place.id in (collection_order or {})),
        (bool(categories), lambda e: e.place.category_id in categories),
        (bool(tags), lambda e: tags <= {fold(tag) for tag in e.all_tags}),
        (params.min_rating is not None, lambda e: (e.rating_average or 0) >= (params.min_rating or 0)),
        (bool(params.price), lambda e: e.place.price_level in params.price),
        (shape is not None, lambda e: shape is not None and shape.contains(e.place.lat, e.place.lon)),
        (params.liked is not None, lambda e: e.liked == params.liked),
        (params.needs_review is not None, lambda e: bool(e.review) == params.needs_review),
        # Whoever names a place wants to find it, open or not.
        (
            not (params.include_closed or params.text.strip() or params.needs_review),
            lambda e: e.place.closed != "for_good",
        ),
        (params.visited is not None, lambda e: bool(e.visits) == params.visited),
        (
            params.last_visit_before is not None,
            lambda e: e.last_visit is not None and e.last_visit < (params.last_visit_before or date.max),
        ),
        (
            params.last_visit_after is not None,
            lambda e: e.last_visit is not None and e.last_visit > (params.last_visit_after or date.min),
        ),
        (
            params.open_now or params.open_at is not None,
            lambda e: params.include_unknown_hours if (is_open := e.open_at(moment)) is None else is_open,
        ),
        (bool(params.text.strip()), lambda e: contains_all_words(e.text(), params.text)),
    ]
    active = [check for wanted, check in checks if wanted]
    return [entry for entry in catalog.places.values() if all(check(entry) for check in active)]


async def _area(session: AsyncSession, params: SearchParams) -> Area | None:
    if not params.area:
        return None
    try:
        area = await find_area(session, params.area)
    except GeocoderUnavailableError as error:
        raise InvalidRequestError(f"{error}. Give an origin with radius_m instead.") from error
    if area is None:
        raise InvalidRequestError(f'No borders found for "{params.area}". Give an origin with radius_m instead.')
    return area


async def _origin(catalog: Catalog, params: SearchParams) -> OriginUsed | None:
    if params.lat is not None and params.lon is not None:
        return OriginUsed(name=None, lat=params.lat, lon=params.lon, alternatives=[])
    if not params.origin:
        return None
    try:
        found = await get_geocoder().lookup(params.origin, near=lookup_bias(catalog))
    except GeocoderUnavailableError as error:
        raise InvalidRequestError(f"{error}. Give the origin as lat and lon instead.") from error
    if not found:
        raise InvalidRequestError(f'Nothing found for the origin "{params.origin}".')
    labels = [", ".join(filter(None, (match.name, match.address))) for match in found]
    return OriginUsed(name=labels[0], lat=found[0].lat, lon=found[0].lon, alternatives=labels[1:4])


async def _travel(
    params: SearchParams,
    origin: OriginUsed | None,
    entries: list[PlaceEntry],
    departure: datetime | None,
    *,
    routed: bool,
) -> TravelAnswer | None:
    if not origin or not params.mode or not params.max_minutes:
        return None
    start = (origin.lat, origin.lon)
    destinations = {entry.place.id: (entry.place.lat, entry.place.lon) for entry in entries}
    if not routed:
        return TravelAnswer(unknown=possible(start, params.mode, params.max_minutes, destinations))
    return await get_travel_client().times(start, params.mode, params.max_minutes, destinations, departure)


def _order(
    params: SearchParams, collection_order: dict[uuid.UUID, int] | None, created: dict[uuid.UUID, datetime]
) -> Callable[[PlaceResult], tuple]:
    sort = params.sort
    if sort is SortBy.AUTO:
        if params.mode:
            sort = SortBy.TRAVEL_TIME
        elif params.lat is not None or params.origin:
            sort = SortBy.DISTANCE
        else:
            sort = SortBy.COLLECTION if collection_order is not None else SortBy.LAST_VISIT

    def key(result: PlaceResult) -> tuple:
        distance = _FAR if result.distance_m is None else result.distance_m
        match sort:
            case SortBy.TRAVEL_TIME:
                return (result.travel.minutes if result.travel else _FAR, distance)
            case SortBy.DISTANCE:
                return (distance,)
            case SortBy.RATING:
                return (-(result.rating_average or 0), -result.rating_count, fold(result.name))
            case SortBy.COLLECTION:
                return ((collection_order or {}).get(result.id, 0),)
            case SortBy.NAME:
                return (fold(result.name),)
        # A newly added place has no visit yet, but is just as recent. A visit at an unknown date says nothing.
        recent = result.last_visit or (date.min if result.visit_count else created[result.id].date())
        return (-recent.toordinal(), fold(result.name))

    return key
