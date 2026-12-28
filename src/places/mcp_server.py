"""The MCP endpoint: the agent's view of the same data and search as the UI."""

import functools
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field, ValidationError
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from places.auth.dependencies import bearer_token
from places.auth.store import authenticate
from places.db import begin_write, get_session_factory
from places.models import AuthKind
from places.schemas.agent import (
    AgentPlaceFields,
    CollectionListing,
    CollectionPlace,
    FoundPlace,
    FoundPlaces,
    SavedPlace,
    Vocabulary,
)
from places.schemas.collection import CollectionCreate, CollectionUpdate
from places.schemas.common import OpeningHours, WebAddress
from places.schemas.lookup import Candidate
from places.schemas.place import PlaceCreate, PlaceRead, PlaceUpdate
from places.schemas.search import SearchParams
from places.schemas.visit import VisitCreate, VisitLogged, VisitMatch, VisitUpdate
from places.services import categories, collections, places, providers, visits
from places.services.catalog import Catalog, load_catalog
from places.services.errors import ConflictError, InvalidRequestError, NotFoundError
from places.services.geocode import GeocoderUnavailableError, get_geocoder
from places.services.search import lookup_bias, search_places
from places.services.text import clean_tags, fold

INSTRUCTIONS = """\
The user's favourite places (restaurants, museums, hikes and more) with every visit, rating and dish.
"Liked" and "mine" refer to the user this connection belongs to.
Tags may be in any language: look at list_categories_and_tags before filtering by or adding a tag.
Never invent coordinates. Take them from lookup_address, from a map link or from the user.
Name the travel time's credit (attribution) when you give travel times, and say when a time is rough or borderline.
Opening hours come with a source and a date. Mention them when they are old or disputed.
places.review says what about an entry needs a look: "flag" (the user doubts it, see flag), "hours" (a source newer than
the last check disagrees), "match" (several entries in OpenStreetMap fit) or "reopening" (closed for_now, and the day it
should open again has come). Find out, for example on the place's website, and ask the user when in doubt.
Then use save_place: correct opening_hours, or give hours_checked_on today's date if they were right; osm_id for the
right entry; flag null once the doubt is settled; closed null if it is open again, or a later reopens_on.
Places that are closed for good are left out of searches unless include_closed is set.
"""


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


def build_mcp() -> MCPServer:  # noqa: PLR0915 - a list of tools
    """Create the MCP server."""
    mcp = MCPServer("places", instructions=INSTRUCTIONS)

    @mcp.tool()
    @_translate_errors
    async def find_places(
        ctx: Context, filters: SearchParams, limit: Annotated[int, Field(ge=1, le=100)] = 20
    ) -> FoundPlaces:
        """Search the user's places. One call combines all filters, for example Italian places they liked within 30
        minutes by public transport of a named spot. Results include the last visit, ratings and liked dishes.
        """  # noqa: D205
        async with _session(ctx) as (session, user_id):
            answer = await search_places(session, user_id, filters)
        return FoundPlaces(
            places=[FoundPlace.from_result(result) for result in answer.results[:limit]],
            total=len(answer.results),
            origin=answer.origin,
            notes=answer.notes,
            attribution=answer.attribution,
        )

    @mcp.tool()
    @_translate_errors
    async def get_place(ctx: Context, place_id: uuid.UUID) -> PlaceRead:
        """Everything about one place: notes, visits with dishes and ratings, opening hours, links, reservation."""
        async with _session(ctx) as (session, user_id):
            catalog = await load_catalog(session, user_id)
        return catalog.place_read(catalog.place(place_id))

    @mcp.tool()
    @_translate_errors
    async def search_visits(  # noqa: PLR0913 - independent optional filters
        ctx: Context,
        *,
        text: Annotated[str, Field(description="Words in the place's name, notes, dishes, remarks or people.")] = "",
        dish: Annotated[str, Field(description="Part of a dish's name.")] = "",
        companion: Annotated[str, Field(description="Who came along.")] = "",
        place_id: uuid.UUID | None = None,
        after: Annotated[date | None, Field(description="On or after this day.")] = None,
        before: Annotated[date | None, Field(description="On or before this day.")] = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 20,
    ) -> list[VisitMatch]:
        """Find visits across all places, newest first. Answers questions such as where a dish was good."""
        async with _session(ctx) as (session, user_id):
            catalog = await load_catalog(session, user_id)
        found = visits.find_visits(
            catalog, text=text, dish=dish, companion=companion, place_id=place_id, after=after, before=before
        )
        return found[:limit]

    @mcp.tool()
    @_translate_errors
    async def save_place(
        ctx: Context,
        place: AgentPlaceFields,
        place_id: Annotated[uuid.UUID | None, Field(description="Give it to change a stored place.")] = None,
        allow_similar: Annotated[bool, Field(description="Save although a similar place exists nearby.")] = False,
    ) -> SavedPlace:
        """Add a place, or change one; fields that are left out stay as they are. A new place needs name, lat, lon and
        category. Take coordinates only from lookup_address, a map link or the user, and never make them up.
        In opening_hours too, weekdays that are left out stay as they are; an empty list means closed on that day.
        """  # noqa: D205
        async with _session(ctx) as (session, user_id):
            await begin_write(session)
            catalog = await load_catalog(session, user_id)
            values = _place_values(catalog, place, place_id)
            if place_id is None:
                data = PlaceCreate.model_validate(values)
                similar = places.find_similar(catalog, data.name, data.lat, data.lon)
                if similar and not allow_similar:
                    return SavedPlace(saved=False, similar=similar)
                place_id = (await places.create_place(session, data)).id
            else:
                await places.update_place(session, place_id, PlaceUpdate.model_validate(values))
            catalog = await load_catalog(session, user_id)
        return SavedPlace(saved=True, place=catalog.place_read(catalog.place(place_id)))

    @mcp.tool()
    @_translate_errors
    async def save_website_hours(
        ctx: Context,
        place_id: uuid.UUID,
        page: Annotated[WebAddress, Field(min_length=1, description="The page of the place that states the hours.")],
        opening_hours: Annotated[OpeningHours, Field(description="All seven days; an empty list means closed.")],
    ) -> PlaceRead:
        """Save opening hours that you read on the place's own website. They keep the page as their source.
        Where the user entered hours by hand, those stay in use, and a clear difference is reported to them. To correct
        the user's hours, as they asked you to, or to enter what they tell you, use save_place instead.
        """  # noqa: D205
        async with _session(ctx) as (session, user_id):
            await providers.store_website_hours(session, place_id, page, opening_hours)
            catalog = await load_catalog(session, user_id)
        return catalog.place_read(catalog.place(place_id))

    @mcp.tool()
    @_translate_errors
    async def refresh_place(ctx: Context, place_id: uuid.UUID) -> str:
        """Ask the outside sources about a place again, for example because its hours look old. Takes some minutes."""
        async with _session(ctx) as (session, _):
            await providers.request_refresh(session, place_id)
        return "Marked. The new values arrive within some minutes, if the sources answer."

    @mcp.tool()
    @_translate_errors
    async def log_visit(
        ctx: Context,
        place_id: uuid.UUID,
        visit: VisitCreate,
        visit_id: Annotated[uuid.UUID | None, Field(description="Give it to correct an earlier visit.")] = None,
    ) -> VisitLogged:
        """Log a visit with notes, dishes, companions and the user's own rating. Only the place is required; without
        visited_on it was today, and null means that the date is unknown. If that day already has a visit, the details
        are added to it (merged: true) unless separate is set. With visit_id, given fields replace the stored ones.
        """  # noqa: D205
        async with _session(ctx) as (session, user_id):
            merged = False
            if visit_id is None:
                stored, merged = await visits.log_visit(session, user_id, place_id, visit)
            else:
                if (await visits.get_visit(session, visit_id)).place_id != place_id:
                    raise InvalidRequestError("This visit belongs to another place")
                changes = VisitUpdate(**visit.model_dump(exclude_unset=True, exclude={"separate"}))
                stored = await visits.update_visit(session, user_id, visit_id, changes)
            catalog = await load_catalog(session, user_id)
        entry = next(entry for entry in catalog.place(place_id).visits if entry.visit.id == stored.id)
        return VisitLogged(**catalog.visit_read(entry).model_dump(), merged=merged)

    @mcp.tool()
    @_translate_errors
    async def lookup_address(
        ctx: Context, text: Annotated[str, Field(min_length=2, max_length=200, description="Name or address.")]
    ) -> list[Candidate]:
        """Coordinates for an address or the name of a business, best match first. Ask the user if it is unclear."""
        async with _session(ctx) as (session, user_id):
            near = lookup_bias(await load_catalog(session, user_id))
        return await get_geocoder().lookup(text, near=near)

    @mcp.tool()
    @_translate_errors
    async def list_categories_and_tags(ctx: Context) -> Vocabulary:
        """Categories and tags in use, with the number of places in each."""
        async with _session(ctx) as (session, user_id):
            catalog = await load_catalog(session, user_id)
        return Vocabulary(
            categories={c.name: c.place_count for c in categories.list_categories(catalog)},
            tags={tag.name: tag.place_count for tag in categories.list_tags(catalog)},
        )

    @mcp.tool()
    @_translate_errors
    async def list_collections(ctx: Context) -> list[CollectionListing]:
        """List the user's named collections with their places in order."""
        async with _session(ctx) as (session, user_id):
            catalog = await load_catalog(session, user_id)
        return [_listing(catalog, collection.id) for collection in catalog.collections]

    @mcp.tool()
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
        add_place_ids: Annotated[list[uuid.UUID], Field(description="Places to append.")] = [],  # noqa: B006
        remove_place_ids: list[uuid.UUID] = [],  # noqa: B006
        place_ids: Annotated[
            list[uuid.UUID] | None, Field(description="All places in their new order; replaces the present content.")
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
                session, existing, content=place_ids, add=add_place_ids, remove=remove_place_ids
            )
            await session.commit()
            catalog = await load_catalog(session, user_id)
        return _listing(catalog, existing)

    return mcp


def _place_values(catalog: Catalog, place: AgentPlaceFields, place_id: uuid.UUID | None) -> dict[str, object]:
    """Translate the agent's fields, with a category name and tags to add, into those of the API."""
    values = place.model_dump(exclude_unset=True, exclude={"category", "add_tags"})
    if place.category:
        by_name = {fold(category.name): category.id for category in catalog.categories}
        if fold(place.category) not in by_name:
            names = ", ".join(category.name for category in catalog.categories)
            raise InvalidRequestError(f'There is no category "{place.category}". Existing ones: {names}.')
        values["category_id"] = by_name[fold(place.category)]
    if place_id and place.opening_hours:
        # An agent told "they now open on Tuesdays" sends only that day.
        stored = catalog.place(place_id).place.opening_hours or {}
        values["opening_hours"] = {**stored, **place.opening_hours.model_dump(exclude_unset=True)}
    if place.add_tags:
        present = catalog.place(place_id).place.tags if place_id else []
        values["tags"] = clean_tags([*(place.tags if "tags" in values else present), *place.add_tags])
    return values


def _listing(catalog: Catalog, collection_id: uuid.UUID) -> CollectionListing:
    collection = collections.read_collection(catalog, collection_id)
    return CollectionListing(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        parent=collection.parent.name if collection.parent else None,
        places=[CollectionPlace(id=place.id, name=place.name) for place in collection.places],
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
