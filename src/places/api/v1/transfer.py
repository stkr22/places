"""Import and export."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Response, UploadFile, status

from places.auth import CurrentUser, SessionDep
from places.schemas.common import FORM_OVERHEAD
from places.schemas.transfer import ImportPreview, ImportRequest, ImportResult
from places.services import exporter, importer
from places.services.catalog import load_catalog

router = APIRouter(tags=["transfer"])


@router.post("/import/preview", max_body_size=importer.MAX_IMPORT_BYTES + FORM_OVERHEAD)
async def preview(file: UploadFile, user: CurrentUser, session: SessionDep) -> ImportPreview:
    """Read a file from Google Takeout without storing anything."""
    if (file.size or 0) > importer.MAX_IMPORT_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "This file is too large")
    return importer.preview(await load_catalog(session, user.id), await file.read())


@router.post("/import", max_body_size=importer.MAX_IMPORT_BYTES)
async def apply(data: ImportRequest, user: CurrentUser, session: SessionDep) -> ImportResult:
    """Store confirmed entries."""
    return await importer.apply(session, user.id, data)


@router.get("/export/places.json", response_class=Response)
async def export_all(user: CurrentUser, session: SessionDep) -> Response:
    """Download all data except the photo files."""
    return _download("places.json", "application/json", exporter.export_all(await load_catalog(session, user.id)))


@router.get("/export/places.geojson", response_class=Response)
async def export_geojson(user: CurrentUser, session: SessionDep) -> Response:
    """Download the places as GeoJSON."""
    data = exporter.export_geojson(await load_catalog(session, user.id))
    return _download("places.geojson", "application/geo+json", data)


def _download(name: str, media_type: str, data: dict[str, Any]) -> Response:
    content = json.dumps(data, ensure_ascii=False, indent=2)
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})
