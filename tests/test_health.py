"""Liveness probe."""

import httpx


async def test_healthz(anon_client: httpx.AsyncClient):
    response = await anon_client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
