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
from places.auth.store import issue_api_token, issue_browser_session, list_sessions, revoke
from places.main import app, mcp_endpoint
from places.models import User
from tests.conftest import WORKER_HEADERS, AddPlace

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
        # Clients pass on both, so an answer in two forms would cost twice.
        assert "structuredContent" not in result
        (content,) = result["content"]
        return json.loads(content["text"]) if content["text"].startswith("{") else content["text"]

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
    listed = (await agent.rpc("tools/list"))["tools"]
    # An agent has this in its context all the time.
    assert len(json.dumps(listed)) < 20_000
    assert not any("outputSchema" in tool for tool in listed)
    reading = {tool["name"] for tool in listed if tool["annotations"]["readOnlyHint"]}
    assert all(name.startswith(("find", "get", "search", "list", "lookup")) for name in reading)
    assert {tool["name"] for tool in listed} == {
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
    answer = await agent.call("find_places", **filters)
    (place,) = answer["places"]
    assert (place["name"], place["last_visit"], place["liked_dishes"]) == ("Trattoria", "2026-06-01", ["Vitello"])
    # No travel server runs here, and an agent must not take the distance for a time.
    assert ("minutes" in place, place["time_is"]) == (False, "unknown")
    assert "not available" in answer["notes"][0]
    details = await agent.call("get_place", place=place["id"])
    assert details["google_maps"].startswith("https://www.google.com/maps/")
    assert answer["origin"]["name"].startswith("Marktplatz")


async def test_save_and_change_a_place(agent: Agent, categories: dict[str, str]) -> None:
    fields = {"name": "Café Paris", "lat": 52.55, "lon": 13.39, "category": "restaurant", "tags": ["French"]}
    saved = await agent.call("save_place", fields=fields)
    duplicate = await agent.call("save_place", fields={**fields, "name": "Cafe Paris"})
    assert (duplicate["saved"], duplicate["similar"][0]["id"]) == (False, saved["id"])
    changes = {"add_tags": ["summer"], "reservation_hint": "Book by phone"}
    await agent.call("save_place", place="cafe paris", fields=changes)
    changed = await agent.call("get_place", place=saved["id"])
    assert (changed["tags"], changed["reservation_hint"], changed["name"]) == (
        ["french", "summer"],
        "Book by phone",
        "Café Paris",
    )
    assert "Museum" in await agent.fail("save_place", fields={**fields, "category": "Pub"})
    assert "lat" in await agent.fail("save_place", fields={"name": "X", "category": "Other"})
    vocabulary = await agent.call("list_categories_and_tags")
    assert vocabulary["tags"] == {"french": 1, "summer": 1}
    fewer = await agent.call("list_categories_and_tags", limit=1)
    assert (len(fewer["tags"]), fewer["more_tags"]) == (1, 1)
    assert (await agent.call("list_categories_and_tags", tag="summ"))["tags"] == {"summer": 1}


async def test_answers_stay_small(agent: Agent, add_place: AddPlace) -> None:
    for number in range(12):
        await add_place(f"Place {number:02}", tags=["ramen"])
    first = await agent.call("find_places", tags="ramen", sort="name")
    assert (first["total"], len(first["places"]), first["next_offset"]) == (12, 10, 10)
    assert "rating" not in first["places"][0]
    assert first["places"][0]["visits"] == 0
    rest = await agent.call("find_places", tags="ramen", sort="name", offset=first["next_offset"])
    assert [place["name"] for place in rest["places"]] == ["Place 10", "Place 11"]
    assert "next_offset" not in rest
    brief = await agent.call("find_places", brief=True, limit=100)
    assert all(place.keys() == {"id", "name"} for place in brief["places"])


async def test_a_misspelt_filter_is_no_silent_yes(agent: Agent, add_place: AddPlace) -> None:
    await add_place(tags=["ramen"])
    assert "cuisine" in await agent.fail("find_places", cuisine="ramen")
    (note,) = (await agent.call("find_places", tags=["ramenn"]))["notes"]
    assert note == "No place has the tag ramenn. Similar: ramen."


async def test_names_that_fit_twice_need_the_id(agent: Agent, add_place: AddPlace) -> None:
    one, two = await add_place("Twin", lat=52.5), await add_place("Twin", lat=48.1)
    problem = await agent.fail("get_place", place="twin")
    assert one["id"][:8] in problem
    assert two["id"][:8] in problem
    assert (await agent.call("get_place", place=two["id"][:8]))["lat"] == 48.1
    assert (await agent.call("get_place", place=two["id"]))["lat"] == 48.1


async def test_visits_go_both_ways(agent: Agent, client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    visit = {"notes": "Slow service", "dishes": [{"name": "Crème brûlée", "liked": True}], "companions": ["Ben"]}
    logged = await agent.call("log_visit", place=place["id"], visit=visit)
    assert logged["merged"] is False
    assert "my_rating" not in logged
    read = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert read["visits"][0]["notes"] == "Slow service"
    corrected = await agent.call("log_visit", place=place["id"], visit_id=logged["id"], visit={"my_rating": 4})
    assert (corrected["my_rating"], corrected["notes"]) == (4, "Slow service")
    await client.patch(f"/api/v1/visits/{read['visits'][0]['id']}", json={"visited_on": "2026-02-03"})
    for query in ({"dish": "creme"}, {"companion": "ben"}, {"text": "slow"}, {"after": "2026-02-03"}):
        (match,) = (await agent.call("search_visits", **query))["visits"]
        assert (match["place"], match["date"]) == ("Trattoria", "2026-02-03")
    assert await agent.call("search_visits", before="2026-02-02") == {"total": 0}
    other = await add_place("Other")
    assert "No visit" in await agent.fail("log_visit", place=other["id"], visit_id=logged["id"], visit={})


async def test_collections(agent: Agent, add_place: AddPlace) -> None:
    a, b = (await add_place("A"))["id"], (await add_place("B"))["id"]

    async def names(collection: str) -> list[str]:
        found = await agent.call("find_places", collection=collection)
        return [place["name"] for place in found.get("places", [])]

    created = await agent.call("save_collection", name="Summer", add_places=[a, "b"])
    assert created == {"name": "Summer", "places": 2}
    assert await names("Summer") == ["A", "B"]
    await agent.call("save_collection", name="summer", new_name="Winter", places_in_order=[b, a])
    assert await agent.call("list_collections") == {"collections": [{"name": "Winter", "places": 2}]}
    assert await names("Winter") == ["B", "A"]
    await agent.call("save_collection", name="Seasons")
    assert (await agent.call("save_collection", name="Winter", parent="seasons"))["part_of"] == "Seasons"
    assert (await agent.call("save_collection", name="Winter", description="Cold"))["part_of"] == "Seasons"
    assert "part_of" not in await agent.call("save_collection", name="Winter", parent="")
    await agent.call("save_collection", name="Winter", remove_places=[b])
    assert await names("Winter") == ["A"]


async def test_errors_are_explained(agent: Agent) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert "No place" in await agent.fail("get_place", place=missing)
    assert "Nothing found" in await agent.fail("find_places", origin="Atlantis")
    assert "at most 60" in await agent.fail("find_places", origin="Marktplatz", mode="transit", max_minutes=90)


async def test_metrics(http: httpx.AsyncClient) -> None:
    await http.get("/healthz")
    text = (await http.get("/metrics")).text
    assert 'route="/healthz"' in text
    assert "places_dependency_failures_total" in text


async def test_correcting_one_weekday_keeps_the_others(agent: Agent, add_place: AddPlace) -> None:
    evening = [{"open": "18:00", "close": "22:00"}]
    place = (await add_place(opening_hours={"mon": evening, "fri": evening}))["id"]
    changes = {"tue": "9:00-14:00, 18:00\u201323:00", "mon": "closed"}
    await agent.call("save_place", place=place, fields={"opening_hours": changes})
    week = (await agent.call("get_place", place=place))["hours"]["week"]
    assert (week["mon"], week["tue"], week["fri"]) == ("closed", "09:00-14:00, 18:00-23:00", "18:00-22:00")
    assert "must look like" in await agent.fail("save_place", place=place, fields={"opening_hours": {"mon": "evening"}})
    assert "opening_hours.mon" in await agent.fail(
        "save_place", place=place, fields={"opening_hours": {"mon": "18:00-25:00"}}
    )


async def test_unknown_hours_are_mentioned(agent: Agent, add_place: AddPlace) -> None:
    await add_place("Trattoria")
    found = await agent.call("find_places", open_now=True)
    assert (found["total"], found["notes"]) == (0, ["1 more fit, but with unknown hours (include_unknown_hours)."])


async def test_open_at_answers_for_that_time(agent: Agent, add_place: AddPlace) -> None:
    week = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    await add_place("Always", opening_hours={day: [{"open": "00:00", "close": "24:00"}] for day in week})
    (asked,) = (await agent.call("find_places", open_at="2026-12-29T20:00:00"))["places"]
    assert asked["open_at_requested_time"] is True
    (plain,) = (await agent.call("find_places"))["places"]
    assert "open_at_requested_time" not in plain


async def test_a_worker_token_is_no_agent(http: httpx.AsyncClient):
    assert (await http.post("/mcp", json=request("tools/list"), headers=WORKER_HEADERS)).status_code == 401


async def test_hours_read_on_a_website_keep_their_source(agent: Agent, add_place: AddPlace):
    place = (await add_place())["id"]
    page = "https://a.example/hours"
    week = {**dict.fromkeys(("mon", "wed", "thu", "fri", "sat", "sun"), "closed"), "tue": "00:00-24:00"}
    assert "mon missing" in await agent.fail(
        "save_website_hours", place=place, page=page, opening_hours={**week, "mon": None}
    )
    saved = await agent.call("save_website_hours", place=place, page=page, opening_hours=week)
    assert saved == {"in_use": "website", "disputed": False}
    hours = (await agent.call("get_place", place=place))["hours"]
    assert (hours["source"], hours["page"], hours["week"]["tue"]) == ("website", page, "00:00-24:00")
    assert hours["checked"]
    assert "Marked" in await agent.call("refresh_place", place=place)
    assert "No place" in await agent.fail("refresh_place", place="00000000-0000-0000-0000-000000000000")


async def test_an_agent_finds_and_settles_what_needs_a_look(agent: Agent, add_place: AddPlace):
    await add_place("Fine")
    place = (await add_place("Doubtful"))["id"]
    await agent.call("save_place", place=place, fields={"flag": "Closed on Mondays now"})
    (found,) = (await agent.call("find_places", needs_review=True))["places"]
    assert (found["name"], found["review"], found["flag"]) == ("Doubtful", ["flag"], "Closed on Mondays now")
    await agent.call("save_place", place=place, fields={"flag": None})
    assert await agent.call("find_places", needs_review=True) == {"total": 0}


async def test_changing_or_confirming_hours_from_elsewhere(agent: Agent, add_place: AddPlace) -> None:
    days = dict.fromkeys(("mon", "tue", "wed", "thu", "fri", "sat", "sun"), "10:00-18:00")
    page = "https://example.com/hours"
    for name in ("One", "Two", "Three"):
        await add_place(name)
    for name in ("One", "Two"):
        await agent.call("save_website_hours", place=name, page=page, opening_hours=days)
    # Correcting a day keeps the others, whoever they are from.
    await agent.call("save_place", place="One", fields={"opening_hours": {"tue": "closed"}})
    hours = (await agent.call("get_place", place="One"))["hours"]
    assert (hours["source"], hours["week"]) == ("manual", {**days, "tue": "closed"})
    # Confirming them makes them the user's word.
    await agent.call("save_place", place="Two", fields={"hours_checked_on": "2026-07-01"})
    hours = (await agent.call("get_place", place="Two"))["hours"]
    assert (hours["source"], hours["checked"], hours["week"]) == ("manual", "2026-07-01", days)
    assert "no opening hours to confirm" in await agent.fail(
        "save_place", place="Three", fields={"hours_checked_on": "2026-07-01"}
    )
