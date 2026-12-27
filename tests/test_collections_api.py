import uuid

import httpx

from tests.conftest import AddPlace


async def test_collection_keeps_its_order(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    a, b, c = [(await add_place(name))["id"] for name in ("A", "B", "C")]
    created = await client.post("/api/v1/collections", json={"name": "Rome weekend"})
    assert created.status_code == 201
    path = f"/api/v1/collections/{created.json()['id']}"
    for place_id in (a, b, c, a):
        assert (await client.put(f"{path}/places/{place_id}")).status_code == 204
    names = [place["name"] for place in (await client.get(path)).json()["places"]]
    assert names == ["A", "B", "C"]
    reordered = await client.put(f"{path}/places", json={"place_ids": [c, a, b, c]})
    assert [place["name"] for place in reordered.json()["places"]] == ["C", "A", "B"]
    found = await client.get("/api/v1/places", params={"collection": "rome weekend"})
    assert [place["name"] for place in found.json()["results"]] == ["C", "A", "B"]
    await client.delete(f"{path}/places/{a}")
    await client.delete(f"/api/v1/places/{b}")
    assert [place["name"] for place in (await client.get(path)).json()["places"]] == ["C"]
    place = (await client.get(f"/api/v1/places/{c}")).json()
    assert [collection["name"] for collection in place["collections"]] == ["Rome weekend"]
    assert (await client.delete(path)).status_code == 204
    assert (await client.get(f"/api/v1/places/{c}")).json()["collections"] == []


async def test_unknown_place_changes_nothing(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    a = (await add_place("A"))["id"]
    path = f"/api/v1/collections/{(await client.post('/api/v1/collections', json={'name': 'X'})).json()['id']}"
    await client.put(f"{path}/places/{a}")
    refused = await client.put(f"{path}/places", json={"place_ids": [str(uuid.uuid4())]})
    assert refused.status_code == 400
    assert len((await client.get(path)).json()["places"]) == 1


async def test_names_are_unique(client: httpx.AsyncClient) -> None:
    first = (await client.post("/api/v1/collections", json={"name": "Summer"})).json()
    assert (await client.post("/api/v1/collections", json={"name": "summer "})).status_code == 409
    renamed = await client.patch(f"/api/v1/collections/{first['id']}", json={"name": "SUMMER", "description": "sun"})
    assert (renamed.json()["name"], renamed.json()["description"]) == ("SUMMER", "sun")
