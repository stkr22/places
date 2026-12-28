"""Shared test fixtures.

Tests run against in-memory SQLite (with the foreign_keys pragma enabled so
ON DELETE behaviour matches production) and authenticate by minting a real
session cookie, so the whole auth dependency chain is exercised.
"""

import os
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterable
from pathlib import Path
from typing import Any

# Configuration must exist before places modules read it.
os.environ.setdefault("SESSION_SECRET_KEY", "test-secret-key-for-sessions-0123456789")
os.environ.setdefault("PLACES_WORKER_TOKEN", "test-secret-of-the-worker-0123456789")
os.environ.setdefault("SESSION_COOKIE_SECURE", "false")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")
os.environ.setdefault("OIDC_ISSUER_URL", "https://auth.test")
os.environ.setdefault("OIDC_CLIENT_ID", "test-client")
os.environ.setdefault("FRONTEND_URL", "http://frontend.test")

import httpx
import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from places.auth.dependencies import CSRF_HEADER
from places.auth.session import SESSION_COOKIE_NAME
from places.auth.store import issue_api_token, issue_browser_session
from places.config import get_settings
from places.db import get_db
from places.main import app
from places.models import Area, Category, User
from places.models.base import utcnow
from places.schemas.lookup import Candidate
from places.services import borders as border_service
from places.services import geocode
from places.services.geocode import GeocoderUnavailableError

WORKER_HEADERS = {"Authorization": f"Bearer {os.environ['PLACES_WORKER_TOKEN']}"}

type AddPlace = Callable[..., Awaitable[dict[str, Any]]]


@pytest.fixture
async def engine() -> AsyncGenerator[AsyncEngine]:
    """Fresh in-memory database per test."""
    test_engine = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(test_engine.sync_engine, "connect")
    def _enable_fk(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with test_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield test_engine
    await test_engine.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncGenerator[AsyncSession]:
    """Database session bound to the test engine."""
    async with AsyncSession(engine, expire_on_commit=False) as db_session:
        yield db_session


@pytest.fixture
async def user(session: AsyncSession) -> User:
    """A provisioned user, as the OIDC callback would create one."""
    test_user = User(oidc_sub="oidc|test-sub", email="user@example.com", display_name="Test User")
    session.add(test_user)
    await session.commit()
    await session.refresh(test_user)
    return test_user


@pytest.fixture
async def client(session: AsyncSession, user: User) -> AsyncGenerator[httpx.AsyncClient]:
    """Authenticated API client; the app uses the test database session."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db] = _override_get_db
    transport = httpx.ASGITransport(app=app)
    # The SPA sends the CSRF header on every request; so does this client.
    headers = {CSRF_HEADER: "places"}
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=headers) as api_client:
        api_client.cookies.set(SESSION_COOKIE_NAME, await issue_browser_session(session, user.id))
        yield api_client
    app.dependency_overrides.clear()


@pytest.fixture
async def anon_client(session: AsyncSession) -> AsyncGenerator[httpx.AsyncClient]:
    """Unauthenticated API client for 401 tests."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db] = _override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as api_client:
        yield api_client
    app.dependency_overrides.clear()


@pytest.fixture
async def other_user(session: AsyncSession) -> User:
    """A second person with access to the same places."""
    person = User(oidc_sub="oidc|anna", email="anna@example.com", display_name="Anna")
    session.add(person)
    await session.commit()
    return person


@pytest.fixture
async def other_client(
    client: httpx.AsyncClient, session: AsyncSession, other_user: User
) -> AsyncGenerator[httpx.AsyncClient]:
    """API client of the second person; depends on ``client`` for the database override."""
    headers = {"Authorization": f"Bearer {await issue_api_token(session, other_user.id, 'other')}"}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=headers) as api_client:
        yield api_client


@pytest.fixture
async def categories(session: AsyncSession) -> dict[str, str]:
    """Ids of some categories by name; the migration that creates them does not run in tests."""
    names = ("Restaurant", "Museum", "Hike", "Other")
    rows = [Category(name=name, icon="map-pin", color="#112233") for name in names]
    session.add_all(rows)
    await session.commit()
    return {row.name: str(row.id) for row in rows}


@pytest.fixture
def add_place(client: httpx.AsyncClient, categories: dict[str, str]) -> AddPlace:
    """Create a place through the API and return it."""

    async def _add(name: str = "Trattoria", category: str = "Restaurant", **fields: Any) -> dict[str, Any]:
        body = {"name": name, "lat": 52.55, "lon": 13.39, "category_id": categories[category], **fields}
        response = await client.post("/api/v1/places", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    return _add


@pytest.fixture(autouse=True)
def photo_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep photo files out of the working directory."""
    monkeypatch.setattr(get_settings(), "PHOTO_DIR", str(tmp_path / "photos"))
    return tmp_path / "photos"


class FakeBorders:
    """Knows one square town."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.down = False

    async def search(self, name: str, languages: str = "") -> list[Area]:
        return self._answer(name, known=name.casefold() == "musterstadt")

    async def by_id(self, area_id: str) -> Area | None:
        return next(iter(await self.by_ids([area_id])), None)

    async def by_ids(self, ids: Iterable[str], languages: str = "") -> list[Area]:
        ids = list(ids)
        return self._answer(*ids, known="relation/1" in ids)

    def _answer(self, *asked: str, known: bool) -> list[Area]:
        self.asked += asked
        if self.down:
            raise GeocoderUnavailableError("The lookup of borders doesn't answer right now")
        rings = [[(13.3, 52.5), (13.41, 52.5), (13.41, 52.6), (13.3, 52.6), (13.3, 52.5)]]
        names = {"name": "Musterstadt", "full_name": "Musterstadt, Deutschland", "kind": "City"}
        return [Area(id="relation/1", rings=rings, fetched_at=utcnow(), **names)] if known else []


@pytest.fixture(autouse=True)
def borders(monkeypatch: pytest.MonkeyPatch) -> FakeBorders:
    """No test asks the real lookup of borders."""
    fake = FakeBorders()
    monkeypatch.setattr(border_service, "_client", fake)
    return fake


class FakeGeocoder:
    """Knows a few names and records the questions."""

    def __init__(self) -> None:
        self.known = {
            "marktplatz": [
                Candidate(name="Marktplatz", address="10178 Berlin", lat=52.5522, lon=13.3939, timezone=""),
                Candidate(name="Marktplatz", address="04109 Leipzig", lat=51.3406, lon=12.3747, timezone=""),
            ]
        }
        self.near: list[tuple[float, float] | None] = []
        self.down = False

    async def lookup(self, text: str, near: tuple[float, float] | None = None) -> list[Candidate]:
        self.near.append(near)
        if self.down:
            raise GeocoderUnavailableError("The address lookup doesn't answer right now")
        return self.known.get(text.casefold(), [])


@pytest.fixture(autouse=True)
def geocoder(monkeypatch: pytest.MonkeyPatch) -> FakeGeocoder:
    """No test asks the real address lookup."""
    fake = FakeGeocoder()
    monkeypatch.setattr(geocode, "_geocoder", fake)
    return fake
