"""Photos: upload, arrangement and the image files."""

import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from places.auth import CurrentUser, SessionDep
from places.schemas.common import FORM_OVERHEAD, ShortText
from places.schemas.photo import PhotoOrder, PhotoUpdate
from places.schemas.place import PhotoRead
from places.services import photo_files, photos

router = APIRouter(tags=["photos"])

# A photo never changes under its id. Private, because only logged-in users may see it.
_CACHE_HEADERS = {"Cache-Control": "private, max-age=31536000, immutable"}


@router.post(
    "/places/{place_id}/photos",
    status_code=status.HTTP_201_CREATED,
    max_body_size=photos.MAX_UPLOAD_BYTES + FORM_OVERHEAD,
)
async def upload(
    place_id: uuid.UUID,
    file: UploadFile,
    _user: CurrentUser,
    session: SessionDep,
    visit_id: Annotated[uuid.UUID | None, Form()] = None,
    caption: Annotated[ShortText, Form()] = "",
) -> PhotoRead:
    """Add a photo to a place."""
    if (file.size or 0) > photos.MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Photos can be up to 20 MB")
    photo = await photos.add_photo(session, place_id, await file.read(), visit_id=visit_id, caption=caption)
    return PhotoRead.model_validate(photo, from_attributes=True)


@router.put("/places/{place_id}/photos/order", status_code=status.HTTP_204_NO_CONTENT)
async def order(place_id: uuid.UUID, data: PhotoOrder, _user: CurrentUser, session: SessionDep) -> None:
    """Put the photos of a place in order. The first one is its cover."""
    await photos.order_photos(session, place_id, data.photo_ids)


@router.patch("/photos/{photo_id}")
async def update(photo_id: uuid.UUID, data: PhotoUpdate, _user: CurrentUser, session: SessionDep) -> PhotoRead:
    """Change the caption or the visit."""
    return PhotoRead.model_validate(await photos.update_photo(session, photo_id, data), from_attributes=True)


@router.delete("/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(photo_id: uuid.UUID, _user: CurrentUser, session: SessionDep) -> None:
    """Delete a photo."""
    await photos.delete_photo(session, photo_id)


@router.get("/photos/{photo_id}/image", response_class=FileResponse)
async def image(photo_id: uuid.UUID, _user: CurrentUser) -> FileResponse:
    """Return the photo."""
    return _file(photo_files.image_path(photo_id))


@router.get("/photos/{photo_id}/thumbnail", response_class=FileResponse)
async def thumbnail(photo_id: uuid.UUID, _user: CurrentUser) -> FileResponse:
    """Return a small version of the photo."""
    return _file(photo_files.thumbnail_path(photo_id))


def _file(path: Path) -> FileResponse:
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")
    return FileResponse(path, media_type="image/jpeg", headers=_CACHE_HEADERS)
