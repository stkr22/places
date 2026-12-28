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


async def test_a_collection_covers_the_places_of_those_in_it(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    a, b, c = [(await add_place(name))["id"] for name in ("A", "B", "C")]

    async def create(name: str, places: list[str], parent: str | None = None) -> str:
        made = (await client.post("/api/v1/collections", json={"name": name, "parent_id": parent})).json()["id"]
        await client.put(f"/api/v1/collections/{made}/places", json={"place_ids": places})
        return made

    japan = await create("Japan", [c])
    kyoto = await create("Kyoto", [b, c], japan)
    osaka = await create("Osaka", [a])
    assert (await client.patch(f"/api/v1/collections/{osaka}", json={"parent_id": japan})).status_code == 200

    found = (await client.get(f"/api/v1/collections/{japan}")).json()
    assert [child["name"] for child in found["children"]] == ["Kyoto", "Osaka"]
    assert [place["name"] for place in found["places"]] == ["C"]
    assert [place["name"] for place in found["places_in_children"]] == ["B", "A"]
    assert (await client.get(f"/api/v1/collections/{kyoto}")).json()["parent"] == {"id": japan, "name": "Japan"}
    counts = {row["name"]: row["place_count"] for row in (await client.get("/api/v1/collections")).json()}
    assert counts == {"Japan": 3, "Kyoto": 2, "Osaka": 1}
    results = (await client.get("/api/v1/places?collection=japan")).json()["results"]
    assert [place["name"] for place in results] == ["C", "B", "A"]

    # Renaming leaves the parent alone; null takes a collection out.
    await client.patch(f"/api/v1/collections/{osaka}", json={"name": "Osaka 2026"})
    assert (await client.get(f"/api/v1/collections/{osaka}")).json()["parent"]["name"] == "Japan"
    await client.patch(f"/api/v1/collections/{osaka}", json={"parent_id": None})
    assert (await client.get(f"/api/v1/collections/{osaka}")).json()["parent"] is None

    # The collections in a deleted one stay, with their places.
    await client.delete(f"/api/v1/collections/{japan}")
    left = (await client.get(f"/api/v1/collections/{kyoto}")).json()
    assert (left["parent"], len(left["places"])) == (None, 2)


async def test_collections_nest_one_level_deep(client: httpx.AsyncClient) -> None:
    async def create(name: str, parent: str | None = None) -> httpx.Response:
        return await client.post("/api/v1/collections", json={"name": name, "parent_id": parent})

    top = (await create("Top")).json()["id"]
    inner = (await create("Inner", top)).json()["id"]
    other = (await create("Other")).json()["id"]
    assert (await create("Deeper", inner)).status_code == 400
    assert (await create("Lost", str(uuid.uuid4()))).status_code == 400
    for collection, parent in ((top, other), (top, top), (other, other), (top, inner)):
        answer = await client.patch(f"/api/v1/collections/{collection}", json={"parent_id": parent})
        assert answer.status_code == 400


async def test_collections_of_places_close_by_are_suggested(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    async def collect(name: str, *places: dict) -> None:
        made = (await client.post("/api/v1/collections", json={"name": name})).json()["id"]
        await client.put(f"/api/v1/collections/{made}/places", json={"place_ids": [place["id"] for place in places]})

    place = await add_place("New", category="Museum")
    here = [await add_place("Bar", category="Hike"), await add_place("Café", category="Museum", lat=52.6)]
    await collect("Bars", here[0])
    await collect("Cafés", here[1])
    await collect("Far away", await add_place("Far", category="Museum", lat=48.1, lon=11.5))
    await collect("Has it", place, *here)
    found = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert [collection["name"] for collection in found["suggested_collections"]] == ["Cafés", "Bars"]
