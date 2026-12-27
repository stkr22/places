"""Versioned API router: one module per domain, aggregated under /api/v1."""

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1")

__all__ = ["router"]
