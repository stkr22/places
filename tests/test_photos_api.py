import io
from pathlib import Path

import httpx
import pytest
from PIL import Image

from places.main import MAX_BODY_BYTES
from places.services import importer, photos
from tests.conftest import AddPlace


def picture(size: tuple[int, int] = (300, 200), kind: str = "JPEG", mode: str = "RGB", **options: object) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, "red").save(buffer, kind, **options)
    return buffer.getvalue()


async def upload(client: httpx.AsyncClient, place_id: str, content: bytes, **data: str) -> httpx.Response:
    return await client.post(f"/api/v1/places/{place_id}/photos", files={"file": ("p.jpg", content)}, data=data)


async def test_rotation_is_applied_and_gps_removed(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # Turned by 90 degrees
    exif.get_ifd(0x8825)[2] = (52.0, 33.0, 0.0)
    exif.get_ifd(0x8825)[1] = "N"
    content = picture((3000, 1500), exif=exif)
    assert dict(Image.open(io.BytesIO(content)).getexif().get_ifd(0x8825))
    place = await add_place()
    photo = (await upload(client, place["id"], content)).json()
    assert (photo["width"], photo["height"]) == (1024, 2048)
    response = await client.get(f"/api/v1/photos/{photo['id']}/image")
    stored = Image.open(io.BytesIO(response.content))
    assert stored.size == (1024, 2048)
    assert dict(stored.getexif()) == {}
    small = Image.open(io.BytesIO((await client.get(f"/api/v1/photos/{photo['id']}/thumbnail")).content))
    assert max(small.size) == photos.THUMBNAIL_EDGE
    assert "private" in response.headers["cache-control"]


@pytest.mark.parametrize(("kind", "mode"), [("PNG", "RGBA"), ("PNG", "P"), ("WEBP", "RGB"), ("JPEG", "CMYK")])
async def test_other_formats(client: httpx.AsyncClient, add_place: AddPlace, kind: str, mode: str) -> None:
    assert (await upload(client, (await add_place())["id"], picture(kind=kind, mode=mode))).status_code == 201


@pytest.mark.parametrize("content", [b"", b"<svg/>", picture(kind="GIF"), picture()[:200]])
async def test_other_files_are_refused(
    client: httpx.AsyncClient, add_place: AddPlace, photo_dir: Path, content: bytes
) -> None:
    assert (await upload(client, (await add_place())["id"], content)).status_code == 400
    assert not photo_dir.exists() or not list(photo_dir.iterdir())


async def test_size_limits(client: httpx.AsyncClient, add_place: AddPlace, monkeypatch: pytest.MonkeyPatch) -> None:
    place_id = (await add_place())["id"]
    monkeypatch.setattr(photos, "_MAX_JPEG_PIXELS", 1000)
    assert (await upload(client, place_id, picture())).status_code == 400
    monkeypatch.setattr(photos, "MAX_UPLOAD_BYTES", 100)
    assert (await upload(client, place_id, picture())).status_code == 413


async def test_cover_visit_and_deletion(client: httpx.AsyncClient, add_place: AddPlace, photo_dir: Path) -> None:
    place = await add_place()
    path = f"/api/v1/places/{place['id']}"
    visit = (await client.post(f"{path}/visits", json={})).json()
    first = (await upload(client, place["id"], picture(), visit_id=visit["id"], caption="Pasta")).json()
    second = (await upload(client, place["id"], picture())).json()
    assert (first["is_cover"], second["is_cover"], first["caption"]) == (True, False, "Pasta")
    await client.patch(f"/api/v1/photos/{second['id']}", json={"is_cover": True})
    read = (await client.get(path)).json()
    assert read["cover_photo_id"] == second["id"]
    assert [photo["is_cover"] for photo in read["photos"]] == [True, False]
    assert read["visits"][0]["photo_ids"] == [first["id"]]

    await client.delete(f"/api/v1/visits/{visit['id']}")
    assert len((await client.get(path)).json()["photos"]) == 2
    await client.delete(f"/api/v1/photos/{second['id']}")
    assert (await client.get(path)).json()["cover_photo_id"] == first["id"]
    assert len(list(photo_dir.iterdir())) == 2
    await client.delete(path)
    assert list(photo_dir.iterdir()) == []


async def test_photo_cannot_join_a_visit_elsewhere(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    here, there = await add_place("A"), await add_place("B")
    visit = (await client.post(f"/api/v1/places/{there['id']}/visits", json={})).json()
    assert (await upload(client, here["id"], picture(), visit_id=visit["id"])).status_code == 400


async def test_comments_are_removed(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    content = picture(comment=b"At home")
    assert b"At home" in content
    photo = (await upload(client, (await add_place())["id"], content)).json()
    for version in ("image", "thumbnail"):
        assert b"At home" not in (await client.get(f"/api/v1/photos/{photo['id']}/{version}")).content


@pytest.mark.parametrize("path", ["/api/v1/import", "/api/v1/places"])
async def test_huge_bodies_are_cut_off_before_the_login(anon_client: httpx.AsyncClient, path: str) -> None:
    body = b" " * (MAX_BODY_BYTES if path != "/api/v1/import" else importer.MAX_IMPORT_BYTES)
    headers = {"Content-Type": "application/json"}
    assert (await anon_client.post(path, content=body + b" ", headers=headers)).status_code == 413


async def test_a_huge_upload_is_cut_off_before_the_login(anon_client: httpx.AsyncClient) -> None:
    files = {"file": ("p.jpg", b" " * (photos.MAX_UPLOAD_BYTES + 1024 * 1024))}
    url = "/api/v1/places/00000000-0000-4000-8000-000000000000/photos"
    assert (await anon_client.post(url, files=files)).status_code == 413
