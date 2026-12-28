"""The MCP endpoint over HTTP, with real tokens."""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from places import db
from places.auth.session import SESSION_COOKIE_NAME
from places.auth.store import issue_api_token, issue_browser_session, issue_worker_token, list_sessions, revoke
from places.main import app, mcp_endpoint
from places.models import User
from tests.conftest import AddPlace

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def request(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


@pytest.fixture
async def http(engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[httpx.AsyncClient]:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(db, "_session_factory", factory)
    ready, done = asyncio.Event(), asyncio.Event()

    async def serve() -> None:
        async with mcp_endpoint.run():
            ready.set()
            await done.wait()

    # A task of its own, because pytest runs setup and teardown in different ones, which the SDK refuses.
    server = asyncio.create_task(serve())
    await ready.wait()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=HEADERS) as api_client:
        yield api_client
    done.set()
    await server


class Agent:
    def __init__(self, http: httpx.AsyncClient, token: str) -> None:
        self.http = http
        self.headers = {"Authorization": f"Bearer {token}"}

    async def rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self.http.post("/mcp", json=request(method, params), headers=self.headers)
        assert response.status_code == 200, response.text
        return response.json()["result"]

    async def call(self, tool: str, **arguments: Any) -> Any:
        result = await self.rpc("tools/call", {"name": tool, "arguments": arguments})
        assert not result.get("isError"), result
        content = result["structuredContent"]
        return content.get("result", content)

    async def fail(self, tool: str, **arguments: Any) -> str:
        result = await self.rpc("tools/call", {"name": tool, "arguments": arguments})
        assert result["isError"], result
        return json.dumps(result["content"])


@pytest.fixture
async def agent(http: httpx.AsyncClient, session: AsyncSession, user: User) -> Agent:
    return Agent(http, await issue_api_token(session, user.id, "agent"))


async def test_only_live_api_tokens_get_in(http: httpx.AsyncClient, session: AsyncSession, user: User) -> None:
    async def status(**kwargs: Any) -> int:
        return (await http.post("/mcp", json=request("tools/list"), **kwargs)).status_code

    token = await issue_api_token(session, user.id, "agent")
    bearer = {"Authorization": f"Bearer {token}"}
    browser = await issue_browser_session(session, user.id)
    assert await status() == 401
    assert await status(headers={"Authorization": "Bearer nonsense"}) == 401
    assert await status(headers={"Authorization": f"Bearer {browser}"}) == 401
    assert await status(headers={"Cookie": f"{SESSION_COOKIE_NAME}={browser}"}) == 401
    assert await status(headers=bearer) == 200
    for row in await list_sessions(session, user.id):
        await revoke(session, user.id, row.id)
    assert await status(headers=bearer) == 401


async def test_tools(agent: Agent) -> None:
    tools = {tool["name"] for tool in (await agent.rpc("tools/list"))["tools"]}
    assert tools == {
        "find_places",
        "get_place",
        "search_visits",
        "save_place",
        "log_visit",
        "lookup_address",
        "list_categories_and_tags",
        "list_collections",
        "save_collection",
        "save_website_hours",
        "refresh_place",
    }


async def test_the_marktplatz_question(agent: Agent, client: httpx.AsyncClient, add_place: AddPlace) -> None:
    liked = await add_place("Trattoria", tags=["italian"], lat=52.56, lon=13.4)
    disliked = await add_place("Osteria", tags=["italian"], lat=52.56, lon=13.401)
    other = await add_place("Sushi", tags=["japanese"], lat=52.56, lon=13.402)
    far = await add_place("Da Mario", tags=["italian"], lat=51.3, lon=12.4)
    for place, stars in ((liked, 5), (disliked, 2), (other, 5), (far, 5)):
        body = {"visited_on": "2026-06-01", "my_rating": stars, "dishes": [{"name": "Vitello", "liked": True}]}
        await client.post(f"/api/v1/places/{place['id']}/visits", json=body)
    filters = {"origin": "Marktplatz", "tags": ["italian"], "liked": True, "mode": "transit", "max_minutes": 30}
    answer = await agent.call("find_places", filters=filters)
    (place,) = answer["places"]
    assert (place["name"], place["last_visit"], place["liked_dishes"]) == ("Trattoria", "2026-06-01", ["Vitello"])
    assert 0 < place["travel"]["minutes"] <= 30
    assert place["google_maps"].startswith("https://www.google.com/maps/")
    assert answer["origin"]["name"].startswith("Marktplatz")


async def test_save_and_change_a_place(agent: Agent, categories: dict[str, str]) -> None:
    fields = {"name": "Café Paris", "lat": 52.55, "lon": 13.39, "category": "restaurant", "tags": ["French"]}
    saved = await agent.call("save_place", place=fields)
    place_id = saved["place"]["id"]
    duplicate = await agent.call("save_place", place={**fields, "name": "Cafe Paris"})
    assert (duplicate["saved"], duplicate["similar"][0]["id"]) == (False, place_id)
    changes = {"add_tags": ["summer"], "reservation_hint": "Book by phone"}
    changed = (await agent.call("save_place", place_id=place_id, place=changes))["place"]
    assert (changed["tags"], changed["reservation_hint"], changed["name"]) == (
        ["french", "summer"],
        "Book by phone",
        "Café Paris",
    )
    assert "Museum" in await agent.fail("save_place", place={**fields, "category": "Pub"})
    assert "lat" in await agent.fail("save_place", place={"name": "X", "category": "Other"})
    vocabulary = await agent.call("list_categories_and_tags")
    assert vocabulary["tags"] == {"french": 1, "summer": 1}


async def test_visits_go_both_ways(agent: Agent, client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    visit = {"notes": "Slow service", "dishes": [{"name": "Crème brûlée", "liked": True}], "companions": ["Ben"]}
    logged = await agent.call("log_visit", place_id=place["id"], visit=visit)
    assert (logged["merged"], logged["my_rating"]) == (False, None)
    read = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert read["visits"][0]["notes"] == "Slow service"
    corrected = await agent.call("log_visit", place_id=place["id"], visit_id=logged["id"], visit={"my_rating": 4})
    assert (corrected["my_rating"], corrected["notes"]) == (4, "Slow service")
    await client.patch(f"/api/v1/visits/{logged['id']}", json={"visited_on": "2026-02-03"})
    for query in ({"dish": "creme"}, {"companion": "ben"}, {"text": "slow"}, {"after": "2026-02-03"}):
        (match,) = await agent.call("search_visits", **query)
        assert (match["place_name"], match["visited_on"]) == ("Trattoria", "2026-02-03")
    assert await agent.call("search_visits", before="2026-02-02") == []


async def test_collections(agent: Agent, add_place: AddPlace) -> None:
    a, b = (await add_place("A"))["id"], (await add_place("B"))["id"]
    created = await agent.call("save_collection", name="Summer", add_place_ids=[a, b])
    assert [place["name"] for place in created["places"]] == ["A", "B"]
    await agent.call("save_collection", name="summer", new_name="Winter", place_ids=[b, a])
    (listed,) = await agent.call("list_collections")
    assert (listed["name"], [place["name"] for place in listed["places"]]) == ("Winter", ["B", "A"])
    await agent.call("save_collection", name="Seasons")
    assert (await agent.call("save_collection", name="Winter", parent="seasons"))["parent"] == "Seasons"
    assert (await agent.call("save_collection", name="Winter", description="Cold"))["parent"] == "Seasons"
    assert (await agent.call("save_collection", name="Winter", parent=""))["parent"] is None
    removed = await agent.call("save_collection", name="Winter", remove_place_ids=[b])
    assert [place["name"] for place in removed["places"]] == ["A"]


async def test_errors_are_explained(agent: Agent) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert "not found" in await agent.fail("get_place", place_id=missing)
    assert "Nothing found" in await agent.fail("find_places", filters={"origin": "Atlantis"})
    assert "at most 60" in await agent.fail(
        "find_places", filters={"origin": "Marktplatz", "mode": "transit", "max_minutes": 90}
    )


async def test_metrics(http: httpx.AsyncClient) -> None:
    await http.get("/healthz")
    text = (await http.get("/metrics")).text
    assert 'route="/healthz"' in text
    assert "places_dependency_failures_total" in text


async def test_correcting_one_weekday_keeps_the_others(agent: Agent, add_place: AddPlace) -> None:
    evening = [{"open": "18:00", "close": "22:00"}]
    place_id = (await add_place(opening_hours={"mon": evening, "fri": evening}))["id"]
    await agent.call("save_place", place_id=place_id, place={"opening_hours": {"tue": evening, "mon": []}})
    hours = (await agent.call("get_place", place_id=place_id))["opening_hours"]
    assert [day for day, ranges in hours.items() if ranges] == ["tue", "fri"]


async def test_open_at_answers_for_that_time(agent: Agent, add_place: AddPlace) -> None:
    week = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    await add_place("Always", opening_hours={day: [{"open": "00:00", "close": "24:00"}] for day in week})
    (asked,) = (await agent.call("find_places", filters={"open_at": "2026-12-29T20:00:00"}))["places"]
    assert asked["open_at_requested_time"] is True
    (plain,) = (await agent.call("find_places", filters={}))["places"]
    assert plain["open_at_requested_time"] is None


async def test_a_worker_token_is_no_agent(http: httpx.AsyncClient, session: AsyncSession, user: User):
    headers = {"Authorization": f"Bearer {await issue_worker_token(session, user.id, 'worker')}"}
    assert (await http.post("/mcp", json=request("tools/list"), headers=headers)).status_code == 401


async def test_hours_read_on_a_website_keep_their_source(agent: Agent, add_place: AddPlace):
    place = await add_place()
    week = {"tue": [{"open": "00:00", "close": "24:00"}]}
    saved = await agent.call(
        "save_website_hours", place_id=place["id"], page="https://a.example/hours", opening_hours=week
    )
    assert saved["opening_hours"] is None
    assert saved["hours_in_use"]["source_url"] == "https://a.example/hours"
    found = (await agent.call("find_places", filters={}))["places"][0]
    assert (found["hours_source"], found["hours_disputed"]) == ("website", False)
    assert found["hours_as_of"]
    assert "Marked" in await agent.call("refresh_place", place_id=place["id"])
    assert "not found" in await agent.fail("refresh_place", place_id="00000000-0000-0000-0000-000000000000")


async def test_an_agent_finds_and_settles_what_needs_a_look(agent: Agent, add_place: AddPlace):
    await add_place("Fine")
    place = await add_place("Doubtful")
    await agent.call("save_place", place_id=place["id"], place={"flag": "Closed on Mondays now"})
    (found,) = (await agent.call("find_places", filters={"needs_review": True}))["places"]
    assert (found["name"], found["review"], found["flag"]) == ("Doubtful", ["flag"], "Closed on Mondays now")
    await agent.call("save_place", place_id=place["id"], place={"flag": None})
    assert (await agent.call("find_places", filters={"needs_review": True}))["places"] == []
