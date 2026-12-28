"""Matches and values from outside sources. They never change a place's own fields."""

import uuid
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import or_
from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from places.db import begin_write
from places.models import MatchStatus, Place, ProviderMatch, ProviderValue
from places.models.base import utcnow
from places.schemas.common import OpeningHours
from places.schemas.provider import DuePlace, ProviderHours, ProviderReport
from places.services.errors import InvalidRequestError
from places.services.places import get_place

REFRESH_AFTER = timedelta(days=30)
# Opening hours that a person or an agent read on the place's own website.
WEBSITE = "website"


async def due_places(session: AsyncSession, provider: str, limit: int) -> list[DuePlace]:
    """Return places that are new, marked for a refresh or not checked for a month, in that order."""
    query = (
        select(Place, ProviderMatch)
        .outerjoin(
            ProviderMatch, (col(ProviderMatch.place_id) == col(Place.id)) & (col(ProviderMatch.provider) == provider)
        )
        .where(
            or_(
                col(ProviderMatch.place_id).is_(None),
                (col(ProviderMatch.status) != MatchStatus.REJECTED)
                & (
                    col(ProviderMatch.checked_at).is_(None)
                    | (col(ProviderMatch.checked_at) <= utcnow() - REFRESH_AFTER)
                ),
            )
        )
        .order_by(col(ProviderMatch.checked_at).nulls_first(), col(Place.created_at))
        .limit(limit)
    )
    due = (await session.exec(query)).all()
    names: dict[uuid.UUID, list[str]] = defaultdict(list)
    stored = select(ProviderValue).where(
        col(ProviderValue.field) == "names", col(ProviderValue.place_id).in_([place.id for place, _ in due])
    )
    for value in (await session.exec(stored)).all():
        names[value.place_id] += value.value
    return [
        DuePlace(
            id=place.id,
            name=place.name,
            other_names=names[place.id],
            lat=place.lat,
            lon=place.lon,
            external_id=match.external_id if match is not None and match.status == MatchStatus.LINKED else "",
        )
        for place, match in due
    ]


async def store_report(session: AsyncSession, provider: str, place_id: uuid.UUID, report: ProviderReport) -> bool:
    """Store the worker's answer. Returns False if a person decided otherwise in the meantime."""
    if report.status == MatchStatus.LINKED and not report.external_id:
        raise InvalidRequestError("A linked entry needs its id")
    await begin_write(session)
    await get_place(session, place_id)
    match = await session.get(ProviderMatch, (place_id, provider), populate_existing=True)
    if match is not None:
        other_entry = report.status != MatchStatus.NOT_FOUND and report.external_id != match.external_id
        if match.status == MatchStatus.REJECTED or (match.status == MatchStatus.LINKED and other_entry):
            # Ends the transaction; nothing was changed.
            await session.commit()
            return False
    now = utcnow()
    match = match or ProviderMatch(place_id=place_id, provider=provider, status=report.status)
    match.status = report.status
    match.external_id = report.external_id if report.status == MatchStatus.LINKED else ""
    unclear = report.status == MatchStatus.UNCLEAR
    match.candidates = [candidate.model_dump() for candidate in report.candidates] if unclear else []
    match.checked_at = now
    session.add(match)
    await _drop_values(session, place_id, provider)
    if report.status == MatchStatus.LINKED:
        # Empty values are not stored: they would hide those of the next source.
        for field, value in report.values.model_dump(mode="json").items():
            if value:
                session.add(
                    ProviderValue(
                        place_id=place_id,
                        provider=provider,
                        field=field,
                        value=value,
                        source_url=report.source_url,
                        fetched_at=now,
                        source_date=report.source_date,
                    )
                )
    await session.commit()
    return True


async def decide(session: AsyncSession, place_id: uuid.UUID, provider: str, external_id: str | None) -> None:
    """Settle an unclear match. The values follow with the worker's next round."""
    await begin_write(session)
    await get_place(session, place_id)
    match = await session.get(ProviderMatch, (place_id, provider), populate_existing=True)
    known = {candidate["external_id"] for candidate in match.candidates} if match else set()
    if match is None or (external_id is not None and external_id not in known):
        raise InvalidRequestError("This entry is no longer proposed for the place")
    match.status = MatchStatus.REJECTED if external_id is None else MatchStatus.LINKED
    match.external_id = external_id or ""
    match.candidates = []
    match.checked_at = None
    session.add(match)
    await session.commit()


async def request_refresh(session: AsyncSession, place_id: uuid.UUID) -> None:
    """Ask all providers about a place again, also those whose entries were rejected."""
    await begin_write(session)
    await get_place(session, place_id)
    for match in (await session.exec(select(ProviderMatch).where(ProviderMatch.place_id == place_id))).all():
        if match.status == MatchStatus.REJECTED:
            await session.delete(match)
        else:
            match.checked_at = None
            session.add(match)
    await session.commit()


async def store_website_hours(session: AsyncSession, place_id: uuid.UUID, url: str, week: OpeningHours) -> None:
    """Keep opening hours that were read on the place's website, with the page as their source."""
    await begin_write(session)
    await get_place(session, place_id)
    await _drop_values(session, place_id, WEBSITE)
    value = ProviderHours(week=week).model_dump(mode="json")
    session.add(
        ProviderValue(
            place_id=place_id,
            provider=WEBSITE,
            field="opening_hours",
            value=value,
            source_url=url,
            fetched_at=utcnow(),
        )
    )
    await session.commit()


async def _drop_values(session: AsyncSession, place_id: uuid.UUID, provider: str) -> None:
    await session.exec(
        delete(ProviderValue).where(col(ProviderValue.place_id) == place_id, col(ProviderValue.provider) == provider)
    )
