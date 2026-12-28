"""Places, categories and tags over the API."""

import uuid
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from tests.conftest import AddPlace


async def test_create_read_update(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place(tags=[" Italian ", "italian", "#Summer", ""], website="trattoria.example")
    assert place["tags"] == ["italian", "summer"]
    assert place["website"] == "https://trattoria.example"
    assert place["timezone"] == "Europe/Berlin"
    changed = await client.patch(f"/api/v1/places/{place['id']}", json={"notes": "Book by phone"})
    assert changed.json()["notes"] == "Book by phone"
    assert changed.json()["tags"] == ["italian", "summer"]


@pytest.mark.parametrize(
    "bad",
    [
        {"website": "javascript:alert(1)"},
        {"website": "JavaScript://x.example/%0aalert(1)"},
        {"reservation_url": "data:text/html,x"},
        {"name": "  "},
        {"lat": 91},
        {"opening_hours": {"mon": [{"open": "25:00", "close": "26:00"}]}},
        {"timezone": "Mars/Base"},
        {"phone": "<script>"},
        {"unknown_field": 1},
    ],
)
async def test_invalid_fields_are_refused(
    client: httpx.AsyncClient, categories: dict[str, str], bad: dict[str, object]
) -> None:
    body = {"name": "X", "lat": 1, "lon": 1, "category_id": categories["Other"], **bad}
    assert (await client.post("/api/v1/places", json=body)).status_code == 422


async def test_required_fields_cannot_be_nulled(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    for field in ("name", "lat", "category_id"):
        assert (await client.patch(f"/api/v1/places/{place['id']}", json={field: None})).status_code == 422


async def test_unknown_category_and_place(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    path = f"/api/v1/places/{place['id']}"
    assert (await client.patch(path, json={"category_id": str(uuid.uuid4())})).status_code == 400
    assert (await client.get(f"/api/v1/places/{uuid.uuid4()}")).status_code == 404


async def test_delete_removes_visits(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    visit = (await client.post(f"/api/v1/places/{place['id']}/visits", json={"my_rating": 5})).json()
    assert (await client.delete(f"/api/v1/places/{place['id']}")).status_code == 204
    assert (await client.patch(f"/api/v1/visits/{visit['id']}", json={})).status_code == 404


async def test_map_links(add_place: AddPlace) -> None:
    def query(url: str) -> dict[str, list[str]]:
        return parse_qs(urlsplit(url).query)

    bare = (await add_place("Hill & Valley", "Hike"))["links"]
    assert query(bare["google"]) == {"api": ["1"], "query": ["52.550000,13.390000"]}
    assert query(bare["apple"]) == {"coordinate": ["52.550000,13.390000"], "name": ["Hill & Valley"]}
    assert query(bare["google_directions"])["destination"] == ["52.550000,13.390000"]

    with_address = (await add_place("Osteria", address="Weg 1, Berlin"))["links"]
    assert query(with_address["google"])["query"] == ["Osteria, Weg 1, Berlin"]

    with_id = (await add_place("Bistro", google_place_id="ChIJ_x-1"))["links"]
    assert query(with_id["google"])["query_place_id"] == ["ChIJ_x-1"]
    assert query(with_id["google_directions"])["destination_place_id"] == ["ChIJ_x-1"]


async def test_similar_places(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    await add_place("Café Paris")
    near = {"lat": 52.5504, "lon": 13.39}
    found = await client.get("/api/v1/places/similar", params={"name": "cafe paris berlin", **near})
    assert [place["name"] for place in found.json()] == ["Café Paris"]
    for params in ({"name": "Sushi Bar", **near}, {"name": "Café Paris", "lat": 52.56, "lon": 13.39}):
        assert (await client.get("/api/v1/places/similar", params=params)).json() == []


async def test_categories(client: httpx.AsyncClient, add_place: AddPlace, categories: dict[str, str]) -> None:
    await add_place(tags=["italian"])
    listed = {c["name"]: c["place_count"] for c in (await client.get("/api/v1/categories")).json()}
    assert listed == {"Hike": 0, "Museum": 0, "Other": 0, "Restaurant": 1}
    assert (await client.delete(f"/api/v1/categories/{categories['Restaurant']}")).status_code == 409
    assert (await client.delete(f"/api/v1/categories/{categories['Hike']}")).status_code == 204
    created = await client.post("/api/v1/categories", json={"name": "Beach", "icon": "waves", "color": "#0088cc"})
    assert created.status_code == 201
    assert (await client.post("/api/v1/categories", json={"name": "beach"})).status_code == 409
    renamed = await client.patch(f"/api/v1/categories/{created.json()['id']}", json={"name": "Lake"})
    assert (renamed.json()["name"], renamed.json()["icon"]) == ("Lake", "waves")
    assert (await client.get("/api/v1/tags")).json() == [{"name": "italian", "place_count": 1}]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/places"),
        ("POST", "/places"),
        ("GET", "/places/similar?name=x&lat=1&lon=1"),
        ("GET", "/places/{id}"),
        ("PATCH", "/places/{id}"),
        ("DELETE", "/places/{id}"),
        ("POST", "/places/{id}/visits"),
        ("POST", "/places/{id}/photos"),
        ("PATCH", "/visits/{id}"),
        ("DELETE", "/visits/{id}"),
        ("PATCH", "/photos/{id}"),
        ("DELETE", "/photos/{id}"),
        ("GET", "/photos/{id}/image"),
        ("GET", "/photos/{id}/thumbnail"),
        ("GET", "/categories"),
        ("POST", "/categories"),
        ("PATCH", "/categories/{id}"),
        ("DELETE", "/categories/{id}"),
        ("GET", "/tags"),
        ("GET", "/collections"),
        ("POST", "/collections"),
        ("GET", "/collections/{id}"),
        ("PATCH", "/collections/{id}"),
        ("DELETE", "/collections/{id}"),
        ("PUT", "/collections/{id}/places"),
        ("PUT", "/collections/{id}/places/{id}"),
        ("DELETE", "/collections/{id}/places/{id}"),
        ("GET", "/lookup?text=abc"),
        ("POST", "/import/preview"),
        ("POST", "/import"),
        ("GET", "/export/places.json"),
        ("GET", "/export/places.geojson"),
    ],
)
async def test_every_route_needs_a_login(anon_client: httpx.AsyncClient, method: str, path: str) -> None:
    response = await anon_client.request(method, "/api/v1" + path.replace("{id}", str(uuid.uuid4())))
    assert response.status_code == 401


async def test_price_level(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place(price_level=3)
    path = f"/api/v1/places/{place['id']}"
    assert (await client.patch(path, json={"notes": "good"})).json()["price_level"] == 3
    assert (await client.patch(path, json={"price_level": 5})).status_code == 422
    assert (await client.patch(path, json={"price_level": None})).json()["price_level"] is None
