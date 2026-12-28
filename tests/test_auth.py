"""Auth tests: session cookie validation and the /auth/me endpoints."""

import uuid

import httpx
import pytest

from places.auth.session import (
    SESSION_COOKIE_NAME,
    create_flow_token,
    create_token,
    verify_flow_token,
    verify_token,
)
from places.config import get_settings
from places.models import AuthKind


async def test_me_requires_authentication(anon_client: httpx.AsyncClient):
    response = await anon_client.get("/auth/me")
    assert response.status_code == 401


async def test_me_rejects_garbage_cookie(anon_client: httpx.AsyncClient):
    anon_client.cookies.set(SESSION_COOKIE_NAME, "not-a-jwt")
    response = await anon_client.get("/auth/me")
    assert response.status_code == 401


async def test_me_rejects_flow_token_as_session(anon_client: httpx.AsyncClient):
    # A signed token of the wrong purpose must not grant a session.
    anon_client.cookies.set(SESSION_COOKIE_NAME, create_flow_token("s", "n", "v"))
    response = await anon_client.get("/auth/me")
    assert response.status_code == 401


async def test_me_rejects_unknown_session(anon_client: httpx.AsyncClient):
    anon_client.cookies.set(SESSION_COOKIE_NAME, create_token(uuid.uuid4(), AuthKind.BROWSER))
    response = await anon_client.get("/auth/me")
    assert response.status_code == 401


async def test_me_returns_profile(client: httpx.AsyncClient):
    response = await client.get("/auth/me")
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "user@example.com"
    assert body["map_start"] == {"lat": 50, "lon": 10, "zoom": 4}
    assert body["travel_times"] is False


async def test_map_start_comes_from_the_environment(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch):
    for name, value in (("LAT", "48.1"), ("LON", "11.6"), ("ZOOM", "11")):
        monkeypatch.setenv(f"MAP_START_{name}", value)
    get_settings.cache_clear()
    try:
        body = (await client.get("/auth/me")).json()
    finally:
        get_settings.cache_clear()
    assert body["map_start"] == {"lat": 48.1, "lon": 11.6, "zoom": 11}


def test_flow_token_roundtrip():
    token = create_flow_token("state123", "nonce456", "verifier789")
    assert verify_flow_token(token) == {"state": "state123", "nonce": "nonce456", "code_verifier": "verifier789"}


def test_tokens_are_not_interchangeable():
    assert verify_token(create_flow_token("s", "n", "v"), AuthKind.BROWSER) is None
    assert verify_flow_token(create_token(uuid.uuid4(), AuthKind.BROWSER)) is None
    assert verify_token(create_token(uuid.uuid4(), AuthKind.API), AuthKind.BROWSER) is None


async def test_cookie_write_without_csrf_header_is_rejected(client: httpx.AsyncClient):
    # What a forged cross-site request looks like: the cookie rides along, the
    # custom header can't.
    del client.headers["X-Requested-With"]
    response = await client.post("/auth/api-token", json={"name": "Forged"})
    assert response.status_code == 403
    assert (await client.get("/auth/me")).status_code == 200  # reads stay open
