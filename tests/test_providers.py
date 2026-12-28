"""Matches and values from outside sources: the worker's access, and which value counts."""

from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from places.auth.session import SESSION_COOKIE_NAME
from places.auth.store import issue_api_token, issue_worker_token
from places.main import app
from places.models import ProviderMatch, User
from places.models.base import utcnow
from places.schemas.common import OpeningHours
from places.services import providers
from places.services.hours import WEEKDAYS, clearly_differ
from tests.conftest import AddPlace


def daily(open_: str, close: str, but: tuple[str, ...] = ()) -> dict[str, Any]:
    return {day: [] if day in but else [{"open": open_, "close": close}] for day in WEEKDAYS}


@pytest.fixture
async def worker(client: httpx.AsyncClient, session: AsyncSession, user: User):
    headers = {"Authorization": f"Bearer {await issue_worker_token(session, user.id, 'worker')}"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1", headers=headers
    ) as api:
        yield api


async def report(worker: httpx.AsyncClient, place: dict[str, Any], provider: str = "osm", **data: Any) -> None:
    body = {"status": "linked", "external_id": "node/1", **data}
    response = await worker.put(f"/worker/{provider}/places/{place['id']}", json=body)
    assert response.status_code == 204, response.text


async def due(worker: httpx.AsyncClient) -> list[tuple[str, str]]:
    return [(place["name"], place["external_id"]) for place in (await worker.get("/worker/osm/due")).json()]


async def read(client: httpx.AsyncClient, place: dict[str, Any]) -> dict[str, Any]:
    return (await client.get(f"/api/v1/places/{place['id']}")).json()


async def test_a_worker_token_reaches_nothing_else(
    worker: httpx.AsyncClient, anon_client: httpx.AsyncClient, session: AsyncSession, user: User, add_place: AddPlace
):
    place = await add_place()
    assert (await worker.get("/worker/osm/due")).status_code == 200
    assert (await worker.get("/places")).status_code == 401
    assert (await worker.delete(f"/places/{place['id']}")).status_code == 401
    assert (await worker.get("http://test/auth/me")).status_code == 401
    # And the other way round: neither a person's token nor a cookie works as the worker.
    token = await issue_api_token(session, user.id, "agent")
    as_agent = {"Authorization": f"Bearer {token}"}
    assert (await anon_client.get("/api/v1/worker/osm/due", headers=as_agent)).status_code == 401


async def test_the_settings_page_can_create_a_worker_token(client: httpx.AsyncClient):
    minted = await client.post("/auth/api-token", json={"name": "Worker", "kind": "worker"})
    kinds = [row["kind"] for row in (await client.get("/auth/sessions")).json()]
    assert sorted(kinds) == ["browser", "worker"]
    client.cookies.delete(SESSION_COOKIE_NAME)
    headers = {"Authorization": f"Bearer {minted.json()['token']}"}
    assert (await client.get("/api/v1/worker/osm/due", headers=headers)).json() == []


async def test_places_are_due_when_new_old_or_marked(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, session: AsyncSession, add_place: AddPlace
):
    place = await add_place("Alt")
    assert await due(worker) == [("Alt", "")]
    await report(worker, place)
    assert await due(worker) == []

    await client.post(f"/api/v1/places/{place['id']}/refresh")
    assert await due(worker) == [("Alt", "node/1")]

    await report(worker, place)
    match = (await session.exec(providers.select(ProviderMatch))).one()
    match.checked_at = utcnow() - timedelta(days=31)
    session.add(match)
    await session.commit()
    await add_place("Neu")
    assert await due(worker) == [("Neu", ""), ("Alt", "node/1")]


async def test_provider_values_fill_gaps_and_never_replace_edits(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place(tags=["Date night"], phone="+49 30 1")
    values = {
        "opening_hours": {"text": "Mo-Su 00:00-24:00", "week": daily("00:00", "24:00")},
        "website": "https://osm.example",
        "phone": "+49 30 2",
        "tags": ["Italian", "date night"],
    }
    await report(worker, place, values=values, source_date="2026-03-01T00:00:00Z")
    found = await read(client, place)
    assert (found["website"], found["website_in_use"], found["phone_in_use"]) == ("", "https://osm.example", "+49 30 1")
    assert (found["tags"], found["provider_tags"]) == (["date night"], ["italian"])
    # Whatever can be filtered by must also be on offer.
    assert {tag["name"] for tag in (await client.get("/api/v1/tags")).json()} == {"date night", "italian"}
    assert found["opening_hours"] is None
    assert (found["hours_in_use"]["source"], found["hours_in_use"]["as_of"][:10]) == ("osm", "2026-03-01")
    assert found["open_now"] is True
    for query in ("tags=italian", "text=italian", "open_now=true"):
        assert len((await client.get(f"/api/v1/places?{query}")).json()["results"]) == 1, query

    # Hours typed by hand win, also after the next refresh.
    await client.patch(
        f"/api/v1/places/{place['id']}", json={"opening_hours": {"mon": [{"open": "10:00", "close": "11:00"}]}}
    )
    await report(worker, place, values=values)
    found = await read(client, place)
    assert (found["hours_in_use"]["source"], found["hours_in_use"]["disputed"]) == ("manual", False)
    assert [version["source"] for version in found["hours_in_use"]["others"]] == ["osm"]

    # What the source no longer says disappears.
    await report(worker, place)
    found = await read(client, place)
    assert (found["provider_tags"], found["website_in_use"], found["hours_in_use"]["others"]) == ([], "", [])


async def test_website_hours_beat_osm_and_a_clear_difference_is_flagged(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, session: AsyncSession, add_place: AddPlace
):
    place = await add_place()
    await report(worker, place, values={"opening_hours": {"text": "11:00-20:00", "week": daily("11:00", "20:00")}})
    week = OpeningHours.model_validate(daily("11:00", "20:00", but=("mon",)))
    await providers.store_website_hours(session, providers.uuid.UUID(place["id"]), "https://a.example/hours", week)
    hours = (await read(client, place))["hours_in_use"]
    assert (hours["source"], hours["source_url"], hours["disputed"]) == ("website", "https://a.example/hours", True)
    assert hours["week"]["mon"] == []


async def test_checked_hours_stand_until_a_newer_source_disagrees(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place(opening_hours=daily("11:00", "20:00"), hours_checked_on="2026-03-01")
    path = f"/api/v1/places/{place['id']}"

    async def review(close: str, source_date: str) -> list[str]:
        values = {"opening_hours": {"week": daily("11:00", close)}}
        await report(worker, place, values=values, source_date=f"{source_date}T00:00:00Z")
        found = await read(client, place)
        assert found["hours_in_use"]["source"] == "manual"
        assert found["hours_disputed"] == ("hours" in found["review"])
        return found["review"]

    assert await review("23:00", "2026-02-01") == []
    assert await review("20:00", "2026-04-01") == []
    assert await review("23:00", "2026-04-01") == ["hours"]
    assert len((await client.get("/api/v1/places?needs_review=true")).json()["results"]) == 1

    # Saving something else is no check of the hours, although the form sends them along.
    same = {"notes": "x", "opening_hours": place["opening_hours"]}
    assert (await client.patch(path, json=same)).json()["review"] == ["hours"]
    confirmed = (await client.patch(path, json={"hours_checked_on": "2026-04-02"})).json()
    assert (confirmed["review"], confirmed["opening_hours"]) == ([], place["opening_hours"])
    assert (await client.get("/api/v1/places?needs_review=true")).json()["results"] == []


async def test_new_hours_count_as_checked_today(client: httpx.AsyncClient, add_place: AddPlace):
    today = utcnow().date()
    recent = {(today + timedelta(days=offset)).isoformat() for offset in (-1, 0, 1)}
    place = await add_place(opening_hours=daily("11:00", "20:00"))
    assert place["hours_checked_on"] in recent
    path = f"/api/v1/places/{place['id']}"
    await client.patch(path, json={"hours_checked_on": "2026-03-01"})
    changed = (await client.patch(path, json={"opening_hours": daily("12:00", "20:00")})).json()
    assert changed["hours_checked_on"] in recent
    assert (await client.patch(path, json={"opening_hours": None})).json()["hours_checked_on"] is None


async def test_a_doubt_is_kept_until_it_is_settled(client: httpx.AsyncClient, add_place: AddPlace):
    place = await add_place()
    path = f"/api/v1/places/{place['id']}"
    # An empty text is a doubt as well: on the go, one tap has to do.
    for flag in ("Moved to the harbour?", ""):
        found = (await client.patch(path, json={"flag": flag})).json()
        assert (found["flag"], found["review"]) == (flag, ["flag"])
    assert (await client.patch(path, json={"notes": "x"})).json()["review"] == ["flag"]
    assert (await client.patch(path, json={"flag": None})).json()["review"] == []


async def test_descriptions_and_reviews_come_with_their_author(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place(notes="Mine")
    text = {"text": "A garden from 1906.", "author": "Wikipedia", "url": "https://wiki.example/garden"}
    await report(worker, place, values={"description": text, "reviews_url": "https://reviews.example/1"})
    found = await read(client, place)
    assert (found["notes"], found["description"]) == ("Mine", text)
    assert found["reviews_url"] == "https://reviews.example/1"
    await report(worker, place)
    found = await read(client, place)
    assert (found["description"], found["reviews_url"]) == (None, "")


async def test_text_that_no_week_expresses_is_shown_but_open_now_stays_unknown(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place()
    await report(worker, place, values={"opening_hours": {"text": "Tu-Sa 18:00+"}})
    found = await read(client, place)
    assert (found["hours_in_use"]["text"], found["hours_in_use"]["week"]) == ("Tu-Sa 18:00+", None)
    assert found["open_now"] is None


async def test_an_unclear_match_waits_for_a_decision(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place("Café Amsel")
    near = [{"external_id": f"node/{i}", "name": f"Amsel {i}", "distance_m": i} for i in (1, 2)]
    await report(worker, place, status="unclear", external_id="", candidates=near)
    waiting = (await client.get("/api/v1/matches/unclear")).json()
    assert [(match["name"], len(match["candidates"])) for match in waiting] == [("Café Amsel", 2)]
    assert (await read(client, place))["review"] == ["match"]

    decision = f"/api/v1/places/{place['id']}/matches/osm"
    assert (await client.put(decision, json={"external_id": "node/9"})).status_code == 400
    assert (await client.put(decision, json={"external_id": "node/2"})).status_code == 204
    assert (await read(client, place))["review"] == []
    assert await due(worker) == [("Café Amsel", "node/2")]
    # An answer that the worker had prepared before the decision doesn't undo it.
    await report(worker, place, status="unclear", external_id="", candidates=near)
    assert await due(worker) == [("Café Amsel", "node/2")]


async def test_a_rejected_match_is_not_proposed_again_until_a_refresh(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place()
    near = [{"external_id": "node/1", "name": "Other", "distance_m": 5}]
    await report(worker, place, status="unclear", external_id="", candidates=near)
    await client.put(f"/api/v1/places/{place['id']}/matches/osm", json={"external_id": None})
    assert await due(worker) == []
    await report(worker, place, status="unclear", external_id="", candidates=near)
    assert (await client.get("/api/v1/matches/unclear")).json() == []
    await client.post(f"/api/v1/places/{place['id']}/refresh")
    assert await due(worker) == [("Trattoria", "")]


async def test_a_closed_place_is_flagged_and_stays(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place()
    await report(worker, place, values={"closed_permanently": True})
    assert (await read(client, place))["closed_permanently"] is True
    assert (await client.delete(f"/api/v1/places/{place['id']}")).status_code == 204


@pytest.mark.parametrize(
    ("first", "second", "differ"),
    [
        (daily("17:30", "24:00"), daily("18:00", "24:00"), False),
        (daily("08:00", "03:00"), daily("08:00", "04:00"), False),
        (daily("12:00", "22:00"), daily("12:00", "20:00"), True),
        (daily("11:00", "20:00"), daily("11:00", "20:00", but=("mon",)), True),
        # Sunday night runs into Monday, across the end of the week.
        ({"sun": [{"open": "18:00", "close": "01:00"}]}, {"sun": [{"open": "18:00", "close": "23:30"}]}, True),
    ],
)
def test_only_clear_differences_count(first: dict, second: dict, differ: bool):
    assert clearly_differ(first, second) is differ


async def test_a_person_can_name_the_entry_in_osm(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place(osm_id="https://www.openstreetmap.org/node/42?layers=N#map=19/1/1")
    assert await due(worker) == [(place["name"], "node/42")]
    await report(worker, place, external_id="node/42", values={"tags": ["thai"]})
    path = f"/api/v1/places/{place['id']}"

    # Saving other fields, or the same entry, changes nothing.
    await client.patch(path, json={"notes": "x", "osm_id": "node/42"})
    assert (await read(client, place))["provider_tags"] == ["thai"]
    await client.patch(path, json={"osm_id": "way/7"})
    assert (await read(client, place))["provider_tags"] == []
    assert await due(worker) == [(place["name"], "way/7")]
    await client.patch(path, json={"osm_id": ""})
    assert await due(worker) == []


async def test_links_to_map_apps_open_the_entry(client: httpx.AsyncClient, add_place: AddPlace):
    google, apple = "https://maps.app.goo.gl/abc", "https://maps.apple.com/place?auid=1"
    place = await add_place(google_maps_url=google, apple_maps_url=apple)
    links = (await read(client, place))["links"]
    assert (links["google"], links["apple"]) == (google, apple)
    path = f"/api/v1/places/{place['id']}"
    for wrong in (
        {"google_maps_url": "https://google.com.evil.example/x"},
        {"google_maps_url": apple},
        {"apple_maps_url": google},
        {"osm_id": "https://www.openstreetmap.org/#map=5/1/1"},
    ):
        assert (await client.patch(path, json=wrong)).status_code == 422, wrong


async def test_other_names_help_the_worker_and_the_search(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place("Aozora Coffee")
    await report(worker, place, "apple", values={"names": ["青空珈琲"]})
    (found,) = (await worker.get("/worker/osm/due")).json()
    assert found["other_names"] == ["青空珈琲"]
    assert len((await client.get("/api/v1/places", params={"text": "青空"})).json()["results"]) == 1


async def test_a_late_not_found_does_not_undo_a_persons_link(
    worker: httpx.AsyncClient, client: httpx.AsyncClient, add_place: AddPlace
):
    place = await add_place("Trattoria")
    # Fetched without a link, and searched for by name; meanwhile a person sets one.
    await client.patch(f"/api/v1/places/{place['id']}", json={"osm_id": "node/5"})
    await report(worker, place, status="not_found", external_id="")
    assert await due(worker) == [("Trattoria", "node/5")]
    await report(worker, place, status="not_found", external_id="node/5")
    assert (await read(client, place))["matches"][0]["status"] == "not_found"
