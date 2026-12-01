import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone

import pytest

from paive.formatting import decimal, moment, number, percent, time_of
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


def test_time_of_is_a_machine_readable_time_element() -> None:
    at = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    assert render(time_of(at)) == f'<time datetime="{at.isoformat()}">2026-01-31 08:05 UTC</time>'


def test_percent_rounds_halves_up() -> None:
    assert percent(0.125) == "13%"
    assert percent(0) == "0%"
    assert percent(0.004) == "0%"
    assert percent(0.005) == "1%"
    assert percent(1) == "100%"
    assert percent(1.5) == "150%"


@pytest.mark.parametrize("fraction", [float("nan"), float("inf"), float("-inf")])
def test_percent_refuses_what_is_not_finite(fraction: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        percent(fraction)
