import pytest

from places.schemas.common import OpeningHours
from places.worker.osm_hours import WEEKDAYS, parse_hours


def short(text: str) -> dict[str, str] | None:
    week = parse_hours(text)
    if week is None:
        return None
    OpeningHours.model_validate(week)
    return {day: " ".join(f"{r['open']}-{r['close']}" for r in ranges) for day, ranges in week.items() if ranges}


def test_a_later_rule_replaces_and_a_comma_adds():
    assert short("Mo-Fr 12:00-14:30, Mo-Th 17:30-21:00, Fr 17:30-22:00, Sa 14:00-22:00") == {
        **dict.fromkeys(("mon", "tue", "wed", "thu"), "12:00-14:30 17:30-21:00"),
        "fri": "12:00-14:30 17:30-22:00",
        "sat": "14:00-22:00",
    }
    assert short("Mo-Su 10:00-18:00; Tu off; Sa 09:00-12:00") == {
        **dict.fromkeys(("mon", "wed", "thu", "fri", "sun"), "10:00-18:00"),
        "sat": "09:00-12:00",
    }


def test_days_wrap_around_the_week_and_nights_around_midnight():
    assert short("Su-Tu 17:00-01:00, Fr,Sa 17:00-26:00") == {
        **dict.fromkeys(("sun", "mon", "tue"), "17:00-01:00"),
        **dict.fromkeys(("fri", "sat"), "17:00-02:00"),
    }


def test_no_days_means_every_day_and_holidays_are_left_out():
    assert short("12:00-16:00") == dict.fromkeys(WEEKDAYS, "12:00-16:00")
    assert short("PH,Mo-Su 12:00-22:00; PH off") == dict.fromkeys(WEEKDAYS, "12:00-22:00")
    assert short("24/7") == dict.fromkeys(WEEKDAYS, "00:00-24:00")


@pytest.mark.parametrize(
    "text",
    ["Tu-Sa 18:00+", "Mo-Su 10:00-18:00+", "Apr-Oct Mo-Su 10:00-18:00", "Mo[1] 10:00-12:00", "sunrise-sunset",
     "Mo-Fr 10:00-25:99", "by appointment", "", "off", "12:00-16:00; 18:00-22:00"],
)  # fmt: skip
def test_what_a_week_cannot_express_stays_unknown(text: str):
    assert parse_hours(text) is None
