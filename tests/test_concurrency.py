"""Requests at the same time, against a database file as in production.

The other tests share one in-memory connection, on which nothing can overlap.
"""

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from sqlmodel import SQLModel

from places import db
from places.auth.dependencies import CSRF_HEADER
from places.auth.session import SESSION_COOKIE_NAME
from places.auth.store import issue_browser_session
from places.config import get_settings
from places.main import app
from places.models import Category, User


@pytest.fixture
async def people(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[list[httpx.AsyncClient]]:
    """Two signed-in people whose requests each get a connection of their own."""
    await db.dispose_engine()
    monkeypatch.setattr(get_settings(), "DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with db.get_engine().begin() as connection:
        await connection.run_sync(SQLModel.metadata.create_all)
    clients = []
    async with db.get_session_factory()() as session:
        session.add(Category(name="Other", icon="map-pin", color="#112233"))
        for name in ("Anna", "Ben"):
            user = User(oidc_sub=name, email=f"{name}@example.com", display_name=name)
            session.add(user)
            await session.commit()
            client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers={CSRF_HEADER: "places"}
            )
            client.cookies.set(SESSION_COOKIE_NAME, await issue_browser_session(session, user.id))
            clients.append(client)
    yield clients
    for client in clients:
        await client.aclose()
    await db.dispose_engine()


async def add(client: httpx.AsyncClient, name: str) -> str:
    category = (await client.get("/api/v1/categories")).json()[0]["id"]
    body = {"name": name, "lat": 52.5, "lon": 13.4, "category_id": category}
    return (await client.post("/api/v1/places", json=body)).json()["id"]


async def test_additions_to_a_collection_all_count(people: list[httpx.AsyncClient]) -> None:
    client = people[0]
    ids = [await add(client, f"P{i}") for i in range(6)]
    collection = (await client.post("/api/v1/collections", json={"name": "Trip"})).json()["id"]
    answers = await asyncio.gather(*(client.put(f"/api/v1/collections/{collection}/places/{i}") for i in ids))
    assert {answer.status_code for answer in answers} == {204}
    stored = (await client.get(f"/api/v1/collections/{collection}")).json()["places"]
    assert {place["id"] for place in stored} == set(ids)


async def test_the_same_evening_logged_at_once_is_one_visit(people: list[httpx.AsyncClient]) -> None:
    place_id = await add(people[0], "Osteria")
    url = f"/api/v1/places/{place_id}/visits"
    bodies = [{"visited_on": "2026-05-01", "my_rating": 5, "notes": "A"}, {"visited_on": "2026-05-01", "my_rating": 3}]
    answers = await asyncio.gather(*(c.post(url, json=b) for c, b in zip(people, bodies, strict=True)))
    assert sorted(answer.json()["merged"] for answer in answers) == [False, True]
    (visit,) = (await people[0].get(f"/api/v1/places/{place_id}")).json()["visits"]
    assert sorted(rating["stars"] for rating in visit["ratings"]) == [3, 5]


async def test_reading_while_others_write(people: list[httpx.AsyncClient]) -> None:
    reader, writer = people
    done = asyncio.Event()

    async def write() -> None:
        for i in range(25):
            place_id = await add(writer, f"W{i}")
            await writer.post(f"/api/v1/places/{place_id}/visits", json={"my_rating": 4, "dishes": [{"name": "X"}]})
            await writer.delete(f"/api/v1/places/{place_id}")
        done.set()

    async def read() -> set[int]:
        seen = set()
        while not done.is_set():
            seen.add((await reader.get("/api/v1/places")).status_code)
        return seen

    _, *seen = await asyncio.gather(write(), read(), read())
    assert set().union(*filter(None, seen)) == {200}


async def test_a_category_name_is_only_given_once(people: list[httpx.AsyncClient]) -> None:
    names = ("Café", "Cafe", "CAFE", "cafe", "café")
    body = {"icon": "coffee", "color": "#112233"}
    answers = await asyncio.gather(*(people[0].post("/api/v1/categories", json={"name": n, **body}) for n in names))
    assert sorted(answer.status_code for answer in answers) == [201, 409, 409, 409, 409]


async def test_a_category_is_deleted_or_used(people: list[httpx.AsyncClient]) -> None:
    client = people[0]
    for i in range(5):
        created = await client.post("/api/v1/categories", json={"name": f"C{i}", "icon": "coffee", "color": "#112233"})
        category = created.json()["id"]
        place = {"name": "P", "lat": 52.5, "lon": 13.4, "category_id": category}
        added, deleted = await asyncio.gather(
            client.post("/api/v1/places", json=place), client.delete(f"/api/v1/categories/{category}")
        )
        assert (added.status_code, deleted.status_code) in {(201, 409), (400, 204)}
