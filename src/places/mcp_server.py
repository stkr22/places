"""The MCP endpoint: the agent's view of the same data and search as the UI."""

import functools
import inspect
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.tools import Tool
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from pydantic import ConfigDict, Field, ValidationError
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from places.auth.dependencies import bearer_token
from places.auth.store import authenticate
from places.db import begin_write, get_session_factory
from places.models import AuthKind
from places.schemas.agent import (
    SHORT_ID,
    AgentHours,
    AgentPlaceFields,
    Candidates,
    CollectionListing,
    CollectionListings,
    FoundPlace,
    FoundPlaces,
    FoundVisit,
    FoundVisits,
    HoursView,
    LeanCandidate,
    LoggedVisit,
    Origin,
    PlaceDetails,
    SavedHours,
    SavedPlace,
    SimilarStored,
    Vocabulary,
    latest,
    osm_choices,
    short,
)
from places.schemas.collection import CollectionCreate, CollectionUpdate
from places.schemas.common import WebAddress
from places.schemas.place import PlaceCreate, PlaceUpdate
from places.schemas.search import PlaceResult, SearchParams
from places.schemas.visit import VisitCreate, VisitUpdate
from places.services import categories, collections, places, providers, visits
from places.services.catalog import Catalog, load_catalog
from places.services.errors import ConflictError, InvalidRequestError, NotFoundError
from places.services.geocode import GeocoderUnavailableError, get_geocoder
from places.services.search import lookup_bias, search_places
from places.services.text import clean_tags, fold

INSTRUCTIONS = """\
The user's own places (restaurants, museums, hikes and more) with visits, ratings and dishes.
Start with find_places: it combines all filters in one call. Fields that are missing in an answer are empty or unknown.
Where a tool takes a place, give its id or its exact name.
Travel times: find_places does them by itself for the user's places, with origin, mode and max_minutes. Don't send these
places to a travel-time server. For any other destination use its tools, with lat and lon from get_place or
lookup_address. Pass on the attribution, and say when a time is borderline or unknown.
Never estimate a travel time from a distance.
Never invent coordinates: take them from lookup_address, a map link or the user.
Don't suggest places that are closed. "reported" means that only an outside source says so.
review says what about an entry needs a look: "flag" (the user doubts it), "hours" (a newer source disagrees), "match"
(see osm_choices) or "reopening" (it should be open again by now). Check the place's website, ask the user if in doubt,
then settle it with save_place: correct opening_hours, or hours_checked_on today if they were right; the right osm_id;
flag null; closed null or a later reopens_on.
"""

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

PlaceRef = Annotated[str, Field(min_length=1, max_length=200, description="Id or exact name of the place.")]
Offset = Annotated[int, Field(ge=0, description="next_offset of the previous answer, for more results.")]


def _translate_errors[**P, R](tool: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """Turn expected errors into answers the agent can act on."""

    @functools.wraps(tool)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await tool(*args, **kwargs)
        except (NotFoundError, ConflictError, InvalidRequestError, GeocoderUnavailableError) as error:
            raise ToolError(str(error)) from error
        except ValidationError as error:
            problems = (f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
            raise ToolError("; ".join(problems)) from error

    return wrapped


@asynccontextmanager
async def _session(ctx: Context) -> AsyncGenerator[tuple[AsyncSession, uuid.UUID]]:
    """Open a database session for the user that the token belongs to."""
    request = ctx.request_context.request
    if not isinstance(request, Request):
        raise ToolError("This server only works over HTTP")
    async with get_session_factory()() as session:
        yield session, request.state.user_id


def _with_filters[R](tool: Callable[..., Awaitable[R]]) -> Callable[..., Awaitable[R]]:
    """Offer the search filters as parameters of the tool itself.

    Small models often get nested arguments wrong. Taking the parameters from SearchParams keeps that the only list of
    filters.
    """

    @functools.wraps(tool)
    async def wrapped(*args: object, **kwargs: object) -> R:
        given = {name: kwargs.pop(name) for name in SearchParams.model_fields if name in kwargs}
        kwargs["filters"] = SearchParams.model_validate(given)
        return await tool(*args, **kwargs)

    own = [p for p in inspect.signature(tool).parameters.values() if p.name != "filters"]
    filters = [
        inspect.Parameter(
            name,
            inspect.Parameter.KEYWORD_ONLY,
            default=field.default,
            annotation=Annotated[field.annotation, *field.metadata, Field(description=field.description)],  # ty: ignore[invalid-type-form]
        )
        for name, field in SearchParams.model_fields.items()
    ]
    wrapped.__signature__ = inspect.Signature([*own[:1], *filters, *own[1:]])  # ty: ignore[missing-attribute]
    return wrapped


def _tool(function: Callable[..., Awaitable[object]], annotations: ToolAnnotations) -> Tool:
    # Structured output would send every answer twice, and describe it in the list of tools, which is always in context.
    tool = Tool.from_function(function, annotations=annotations, structured_output=False)

    # The name shows up in error messages.
    class Arguments(tool.fn_metadata.arg_model):  # ty: ignore[unsupported-base]
        # The SDK ignores unknown arguments. A misspelt filter would then return everything.
        model_config = ConfigDict(extra="forbid")

    tool.fn_metadata.arg_model = Arguments
    tool.parameters["additionalProperties"] = False
    return tool


def build_mcp() -> MCPServer:
    """Create the MCP server."""
    reading = (find_places, get_place, search_visits, list_categories_and_tags, list_collections, lookup_address)
    writing = (save_place, log_visit, save_collection, save_website_hours, refresh_place)
    tools = [*(_tool(function, _READ) for function in reading), *(_tool(function, _WRITE) for function in writing)]
    return MCPServer("places", instructions=INSTRUCTIONS, tools=tools)


@_translate_errors
@_with_filters
async def find_places(
    ctx: Context,
    *,
    filters: SearchParams,
    brief: Annotated[bool, Field(description="Only ids and names, for long lists.")] = False,
    limit: Annotated[int, Field(ge=1, le=100)] = 10,
    offset: Offset = 0,
) -> FoundPlaces:
    """Search the user's places. All filters combine, for example Italian, liked, within 30 minutes by transit."""
    async with _session(ctx) as (session, user_id):
        answer = await search_places(session, user_id, filters)
    end = offset + limit
    notes = answer.notes
    if answer.unknown_hours:
        # Otherwise nothing tells "all closed" from "nobody knows".
        notes = [
            *notes,
            f"{answer.unknown_hours} more fit, but with unknown hours (include_unknown_hours).",
        ]
    return FoundPlaces(
        total=len(answer.results),
        places=[FoundPlace.from_result(result, brief=brief) for result in answer.results[offset:end]],
        next_offset=end if end < len(answer.results) else None,
        origin=Origin.from_used(answer.origin) if answer.origin else None,
        notes=notes,
        attribution=answer.attribution,
    )


@_translate_errors
async def get_place(ctx: Context, place: PlaceRef) -> PlaceDetails:
    """Everything about one place: notes, opening hours, contact, map links, coordinates and the latest visits."""
    async with _session(ctx) as (session, user_id):
        catalog = await load_catalog(session, user_id)
    return _details(catalog, _find(catalog, place))


@_translate_errors
async def search_visits(  # noqa: PLR0913 - independent optional filters
    ctx: Context,
    *,
    text: Annotated[str, Field(description="Words in the place's name, notes, dishes, remarks or people.")] = "",
    dish: Annotated[str, Field(description="Part of a dish's name.")] = "",
    companion: Annotated[str, Field(description="Who came along.")] = "",
    place: Annotated[str, Field(description="Id or exact name of a place.")] = "",
    after: Annotated[date | None, Field(description="On or after this day.")] = None,
    before: Annotated[date | None, Field(description="On or before this day.")] = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 10,
    offset: Offset = 0,
) -> FoundVisits:
    """Find visits across all places, newest first. Answers questions such as where a dish was good."""
    async with _session(ctx) as (session, user_id):
        catalog = await load_catalog(session, user_id)
    place_id = _find(catalog, place) if place else None
    found = visits.find_visits(
        catalog, text=text, dish=dish, companion=companion, place_id=place_id, after=after, before=before
    )
    end = offset + limit
    return FoundVisits(
        total=len(found),
        visits=[FoundVisit.from_read(visit, visit.place_name) for visit in found[offset:end]],
        next_offset=end if end < len(found) else None,
    )


@_translate_errors
async def save_place(
    ctx: Context,
    fields: AgentPlaceFields,
    place: Annotated[
        str | None, Field(description="Id or exact name of the place to change. Leave it out to add one.")
    ] = None,
    allow_similar: Annotated[bool, Field(description="Save although a similar place exists nearby.")] = False,
) -> SavedPlace:
    """Add a place, or change one; fields that are left out stay as they are. A new place needs name, lat, lon and
    category. Take coordinates only from lookup_address, a map link or the user, and never make them up.
    """  # noqa: D205
    async with _session(ctx) as (session, user_id):
        await begin_write(session)
        catalog = await load_catalog(session, user_id)
        place_id = _find(catalog, place) if place else None
        values = _place_values(catalog, fields, place_id)
        if place_id is None:
            data = PlaceCreate.model_validate(values)
            similar = places.find_similar(catalog, data.name, data.lat, data.lon)
            if similar and not allow_similar:
                return SavedPlace(
                    saved=False,
                    similar=[SimilarStored(**{**found.model_dump(), "id": short(found.id)}) for found in similar],
                    hint="Nothing was saved. Change the stored place, or set allow_similar if this is another one.",
                )
            place_id = (await places.create_place(session, data)).id
        else:
            await places.update_place(session, place_id, PlaceUpdate.model_validate(values))
        entry = (await load_catalog(session, user_id)).place(place_id)
    return SavedPlace(saved=True, id=short(place_id), name=entry.place.name, review=entry.review)


@_translate_errors
async def save_website_hours(
    ctx: Context,
    place: PlaceRef,
    page: Annotated[WebAddress, Field(min_length=1, description="The page of the place that states the hours.")],
    opening_hours: Annotated[AgentHours, Field(description='All seven days, "closed" where it is.')],
) -> SavedHours:
    """Save opening hours that you read on the place's own website. They keep the page as their source.
    Hours that the user entered stay in use, and a clear difference is reported to them. To correct the user's hours, as
    they asked you to, use save_place instead.
    """  # noqa: D205
    try:
        week = opening_hours.whole_week()
    except ValueError as error:
        raise InvalidRequestError(str(error)) from error
    async with _session(ctx) as (session, user_id):
        place_id = _find(await load_catalog(session, user_id), place)
        await providers.store_website_hours(session, place_id, page, week)
        hours = (await load_catalog(session, user_id)).place(place_id).hours_in_use
    return SavedHours(in_use=hours.source if hours else "", disputed=bool(hours and hours.disputed))


@_translate_errors
async def refresh_place(ctx: Context, place: PlaceRef) -> str:
    """Ask the outside sources about a place again, for example because its hours look old. Takes some minutes."""
    async with _session(ctx) as (session, user_id):
        await providers.request_refresh(session, _find(await load_catalog(session, user_id), place))
    return "Marked. The new values arrive within some minutes, if the sources answer."


@_translate_errors
async def log_visit(
    ctx: Context,
    place: PlaceRef,
    visit: VisitCreate,
    visit_id: Annotated[str | None, Field(description="Give it to correct an earlier visit.")] = None,
) -> LoggedVisit:
    """Log a visit with notes, dishes, companions and the user's own rating. Only the place is required; without
    visited_on it was today, and null means that the date is unknown. If that day already has a visit, the details
    are added to it (merged: true) unless separate is set. With visit_id, given fields replace the stored ones.
    """  # noqa: D205
    async with _session(ctx) as (session, user_id):
        catalog = await load_catalog(session, user_id)
        place_id = _find(catalog, place)
        merged = False
        if visit_id is None:
            stored, merged = await visits.log_visit(session, user_id, place_id, visit)
        else:
            known = {entry.visit.id: "" for entry in catalog.place(place_id).visits}
            changes = VisitUpdate(**visit.model_dump(exclude_unset=True, exclude={"separate"}))
            stored = await visits.update_visit(
                session, user_id, _match(known, visit_id, "visit of this place"), changes
            )
        catalog = await load_catalog(session, user_id)
    entry = next(entry for entry in catalog.place(place_id).visits if entry.visit.id == stored.id)
    return LoggedVisit.from_read(catalog.visit_read(entry)).model_copy(update={"merged": merged})


@_translate_errors
async def lookup_address(
    ctx: Context, text: Annotated[str, Field(min_length=2, max_length=200, description="Name or address.")]
) -> Candidates:
    """Coordinates for an address or the name of a business, best match first. Ask the user if it is unclear."""
    async with _session(ctx) as (session, user_id):
        near = lookup_bias(await load_catalog(session, user_id))
    found = await get_geocoder().lookup(text, near=near)
    return Candidates(matches=[LeanCandidate(**match.model_dump(exclude={"timezone"})) for match in found])


@_translate_errors
async def list_categories_and_tags(
    ctx: Context,
    tag: Annotated[str, Field(description="Only tags that contain this.")] = "",
    limit: Annotated[int, Field(ge=1, le=500, description="Number of tags, the most common first.")] = 40,
) -> Vocabulary:
    """Categories and tags in use, with the number of places in each. Tags may be in any language."""
    async with _session(ctx) as (session, user_id):
        catalog = await load_catalog(session, user_id)
    tags = [known for known in categories.list_tags(catalog) if fold(tag) in fold(known.name)]
    return Vocabulary(
        categories={c.name: c.place_count for c in categories.list_categories(catalog)},
        tags={known.name: known.place_count for known in tags[:limit]},
        more_tags=max(0, len(tags) - limit) or None,
    )


@_translate_errors
async def list_collections(ctx: Context) -> CollectionListings:
    """List the user's named collections. For the places in one, in order, use find_places with collection."""
    async with _session(ctx) as (session, user_id):
        catalog = await load_catalog(session, user_id)
    return CollectionListings(collections=[_listing(catalog, collection.id) for collection in catalog.collections])


@_translate_errors
async def save_collection(  # noqa: PLR0913 - independent optional changes
    ctx: Context,
    *,
    name: Annotated[str, Field(description="Name of an existing collection, or of the one to create.")],
    new_name: str | None = None,
    description: str | None = None,
    parent: Annotated[
        str | None, Field(description="Name of the collection to put it in, one level deep; empty takes it out.")
    ] = None,
    add_places: Annotated[list[str], Field(description="Ids or exact names of places to append.")] = [],  # noqa: B006
    remove_places: list[str] = [],  # noqa: B006
    places_in_order: Annotated[
        list[str] | None, Field(description="All places in their new order; replaces the present content.")
    ] = None,
) -> CollectionListing:
    """Create or change a collection: rename it, or add, remove and reorder places. The places are never deleted."""
    async with _session(ctx) as (session, user_id):
        await begin_write(session)
        catalog = await load_catalog(session, user_id)
        existing = next((c.id for c in catalog.collections if fold(c.name) == fold(name)), None)
        if existing is None:
            data = CollectionCreate(name=new_name or name, description=description or "")
            existing = (await collections.store_collection(session, data)).id
        else:
            changes = {"name": new_name, "description": description}
            update = CollectionUpdate.model_validate({k: v for k, v in changes.items() if v is not None})
            await collections.store_changes(session, existing, update)
        if parent is not None:
            parent_id = next((c.id for c in catalog.collections if fold(c.name) == fold(parent)), None)
            if parent and parent_id is None:
                raise InvalidRequestError(f'There is no collection "{parent}"')
            await collections.store_changes(session, existing, CollectionUpdate(parent_id=parent_id))
        await collections.store_places(
            session,
            existing,
            content=None if places_in_order is None else [_find(catalog, place) for place in places_in_order],
            add=[_find(catalog, place) for place in add_places],
            remove=[_find(catalog, place) for place in remove_places],
        )
        await session.commit()
        catalog = await load_catalog(session, user_id)
    return _listing(catalog, existing)


def _match(known: dict[uuid.UUID, str], wanted: str, kind: str) -> uuid.UUID:
    """Return the entry with this name or this beginning of an id."""
    prefix = wanted.strip().lower().replace("-", "")
    found = [i for i in known if len(prefix) >= SHORT_ID and i.hex.startswith(prefix)]
    found = found or [i for i, name in known.items() if name and fold(name) == fold(wanted)]
    if not found:
        raise NotFoundError(f'No {kind} has the id or name "{wanted}"')
    if len(found) > 1:
        raise InvalidRequestError(f'Several fit "{wanted}": give the id, one of {", ".join(map(short, found))}')
    return found[0]


def _find(catalog: Catalog, wanted: str) -> uuid.UUID:
    return _match({i: entry.place.name for i, entry in catalog.places.items()}, wanted, "place")


def _details(catalog: Catalog, place_id: uuid.UUID) -> PlaceDetails:
    entry = catalog.place(place_id)
    read = catalog.place_read(entry)
    summary = FoundPlace.from_result(PlaceResult.model_validate(read.model_dump()), brief=False)
    hours = read.hours_in_use
    return PlaceDetails(
        **dict(summary),
        lat=read.lat,
        lon=read.lon,
        timezone=read.timezone,
        notes=read.notes,
        hours=HoursView.from_version(hours) if hours else None,
        hours_note=read.opening_hours_note,
        other_hours=[HoursView.from_version(other) for other in hours.others] if hours and hours.disputed else [],
        osm_choices=osm_choices(entry),
        website=read.website_in_use,
        phone=read.phone_in_use,
        reservation_url=read.reservation_url,
        reservation_hint=read.reservation_hint,
        description=read.description.text if read.description else "",
        collections=[collection.name for collection in read.collections],
        photos=len(read.photos),
        google_maps=read.links.google,
        apple_maps=read.links.apple,
        reviews_url=read.reviews_url,
        latest_visits=latest(read.visits),
    )


def _place_values(catalog: Catalog, place: AgentPlaceFields, place_id: uuid.UUID | None) -> dict[str, object]:
    """Translate the agent's fields, with a category name and tags to add, into those of the API."""
    values = place.model_dump(exclude_unset=True, exclude={"category", "add_tags"})
    if place.category:
        by_name = {fold(category.name): category.id for category in catalog.categories}
        if fold(place.category) not in by_name:
            names = ", ".join(category.name for category in catalog.categories)
            raise InvalidRequestError(f'There is no category "{place.category}". Existing ones: {names}.')
        values["category_id"] = by_name[fold(place.category)]
    if place.opening_hours:
        # An agent told "they now open on Tuesdays" sends only that day.
        stored = catalog.place(place_id).week if place_id else None
        values["opening_hours"] = {**(stored or {}), **place.opening_hours.given()}
    elif place.hours_checked_on and "opening_hours" not in values:
        # Only the user's own hours have such a date, so confirming those of another source makes them the user's.
        values["opening_hours"] = catalog.place(place_id).week if place_id else None
        if values["opening_hours"] is None:
            raise InvalidRequestError("There are no opening hours to confirm. Give them as opening_hours.")
    if place.add_tags:
        present = catalog.place(place_id).place.tags if place_id else []
        values["tags"] = clean_tags([*(place.tags if "tags" in values else present), *place.add_tags])
    return values


def _listing(catalog: Catalog, collection_id: uuid.UUID) -> CollectionListing:
    collection = next(c for c in catalog.collections if c.id == collection_id)
    return CollectionListing(
        name=collection.name,
        description=collection.description,
        part_of=next((c.name for c in catalog.collections if c.id == collection.parent_id), None),
        places=len(catalog.places_within(collection_id)),
    )


class McpEndpoint:
    """Serves the MCP app behind the check of the API token.

    Only bearer tokens count here. A browser attaches its cookie by itself, so accepting that would let any
    website the user visits call the tools.
    """

    def __init__(self) -> None:
        """Start without an app; it exists only while ``run`` is active."""
        self._app: ASGIApp | None = None

    @asynccontextmanager
    async def run(self) -> AsyncGenerator[None]:
        """Serve requests until the context ends. The SDK allows this once per server, hence a new one."""
        mcp = build_mcp()
        self._app = mcp.streamable_http_app(
            stateless_http=True,
            json_response=True,
            # The token is the boundary, not the Host header, which differs per deployment.
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )
        try:
            async with mcp.session_manager.run():
                yield
        finally:
            self._app = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer one request."""
        if self._app is None:
            await JSONResponse({"error": "not ready"}, status_code=503)(scope, receive, send)
            return
        token = bearer_token(Request(scope))
        async with get_session_factory()() as session:
            credential = await authenticate(session, token, AuthKind.API) if token else None
        if credential is None:
            headers = {"WWW-Authenticate": "Bearer"}
            await JSONResponse({"error": "unauthorized"}, status_code=401, headers=headers)(scope, receive, send)
            return
        state = {**scope.get("state", {}), "user_id": credential.user_id}
        await self._app({**scope, "state": state}, receive, send)
