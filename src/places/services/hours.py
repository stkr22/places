"""Opening hours."""

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
# Sources often differ by half an hour. Flagging that would flag nearly every place.
TOLERANCE_MINUTES = 60
_DAY_MINUTES = 24 * 60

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
    one, other = _open_minutes(first), _open_minutes(second)
    stretch = 0
    # Twice around, for a stretch that runs across the end of the week.
    for minute in range(2 * len(one)):
        differs = one[minute % len(one)] != other[minute % len(one)]
        stretch = stretch + 1 if differs else 0
        if stretch > TOLERANCE_MINUTES:
            return True
    return False


def _open_minutes(week: Week) -> list[bool]:
    is_open_at = [False] * (7 * _DAY_MINUTES)
    for index, day in enumerate(WEEKDAYS):
        for entry in week.get(day, []):
            start, end = (int(clock[:2]) * 60 + int(clock[3:]) for clock in (entry["open"], entry["close"]))
            if end <= start:
                end += _DAY_MINUTES
            for minute in range(index * _DAY_MINUTES + start, index * _DAY_MINUTES + end):
                is_open_at[minute % len(is_open_at)] = True
    return is_open_at


def _at(day: date, clock: str) -> datetime:
    midnight = datetime.combine(day, time())
    hour, minute = clock.split(":")
    return midnight + timedelta(hours=int(hour), minutes=int(minute))
