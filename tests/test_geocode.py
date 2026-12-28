import httpx
import pytest

from places.config import get_settings
from places.services.geocode import Geocoder, GeocoderUnavailableError

MATCH = {
    "type": "ADDRESS",
    "name": "Weg 12",
    "street": "Weg",
    "houseNumber": "12",
    "zip": "13353",
    "lat": 52.58,
    "lon": 13.41,
    "tz": "Europe/Berlin",
    "areas": [{"name": "Berlin", "default": True}, {"name": "Nord", "default": False}],
}


async def test_lookup_reads_dedupes_and_caches() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        stop = {"type": "STOP", "name": "Weg", "zip": "13353", "lat": 52.5, "lon": 13.4}
        return httpx.Response(200, json=[MATCH, {**MATCH, "lat": 52.6}, stop])

    geocoder = Geocoder(httpx.MockTransport(answer))
    found = await geocoder.lookup("Weg 12", near=(52.5512, 13.3937))
    assert [(c.name, c.address, c.lat) for c in found] == [
        ("Weg 12", "Weg 12, 13353 Berlin", 52.58),
        ("Weg", "13353", 52.5),
    ]
    await geocoder.lookup(" weg  12", near=(52.5533, 13.3901))
    (request,) = requests
    assert request.url.params["place"] == "52.6,13.4"
    # Whom to contact identifies the operator, so it is only sent once they have set it.
    assert request.headers["user-agent"] == "places"


async def test_the_operators_contact_is_sent_if_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "GEOCODER_CONTACT", "ops@example.com")
    agents: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        agents.append(request.headers["user-agent"])
        return httpx.Response(200, json=[])

    await Geocoder(httpx.MockTransport(answer)).lookup("Weg 12")
    assert agents == ["places (+ops@example.com)"]


@pytest.mark.parametrize("response", [httpx.Response(500), httpx.Response(200, text="<html>")])
async def test_failures_are_not_cached(response: httpx.Response) -> None:
    answers = [response, httpx.Response(200, json=[MATCH])]
    geocoder = Geocoder(httpx.MockTransport(lambda _: answers.pop(0)))
    with pytest.raises(GeocoderUnavailableError):
        await geocoder.lookup("Weg")
    assert len(await geocoder.lookup("Weg")) == 1


def area(name: str, level: int, *, default: bool = False) -> dict[str, object]:
    return {"name": name, "adminLevel": level, "default": default}


async def found(*matches: dict[str, object]) -> list[tuple[str, str, str]]:
    body = [{"lat": 1, "lon": 1, **match} for match in matches]
    geocoder = Geocoder(httpx.MockTransport(lambda _: httpx.Response(200, json=body)))
    return [(c.name, c.kind, c.address) for c in await geocoder.lookup("Neustadt")]


@pytest.mark.parametrize(
    ("match", "kind"),
    [
        ({"type": "ADDRESS", "houseNumber": "1", "street": "Weg"}, "Address"),
        ({"type": "ADDRESS"}, "Street"),
        ({"type": "STOP", "modes": ["BUS", "REGIONAL_RAIL"]}, "Station"),
        ({"type": "STOP", "modes": ["SUBWAY"]}, "Station"),
        ({"type": "STOP", "modes": ["FERRY"]}, "Ferry stop"),
        ({"type": "STOP", "modes": ["BUS", "TRAM"]}, "Stop"),
        ({"type": "STOP"}, "Stop"),
        ({"type": "PLACE", "category": "place_capital_8"}, "City"),
        ({"type": "PLACE", "category": "neighbourhood"}, "District"),
        ({"type": "PLACE", "category": "fast_food_16"}, "Fast food"),
        ({"type": "PLACE", "category": "parking_entrance_multi_storey_14"}, "Parking"),
        ({"type": "PLACE", "category": "None"}, ""),
        ({"type": "PLACE"}, ""),
    ],
)
async def test_a_match_says_what_it_is(match: dict[str, object], kind: str) -> None:
    assert [seen for _, seen, _ in await found({"name": "Weg", **match})] == [kind]


async def test_cities_of_the_same_name_say_where_they_are() -> None:
    city = {"type": "PLACE", "name": "Neustadt", "category": "town", "zip": "12345"}
    here = [area("Land", 2), area("Staat", 4), area("Kreis", 6), area("Amt", 7), area("Neustadt", 8, default=True)]
    there = [area("Land", 2), area("Neustadt", 4, default=True), area("Mitte", 9)]
    district = [area("Land", 2), area("Staat", 4), area("Musterstadt", 6, default=True), area("Mitte", 9)]
    state = [area("Land", 2), area("Nova Urbe", 4), area("Dorf", 8, default=True)]
    assert await found(
        {**city, "areas": here},
        {**city, "areas": there, "category": "place_6"},
        {**city, "areas": district, "category": "suburb"},
        {**city, "areas": state, "category": "state"},
    ) == [
        ("Neustadt", "Town", "Amt, Staat, Land"),
        ("Neustadt", "City", "Land"),
        ("Neustadt", "District", "Musterstadt, Staat, Land"),
        ("Neustadt", "State", "Land"),
    ]
