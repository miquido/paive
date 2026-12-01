from datetime import UTC, datetime
from math import floor, isfinite

from paive.markup import Node, htmx

__all__ = (
    "decimal",
    "moment",
    "number",
    "percent",
    "time_of",
)


def number(value: int) -> str:
    """A whole number with its thousands separated by spaces - ``1 234 567``.

    Parameters
    ----------
    value : int
        The number to write.

    Returns
    -------
    str
        The number with a space between each group of three digits.
    """
    return f"{value:,}".replace(",", " ")


def decimal(value: float, *, places: int = 3) -> str:
    """A number with up to ``places`` decimals - thousands separated by spaces, trailing zeros
    dropped, no ``-0``: ``1 234.5``, ``0.25``, ``-3``, ``0``.

    There is no locale and no exponent; a value which is not finite is written as Python writes it.

    Parameters
    ----------
    value : float
        The number to write.
    places : int
        The most decimals kept, not negative.

    Returns
    -------
    str
        The formatted number.

    Raises
    ------
    ValueError
        When ``places`` is negative.
    """
    if places < 0:
        raise ValueError("The places of a decimal are not negative")

    text: str = f"{value:,.{places}f}".replace(",", " ")
    if "." in text:
        text = text.rstrip("0").rstrip(".")

    return "0" if text in {"", "-0"} else text


def percent(fraction: float, /) -> str:
    """A fraction as a whole percentage, halves rounded up - ``0.125`` is ``13%``.

    The one rule of every percentage paive writes (``ui.progress``, ``ui.meter``), so the same
    value reads the same everywhere. A value outside 0 to 1 is written as it is: ``1.5`` is
    ``150%``.

    Parameters
    ----------
    fraction : float
        The share, 1 being the whole.

    Returns
    -------
    str
        The percentage with no decimals and a ``%``.

    Raises
    ------
    ValueError
        When ``fraction`` is not finite.
    """
    if not isfinite(fraction):
        raise ValueError(f"A percentage needs a finite fraction, got {fraction!r}")

    return f"{floor(fraction * 100 + 0.5)}%"


def _utc(at: datetime) -> datetime:
    # a datetime without a time zone is UTC, never the local time of the process
    return at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)


def moment(at: datetime) -> str:
    """A moment in UTC to the minute - ``2026-01-31 08:05 UTC``.

    A datetime without a time zone is taken as UTC; one with a time zone is converted to UTC.

    Parameters
    ----------
    at : datetime
        The moment to write.

    Returns
    -------
    str
        The moment as ``YYYY-MM-DD HH:MM UTC``, seconds dropped.
    """
    return _utc(at).strftime("%Y-%m-%d %H:%M UTC")


def time_of(at: datetime) -> Node:
    """A ``time`` element of ``moment``, machine readable by its ``datetime``.

    A datetime without a time zone is taken as UTC; the ``datetime`` attribute carries the
    moment converted to UTC (``+00:00``), so it agrees with the text.

    Parameters
    ----------
    at : datetime
        The moment to write.

    Returns
    -------
    Node
        A ``time`` element holding ``moment(at)``.
    """
    normalised: datetime = _utc(at)
    return htmx.time(moment(normalised), datetime=normalised.isoformat(timespec="seconds"))
