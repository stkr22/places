"""Travel times from the travel-time MCP server, or estimates if it doesn't answer."""

import asyncio
import logging
import uuid
from collections.abc import Mapping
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
# The same assumptions as the travel-time server makes for its own estimates.
_WALK_DETOUR = 1.3
_WALK_M_PER_MINUTE = 80
_SPEED_KMH = {"transit": 12, "bike": 12, "car": 25}

ROUGH_NOTE = "Travel times are rough guesses from the distance, because routing is not available right now."
CAR_NOTE = "Car times ignore traffic and parking: treat them as a minimum."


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
    """Travel times by place id. Places that are missing are out of reach within the limit."""

    times: dict[uuid.UUID, TravelInfo] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    attribution: str | None = None


def estimate(origin: Point, mode: str, max_minutes: int, destinations: Mapping[uuid.UUID, Point]) -> TravelAnswer:
    """Guess the times from the straight-line distance."""
    answer = TravelAnswer(notes=[CAR_NOTE] if mode == "car" else [])
    for place_id, point in destinations.items():
        distance = distance_m(*origin, *point)
        walk = distance * _WALK_DETOUR / _WALK_M_PER_MINUTE
        minutes = walk if mode == "walk" else distance / (_SPEED_KMH[mode] * _KMH_TO_M_PER_MINUTE)
        if mode == "transit":
            minutes = min(minutes, walk)
        if round(minutes) <= max_minutes:
            answer.times[place_id] = TravelInfo(
                minutes=round(minutes), basis="straight_line", rough=True, borderline=False
            )
    return answer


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
        """Return the places within the limit; estimates them if the server fails or is not configured."""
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
        answer = estimate(origin, mode, max_minutes, destinations)
        answer.notes.insert(0, ROUGH_NOTE)
        return answer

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
                    basis=time.basis,
                    rough=time.basis == "straight_line",
                    borderline=time.borderline,
                )
                for time in answer.results
                if time.id in destinations
            }
            unknown = {place_id: destinations[place_id] for place_id in answer.unknown if place_id in destinations}
            combined.times |= estimate(origin, mode, max_minutes, unknown).times
            combined.notes = list(dict.fromkeys([*combined.notes, *answer.notes]))
            combined.attribution = answer.attribution or combined.attribution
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
