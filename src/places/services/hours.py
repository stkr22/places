"""Opening hours."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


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


def _at(day: date, clock: str) -> datetime:
    midnight = datetime.combine(day, time())
    hour, minute = clock.split(":")
    return midnight + timedelta(hours=int(hour), minutes=int(minute))
