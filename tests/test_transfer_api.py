import json
from typing import Any

import httpx
import pytest

from tests.conftest import AddPlace


def feature(name: str, lon: float, lat: float, **properties: Any) -> dict[str, Any]:
    location = {"name": name, "address": f"{name} street 1, Berlin", "country_code": "DE"} if name else {}
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": {"date": "2024-05-06T07:08:09Z", "google_maps_url": "x", "location": location, **properties},
    }


def geojson(*features: dict[str, Any]) -> bytes:
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


async def preview(client: httpx.AsyncClient, content: bytes) -> dict[str, Any]:
    response = await client.post("/api/v1/import/preview", files={"file": ("x", content)})
    assert response.status_code == 200, response.text
    return response.json()


async def test_reviews(client: httpx.AsyncClient, categories: dict[str, str]) -> None:
    content = geojson(
        feature("Osteria", 13.4, 52.5, five_star_rating_published=4, review_text_published="Nice"),
        feature("", 13.4, 52.5),
        feature("Nowhere", 0, 0),
        {"broken": True},
    )
    seen = await preview(client, content)
    assert (seen["kind"], seen["skipped"]) == ("reviews", 3)
    (entry,) = seen["entries"]
    assert (entry["name"], entry["stars"], entry["visited_on"], entry["notes"]) == ("Osteria", 4, "2024-05-06", "Nice")
    item = {k: entry[k] for k in ("name", "address", "lat", "lon", "notes", "stars", "visited_on")}
    body = {"items": [{**item, "category_id": categories["Other"], "status": "visited"}], "collection": "Google"}
    first = (await client.post("/api/v1/import", json=body)).json()
    assert first == {"places_added": 1, "visits_added": 1, "unchanged": 0}
    again = (await client.post("/api/v1/import", json=body)).json()
    assert again == {"places_added": 0, "visits_added": 0, "unchanged": 1}
    (place,) = (await client.get("/api/v1/places", params={"collection": "google"})).json()["results"]
    assert (place["rating_mine"], place["last_visit"]) == (4, "2024-05-06")
    read = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert (read["notes"], read["visits"][0]["notes"]) == ("", "Nice")
    assert (await preview(client, content))["entries"][0]["existing_place"] == "Osteria"


async def test_starred(client: httpx.AsyncClient, categories: dict[str, str]) -> None:
    seen = await preview(client, geojson(feature("A", 13.4, 52.5), feature("B", 11.0, 52.5)))
    assert seen["kind"] == "starred"
    assert [entry["visited_on"] for entry in seen["entries"]] == [None, None]
    common = {"category_id": categories["Other"], "lat": 52.5}
    items = [
        {"name": "A", "lon": 13.4, "status": "visited", **common},
        {"name": "B", "lon": 11.0, "status": "wishlist", **common},
    ]
    for expected in ((2, 1, 0), (0, 0, 2)):
        result = (await client.post("/api/v1/import", json={"items": items})).json()
        assert (result["places_added"], result["visits_added"], result["unchanged"]) == expected
    wishlist = (await client.get("/api/v1/places", params={"visited": False})).json()["results"]
    assert [place["name"] for place in wishlist] == ["B"]


@pytest.mark.parametrize("header", ["Title,Note,URL,Tags,Comment", "Titel,Notiz,URL,Tags,Kommentar"])
async def test_saved_list(client: httpx.AsyncClient, header: str) -> None:
    text = f'\ufeffMy list description\n\n{header}\n"Café, Paris",try the cake,https://x,,\n,,,,\n,note only,,,\n'
    seen = await preview(client, text.encode())
    assert (seen["kind"], seen["skipped"]) == ("list", 1)
    assert [(e["name"], e["notes"], e["lat"]) for e in seen["entries"]] == [("Café, Paris", "try the cake", None)]


@pytest.mark.parametrize("content", [b"", b"hello", b"{}", b'{"features": 3}', b"\xff\xfe\x00", b"PK\x03\x04\xff"])
async def test_other_files_are_refused(client: httpx.AsyncClient, content: bytes) -> None:
    assert (await client.post("/api/v1/import/preview", files={"file": ("x", content)})).status_code == 400


async def test_export(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place("Café", tags=["cake"])
    await client.post(f"/api/v1/places/{place['id']}/visits", json={"my_rating": 5, "dishes": [{"name": "Torte"}]})
    everything = await client.get("/api/v1/export/places.json")
    assert "attachment" in everything.headers["content-disposition"]
    assert everything.json()["places"][0]["visits"][0]["dishes"][0]["name"] == "Torte"
    points = (await client.get("/api/v1/export/places.geojson")).json()
    (point,) = points["features"]
    assert (points["type"], point["geometry"]) == (
        "FeatureCollection",
        {"type": "Point", "coordinates": [13.39, 52.55]},
    )
    assert (point["id"], point["properties"]["name"]) == (place["id"], "Café")
