from collections.abc import Mapping
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Context, Decimal
from math import isfinite
from typing import Annotated, Any, Literal, Self

from haiway import State, Verifier

from paive._context import state_of
from paive._zones import UTC_ZONE, local_in, utc_of, zone_of
from paive.markup import Node, htmx

__all__ = (
    "Formats",
    "day",
    "decimal",
    "duration",
    "moment",
    "number",
    "percent",
    "time_of",
)

_HALF_DAY: int = 12
_PARTS: int = 1000
_DURATION_DIGITS: int = 400
_MINUTE: int = 60
_HOUR: int = 3600
# the digits of a percentage of the largest float, 1.8e308 times 100
_PERCENT_DIGITS: int = 400


def _verified_time_zone(value: str) -> str:
    try:
        zone_of(value)

    except (KeyError, ValueError, OSError) as exc:
        # a key which is not there is a KeyError, a malformed one a ValueError
        raise ValueError(f"{value!r} is not a time zone the system knows") from exc

    return value


class Formats(State):
    """How numbers, dates and moments are written - the conventions of the people who read them.

    Put one into the context (``ctx.scope(..., Formats(...))``) and every ``paive.formatting``
    function, with the components which use them (``ui.progress``, ``ui.meter``, the default
    value format of the charts, the time of ``ui.chat_message``), follows it; a ``formats=``
    given to a call wins over the context. Outside a context ``Formats()`` is the default.

    There are no named locales, no names of months or weekdays: they need the CLDR data, which
    paive does not depend on. An application writes the convention it wants out of these fields,
    from a preference of the user, and words which are not digits stay in its own language.

    Every way of making one checks it: the constructor, ``updating``, ``copy.replace``,
    ``validate``, ``from_mapping`` and ``from_json``.

    Parameters
    ----------
    time_zone : str
        The IANA key of the zone moments are written in (``Europe/Warsaw``), which has to load
        when the value is made. ``UTC`` needs no time zone database; any other key does - on
        Windows the application installs ``tzdata`` itself, paive depends on nothing for it.
    decimal_mark : str
        ``.`` or ``,``.
    group_mark : str
        What separates the thousands: a space, a no-break space (``\u00a0``), a narrow no-break
        space (``\u202f``), ``,``, ``.``, ``'`` or nothing. The default is a space. It is never
        the same as ``decimal_mark``.
    date_order : str
        ``ymd`` (``2026-01-31``), ``dmy`` (``31-01-2026``) or ``mdy`` (``01-31-2026``).
    date_mark : str
        What stands between the parts of a date: ``-``, ``.`` or ``/``.
    clock : str
        ``24h`` (``08:05``, ``17:30``) or ``12h`` (``8:05 AM``, ``5:30 PM``).
    week_start : str
        The first day of a week in a calendar (``ui.date_field`` with ``picker="calendar"``):
        ``monday``, ``friday``, ``saturday`` or ``sunday``.
    zone_shown : bool
        Whether a moment is followed by its zone: ``UTC`` for UTC, otherwise the offset as
        ``UTC+01:00`` - never an abbreviation (``CET``, ``IST``), which the time zone database does
        not keep unambiguous nor always spell. The short times of the chat components never have
        it.
    """

    time_zone: Annotated[str, Verifier(_verified_time_zone)] = UTC_ZONE
    decimal_mark: Literal[".", ","] = "."
    group_mark: Literal[" ", "\u00a0", "\u202f", ",", ".", "'", ""] = " "
    date_order: Literal["ymd", "dmy", "mdy"] = "ymd"
    date_mark: Literal["-", ".", "/"] = "-"
    clock: Literal["24h", "12h"] = "24h"
    week_start: Literal["monday", "friday", "saturday", "sunday"] = "monday"
    zone_shown: bool = True

    def __init__(self, **values: Any) -> None:
        """Make the value from its fields, by keyword.

        Raises
        ------
        ValidationError
            When a field breaks its rule, as for any ``State``: a ``time_zone`` the system does
            not know, or a mark which is not one of the listed.
        ValueError
            When ``decimal_mark`` and ``group_mark`` are the same.
        """
        super().__init__(**values)
        # the fields are verified one by one - how they stand to each other is checked here
        if self.decimal_mark == self.group_mark:
            raise ValueError(f"The decimal mark and the group mark are both {self.group_mark!r}")

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so the marks are checked."""
        return type(self)(**{**self.to_mapping(), **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


def formats_of(formats: Formats | None, /) -> Formats:
    # the one rule of "None is the Formats of the context", for the module and ``_moments``
    return formats if formats is not None else state_of(Formats)


def number(value: int, *, formats: Formats | None = None) -> str:
    """A whole number with its thousands separated - ``1 234 567`` by default.

    Parameters
    ----------
    value : int
        The number to write.
    formats : Formats | None
        The conventions to write it in; the ``Formats`` of the context when ``None``.

    Returns
    -------
    str
        The number with the ``group_mark`` between each group of three digits.
    """
    marks: Formats = formats_of(formats)
    return f"{value:,}".replace(",", marks.group_mark)


def decimal(
    value: float,
    *,
    places: int = 3,
    grouped: bool = True,
    formats: Formats | None = None,
) -> str:
    """A number with up to ``places`` decimals - thousands separated, trailing zeros dropped, no
    ``-0``: ``1 234.5``, ``0.25``, ``-3``, ``0`` by default.

    There is no named locale and no exponent; a value which is not finite is written as Python
    writes it.

    Parameters
    ----------
    value : float
        The number to write.
    places : int
        The most decimals kept, not negative.
    grouped : bool
        Whether the thousands are separated by the ``group_mark``.
    formats : Formats | None
        The conventions to write it in; the ``Formats`` of the context when ``None``.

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

    marks: Formats = formats_of(formats)
    text: str = f"{value:,.{places}f}" if grouped else f"{value:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")

    if text in {"", "-0"}:
        return "0"

    # both marks at once - one is the other's character
    return text.translate({ord(","): marks.group_mark, ord("."): marks.decimal_mark})


def percent(fraction: float, /, *, places: int = 0) -> str:
    """A fraction as a percentage, halves rounded away from zero - ``0.125`` is ``13%``.

    The one rule of every percentage paive writes (``ui.progress``, ``ui.meter``, the charts), so
    the same value reads the same everywhere. The fraction is read as the decimal number it is
    written as, so ``0.285`` is ``29%`` and not ``28%`` by the error of a float; a half is rounded
    away from zero. With no ``places`` there are no decimals and no ``Formats`` applies to it;
    with ``places`` the number is written by ``decimal`` - trailing zeros dropped, not grouped,
    the decimal mark of the ``Formats`` of the context - so ``percent(0.1225, places=1)`` is
    ``12.3%``. A value outside 0 to 1 is written as it is: ``1.5`` is ``150%``.

    Parameters
    ----------
    fraction : float
        The share, 1 being the whole.
    places : int
        The most decimals of the percentage, not negative; 0 by default.

    Returns
    -------
    str
        The percentage and a ``%``.

    Raises
    ------
    ValueError
        When ``fraction`` is not finite or ``places`` is negative.
    """
    if places < 0:
        raise ValueError("The places of a percentage are not negative")

    if not isfinite(fraction):
        raise ValueError(f"A percentage needs a finite fraction, got {fraction!r}")

    # the digits of the largest float times 100 fit
    context: Context = Context(prec=_PERCENT_DIGITS + places, rounding=ROUND_HALF_UP)
    scaled: Decimal = context.multiply(Decimal(repr(float(fraction))), Decimal(100))
    rounded: Decimal = scaled.quantize(Decimal(1).scaleb(-places), context=context)
    if places == 0:
        return f"{int(rounded)}%"

    return f"{decimal(float(rounded), places=places, grouped=False)}%"


def _half_up(value: Decimal, places: int, /) -> Decimal:
    # halves away from zero, as ``percent`` rounds; the digits of the largest float fit
    context: Context = Context(prec=_DURATION_DIGITS, rounding=ROUND_HALF_UP)
    return value.quantize(Decimal(1).scaleb(-places), context=context)


def _below_a_second(exact: Decimal, /) -> str | None:
    micros: int = int(_half_up(exact.scaleb(6), 0))
    if micros < 1:
        return "<1 \u00b5s"

    if micros < _PARTS:
        return f"{micros} \u00b5s"

    millis: int = int(_half_up(exact.scaleb(3), 0))
    return f"{millis} ms" if millis < _PARTS else None


def duration(seconds: float, *, formats: Formats | None = None) -> str:
    """A length of time in the unit which suits it - ``40 \u00b5s``, ``412 ms``, ``1.24 s``,
    ``2 min 05 s``, ``1 h 02 min``.

    Below a millisecond whole microseconds, below a second whole milliseconds, below a minute two
    decimals of seconds, below an hour minutes and whole seconds, else hours and whole minutes.
    Halves are rounded away from zero, as ``percent`` does, from the decimal the value is written
    as, and a value which rounds up to the next unit is written in that unit (``999.5`` ms is
    ``1.00 s``). Zero is ``0``, no unit; anything above zero and below half a microsecond is
    ``<1 \u00b5s``. The decimal mark is the one of the ``Formats``; the units are not translated.

    Parameters
    ----------
    seconds : float
        The length, in seconds; finite, not negative.
    formats : Formats | None
        The conventions to write it in; the ``Formats`` of the context when ``None``.

    Returns
    -------
    str
        The duration with its unit.

    Raises
    ------
    ValueError
        When ``seconds`` is negative or not finite.
    """
    if not isfinite(seconds) or seconds < 0:
        raise ValueError(f"A duration needs finite, not negative seconds, got {seconds!r}")

    mark: str = formats_of(formats).decimal_mark
    exact: Decimal = Decimal(repr(float(seconds)))
    if exact == 0:
        return "0"

    short: str | None = _below_a_second(exact)
    if short is not None:
        return short

    hundredths: Decimal = _half_up(exact, 2)
    if hundredths < _MINUTE:
        return f"{hundredths:.2f}".replace(".", mark) + " s"

    total: int = int(_half_up(exact, 0))
    if total < _HOUR:
        minutes, rest = divmod(total, _MINUTE)
        return f"{minutes} min {rest:02d} s"

    hours, minutes = divmod(int(_half_up(exact / _MINUTE, 0)), _MINUTE)
    return f"{hours} h {minutes:02d} min"


def _local(at: datetime, marks: Formats, /) -> datetime:
    return local_in(at, marks.time_zone)


def _offset(at: datetime, /) -> str:
    offset = at.utcoffset()
    minutes: int = round(offset.total_seconds() / 60) if offset is not None else 0
    sign: str = "-" if minutes < 0 else "+"
    hours, rest = divmod(abs(minutes), 60)
    return f"UTC{sign}{hours:02d}:{rest:02d}"


def day(value: date, *, formats: Formats | None = None) -> str:
    """A date in the order and with the marks of ``Formats`` - ``2026-01-31`` by default.

    The date as it is: a ``datetime`` is not moved to a time zone (``moment`` does that), only
    its date is written.

    Parameters
    ----------
    value : date
        The date to write.
    formats : Formats | None
        The conventions to write it in; the ``Formats`` of the context when ``None``.

    Returns
    -------
    str
        The date as ``2026-01-31``, ``31.01.2026`` or ``01/31/2026``, by ``date_order`` and
        ``date_mark``, every part padded.
    """
    marks: Formats = formats_of(formats)
    parts: Mapping[str, str] = {
        "y": f"{value.year:04d}",
        "m": f"{value.month:02d}",
        "d": f"{value.day:02d}",
    }
    return marks.date_mark.join(parts[part] for part in marks.date_order)


def _clock(at: datetime | time, marks: Formats, /, *, seconds: bool = False) -> str:
    rest: str = f":{at.second:02d}" if seconds else ""
    if marks.clock == "24h":
        return f"{at.hour:02d}:{at.minute:02d}{rest}"

    afternoon, hour = divmod(at.hour, _HALF_DAY)
    return f"{hour or _HALF_DAY}:{at.minute:02d}{rest} {'PM' if afternoon else 'AM'}"


def time_of_day(at: time, /, *, seconds: bool = False, formats: Formats | None = None) -> str:
    # a time of day on the ``clock`` of the formats, as ``moment`` writes the one of a moment, its
    # time zone not written (internal: the bounds ``bind_form`` names in its messages)
    return _clock(at, formats_of(formats), seconds=seconds)


def moment(at: datetime, *, seconds: bool = False, formats: Formats | None = None) -> str:
    """A moment in the time zone of ``Formats`` to the minute - ``2026-01-31 08:05 UTC`` by default.

    A datetime without a time zone is taken as UTC; one with a time zone is converted to the
    ``time_zone`` of the formats, with the offset of that moment (so either side of a change of
    summer time is right). With ``zone_shown`` the zone follows: ``UTC``, or the offset as
    ``UTC+01:00``. With ``seconds`` the time of day has its seconds too: ``08:05:30``.

    Parameters
    ----------
    at : datetime
        The moment to write.
    seconds : bool
        Whether the time of day is written to the second.
    formats : Formats | None
        The conventions to write it in; the ``Formats`` of the context when ``None``.

    Returns
    -------
    str
        The date (``day``), the time of day to the minute (or the second), and the zone.
    """
    marks: Formats = formats_of(formats)
    local: datetime = _local(at, marks)
    text: str = f"{day(local, formats=marks)} {_clock(local, marks, seconds=seconds)}"
    if not marks.zone_shown:
        return text

    return f"{text} {'UTC' if marks.time_zone == UTC_ZONE else _offset(local)}"


def time_of(at: datetime, *, formats: Formats | None = None) -> Node:
    """A ``time`` element of ``moment``, machine readable by its ``datetime``.

    A datetime without a time zone is taken as UTC; the ``datetime`` attribute carries the
    moment converted to UTC (``+00:00``) whatever the formats are, so it agrees with the text and
    a script reads one value everywhere.

    Parameters
    ----------
    at : datetime
        The moment to write.
    formats : Formats | None
        The conventions to write it in; the ``Formats`` of the context when ``None``.

    Returns
    -------
    Node
        A ``time`` element holding ``moment(at)``.
    """
    normalised: datetime = utc_of(at)
    return htmx.time(
        moment(normalised, formats=formats),
        datetime=normalised.isoformat(timespec="seconds"),
    )
