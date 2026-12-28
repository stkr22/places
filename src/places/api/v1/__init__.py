"""Versioned API router: one module per domain, aggregated under /api/v1."""

from fastapi import APIRouter

from places.api.v1 import areas, categories, collections, lookup, photos, places, providers, transfer, visits

router = APIRouter(prefix="/api/v1")
for _module in (places, visits, photos, categories, collections, lookup, transfer, providers, areas):
    router.include_router(_module.router)

__all__ = ["router"]
