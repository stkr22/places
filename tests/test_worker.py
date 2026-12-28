"""The worker: matching with cases from the coverage test, and its loop against the real app."""

import asyncio
import json
import uuid
from typing import Any

import httpx
import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from places.auth.store import issue_worker_token
from places.main import app
from places.models import User
from places.schemas.provider import DuePlace
from places.worker import run
from places.worker.matching import Entry, choose
from places.worker.osm import OsmProvider
from places.worker.provider import ProviderUnavailableError
from places.worker.run import run_batch
from tests.conftest import AddPlace


def entry(name: str, distance: float, *others: str) -> Entry:
    return Entry(name, (name, *others), "", distance)


def result(name: str | tuple[str, ...], *entries: Entry) -> str | list[str]:
    chosen, doubtful = choose((name,) if isinstance(name, str) else name, entries)
    return chosen.names[0] if chosen else [e.names[0] for e in doubtful]


@pytest.mark.parametrize(
    ("name", "entries", "expected"),
    [
        ("Blaubar", [entry("Blau-Bar", 4), entry("Amt Nord", 14)], "Blau-Bar"),
        ("Halle Ost", [entry("Fromagerie Halle Ost", 34), entry("Halle Ost", 18)], "Halle Ost"),
        ("Aoyama-dera Temple", [entry("青山寺", 62, "Aoyama-dera")], "青山寺"),
        ("Trattoria Lo Lo", [entry("Trattoria Lò Lò", 23), entry("Trattoria Mira", 40)], "Trattoria Lò Lò"),
        # Two that fit equally well: a person decides.
        ("Kornblume", [entry("Kornblume Café", 19), entry("KORNBLUME Haupthaus", 10)],
         ["KORNBLUME Haupthaus", "Kornblume Café"]),
        # The café next door must not win because of the word "coffee".
        ("Aozora Coffee", [entry("黒猫珈琲", 6, "Kuroneko Coffee"), entry("青空珈琲", 8)], ["黒猫珈琲", "青空珈琲"]),
        ("Aozora Coffee", [entry("Coffee", 3)], ["Coffee"]),
        # With the local name, neighbours in that script are no longer worth a question.
        (("Aozora Coffee", "青空珈琲"), [entry("黒猫歯科", 6), entry("青空珈琲", 8)], "青空珈琲"),
        (("Aozora Coffee", "青空珈琲"), [entry("黒猫歯科", 6)], []),
        # The right name, but too far away.
        ("Grünkern", [entry("Grünkern", 140)], ["Grünkern"]),
        ("Café Amsel", [entry("Musterstraße", 56), entry("Friseur Kamm", 5)], []),
    ],
)  # fmt: skip
def test_only_clear_matches_are_linked(name: str | tuple[str, ...], entries: list[Entry], expected: str | list[str]):
    assert result(name, *entries) == expected


class Overpass:
    """Answers with fixed elements and records the queries."""

    def __init__(self, *elements: dict[str, Any]) -> None:
        self.elements = list(elements)
        self.queries: list[str] = []
        self.failure: httpx.Response | None = None
        self.provider = OsmProvider(httpx.AsyncClient(transport=httpx.MockTransport(self._answer)), "https://osm.test")

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.queries.append(httpx.QueryParams(request.content.decode())["data"])
        return self.failure or httpx.Response(200, text=json.dumps({"elements": self.elements}))


def node(id_: int, lat: float = 52.55, lon: float = 13.39, **tags: str) -> dict[str, Any]:
    tags = {key.replace("__", ":"): value for key, value in tags.items()}
    return {"type": "node", "id": id_, "lat": lat, "lon": lon, "tags": tags}


def due_place(external_id: str = "") -> DuePlace:
    return DuePlace(id=uuid.uuid4(), name="Trattoria", lat=52.55, lon=13.39, external_id=external_id)


async def test_values_from_osm():
    overpass = Overpass(
        node(1, name="Trattoria", amenity="restaurant", cuisine="italian;stone_oven", diet__vegan="yes",
             contact__website="trattoria.example", phone="+49 30 1; +49 30 2", opening_hours="Mo-Fr 12:00-22:00",
             check_date="2026-03-01"),
        node(2, name="Trattoriastraße", highway="residential"),
    )  # fmt: skip
    place = due_place()
    report = (await overpass.provider.check([place]))[place.id]
    assert (report.status, report.external_id) == ("linked", "node/1")
    values = report.values
    assert (values.website, values.phone) == ("https://trattoria.example", "+49 30 1")
    assert values.tags == ["italian", "stone oven", "vegan"]
    assert values.opening_hours and values.opening_hours.week and len(values.opening_hours.week.mon) == 1
    assert report.source_date and report.source_date.date().isoformat() == "2026-03-01"


async def test_a_linked_entry_is_fetched_by_its_id_whatever_its_name():
    overpass = Overpass(node(7, name="Renamed", amenity="cafe", website="javascript:alert(1)"))
    place = due_place("node/7")
    report = (await overpass.provider.check([place]))[place.id]
    assert "node(7);" in overpass.queries[0] and "around" not in overpass.queries[0]
    assert (report.external_id, report.values.website) == ("node/7", "")
    gone = due_place("node/8")
    assert (await overpass.provider.check([gone]))[gone.id].status == "not_found"


async def test_without_a_check_date_the_last_edit_tells_the_age():
    overpass = Overpass({**node(7, name="Trattoria", amenity="cafe"), "timestamp": "2021-05-06T07:08:09Z"})
    place = due_place("node/7")
    report = (await overpass.provider.check([place]))[place.id]
    assert report.source_date and report.source_date.date().isoformat() == "2021-05-06"
    assert "out meta center;" in overpass.queries[0]


async def test_a_disused_entry_means_closed():
    overpass = Overpass(node(1, name="Trattoria", disused__amenity="restaurant"))
    place = due_place()
    assert (await overpass.provider.check([place]))[place.id].values.closed_permanently


@pytest.mark.parametrize(
    ("failure", "wait"),
    [
        (httpx.Response(429, headers={"retry-after": "540"}), 540),
        (httpx.Response(504), 0),
        (httpx.Response(200, text="<html>busy</html>"), 0),
        (httpx.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"}), 0),
    ],
)
async def test_an_overloaded_server_is_no_answer(failure: httpx.Response, wait: float):
    overpass = Overpass()
    overpass.failure = failure
    with pytest.raises(ProviderUnavailableError) as caught:
        await overpass.provider.check([due_place()])
    assert caught.value.retry_after == wait


async def test_the_loop_fills_the_app_and_a_failure_keeps_the_values(
    client: httpx.AsyncClient, session: AsyncSession, user: User, add_place: AddPlace
):
    headers = {"Authorization": f"Bearer {await issue_worker_token(session, user.id, 'worker')}"}
    transport = httpx.ASGITransport(app=app)
    place = await add_place("Trattoria")
    overpass = Overpass(node(1, name="Trattoria", amenity="restaurant", cuisine="italian", opening_hours="24/7"))
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=headers) as api:
        assert await run_batch(api, overpass.provider, 5) is True
        assert await run_batch(api, overpass.provider, 5) is False

        await client.post(f"/api/v1/places/{place['id']}/refresh")
        overpass.failure = httpx.Response(504)
        with pytest.raises(ProviderUnavailableError):
            await run_batch(api, overpass.provider, 5)
    found = (await client.get(f"/api/v1/places/{place['id']}")).json()
    assert (found["provider_tags"], found["open_now"]) == (["italian"], True)


async def test_odd_values_in_osm_are_no_obstacle():
    showings = ",".join(f"{hour}:00-{hour}:30" for hour in range(10, 20))
    overpass = Overpass(
        node(7, name="Kino", amenity="cinema", opening_hours=f"Mo {showings}", check_date="2999-01-01"),
        node(8, name="Kino", amenity="cinema", check_date="0001-01-01"),
    )
    first, second = due_place("node/7"), due_place("node/8")
    reports = await overpass.provider.check([first, second])
    hours = reports[first.id].values.opening_hours
    assert hours and hours.week is None and hours.text.startswith("Mo 10:00")
    # A date in the future would beat everything a person says.
    assert reports[first.id].source_date is None and reports[second.id].source_date is None


async def test_an_unexpected_error_does_not_end_the_worker(monkeypatch: pytest.MonkeyPatch):
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 2:
            raise asyncio.CancelledError

    async def fail(*_: object) -> bool:
        raise ValueError("odd")

    monkeypatch.setattr(run, "run_batch", fail)
    monkeypatch.setattr(run.asyncio, "sleep", sleep)
    async with httpx.AsyncClient() as nowhere:
        with pytest.raises(asyncio.CancelledError):
            await run.run_provider(nowhere, Overpass().provider, batch_size=1, pause=1, poll=1)
    assert waits[1] > waits[0] >= run.FIRST_BACKOFF_SECONDS
