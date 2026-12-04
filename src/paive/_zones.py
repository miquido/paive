# time zones and the UTC reading of a datetime, which imports nothing of paive: ``formatting`` needs
# them to check and write ``Formats``, and ``_moments`` needs ``Formats`` to apply them

from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo

__all__ = (
    "UTC_ZONE",
    "local_in",
    "utc_of",
    "zone_of",
)

# the zone "UTC" is `datetime.UTC`, never a ZoneInfo - it needs no time zone database, which
# Windows does not have; any other key is read from it
UTC_ZONE: str = "UTC"


def zone_of(key: str, /) -> tzinfo:
    return UTC if key == UTC_ZONE else ZoneInfo(key)


def utc_of(at: datetime, /) -> datetime:
    # a datetime without a time zone is UTC, never the local time of the process
    return at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)


def local_in(at: datetime, key: str, /) -> datetime:
    return utc_of(at).astimezone(zone_of(key))
