from datetime import UTC, datetime
from typing import Final, Literal

from paive._context import state_of
from paive._zones import local_in, utc_of, zone_of
from paive.formatting import Formats

__all__ = (
    "WallClock",
    "local_moment",
    "utc_moment",
    "wall_clock",
    "zoned_moment",
)

# what is wrong with a wall clock time in a zone: it happens twice (the clocks go back) or never
# (the clocks go forward)
type WallClock = Literal["ambiguous", "nonexistent"]

_AMBIGUOUS: Final[WallClock] = "ambiguous"
_NONEXISTENT: Final[WallClock] = "nonexistent"


def _time_zone(formats: Formats | None, /) -> str:
    return (formats if formats is not None else state_of(Formats)).time_zone


def utc_moment(at: datetime, /) -> datetime:
    """A moment in UTC, to compare with another: a datetime without a time zone is UTC.

    Converted, not only labelled: two datetimes of one ``ZoneInfo`` are compared by their wall
    clock, which ignores the ``fold`` of the hour the clocks repeat.
    """
    return utc_of(at)


def local_moment(at: datetime, /, *, formats: Formats | None = None) -> datetime:
    """A moment in the time zone of the formats, for the fields and the timeline of the library.

    A datetime without a time zone is taken as UTC, as ``moment`` does.
    """
    return local_in(at, _time_zone(formats))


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
