"""Opening hours."""

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
# Sources often differ by half an hour. Flagging that would flag nearly every place.
TOLERANCE_MINUTES = 60
_DAY_MINUTES = 24 * 60
_WEEK_MINUTES = 7 * _DAY_MINUTES

type Week = Mapping[str, list[dict[str, str]]]


def is_open(hours: dict[str, list[dict[str, str]]] | None, moment: datetime, timezone: str) -> bool | None:
    """Tell whether a place is open, or None if its hours are unknown.

    ``moment`` must carry a time zone. A range whose end is not after its start runs into the next day, so the
    ranges of the day before count as well.
    """
    if not hours or not any(hours.values()):
        return None
    zone = ZoneInfo(timezone)
    # Compared as wall-clock time: opening hours don't shift when the clocks change.
    local = moment.astimezone(zone).replace(tzinfo=None)
    for offset in (0, -1):
        day = local.date() + timedelta(days=offset)
        for entry in hours.get(WEEKDAYS[day.weekday()], []):
            start = _at(day, entry["open"])
            end = _at(day, entry["close"])
            if end <= start:
                end += timedelta(days=1)
            if start <= local < end:
                return True
    return False


def clearly_differ(first: Week, second: Week) -> bool:
    """Tell whether two weeks disagree about a whole day, or for more than an hour at a stretch."""
    if any(bool(first.get(day)) != bool(second.get(day)) for day in WEEKDAYS):
        return True
    differs = _open_minutes(first) ^ _open_minutes(second)
    # Twice around, for a stretch that runs across the end of the week.
    differs |= differs << _WEEK_MINUTES
    # A bit that is still set after this begins a stretch of that many set bits.
    wanted, length = TOLERANCE_MINUTES + 1, 1
    while differs and length < wanted:
        step = min(length, wanted - length)
        differs &= differs >> step
        length += step
    return bool(differs)


def _open_minutes(week: Week) -> int:
    """Return one bit per minute of the week. Searching compares hundreds of weeks, too many to go minute by minute."""
    minutes = 0
    for index, day in enumerate(WEEKDAYS):
        for entry in week.get(day, []):
            start, end = (int(clock[:2]) * 60 + int(clock[3:]) for clock in (entry["open"], entry["close"]))
            if end <= start:
                end += _DAY_MINUTES
            minutes |= ((1 << (end - start)) - 1) << (index * _DAY_MINUTES + start)
    # Sunday night belongs to the beginning of the week.
    return (minutes | minutes >> _WEEK_MINUTES) & ((1 << _WEEK_MINUTES) - 1)


def _at(day: date, clock: str) -> datetime:
    midnight = datetime.combine(day, time())
    hour, minute = clock.split(":")
    return midnight + timedelta(hours=int(hour), minutes=int(minute))
