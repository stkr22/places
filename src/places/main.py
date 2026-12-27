"""FastAPI application entry point.

Run locally with: uvicorn places.main:app --reload
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from sqlmodel import text

from places import auth
from places.api import v1
from places.config import get_settings
from places.db import dispose_engine, get_engine


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    """Configure logging and release the database on shutdown."""
    logging.basicConfig(level=get_settings().LOG_LEVEL.upper())
    try:
        yield
    finally:
        await dispose_engine()


app = FastAPI(title="Places", version="0.1.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(v1.router)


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
