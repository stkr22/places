"""Filters and travel times of the search, over the API."""

import asyncio
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest

from places.config import get_settings
from places.services.travel import TravelClient
from tests.conftest import AddPlace, FakeBorders, FakeGeocoder

ORIGIN = {"lat": 52.5522, "lon": 13.3939}


async def names(client: httpx.AsyncClient, **params: Any) -> list[str]:
    response = await client.get("/api/v1/places", params=params)
    assert response.status_code == 200, response.text
    return [place["name"] for place in response.json()["results"]]


@pytest.fixture
async def stored(client: httpx.AsyncClient, add_place: AddPlace) -> dict[str, dict[str, Any]]:
    """A handful of places that differ in what the filters look at."""
    evening = {day: [{"open": "18:00", "close": "02:00"}] for day in ("fri", "sat")}
    places = [
        await add_place(
            "Trattoria", tags=["italian", "summer"], lat=52.56, lon=13.4, opening_hours=evening, price_level=2
        ),
        await add_place("Osteria", tags=["italian"], lat=52.57, lon=13.42),
        await add_place(
            "Kunsthalle", "Museum", tags=["art"], lat=52.555, lon=13.402, notes="Café im Erdgeschoß", price_level=4
        ),
        await add_place("Harz", "Hike", lat=51.8, lon=10.6),
    ]
    by_name = {place["name"]: place for place in places}
    visits = {
        "Trattoria": {
            "visited_on": "2026-06-01",
            "my_rating": 5,
            "dishes": [{"name": "Vitello tonnato", "liked": True}, {"name": "Crème brûlée"}],
        },
        "Osteria": {"visited_on": "2026-03-01", "my_rating": 2},
        "Kunsthalle": {"visited_on": "2026-08-01", "notes": "Great Friedrich exhibition"},
    }
    for name, body in visits.items():
        await client.post(f"/api/v1/places/{by_name[name]['id']}/visits", json=body)
    return by_name


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"text": "vitello"}, {"Trattoria"}),
        ({"text": "CREME BRULEE"}, {"Trattoria"}),
        ({"text": "cafe erdgeschoss"}, {"Kunsthalle"}),
        ({"text": "friedrich kunsthalle"}, {"Kunsthalle"}),
        ({"text": "vitello friedrich"}, set()),
        ({"area": "relation/1"}, {"Trattoria", "Kunsthalle"}),
        ({"price": 2}, {"Trattoria"}),
        ({"price": [2, 4]}, {"Trattoria", "Kunsthalle"}),
        ({"category": "museum"}, {"Kunsthalle"}),
        ({"category": ["Museum", "Hike"]}, {"Kunsthalle", "Harz"}),
        ({"tags": "Italian"}, {"Trattoria", "Osteria"}),
        ({"tags": ["italian", "summer"]}, {"Trattoria"}),
        ({"min_rating": 3}, {"Trattoria"}),
        ({"liked": True}, {"Trattoria"}),
        ({"visited": False}, {"Harz"}),
        ({"last_visit_before": "2026-06-01"}, {"Osteria"}),
        ({"last_visit_after": "2026-06-01"}, {"Kunsthalle"}),
        ({"open_at": "2026-07-04T01:00"}, {"Trattoria"}),
        ({"open_at": "2026-07-04T01:00", "include_unknown_hours": True, "tags": "italian"}, {"Trattoria", "Osteria"}),
        ({"open_at": "2026-07-04T12:00"}, set()),
        ({**ORIGIN, "radius_m": 2000}, {"Trattoria", "Kunsthalle"}),
        ({**ORIGIN, "radius_m": 2000, "liked": True}, {"Trattoria"}),
    ],
)
async def test_filters(client: httpx.AsyncClient, params: dict[str, Any], expected: set[str]) -> None:
    assert set(await names(client, **params)) == expected


@pytest.mark.usefixtures("stored")
async def test_orders(client: httpx.AsyncClient) -> None:
    assert await names(client, sort="name") == ["Harz", "Kunsthalle", "Osteria", "Trattoria"]
    assert (await names(client, sort="rating"))[:2] == ["Trattoria", "Osteria"]
    assert await names(client, **ORIGIN) == ["Kunsthalle", "Trattoria", "Osteria", "Harz"]


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(
    "params",
    [
        {"lat": 53},
        {"radius_m": 100},
        {"mode": "walk", **ORIGIN},
        {"mode": "transit", "max_minutes": 61, **ORIGIN},
        {"mode": "bike", "max_minutes": 121, **ORIGIN},
        {"sort": "collection"},
    ],
)
async def test_impossible_questions_are_refused(client: httpx.AsyncClient, params: dict[str, Any]) -> None:
    assert (await client.get("/api/v1/places", params=params)).status_code == 422


@pytest.mark.usefixtures("stored")
async def test_unknown_names_are_explained(client: httpx.AsyncClient) -> None:
    category = await client.get("/api/v1/places", params={"category": "Pub"})
    assert category.status_code == 400
    assert "Restaurant" in category.json()["detail"]
    tags = (await client.get("/api/v1/places", params={"tags": "italienisch"})).json()
    assert tags["results"] == []
    assert "italian" in tags["notes"][0]


@pytest.mark.usefixtures("stored")
async def test_origin_by_name(client: httpx.AsyncClient, geocoder: FakeGeocoder) -> None:
    params = {"origin": "Marktplatz", "radius_m": 1200}
    answer = (await client.get("/api/v1/places", params=params)).json()
    assert [place["name"] for place in answer["results"]] == ["Kunsthalle", "Trattoria"]
    assert answer["origin"]["name"] == "Marktplatz, 10178 Berlin"
    assert answer["origin"]["alternatives"] == ["Marktplatz, 04109 Leipzig"]
    # The user's own places decide which city is meant.
    assert geocoder.near[0] == pytest.approx((52.5575, 13.411), abs=0.01)
    assert (await client.get("/api/v1/places", params={**params, "origin": "Atlantis"})).status_code == 400
    geocoder.down = True
    assert (await client.get("/api/v1/places", params=params)).status_code == 400


class FakeTravelServer:
    """Answers like travel-time-mcp."""

    def __init__(self) -> None:
        self.minutes: dict[str, int] = {}
        self.basis = "fresh"
        self.borderline: set[str] = set()
        self.unknown: set[str] = set()
        self.calls: list[dict[str, Any]] = []
        self.reply: object = None
        self.delay = 0.0

    async def call(self, _tool: str, arguments: dict[str, Any]) -> object:
        self.calls.append(arguments)
        await asyncio.sleep(self.delay)
        if isinstance(self.reply, Exception):
            raise self.reply
        if self.reply is not None:
            return self.reply
        ids = [destination["id"] for destination in arguments["destinations"]]
        return {
            "mode": arguments["mode"],
            "max_minutes": arguments["max_minutes"],
            "results": [
                {"id": i, "minutes": self.minutes[i], "basis": self.basis, "borderline": i in self.borderline,
                 "distance_m": 1, "name": None, "search_offset_m": None}
                for i in ids if i in self.minutes
            ],
            "not_reachable_count": 0,
            "not_reachable": [i for i in ids if i not in self.minutes and i not in self.unknown],
            "unknown": [i for i in ids if i in self.unknown],
            "notes": [],
            "attribution": "Routing by Transitous",
        }  # fmt: skip


@pytest.fixture
def travel(monkeypatch: pytest.MonkeyPatch) -> FakeTravelServer:
    server = FakeTravelServer()
    monkeypatch.setattr(get_settings(), "TRAVEL_TIME_URL", "http://travel.test/mcp")
    monkeypatch.setattr(TravelClient, "_call", staticmethod(server.call))
    return server


TRANSIT = {**ORIGIN, "mode": "transit", "max_minutes": 30}


async def test_travel_times(
    client: httpx.AsyncClient, stored: dict[str, dict[str, Any]], travel: FakeTravelServer
) -> None:
    ids = {name: place["id"] for name, place in stored.items()}
    travel.minutes = {ids["Trattoria"]: 22, ids["Kunsthalle"]: 9, ids["Osteria"]: 33}
    travel.borderline = {ids["Osteria"]}
    answer = (await client.get("/api/v1/places", params={**TRANSIT, "include_outside": True})).json()
    assert [(p["name"], p["travel"]["minutes"], p["travel"]["borderline"]) for p in answer["results"]] == [
        ("Kunsthalle", 9, False),
        ("Trattoria", 22, False),
        ("Osteria", 33, True),
    ]
    assert [(p["name"], p["travel"], p["within_minutes"]) for p in answer["outside"]] == [("Harz", None, False)]
    assert not answer["travel_unavailable"]
    # Nobody gets to the Harz that fast, so nobody needs to calculate it.
    assert ids["Harz"] not in [destination["id"] for destination in travel.calls[0]["destinations"]]
    assert answer["attribution"] == "Routing by Transitous"
    assert (await client.get("/api/v1/places", params=TRANSIT)).json()["outside"] == []


async def test_other_filters_come_first(
    client: httpx.AsyncClient, stored: dict[str, dict[str, Any]], travel: FakeTravelServer
) -> None:
    await names(client, **TRANSIT, liked=True, tags="italian", open_at="2026-07-04T01:00")
    (call,) = travel.calls
    # The Osteria only counts as one more that fits, as its hours are unknown.
    assert [destination["id"] for destination in call["destinations"]] == [stored["Trattoria"]["id"]]
    assert call["departure"] == "2026-07-04T01:00:00+02:00"


async def test_only_places_that_could_be_in_reach_are_sent(
    client: httpx.AsyncClient, stored: dict[str, dict[str, Any]], add_place: AddPlace, travel: FakeTravelServer
) -> None:
    await add_place("Kyoto", lat=35.01, lon=135.77)
    by_id = {place["id"]: name for name, place in stored.items()}
    # The Kunsthalle is 600 m away, the Trattoria 1 km and the Osteria 2.7 km.
    for mode, minutes, expected in (
        ("walk", 5, {"Kunsthalle"}),
        ("walk", 10, {"Kunsthalle", "Trattoria"}),
        ("bike", 5, {"Kunsthalle", "Trattoria", "Osteria"}),
        ("transit", 60, {"Kunsthalle", "Trattoria", "Osteria"}),
    ):
        travel.calls.clear()
        await names(client, **ORIGIN, mode=mode, max_minutes=minutes)
        (call,) = travel.calls
        assert {by_id[destination["id"]] for destination in call["destinations"]} == expected, mode
    travel.calls.clear()
    assert await names(client, lat=0, lon=0, mode="car", max_minutes=120) == []
    assert travel.calls == []


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize("mode", ["walk", "bike", "car", "transit"])
async def test_the_top_speed_can_be_set(
    client: httpx.AsyncClient, travel: FakeTravelServer, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setattr(get_settings(), f"TOP_SPEED_{mode.upper()}_KMH", 1)
    # 500 metres in 30 minutes: not even the Kunsthalle.
    await names(client, **ORIGIN, mode=mode, max_minutes=30)
    assert travel.calls == []


async def test_radius_or_minutes(
    client: httpx.AsyncClient, stored: dict[str, dict[str, Any]], travel: FakeTravelServer
) -> None:
    travel.minutes = {stored["Osteria"]["id"]: 12}
    answer = (await client.get("/api/v1/places", params={**TRANSIT, "radius_m": 1200})).json()
    found = {p["name"]: (p["within_radius"], p["within_minutes"]) for p in answer["results"]}
    assert found == {"Osteria": (False, True), "Trattoria": (True, False), "Kunsthalle": (True, False)}
    assert answer["results"][0]["name"] == "Osteria"


async def test_a_place_without_a_route_stays_and_says_so(
    client: httpx.AsyncClient, stored: dict[str, dict[str, Any]], travel: FakeTravelServer
) -> None:
    travel.minutes = {stored["Osteria"]["id"]: 20}
    travel.unknown = {stored["Trattoria"]["id"]}
    answer = (await client.get("/api/v1/places", params=TRANSIT)).json()
    seen = [(p["name"], p["travel"] and p["travel"]["minutes"], p["time_unknown"]) for p in answer["results"]]
    assert seen == [("Osteria", 20, False), ("Trattoria", None, True)]
    assert not answer["travel_unavailable"]


UNAVAILABLE = [("Kunsthalle", None, None, True), ("Trattoria", None, None, True), ("Osteria", None, None, True)]


def times(answer: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [(p["name"], p["travel"], p["within_minutes"], p["time_unknown"]) for p in answer["results"]]


async def test_guesses_of_the_travel_server_are_not_passed_on(
    client: httpx.AsyncClient, stored: dict[str, dict[str, Any]], travel: FakeTravelServer
) -> None:
    travel.basis = "straight_line"
    travel.minutes = {place["id"]: 7 for place in stored.values()}
    answer = (await client.get("/api/v1/places", params=TRANSIT)).json()
    assert times(answer) == UNAVAILABLE
    assert answer["travel_unavailable"]


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize(
    "reply", [OSError("down"), "nonsense", {"results": [{"id": "x"}]}, [], ExceptionGroup("g", [OSError()])]
)
async def test_broken_travel_server_gives_no_times(
    client: httpx.AsyncClient, travel: FakeTravelServer, reply: object
) -> None:
    travel.reply = reply
    answer = (await client.get("/api/v1/places", params=TRANSIT)).json()
    assert times(answer) == UNAVAILABLE
    assert answer["travel_unavailable"]
    assert "not available" in answer["notes"][0]


@pytest.mark.usefixtures("stored")
async def test_without_a_travel_server_there_are_no_times(client: httpx.AsyncClient) -> None:
    answer = (await client.get("/api/v1/places", params=TRANSIT)).json()
    assert (times(answer), answer["travel_unavailable"]) == (UNAVAILABLE, True)


@pytest.mark.usefixtures("stored")
async def test_slow_travel_server(
    client: httpx.AsyncClient, travel: FakeTravelServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    travel.delay = 5
    monkeypatch.setattr(get_settings(), "TRAVEL_TIME_TIMEOUT_SECONDS", 0.05)
    assert times((await client.get("/api/v1/places", params=TRANSIT)).json()) == UNAVAILABLE
    travel.calls.clear()
    instant = (await client.get("/api/v1/places", params={**TRANSIT, "routed": False})).json()
    # The times are still on their way, which is something else than unknown.
    assert times(instant) == [(name, None, None, False) for name, *_ in UNAVAILABLE]
    assert (instant["travel_unavailable"], instant["notes"], travel.calls) == (False, [], [])


async def test_unknown_hours_only_count_within_reach(
    client: httpx.AsyncClient, stored: dict[str, dict[str, Any]], travel: FakeTravelServer
) -> None:
    params = {**TRANSIT, "open_at": "2026-07-04T01:00", "tags": "italian"}
    assert (await client.get("/api/v1/places", params=params)).json()["unknown_hours"] == 0
    travel.minutes = {stored["Osteria"]["id"]: 12}
    answer = (await client.get("/api/v1/places", params=params)).json()
    assert (answer["results"], answer["unknown_hours"]) == ([], 1)


async def test_places_closed_for_good_only_show_on_request(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    gone = await add_place("Alte Post")
    path = f"/api/v1/places/{gone['id']}"
    read = (await client.patch(path, json={"closed": "for_good", "reopens_on": "2027-01-01"})).json()
    assert (read["closed"], read["reopens_on"], read["open_now"], read["review"]) == ("for_good", None, False, [])
    assert "Alte Post" not in await names(client)
    assert "Alte Post" in await names(client, include_closed=True)
    # Whoever names it wants to find it, and a doubt about it must not get lost.
    assert await names(client, text="alte post") == ["Alte Post"]
    await client.patch(path, json={"flag": ""})
    assert await names(client, needs_review=True) == ["Alte Post"]
    assert (await client.patch(path, json={"closed": "maybe"})).status_code == 422


async def test_places_closed_for_now_come_back_with_a_question(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    always = {day: [{"open": "00:00", "close": "00:00"}] for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    place = await add_place("Umbau", opening_hours=always)
    path = f"/api/v1/places/{place['id']}"
    today = datetime.now(ZoneInfo(place["timezone"])).date()
    ahead = today + timedelta(days=30)

    async def close(day: date | None) -> tuple[object, ...]:
        read = (await client.patch(path, json={"closed": "for_now", "reopens_on": day and day.isoformat()})).json()
        return read["closed"], read["open_now"], read["review"]

    assert await close(None) == ("for_now", False, [])
    assert await close(ahead) == ("for_now", False, [])
    assert "Umbau" in await names(client)
    assert await names(client, open_at=f"{ahead - timedelta(days=1)}T12:00") == []
    assert "Umbau" in await names(client, open_at=f"{ahead}T12:00")
    assert await close(today) == (None, True, ["reopening"])
    settled = (await client.patch(path, json={"closed": None})).json()
    assert (settled["reopens_on"], settled["review"]) == (None, [])


async def test_unknown_dates_are_not_recent(client: httpx.AsyncClient, add_place: AddPlace) -> None:
    for name, body in (("Dated", {"visited_on": "2020-01-01"}), ("Undated", {"visited_on": None})):
        place = await add_place(name)
        await client.post(f"/api/v1/places/{place['id']}/visits", json=body)
    await add_place("New")
    assert await names(client) == ["New", "Dated", "Undated"]


@pytest.mark.usefixtures("stored")
async def test_an_area_by_name_says_which_one_was_meant(client: httpx.AsyncClient, borders: FakeBorders) -> None:
    answer = (await client.get("/api/v1/places", params={"area": "musterstadt"})).json()
    assert len(answer["results"]) == 2
    assert answer["notes"] == ["Places within the borders of Musterstadt, Deutschland."]
    unknown = await client.get("/api/v1/places", params={"area": "Nirgendwo"})
    assert unknown.status_code >= 400
    assert "Nirgendwo" in unknown.text
    # The borders are stored, so only a new name needs the server.
    borders.down = True
    assert await names(client, area="Musterstadt") == await names(client, area="relation/1") != []
    unavailable = await client.get("/api/v1/places", params={"area": "Neustadt"})
    assert unavailable.status_code >= 400
    assert "radius_m" in unavailable.text


@pytest.mark.usefixtures("stored")
async def test_an_area_is_looked_up_and_stored_once_it_is_used(client: httpx.AsyncClient, borders: FakeBorders) -> None:
    found = await client.get("/api/v1/lookup/areas", params={"text": "Musterstadt"})
    names_of_it = {"name": "Musterstadt", "full_name": "Musterstadt, Deutschland"}
    assert found.json() == [{"id": "relation/1", "kind": "City", **names_of_it}]
    assert (await client.get("/api/v1/lookup/areas", params={"text": "Nirgendwo"})).json() == []
    assert (await client.get("/api/v1/areas")).json() == []
    assert len(await names(client, area="relation/1")) == 2
    (listed,) = (await client.get("/api/v1/areas")).json()
    assert (listed["id"], listed["kind"], listed["aliases"]) == ("relation/1", "City", ["musterstadt"])
    borders.down = True
    assert (await client.get("/api/v1/lookup/areas", params={"text": "Musterstadt"})).status_code == 503


@pytest.mark.usefixtures("stored")
async def test_an_area_combines_with_a_text_and_a_distance(client: httpx.AsyncClient) -> None:
    assert await names(client, area="relation/1", text="trattoria") == ["Trattoria"]
    near = {"lat": 52.55, "lon": 13.39, "radius_m": 20_000_000}
    assert set(await names(client, area="relation/1", **near)) == {"Trattoria", "Kunsthalle"}
    assert await names(client, area="relation/1", lat=0, lon=0, radius_m=1) == []


async def test_borders_are_reloaded_on_request(client: httpx.AsyncClient, borders: FakeBorders) -> None:
    assert (await client.post("/api/v1/areas/reload")).json() == []
    assert borders.asked == []
    await names(client, area="Musterstadt")
    (before,) = (await client.get("/api/v1/areas")).json()
    assert before["full_name"] == "Musterstadt, Deutschland"
    (after,) = (await client.post("/api/v1/areas/reload")).json()
    assert after["fetched_at"] > before["fetched_at"]
    borders.down = True
    assert (await client.post("/api/v1/areas/reload")).status_code == 503
    assert (await client.get("/api/v1/areas")).json() == [after]


@pytest.mark.usefixtures("stored")
async def test_unknown_hours_are_counted(client: httpx.AsyncClient) -> None:
    async def count(**params: Any) -> int:
        params = {"open_at": "2026-07-04T01:00", "tags": "italian", **params}
        return (await client.get("/api/v1/places", params=params)).json()["unknown_hours"]

    assert await count() == 1
    assert await count(include_unknown_hours=True) == 0
    # The Osteria is out of reach.
    assert await count(**ORIGIN, radius_m=2000) == 0
    assert await count(**ORIGIN, mode="walk", max_minutes=10) == 0
    assert await count(**ORIGIN, radius_m=10_000_000) == 1


@pytest.mark.usefixtures("stored")
@pytest.mark.parametrize("moment", ["0001-01-01T00:00:00", "9999-12-31T23:59:59-12:00"])
async def test_impossible_times_are_refused(client: httpx.AsyncClient, moment: str) -> None:
    assert (await client.get("/api/v1/places", params={"open_at": moment})).status_code == 422
