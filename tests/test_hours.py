from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from places.services.hours import WEEKDAYS, clearly_differ, is_open

BERLIN = "Europe/Berlin"
BAR = {"fri": [{"open": "20:00", "close": "03:00"}], "sun": [{"open": "10:00", "close": "24:00"}]}


def at(text: str, zone: str = BERLIN) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(zone))


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        ("2026-07-03T19:59", False),  # Friday
        ("2026-07-03T20:00", True),
        ("2026-07-04T01:00", True),  # Saturday, still Friday's range
        ("2026-07-04T03:00", False),
        ("2026-07-05T23:59", True),  # Sunday until midnight
        ("2026-07-06T00:00", False),
    ],
)
def test_ranges_run_past_midnight(moment: str, expected: bool) -> None:
    assert is_open(BAR, at(moment), BERLIN) is expected


def test_uses_the_time_zone_of_the_place() -> None:
    # 19:30 in Berlin is 02:30 the next day in Tokyo.
    assert is_open(BAR, at("2026-07-03T19:30"), "Asia/Tokyo") is True
    assert is_open(BAR, at("2026-07-03T19:30"), BERLIN) is False


@pytest.mark.parametrize("hours", [None, {}, {"mon": []}])
def test_missing_hours_are_unknown_not_closed(hours: dict | None) -> None:
    assert is_open(hours, at("2026-07-03T20:00"), BERLIN) is None


def test_open_around_the_clock() -> None:
    always = {"mon": [{"open": "00:00", "close": "00:00"}]}
    assert is_open(always, at("2026-07-06T15:00"), BERLIN) is True
    assert is_open(always, at("2026-07-07T00:00"), BERLIN) is False


def week(open_: str, close: str) -> dict:
    return {day: [{"open": open_, "close": close}] for day in WEEKDAYS}


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        (week("09:00", "18:00"), week("09:00", "18:00"), False),
        (week("09:00", "18:00"), week("08:00", "19:00"), False),
        (week("09:00", "18:00"), week("09:00", "19:01"), True),
        # An hour before and an hour after midnight are one stretch, also between Sunday and Monday.
        (week("09:00", "23:30"), week("09:00", "00:31"), True),
        (BAR, {**BAR, "sun": [{"open": "10:00", "close": "01:01"}]}, True),
        (BAR, {**BAR, "sun": [{"open": "10:00", "close": "01:00"}]}, False),
        (BAR, {**BAR, "sat": [{"open": "10:00", "close": "10:30"}]}, True),
    ],
)
def test_only_clear_differences_count(first: dict, second: dict, expected: bool) -> None:
    assert clearly_differ(first, second) is expected
    assert clearly_differ(second, first) is expected
