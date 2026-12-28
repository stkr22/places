"""FastAPI application entry point.

Run locally with: uvicorn places.main:app --reload
"""

import json
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from importlib.metadata import version
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlmodel import text
from starlette.routing import Route

from places import auth
from places.api import v1
from places.config import get_settings
from places.db import dispose_engine, get_engine
from places.mcp_server import McpEndpoint
from places.metrics import MetricsMiddleware
from places.services.errors import ConflictError, InvalidRequestError, NotFoundError

mcp_endpoint = McpEndpoint()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    """Configure logging and release the database on shutdown."""
    logging.basicConfig(level=get_settings().LOG_LEVEL.upper())
    # Their lines hold the full address of every request, and with it searched addresses and positions.
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        async with mcp_endpoint.run():
            yield
    finally:
        await dispose_engine()


# FastAPI reads the body before it checks the login, so without a limit anyone could fill memory and disk.
# Uploads have a higher limit of their own.
MAX_BODY_BYTES = 1024 * 1024

# No pages about the API: they would answer without a login, and the schema is in the repository.
app = FastAPI(
    title="Places", version=version("places"), lifespan=lifespan, max_body_size=MAX_BODY_BYTES, openapi_url=None
)
app.include_router(auth.router)
app.include_router(v1.router)
app.router.routes.append(Route("/mcp", endpoint=mcp_endpoint, include_in_schema=False))
app.add_middleware(MetricsMiddleware)

_ERROR_STATUS: dict[type[Exception], int] = {NotFoundError: 404, ConflictError: 409, InvalidRequestError: 400}


async def _service_error(_request: Request, error: Exception) -> JSONResponse:
    """Give errors from the services the same shape as FastAPI's own."""
    return JSONResponse({"detail": str(error)}, status_code=_ERROR_STATUS[type(error)])


for _error in _ERROR_STATUS:
    app.add_exception_handler(_error, _service_error)


@app.exception_handler(RequestValidationError)
async def _invalid_request(_request: Request, error: RequestValidationError) -> Response:
    """Say what is wrong without repeating the input, which may not even be valid text."""
    problems = [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in error.errors()]
    return Response(json.dumps({"detail": problems}), status_code=422, media_type="application/json")


@app.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    """Prometheus metrics. Open for the scraper, so this path must not be routed publicly."""
    # A gateway's rule for the path may not recognise spellings such as /%6detrics.
    if request.scope.get("raw_path", b"/metrics") != b"/metrics":
        return Response(status_code=404)
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/healthz", include_in_schema=False)
async def healthz() -> dict[str, str]:
    """Liveness probe: the process is up."""
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
async def readyz() -> dict[str, str]:
    """Readiness probe: the database answers a trivial query."""
    async with get_engine().connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status": "ready"}


# Serve the built SPA at / in the production image; the API routers and probes
# registered above take precedence. The index.html fallback only applies to
# requests that accept HTML, so a deep link like /places/123 resolves to the SPA
# shell while a stale asset or an unknown /api path still gets a real 404.
_static_dir = get_settings().STATIC_DIR
if _static_dir and Path(_static_dir).is_dir():
    app.frontend("/", directory=_static_dir, fallback="index.html")
