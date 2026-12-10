import os
import re
import time
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from haiway import ValidationError, ctx

from paive import Formats as ExportedFormats
from paive.components import Datum, Series, ui
from paive.formatting import Formats, day, decimal, duration, moment, number, percent, time_of
from paive.markup import render


@pytest.fixture
def warsaw() -> Iterator[None]:
    previous = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Warsaw"
    time.tzset()
    yield
    if previous is None:
        del os.environ["TZ"]
    else:
        os.environ["TZ"] = previous
    time.tzset()


def test_a_datetime_without_a_time_zone_is_utc(warsaw: None) -> None:
    at = datetime(2026, 1, 31, 8, 5)
    assert moment(at) == "2026-01-31 08:05 UTC"
    expected = '<time datetime="2026-01-31T08:05:00+00:00">2026-01-31 08:05 UTC</time>'
    assert render(time_of(at)) == expected


def test_time_of_carries_the_utc_moment_of_an_aware_datetime() -> None:
    at = datetime(2026, 1, 31, 8, 5, tzinfo=timezone(timedelta(hours=2)))
    expected = '<time datetime="2026-01-31T06:05:00+00:00">2026-01-31 06:05 UTC</time>'
    assert render(time_of(at)) == expected


def test_number_separates_thousands_with_spaces() -> None:
    assert number(0) == "0"
    assert number(999) == "999"
    assert number(1234567) == "1 234 567"
    assert number(-1234) == "-1 234"


def test_decimal_separates_thousands_and_drops_trailing_zeros() -> None:
    assert decimal(1234567) == "1 234 567"
    assert decimal(1234.5) == "1 234.5"
    assert decimal(0.25) == "0.25"
    assert decimal(2.0) == "2"
    assert decimal(-1234.1234567) == "-1 234.123"


def test_decimal_has_no_negative_zero_and_rounds_to_the_places() -> None:
    assert decimal(-0.0) == "0"
    assert decimal(-0.0001) == "0"
    assert decimal(0.12345, places=2) == "0.12"
    assert decimal(1234.5, places=0) == "1 234"
    assert decimal(100, places=0) == "100"
    assert decimal(1e20) == "100 000 000 000 000 000 000"


def test_decimal_refuses_negative_places() -> None:
    with pytest.raises(ValueError, match="places"):
        decimal(1, places=-1)


def test_moment_is_in_utc_to_the_minute() -> None:
    assert moment(datetime(2026, 1, 31, 8, 5, 59, tzinfo=UTC)) == "2026-01-31 08:05 UTC"
    local = datetime(2026, 1, 31, 8, 5, tzinfo=timezone(timedelta(hours=2)))
    assert moment(local) == "2026-01-31 06:05 UTC"


def test_moment_writes_the_seconds_when_asked() -> None:
    at = datetime(2026, 1, 31, 20, 5, 7, tzinfo=UTC)
    assert moment(at, seconds=True) == "2026-01-31 20:05:07 UTC"
    assert moment(at, seconds=True, formats=Formats(clock="12h")) == "2026-01-31 8:05:07 PM UTC"
    assert moment(at) == "2026-01-31 20:05 UTC"


def test_time_of_is_a_machine_readable_time_element() -> None:
    at = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    assert render(time_of(at)) == f'<time datetime="{at.isoformat()}">2026-01-31 08:05 UTC</time>'


def test_percent_rounds_halves_away_from_zero() -> None:
    assert percent(0.125) == "13%"
    assert percent(-0.125) == "-13%"
    assert percent(0) == "0%"
    assert percent(0.004) == "0%"
    assert percent(0.005) == "1%"
    assert percent(1) == "100%"
    assert percent(1.5) == "150%"


def test_percent_rounds_the_decimal_the_fraction_is_written_as() -> None:
    # 0.285 * 100 is 28.499999999999996 as floats
    assert percent(0.285) == "29%"
    assert percent(0.145) == "15%"
    assert percent(1e300).endswith("%")


def test_percent_takes_places_and_writes_them_by_the_formats() -> None:
    assert percent(0.1225, places=1) == "12.3%"
    assert percent(0.12, places=1) == "12%"
    assert percent(0.125, places=2) == "12.5%"
    assert percent(0.0004, places=1) == "0%"


@pytest.mark.asyncio
async def test_percent_places_follow_the_formats_of_the_context() -> None:
    async with ctx.scope("test", WARSAW):
        assert percent(0.1225, places=1) == "12,3%"
        assert percent(0.5) == "50%"


def test_percent_refuses_negative_places() -> None:
    with pytest.raises(ValueError, match="places"):
        percent(0.5, places=-1)


@pytest.mark.parametrize("fraction", [float("nan"), float("inf"), float("-inf")])
def test_percent_refuses_what_is_not_finite(fraction: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        percent(fraction)


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "0"),
        (3e-7, "<1 \u00b5s"),
        (5e-7, "1 \u00b5s"),
        (0.00004, "40 \u00b5s"),
        (0.0009994, "999 \u00b5s"),
        (0.0009995, "1 ms"),
        (0.001, "1 ms"),
        (0.4123, "412 ms"),
        (0.9994, "999 ms"),
        (0.9995, "1.00 s"),
        (1, "1.00 s"),
        (1.236, "1.24 s"),
        (59.994, "59.99 s"),
        (59.995, "1 min 00 s"),
        (60, "1 min 00 s"),
        (125, "2 min 05 s"),
        (3599.4, "59 min 59 s"),
        (3599.5, "1 h 00 min"),
        (3720, "1 h 02 min"),
        (3749.9, "1 h 02 min"),
        (3750, "1 h 03 min"),
        (90000, "25 h 00 min"),
    ],
)
def test_duration_picks_the_unit_which_suits_the_length(seconds: float, text: str) -> None:
    # halves go away from zero, from the decimal the value is written as, and a value which
    # rounds up to the next unit is written in it
    assert duration(seconds) == text


@pytest.mark.asyncio
async def test_duration_writes_the_decimal_mark_of_the_formats() -> None:
    comma = Formats(decimal_mark=",", group_mark=" ")
    assert duration(1.236, formats=comma) == "1,24 s"
    assert duration(0.0003, formats=comma) == "300 \u00b5s"
    assert duration(0.4123, formats=comma) == "412 ms"
    async with ctx.scope("test", comma):
        assert duration(1.5) == "1,50 s"


@pytest.mark.parametrize("seconds", [-0.001, float("nan"), float("inf"), float("-inf")])
def test_duration_refuses_what_is_negative_or_not_finite(seconds: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        duration(seconds)


def test_duration_holds_for_the_largest_float() -> None:
    assert duration(1.7e308).endswith(" min")


WARSAW = Formats(
    time_zone="Europe/Warsaw", decimal_mark=",", group_mark=" ", date_order="dmy", date_mark="."
)
NEW_YORK = Formats(time_zone="America/New_York", date_order="mdy", date_mark="/", clock="12h")


def test_formats_are_exported_from_the_package() -> None:
    assert ExportedFormats is Formats


def test_the_default_formats() -> None:
    formats = Formats()
    assert (formats.time_zone, formats.decimal_mark, formats.group_mark) == ("UTC", ".", " ")
    assert (formats.date_order, formats.date_mark, formats.clock) == ("ymd", "-", "24h")
    assert formats.zone_shown is True


def test_numbers_follow_the_marks() -> None:
    assert number(1234567, formats=WARSAW) == "1 234 567"
    assert decimal(-1234567.891, formats=WARSAW) == "-1 234 567,891"
    assert decimal(0.25, formats=WARSAW) == "0,25"
    dotted = Formats(decimal_mark=",", group_mark=".")
    assert number(1234567, formats=dotted) == "1.234.567"
    assert decimal(1234.5, formats=dotted) == "1.234,5"
    swiss = Formats(group_mark="'")
    assert decimal(1234567.5, formats=swiss) == "1'234'567.5"
    assert number(-1234, formats=Formats(group_mark=",")) == "-1,234"
    assert number(1234567, formats=Formats(group_mark="")) == "1234567"
    assert number(1234, formats=Formats(group_mark="\u202f")) == "1\u202f234"


def test_decimal_can_leave_the_thousands_together() -> None:
    assert decimal(1234567.5, grouped=False) == "1234567.5"
    assert decimal(1234567.5, grouped=False, formats=WARSAW) == "1234567,5"
    assert decimal(0, grouped=False) == "0"
    assert decimal(-0.0001, formats=WARSAW) == "0"


def test_a_value_which_is_not_finite_has_no_marks() -> None:
    assert decimal(float("inf"), formats=WARSAW) == "inf"
    assert decimal(float("nan"), formats=WARSAW) == "nan"


def test_day_follows_the_order_and_the_mark() -> None:
    value = date(2026, 1, 31)
    assert day(value) == "2026-01-31"
    assert day(value, formats=WARSAW) == "31.01.2026"
    assert day(value, formats=NEW_YORK) == "01/31/2026"
    assert day(date(987, 3, 4)) == "0987-03-04"


def test_the_clock_has_twelve_hours() -> None:
    twelve = Formats(clock="12h")
    assert moment(datetime(2026, 1, 31, 0, 5), formats=twelve) == "2026-01-31 12:05 AM UTC"
    assert moment(datetime(2026, 1, 31, 8, 5), formats=twelve) == "2026-01-31 8:05 AM UTC"
    assert moment(datetime(2026, 1, 31, 12, 0), formats=twelve) == "2026-01-31 12:00 PM UTC"
    assert moment(datetime(2026, 1, 31, 17, 30), formats=twelve) == "2026-01-31 5:30 PM UTC"


def test_the_zone_can_be_left_out() -> None:
    hidden = Formats(zone_shown=False, time_zone="Europe/Warsaw")
    assert moment(datetime(2026, 1, 31, 8, 5), formats=hidden) == "2026-01-31 09:05"


def test_a_moment_is_written_in_the_time_zone() -> None:
    at = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    assert moment(at, formats=WARSAW) == "31.01.2026 09:05 UTC+01:00"
    assert moment(at, formats=NEW_YORK) == "01/31/2026 3:05 AM UTC-05:00"
    # an aware datetime in another zone is the same moment
    other = datetime(2026, 1, 31, 3, 5, tzinfo=timezone(timedelta(hours=-5)))
    assert moment(other, formats=WARSAW) == "31.01.2026 09:05 UTC+01:00"


def test_an_offset_with_minutes_is_written_with_them() -> None:
    at = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    assert moment(at, formats=Formats(time_zone="Asia/Kolkata")) == "2026-01-31 13:35 UTC+05:30"
    assert moment(at, formats=Formats(time_zone="America/St_Johns")) == "2026-01-31 04:35 UTC-03:30"


def test_the_offset_is_right_on_both_sides_of_summer_time() -> None:
    # Europe/Warsaw: 2026-03-29 01:00 UTC is the change, +01:00 to +02:00; 2026-10-25 the way back
    before = datetime(2026, 3, 29, 0, 59, tzinfo=UTC)
    after = datetime(2026, 3, 29, 1, 0, tzinfo=UTC)
    assert moment(before, formats=WARSAW) == "29.03.2026 01:59 UTC+01:00"
    assert moment(after, formats=WARSAW) == "29.03.2026 03:00 UTC+02:00"
    back_before = datetime(2026, 10, 25, 0, 59, tzinfo=UTC)
    back_after = datetime(2026, 10, 25, 1, 0, tzinfo=UTC)
    assert moment(back_before, formats=WARSAW) == "25.10.2026 02:59 UTC+02:00"
    assert moment(back_after, formats=WARSAW) == "25.10.2026 02:00 UTC+01:00"
    # America/New_York: 2026-03-08 07:00 UTC is the change, -05:00 to -04:00; 2026-11-01 06:00 back
    assert moment(datetime(2026, 3, 8, 6, 59, tzinfo=UTC), formats=NEW_YORK) == (
        "03/08/2026 1:59 AM UTC-05:00"
    )
    assert moment(datetime(2026, 3, 8, 7, 0, tzinfo=UTC), formats=NEW_YORK) == (
        "03/08/2026 3:00 AM UTC-04:00"
    )
    assert moment(datetime(2026, 11, 1, 5, 59, tzinfo=UTC), formats=NEW_YORK) == (
        "11/01/2026 1:59 AM UTC-04:00"
    )
    assert moment(datetime(2026, 11, 1, 6, 0, tzinfo=UTC), formats=NEW_YORK) == (
        "11/01/2026 1:00 AM UTC-05:00"
    )


def test_a_datetime_without_a_time_zone_is_utc_whatever_the_formats(warsaw: None) -> None:
    assert moment(datetime(2026, 7, 1, 8, 5), formats=WARSAW) == "01.07.2026 10:05 UTC+02:00"


def test_time_of_keeps_the_machine_value_in_utc() -> None:
    at = datetime(2026, 7, 1, 8, 5, 59, tzinfo=UTC)
    assert render(time_of(at, formats=WARSAW)) == (
        '<time datetime="2026-07-01T08:05:59+00:00">01.07.2026 10:05 UTC+02:00</time>'
    )


def test_the_time_zone_has_to_be_known() -> None:
    for key in ("Mars/Olympus", "", "../etc/passwd", "Europe"):
        with pytest.raises(ValidationError):
            Formats(time_zone=key)


def test_utc_needs_no_time_zone_database(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(key: str) -> None:
        raise AssertionError("UTC is not read from the database")

    monkeypatch.setattr("paive._zones.ZoneInfo", refuse)
    assert moment(datetime(2026, 1, 31, 8, 5), formats=Formats()) == "2026-01-31 08:05 UTC"


def test_the_marks_have_to_differ() -> None:
    with pytest.raises(ValueError, match="both"):
        Formats(decimal_mark=",", group_mark=",")
    with pytest.raises(ValueError, match="both"):
        Formats(group_mark=".")
    with pytest.raises(ValueError, match="both"):
        WARSAW.updating(group_mark=",")
    assert WARSAW.updating(group_mark=".").group_mark == "."


@pytest.mark.parametrize(
    "field", ["decimal_mark", "group_mark", "date_order", "date_mark", "clock"]
)
def test_a_field_takes_only_its_values(field: str) -> None:
    with pytest.raises(ValidationError):
        Formats(**{field: "x"})


def test_every_way_of_making_formats_checks_them() -> None:
    with pytest.raises(ValidationError):
        Formats.from_mapping({"time_zone": "Mars/Olympus"})
    with pytest.raises(ValueError, match="both"):
        Formats.from_mapping({"decimal_mark": ",", "group_mark": ","})


@pytest.mark.asyncio
async def test_the_context_sets_the_formats_and_a_call_wins() -> None:
    at = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    async with ctx.scope("test", WARSAW):
        assert number(1234) == "1 234"
        assert decimal(1234.5) == "1 234,5"
        assert moment(at) == "31.01.2026 09:05 UTC+01:00"
        assert day(date(2026, 1, 31)) == "31.01.2026"
        assert moment(at, formats=Formats()) == "2026-01-31 08:05 UTC"
        assert decimal(1234.5, formats=Formats()) == "1 234.5"
    assert decimal(1234.5) == "1 234.5"


@pytest.mark.asyncio
async def test_a_context_without_formats_has_the_default() -> None:
    async with ctx.scope("test"):
        assert decimal(1234.5) == "1 234.5"


@pytest.mark.asyncio
async def test_the_components_follow_the_context() -> None:
    at = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    async with ctx.scope("test", WARSAW):
        message = render(ui.chat_message("Hi", author="Ann", at=at))
        assert '<time datetime="2026-01-31T08:05:00+00:00">31.01.2026 09:05 UTC+01:00</time>' in (
            message
        )
        meter = render(ui.meter("Load", value=1234.5, min=0, max=5000))
        assert "1 234,5" in meter
        assert "1 234.5" not in meter
        bars = render(ui.bar_chart("Bars", data=[Datum(label="a", value=1234.5)]))
        assert "1 234,5" in bars
        # shares and the default format of the data table
        donut = render(
            ui.donut_chart("D", data=[Datum(label="a", value=1), Datum(label="b", value=7)])
        )
        assert "12,5%" in donut
        assert "12.5%" not in donut


@pytest.mark.asyncio
async def test_the_path_data_of_the_charts_is_the_same_whatever_the_formats() -> None:
    labels = ("a", "b", "c", "d")
    series = (Series(name="x", values=(1.25, 1234.5, 3.14159, 1e6)),)
    data = (Datum(label="a", value=1234.5), Datum(label="b", value=0.0123))
    odd = Formats(decimal_mark=",", group_mark=".")

    def drawings() -> Sequence[str]:
        return (
            render(ui.line_chart("L", labels=labels, series=series, area=True)),
            render(ui.bar_chart("B", data=data)),
            render(ui.bar_chart("B", data=data, orientation="horizontal")),
            render(ui.grouped_bar_chart("G", labels=labels, series=series, stacked=True)),
            render(ui.donut_chart("D", data=data)),
        )

    plain = drawings()
    async with ctx.scope("test", odd):
        formatted = drawings()

    def attributes(markup: str, name: str) -> Sequence[str]:
        return re.findall(rf'\b{name}="([^"]*)"', markup)

    for before, after in zip(plain, formatted, strict=True):
        for name in ("d", "points", "x", "y", "width", "height", "cx", "cy", "r", "transform"):
            assert attributes(before, name) == attributes(after, name)
    assert any(attributes(markup, "d") for markup in plain)
