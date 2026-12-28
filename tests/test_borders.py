"""Borders of cities: reading them and telling what lies inside."""

import json
from typing import Any

import httpx
import pytest

from places.services.borders import Area, BorderLookup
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
        self.lookup = BorderLookup(httpx.MockTransport(self._respond))

    def _respond(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer


def test_holes_and_islands() -> None:
    hole, island = square(4, 4, 2), square(20, 20, 1)
    area = Area("relation/1", "A", "A", [[(x, y) for x, y in ring] for ring in (square(0, 0, 10), hole, island)])
    inside = [(1, 1), (5, 3), (5, 7), (9.99, 9.99), (20.5, 20.5)]
    outside = [(5, 5), (-1, 5), (11, 5), (5, -1), (5, 11), (15, 15), (20.5, 22)]
    assert [point for point in inside + outside if area.contains(point[1], point[0])] == inside


async def test_the_area_around_the_chosen_point_wins_and_is_asked_for_once() -> None:
    server = Server(result(1, ELSEWHERE), result(2, HERE, "leisure"), result(3, HERE))
    area = await server.lookup.around("Neustadt", 52.5, 13.5)
    assert area is not None
    assert area.id == "relation/3"
    assert await server.lookup.around("neustadt", 52.5, 13.5) is area
    assert await server.lookup.find("relation/3") is area
    (request,) = server.requests
    assert request.url.path == "/search"
    assert request.headers["user-agent"] == "places"


async def test_a_street_has_no_borders_and_that_is_remembered() -> None:
    server = Server(result(1, {"type": "Point", "coordinates": [13.5, 52.5]}))
    for _ in range(2):
        assert await server.lookup.around("Weg 12", 52.5, 13.5) is None
    assert len(server.requests) == 1


async def test_find_by_id_and_by_name() -> None:
    server = Server(result(3, HERE))
    assert (await server.lookup.find("relation/3")) is not None
    assert (await server.lookup.find("Neustadt")) is not None
    by_id, by_name = server.requests
    assert (by_id.url.path, by_id.url.params["osm_ids"]) == ("/lookup", "R3")
    assert (by_name.url.path, by_name.url.params["q"]) == ("/search", "Neustadt")


@pytest.mark.parametrize("broken", [httpx.Response(429), httpx.Response(200, text="<html>")])
async def test_failures_are_not_remembered(broken: httpx.Response) -> None:
    server = Server(result(3, HERE))
    working, server.answer = server.answer, broken
    with pytest.raises(GeocoderUnavailableError):
        await server.lookup.around("Neustadt", 52.5, 13.5)
    server.answer = working
    assert await server.lookup.around("Neustadt", 52.5, 13.5) is not None
