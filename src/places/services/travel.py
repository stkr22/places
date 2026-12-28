"""Travel times from the travel-time MCP server. Without an answer from it they are unknown, never guessed."""

import asyncio
import logging
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from itertools import batched
from typing import Any, Literal

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel

from places import metrics
from places.config import get_settings
from places.schemas.search import TravelInfo
from places.services.geo import distance_m

logger = logging.getLogger(__name__)

Point = tuple[float, float]

_BATCH_SIZE = 500
_KMH_TO_M_PER_MINUTE = 1000 / 60
# Straight-line speeds that hardly anyone beats: even fast trains average less from station to station. They only decide
# which places are worth asking about, and never say how long it takes.
_TOP_SPEED_KMH = {"walk": 8, "bike": 40, "car": 150, "transit": 200}

UNAVAILABLE_NOTE = (
    "Travel times are not available right now, so nothing is known to be within the limit. "
    "These are the matches that could be, closest first: give their distance, never a time."
)
UNKNOWN_NOTE = "Where time_is says unknown, no route could be calculated: give the distance, never a time."


# How the server marks times that it only guessed from the distance.
_GUESSED = "straight_line"


class _Time(BaseModel):
    id: uuid.UUID
    minutes: int
    basis: Literal["fresh", "nearby_search", "straight_line"]
    borderline: bool = False


class _Answer(BaseModel):
    results: list[_Time]
    unknown: list[uuid.UUID] = []
    notes: list[str] = []
    attribution: str = ""


@dataclass
class TravelAnswer:
    """Travel times by place id. Places that are in neither field are out of reach within the limit."""

    times: dict[uuid.UUID, TravelInfo] = field(default_factory=dict)
    # Could be within the limit.
    unknown: set[uuid.UUID] = field(default_factory=set)
    # Nothing could be calculated at all.
    unavailable: bool = False
    notes: list[str] = field(default_factory=list)
    attribution: str | None = None


def possible(origin: Point, mode: str, max_minutes: int, destinations: Mapping[uuid.UUID, Point]) -> set[uuid.UUID]:
    """Return the places that are not too far away at any speed. Another continent needs no routing."""
    reach = max_minutes * _TOP_SPEED_KMH[mode] * _KMH_TO_M_PER_MINUTE
    return {place_id for place_id, point in destinations.items() if distance_m(*origin, *point) <= reach}


def _unavailable(places: Iterable[uuid.UUID]) -> TravelAnswer:
    return TravelAnswer(unknown=set(places), unavailable=True, notes=[UNAVAILABLE_NOTE])


class TravelClient:
    """Asks the travel-time server."""

    async def times(
        self,
        origin: Point,
        mode: str,
        max_minutes: int,
        destinations: Mapping[uuid.UUID, Point],
        departure: datetime | None = None,
    ) -> TravelAnswer:
        """Return the places within the limit, and those where that is unknown."""
        close = possible(origin, mode, max_minutes, destinations)
        destinations = {place_id: point for place_id, point in destinations.items() if place_id in close}
        if not destinations:
            return TravelAnswer()
        settings = get_settings()
        if settings.TRAVEL_TIME_URL:
            try:
                async with asyncio.timeout(settings.TRAVEL_TIME_TIMEOUT_SECONDS):
                    return await self._ask(origin, mode, max_minutes, destinations, departure)
            except Exception as error:
                metrics.DEPENDENCY_FAILURES.labels("travel-time").inc()
                logger.warning("Travel-time server failed: %r", error)
        return _unavailable(destinations)

    async def _ask(
        self,
        origin: Point,
        mode: str,
        max_minutes: int,
        destinations: Mapping[uuid.UUID, Point],
        departure: datetime | None,
    ) -> TravelAnswer:
        combined = TravelAnswer()
        for batch in batched(destinations.items(), _BATCH_SIZE, strict=False):
            arguments: dict[str, Any] = {
                "origin": {"lat": origin[0], "lon": origin[1]},
                "mode": mode,
                "max_minutes": max_minutes,
                "destinations": [{"id": str(i), "lat": lat, "lon": lon} for i, (lat, lon) in batch],
            }
            if departure is not None:
                arguments["departure"] = departure.isoformat()
            answer = _Answer.model_validate(await self._call("travel_times", arguments))
            combined.times |= {
                time.id: TravelInfo(
                    minutes=time.minutes,
                    borderline=time.borderline,
                )
                for time in answer.results
                if time.id in destinations and time.basis != _GUESSED
            }
            guessed = {time.id for time in answer.results if time.basis == _GUESSED}
            combined.unknown |= guessed.union(answer.unknown) & destinations.keys()
            # Those about its guesses don't apply here.
            notes = (note for note in answer.notes if _GUESSED not in note)
            combined.notes = list(dict.fromkeys([*combined.notes, *notes]))
            combined.attribution = answer.attribution or combined.attribution
        if combined.unknown == destinations.keys():
            return _unavailable(destinations)
        if combined.unknown:
            combined.notes.append(UNKNOWN_NOTE)
        return combined

    async def _call(self, tool: str, arguments: dict[str, Any]) -> object:
        settings = get_settings()
        token = settings.TRAVEL_TIME_TOKEN.get_secret_value()
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        async with (
            httpx2.AsyncClient(headers=headers, timeout=settings.TRAVEL_TIME_TIMEOUT_SECONDS) as http,
            Client(streamable_http_client(settings.TRAVEL_TIME_URL, http_client=http)) as client,
        ):
            result = await client.call_tool(tool, arguments)
        if result.is_error:
            raise RuntimeError(f"{tool} failed: {result.content}")
        return result.structured_content


_client: TravelClient | None = None


def get_travel_client() -> TravelClient:
    """Return the process-wide client."""
    global _client  # noqa: PLW0603 - intentional lazy singleton
    if _client is None:
        _client = TravelClient()
    return _client
