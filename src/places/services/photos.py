"""Uploading and arranging photos."""

import asyncio
import io
import uuid
import warnings
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.db import begin_write
from places.models import Photo
from places.schemas.photo import PhotoUpdate
from places.services import photo_files
from places.services.errors import InvalidRequestError, NotFoundError
from places.services.places import get_place
from places.services.visits import get_visit

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_EDGE = 2048
THUMBNAIL_EDGE = 480
# Phones reach 50 megapixels, some 108 as JPEG, which is decoded at a reduced size. Other formats need four bytes per
# pixel, and a file of a few kilobytes can claim any size.
_MAX_JPEG_PIXELS = 110_000_000
_MAX_PIXELS = 50_000_000
_FORMATS = ("JPEG", "PNG", "WEBP")
# One at a time, or a few large uploads at once would need more memory than the container has.
_decoder = ThreadPoolExecutor(max_workers=1, thread_name_prefix="photo")


async def add_photo(
    session: AsyncSession, place_id: uuid.UUID, content: bytes, *, visit_id: uuid.UUID | None = None
) -> Photo:
    """Store a photo, after those the place already has."""
    await get_place(session, place_id)
    await _require_visit_of(session, visit_id, place_id)
    photo_id = uuid.uuid4()
    width, height = await asyncio.get_running_loop().run_in_executor(_decoder, _write, photo_id, content)
    try:
        return await _store(
            session,
            Photo(id=photo_id, place_id=place_id, visit_id=visit_id, width=width, height=height),
        )
    except Exception:
        await photo_files.remove([photo_id])
        raise


async def _store(session: AsyncSession, photo: Photo) -> Photo:
    await begin_write(session)
    # Reading the image took a while, and either may have been deleted since.
    session.expire_all()
    await get_place(session, photo.place_id)
    await _require_visit_of(session, photo.visit_id, photo.place_id)
    last = (await session.exec(select(func.max(Photo.position)).where(Photo.place_id == photo.place_id))).one()
    photo.position = 0 if last is None else last + 1
    session.add(photo)
    await session.commit()
    return photo


async def update_photo(session: AsyncSession, photo_id: uuid.UUID, data: PhotoUpdate) -> Photo:
    """Change the caption."""
    await begin_write(session)
    photo = await get_photo(session, photo_id)
    photo.sqlmodel_update(data.model_dump(exclude_unset=True))
    session.add(photo)
    await session.commit()
    return photo


async def order_photos(session: AsyncSession, place_id: uuid.UUID, photo_ids: Sequence[uuid.UUID]) -> None:
    """Put these photos of a place first, in this order.

    The others follow as they were: one may have been added elsewhere since the order was read.
    """
    await begin_write(session)
    await get_place(session, place_id)
    query = select(Photo).where(Photo.place_id == place_id).order_by(col(Photo.position))
    photos = {photo.id: photo for photo in (await session.exec(query)).all()}
    if not photos.keys() >= set(photo_ids):
        raise InvalidRequestError("One of these photos doesn't exist (any more)")
    for position, photo_id in enumerate(dict.fromkeys([*photo_ids, *photos])):
        photos[photo_id].position = position
    await session.commit()


async def delete_photo(session: AsyncSession, photo_id: uuid.UUID) -> None:
    """Delete a photo."""
    await begin_write(session)
    photo = await get_photo(session, photo_id)
    await session.delete(photo)
    await session.commit()
    await photo_files.remove([photo_id])


async def get_photo(session: AsyncSession, photo_id: uuid.UUID) -> Photo:
    """Return a photo, or raise NotFoundError."""
    photo = await session.get(Photo, photo_id)
    if photo is None:
        raise NotFoundError("Photo not found")
    return photo


async def _require_visit_of(session: AsyncSession, visit_id: uuid.UUID | None, place_id: uuid.UUID) -> None:
    if visit_id is not None and (await get_visit(session, visit_id)).place_id != place_id:
        raise InvalidRequestError("This visit belongs to another place")


def _write(photo_id: uuid.UUID, content: bytes) -> tuple[int, int]:
    """Scale the image down and write both versions; return the size of the larger one.

    Saving afresh, without passing any metadata on, is what removes the GPS position.
    """
    try:
        with warnings.catch_warnings():
            # Pillow only warns between one and two times its limit; ours is checked below.
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(content), formats=_FORMATS)
        if image.width * image.height > (_MAX_JPEG_PIXELS if image.format == "JPEG" else _MAX_PIXELS):
            raise InvalidRequestError("This image has too many pixels")
        # Decodes large JPEGs at a reduced size, which saves most of the time and memory.
        image.draft("RGB", (MAX_EDGE, MAX_EDGE))
        profile = image.info.get("icc_profile")
        # Turning makes a copy, so it comes after the scaling.
        image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
        image = _on_white(ImageOps.exif_transpose(image))
        # Pillow would pass some of it on, such as the comment of a JPEG.
        image.info = {}
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as error:
        if isinstance(error, InvalidRequestError):
            raise
        raise InvalidRequestError("Only JPEG, PNG and WebP images are supported") from error
    path = photo_files.image_path(photo_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Without its colour profile, a photo from an iPhone would look dull.
    image.save(path, "JPEG", quality=85, optimize=True, progressive=True, icc_profile=profile)
    small = image.copy()
    small.thumbnail((THUMBNAIL_EDGE, THUMBNAIL_EDGE), Image.Resampling.LANCZOS)
    small.save(photo_files.thumbnail_path(photo_id), "JPEG", quality=80, optimize=True, icc_profile=profile)
    return image.size


def _on_white(image: Image.Image) -> Image.Image:
    """JPEG has no transparency, which would otherwise turn black."""
    if image.mode == "RGB":
        return image
    rgba = image.convert("RGBA")
    background = Image.new("RGB", rgba.size, "white")
    background.paste(rgba, mask=rgba.getchannel("A"))
    return background
