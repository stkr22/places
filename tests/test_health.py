"""Probes, metrics, and what the app says without being asked."""

import logging

import httpx
import pytest

from places.main import app, lifespan


async def test_healthz(anon_client: httpx.AsyncClient):
    response = await anon_client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_metrics_only_answer_to_the_path_that_gateways_block(anon_client: httpx.AsyncClient):
    assert (await anon_client.get("/metrics")).status_code == 200
    assert (await anon_client.get("/%6detrics")).status_code == 404


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
async def test_nothing_describes_the_api_to_strangers(anon_client: httpx.AsyncClient, path: str):
    assert (await anon_client.get(path)).status_code == 404


async def test_requests_to_other_services_are_not_logged():
    async with lifespan(app):
        assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


@pytest.mark.parametrize("content", ['{"name": "\\ud800"}', '{"name": "Secret", "color": NaN}', '{"\\ud800": 1}'])
async def test_refused_input_is_not_repeated(client: httpx.AsyncClient, content: str):
    response = await client.post("/api/v1/categories", content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert "Secret" not in response.text
    assert response.json()["detail"][0]["msg"]
