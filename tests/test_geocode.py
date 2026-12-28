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
