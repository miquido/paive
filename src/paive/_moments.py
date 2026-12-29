from datetime import UTC, date, datetime, time, timedelta
from typing import Final, Literal

from paive._zones import local_in, zone_of
from paive.formatting import Formats, formats_of

__all__ = (
    "WallClock",
    "clock_text",
    "day_text",
    "instant",
    "local_moment",
    "moment_text",
    "shown_moment",
    "today",
    "wall_clock",
    "wants_seconds",
    "whole_day",
    "zoned_moment",
)

# what is wrong with a wall clock time in a zone: it happens twice (the clocks go back) or never
# (the clocks go forward)
type WallClock = Literal["ambiguous", "nonexistent"]

_AMBIGUOUS: Final[WallClock] = "ambiguous"
_NONEXISTENT: Final[WallClock] = "nonexistent"
_SECONDS_IN_MINUTE: Final = 60


def _time_zone(formats: Formats | None, /) -> str:
    return formats_of(formats).time_zone


def instant(at: datetime, /) -> timedelta:
    """The key two moments are compared by: a datetime without a time zone is UTC.

    The distance of the moment from the first one of the calendar in UTC. Never out of range,
    where a datetime converted to UTC is past the ends of the calendar near them; and the ``fold``
    of an hour the clocks repeat counts, which a comparison of two datetimes of one ``ZoneInfo``
    ignores (it compares their wall clocks).
    """
    return at.replace(tzinfo=None) - datetime.min - (at.utcoffset() or timedelta())


def local_moment(at: datetime, /, *, formats: Formats | None = None) -> datetime:
    """A moment in the time zone of the formats, for the fields and the timeline of the library.

    A datetime without a time zone is taken as UTC, as ``moment`` does.
    """
    return local_in(at, _time_zone(formats))


def today(*, formats: Formats | None = None) -> date:
    """The day it is now in the time zone of the formats, by the clock of the server."""
    return local_moment(datetime.now(UTC), formats=formats).date()


def shown_moment(at: datetime, /, *, formats: Formats | None = None) -> datetime | None:
    """The wall clock of a moment in the time zone of the formats, without a time zone.

    ``None`` when that wall clock is past an end of the calendar, which no datetime holds: the last
    hours of the year 9999 (UTC) in Tokyo, say.
    """
    try:
        return local_moment(at, formats=formats).replace(tzinfo=None)

    except OverflowError:
        return None


def zoned_moment(at: datetime, /, *, formats: Formats | None = None) -> datetime:
    """A datetime without a time zone, read as the wall clock of the zone of the formats.

    For ``bind_form``. A datetime which has a time zone is returned as it is. The first of the two
    readings of an ambiguous time is taken - ``wall_clock`` tells whether it is one.
    """
    if at.tzinfo is not None:
        return at

    return at.replace(tzinfo=zone_of(_time_zone(formats)))


def wall_clock(at: datetime, /, *, formats: Formats | None = None) -> WallClock | None:
    """Whether a datetime without a time zone is no single moment in the zone of the formats.

    ``"ambiguous"`` when the wall clock shows ``at`` twice (the two readings have different UTC
    offsets, the clocks went back), ``"nonexistent"`` when it never shows it (the clocks went
    forward over it, so ``at`` does not survive a trip through UTC), ``None`` otherwise - also for
    a datetime which has a time zone.
    """
    if at.tzinfo is not None:
        return None

    zone = zone_of(_time_zone(formats))
    first: datetime = at.replace(tzinfo=zone, fold=0)
    second: datetime = at.replace(tzinfo=zone, fold=1)
    if first.utcoffset() == second.utcoffset():
        return None

    # in the gap neither reading comes back as ``at``; in the overlap both do
    back: datetime = first.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
    return _AMBIGUOUS if back == at else _NONEXISTENT


def whole_day(at: date | None, /) -> date | None:
    """The date a field shows: for a datetime, the one on the wall clock of the formats' zone."""
    if isinstance(at, datetime):
        return local_moment(at).date()

    return None if at is None else date(at.year, at.month, at.day)


def day_text(at: date | None, /) -> str | None:
    """A date as ``2026-01-31``, as a date field writes it - ``None`` for none."""
    day: date | None = whole_day(at)
    return None if day is None else day.isoformat()


def clock_text(at: time, /, *, seconds: bool) -> str:
    """The wall clock as ``HH:MM`` or ``HH:MM:SS``, a zone and the fractions of a second dropped."""
    return at.replace(tzinfo=None).isoformat(timespec="seconds" if seconds else "minutes")


def wants_seconds(step: float | None, *given: time | datetime | None) -> bool:
    """Whether a time field writes its seconds: for a step below a minute, or a value with some."""
    return (step is not None and step < _SECONDS_IN_MINUTE) or any(
        at is not None and at.second != 0 for at in given
    )


def moment_text(at: datetime, /, *, seconds: bool) -> str:
    """A wall clock datetime as ``2026-01-31T08:05``, with ``:SS`` when ``seconds``."""
    return at.isoformat(timespec="seconds" if seconds else "minutes")
