"""Visits and the ratings that follow from them."""

from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from tests.conftest import AddPlace


async def test_visit_defaults_to_today_and_needs_no_rating(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    visit = (await client.post(f"/api/v1/places/{place['id']}/visits", json={})).json()
    assert visit["visited_on"] == datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat()
    assert visit["my_rating"] is None
    read = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert (read["visit_count"], read["rating_count"], read["rating_average"]) == (1, 0, None)
    assert (read["rating_last"], read["rating_mine"], read["liked"]) == (None, None, False)


async def test_ratings_of_two_people(
    client: httpx.AsyncClient, other_client: httpx.AsyncClient, add_place: AddPlace
) -> None:
    place = await add_place()
    path = f"/api/v1/places/{place['id']}/visits"
    await client.post(path, json={"visited_on": "2026-10-03", "my_rating": 4})
    first = (await client.post(path, json={"visited_on": "2026-12-12", "my_rating": 5, "notes": "great pasta"})).json()
    second = (
        await other_client.post(path, json={"visited_on": "2026-12-12", "my_rating": 3, "notes": "slow service"})
    ).json()
    assert second["id"] == first["id"]
    assert (first["merged"], second["merged"]) == (False, True)
    assert second["notes"] == "great pasta\nslow service"
    # A later visit without a rating changes no rating.
    await client.post(path, json={"visited_on": "2026-12-20"})

    mine = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert (mine["rating_average"], mine["rating_last"], mine["rating_mine"], mine["liked"]) == (4.0, 4.0, 5, True)
    assert mine["last_visit"] == "2026-12-20"
    theirs = (await other_client.get(f"/api/v1/places/{place['id']}")).json()
    assert (theirs["rating_average"], theirs["rating_mine"], theirs["liked"]) == (4.0, 3, False)

    # Clearing one's own rating leaves the other person's alone.
    cleared = (await client.patch(f"/api/v1/visits/{first['id']}", json={"my_rating": None})).json()
    assert [(r["user_name"], r["stars"], r["mine"]) for r in cleared["ratings"]] == [("Anna", 3, False)]


async def test_unknown_dates_count_but_sort_last(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    path = f"/api/v1/places/{place['id']}/visits"
    await client.post(path, json={"visited_on": "2020-01-01", "my_rating": 2})
    await client.post(path, json={"visited_on": None, "my_rating": 5})
    another = await client.post(path, json={"visited_on": None})
    assert another.json()["merged"] is False
    read = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert [visit["visited_on"] for visit in read["visits"]] == ["2020-01-01", None, None]
    assert (read["rating_mine"], read["rating_average"], read["last_visit"]) == (2, 3.5, "2020-01-01")


async def test_merge_combines_dishes_and_people(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    path = f"/api/v1/places/{place['id']}/visits"
    day = {"visited_on": "2026-05-01"}
    await client.post(path, json={**day, "companions": ["Ben"], "dishes": [{"name": "Crème brûlée"}], "my_rating": 4})
    dishes = [{"name": "creme brulee", "liked": True}, {"name": "Risotto", "liked": False, "remark": "salty"}]
    merged = (await client.post(path, json={**day, "companions": ["ben", "Cleo"], "dishes": dishes})).json()
    assert merged["companions"] == ["Ben", "Cleo"]
    assert merged["dishes"] == [
        {"name": "Crème brûlée", "liked": True, "remark": ""},
        {"name": "Risotto", "liked": False, "remark": "salty"},
    ]
    # Not mentioning a rating keeps it.
    assert merged["my_rating"] == 4
    apart = (await client.post(path, json={**day, "separate": True})).json()
    assert (apart["merged"], apart["dishes"]) == (False, [])


async def test_update_replaces_only_given_fields(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    body = {"visited_on": "2026-05-01", "notes": "fine", "dishes": [{"name": "A"}], "my_rating": 3}
    visit = (await client.post(f"/api/v1/places/{place['id']}/visits", json=body)).json()
    path = f"/api/v1/visits/{visit['id']}"
    changed = (await client.patch(path, json={"dishes": [{"name": "B", "liked": True}]})).json()
    assert ([d["name"] for d in changed["dishes"]], changed["notes"], changed["my_rating"]) == (["B"], "fine", 3)
    assert (await client.patch(path, json={"visited_on": None})).json()["visited_on"] is None
    assert (await client.delete(path)).status_code == 204
    assert (await client.get(f"/api/v1/places/{place['id']}")).json()["visits"] == []


@pytest.mark.parametrize("stars", [0, 6, 4.5])
async def test_rating_range(client: httpx.AsyncClient, add_place: AddPlace, stars: float) -> None:
    place = await add_place()
    response = await client.post(f"/api/v1/places/{place['id']}/visits", json={"my_rating": stars})
    assert response.status_code == 422


async def test_newest_verdict_on_a_dish_counts(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    place = await add_place()
    path = f"/api/v1/places/{place['id']}/visits"
    await client.post(path, json={"visited_on": "2026-01-01", "dishes": [{"name": "Pizza", "liked": True}]})
    await client.post(
        path,
        json={
            "visited_on": "2026-02-01",
            "dishes": [{"name": "pizza", "liked": False}, {"name": "Tiramisu", "liked": True}],
        },
    )
    assert (await client.get(f"/api/v1/places/{place['id']}")).json()["liked_dishes"] == ["Tiramisu"]


async def test_what_a_visit_cost(
    client: httpx.AsyncClient, other_client: httpx.AsyncClient, add_place: AddPlace
) -> None:
    place = await add_place()
    path = f"/api/v1/places/{place['id']}/visits"
    first = (await client.post(path, json={"visited_on": "2026-10-03", "spent": 84.5})).json()
    assert (first["spent"], first["currency"]) == (84.5, "EUR")
    # Whoever says nothing about the bill changes nothing about it.
    merged = (await other_client.post(path, json={"visited_on": "2026-10-03", "my_rating": 4})).json()
    assert (merged["merged"], merged["spent"]) == (True, 84.5)
    merged = (await other_client.post(path, json={"visited_on": "2026-10-03", "spent": 9000, "currency": "JPY"})).json()
    assert (merged["spent"], merged["currency"]) == (9000, "JPY")

    visit = f"/api/v1/visits/{first['id']}"
    assert (await client.patch(visit, json={"notes": "good"})).json()["spent"] == 9000
    assert (await client.patch(visit, json={"spent": None})).json()["spent"] is None
    for wrong in ({"spent": -1}, {"spent": 5, "currency": "euro"}):
        assert (await client.patch(visit, json=wrong)).status_code == 422
