from datetime import UTC, datetime, timedelta, timezone

import pytest
from haiway import ctx

from paive import Formats, formatting
from paive._moments import local_moment, wall_clock, zoned_moment

WARSAW = Formats(time_zone="Europe/Warsaw")


def test_the_helpers_of_the_fields_are_not_exported_by_formatting() -> None:
    names = dir(formatting)
    assert "local_moment" not in names
    assert "zoned_moment" not in names
    assert "wall_clock" not in names


@pytest.mark.asyncio
async def test_a_moment_is_in_the_time_zone_of_the_formats() -> None:
    async with ctx.scope("test", WARSAW):
        assert local_moment(datetime(2026, 1, 31, 8, 0)).hour == 9
        assert local_moment(datetime(2026, 7, 1, 8, 0, tzinfo=UTC)).hour == 10

    assert local_moment(datetime(2026, 7, 1, 8, 0), formats=WARSAW).hour == 10


def test_a_datetime_without_a_time_zone_is_read_as_the_wall_clock() -> None:
    at = zoned_moment(datetime(2026, 7, 1, 10, 0), formats=WARSAW)
    assert at.utcoffset() == timedelta(hours=2)
    # one with a time zone is kept
    aware = datetime(2026, 7, 1, 10, 0, tzinfo=timezone(timedelta(hours=5)))
    assert zoned_moment(aware, formats=WARSAW) is aware


def test_the_wall_clock_tells_a_time_which_is_twice_or_never() -> None:
    assert wall_clock(datetime(2026, 10, 25, 2, 30), formats=WARSAW) == "ambiguous"
    assert wall_clock(datetime(2026, 10, 25, 2, 0), formats=WARSAW) == "ambiguous"
    assert wall_clock(datetime(2026, 3, 29, 2, 30), formats=WARSAW) == "nonexistent"
    assert wall_clock(datetime(2026, 3, 29, 2, 0), formats=WARSAW) == "nonexistent"
    assert wall_clock(datetime(2026, 3, 29, 3, 0), formats=WARSAW) is None
    assert wall_clock(datetime(2026, 10, 25, 3, 0), formats=WARSAW) is None
    assert wall_clock(datetime(2026, 10, 25, 1, 59), formats=WARSAW) is None
    assert wall_clock(datetime(2026, 1, 1, 12, 0), formats=WARSAW) is None
    # UTC has no such times, and a datetime with a time zone is not a wall clock
    assert wall_clock(datetime(2026, 10, 25, 2, 30), formats=Formats()) is None
    assert wall_clock(datetime(2026, 10, 25, 2, 30, tzinfo=UTC), formats=WARSAW) is None
