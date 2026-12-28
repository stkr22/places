"""Conversion of OpenStreetMap opening hours to ranges per weekday.

Only rules that a plain week can express are converted. Anything else (seasons, open ends, weeks of the month)
returns None, and the app shows the original text: no answer is better than a wrong "open now".
"""

import re

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DAYS = {name: index for index, name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"))}
_DAY = "(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH)"
_TIME = r"\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}"
_RULE = re.compile(
    rf"(?P<days>{_DAY}(?:\s*-\s*{_DAY})?(?:\s*,\s*{_DAY}(?:\s*-\s*{_DAY})?)*)?\s*:?\s*"
    rf"(?P<times>{_TIME}(?:\s*,\s*{_TIME})*|off|closed)"
)
# A comma followed by a day adds hours to those before; a semicolon replaces them.
_ADDITION = re.compile(rf"(?<=\d)\s*,\s*(?={_DAY})")
_DAY_MINUTES = 24 * 60

type Week = dict[str, list[dict[str, str]]]


def parse_hours(text: str) -> Week | None:
    """Return the ranges per weekday, or None if a plain week can't express them."""
    if text.strip() == "24/7":
        return {day: [{"open": "00:00", "close": "24:00"}] for day in WEEKDAYS}
    week: Week = {day: [] for day in WEEKDAYS}
    seen: list[list[int]] = []
    for rule in filter(None, (part.strip() for part in text.split(";"))):
        for position, part in enumerate(_ADDITION.split(rule)):
            match = _RULE.fullmatch(part)
            days = _days(match["days"]) if match else None
            ranges = _ranges(match["times"]) if match else None
            if days is None or ranges is None:
                return None
            if not position and ranges:
                # "12:00-16:00; 18:00-22:00" strictly means evenings only, but surely isn't meant that way.
                if days in seen:
                    return None
                seen.append(days)
            for day in days:
                week[WEEKDAYS[day]] = [*(week[WEEKDAYS[day]] if position else []), *ranges]
    return week if any(week.values()) else None


def _days(text: str | None) -> list[int] | None:
    if text is None:
        return list(range(7))
    days: list[int] = []
    for part in text.split(","):
        first, _, last = (name.strip() for name in part.partition("-"))
        # Holidays don't fit into a week. They are left out, which the original text still tells.
        if first in {"PH", "SH"} and not last:
            continue
        if first not in _DAYS or (last and last not in _DAYS):
            return None
        start = _DAYS[first]
        length = (_DAYS[last] - start) % 7 if last else 0
        days += [(start + offset) % 7 for offset in range(length + 1)]
    return days


def _ranges(text: str) -> list[dict[str, str]] | None:
    if text in {"off", "closed"}:
        return []
    ranges = []
    for part in text.split(","):
        start, end = (_minutes(clock) for clock in part.split("-"))
        if start is None or end is None or start >= _DAY_MINUTES:
            return None
        # OSM may write 26:00 for two in the morning.
        ranges.append({"open": _clock(start), "close": _clock(end if end <= _DAY_MINUTES else end - _DAY_MINUTES)})
    return ranges


def _minutes(clock: str) -> int | None:
    hour, minute = (int(part) for part in clock.strip().split(":"))
    total = hour * 60 + minute
    return total if minute < 60 and total <= 2 * _DAY_MINUTES else None  # noqa: PLR2004


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"
