"""Borders of cities: reading them and telling what lies inside."""

import json
from typing import Any

import httpx
import pytest
from sqlmodel.ext.asyncio.session import AsyncSession

from places.services import borders
from places.services.borders import BorderClient, Shape
from places.services.geocode import GeocoderUnavailableError


def square(west: float, south: float, size: float) -> list[list[float]]:
    east, north = west + size, south + size
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


def result(osm_id: int, geometry: dict[str, Any], category: str = "boundary") -> dict[str, Any]:
    names = {"name": "Neustadt", "display_name": f"Neustadt {osm_id}, Deutschland"}
    return {"osm_type": "relation", "osm_id": osm_id, "category": category, "geojson": geometry, **names}


HERE = {"type": "Polygon", "coordinates": [square(13, 52, 1)]}
ELSEWHERE = {"type": "MultiPolygon", "coordinates": [[square(8, 50, 1)]]}


class Server:
    """Answers like Nominatim and records the requests."""

    def __init__(self, *results: dict[str, Any]) -> None:
        self.answer = httpx.Response(200, content=json.dumps(results))
        self.requests: list[httpx.Request] = []
        self.client = BorderClient(httpx.MockTransport(self._respond))

    def _respond(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer


def test_holes_and_islands() -> None:
    hole, island = square(4, 4, 2), square(20, 20, 1)
    shape = Shape([[(x, y) for x, y in ring] for ring in (square(0, 0, 10), hole, island)])
    inside = [(1, 1), (5, 3), (5, 7), (9.99, 9.99), (20.5, 20.5)]
    outside = [(5, 5), (-1, 5), (11, 5), (5, -1), (5, 11), (15, 15), (20.5, 22)]
    assert [point for point in inside + outside if shape.contains(point[1], point[0])] == inside


async def test_only_areas_with_borders_count() -> None:
    point = {"type": "Point", "coordinates": [13.5, 52.5]}
    server = Server(result(1, ELSEWHERE), result(2, HERE, "leisure"), result(3, HERE), result(4, point))
    found = await server.client.search("Neustadt", near=(52.5, 13.5))
    assert [area.id for area in found] == ["relation/1", "relation/3"]
    (request,) = server.requests
    assert (request.url.path, request.url.params["q"]) == ("/search", "Neustadt")
    assert request.headers["user-agent"] == "places"


async def test_the_area_around_the_chosen_point_is_stored(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = Server(result(1, ELSEWHERE), result(3, HERE))
    monkeypatch.setattr(borders, "_client", server.client)
    area = await borders.area_around(session, "Neustadt", 52.5, 13.5)
    assert area is not None
    assert area.id == "relation/3"
    assert await borders.area_around(session, "NEUSTADT", 52.4, 13.4) is not None
    assert await borders.find_area(session, "relation/3") is not None
    assert len(server.requests) == 1
    # Another town of the same name; from then on the name alone is ambiguous and asks for the best known.
    other = await borders.area_around(session, "Neustadt", 50.5, 8.5)
    assert other is not None
    assert other.id == "relation/1"
    assert [area.aliases for area in await borders.list_areas(session)] == [["neustadt"], ["neustadt"]]
    await borders.find_area(session, "Neustadt")
    assert len(server.requests) == 3


async def test_many_ids_are_asked_for_in_few_requests() -> None:
    server = Server(result(3, HERE))
    await server.client.by_ids([f"relation/{number}" for number in range(60)])
    assert [request.url.path for request in server.requests] == ["/lookup", "/lookup"]
    assert server.requests[1].url.params["osm_ids"].startswith("R50,R51")


@pytest.mark.parametrize("broken", [httpx.Response(429), httpx.Response(200, text="<html>")])
async def test_failures_are_not_remembered(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch, broken: httpx.Response
) -> None:
    server = Server(result(3, HERE))
    monkeypatch.setattr(borders, "_client", server.client)
    working, server.answer = server.answer, broken
    with pytest.raises(GeocoderUnavailableError):
        await borders.area_around(session, "Neustadt", 52.5, 13.5)
    server.answer = working
    assert await borders.area_around(session, "Neustadt", 52.5, 13.5) is not None
