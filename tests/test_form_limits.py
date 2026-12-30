import re
from collections.abc import Mapping, Sequence
from copy import replace
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from haiway import Alias, Sensitive, State, ValidationError, Verifier, ctx

from paive import (
    BindingText,
    Bounds,
    Control,
    FieldError,
    Formats,
    FormErrors,
    Length,
    Texts,
    bind_form,
    form_values,
    ui,
)
from paive.binding import field_shapes
from paive.components import FieldText, Option
from paive.formatting import number
from paive.markup import MarkupError, render


def _no_shouting(value: str) -> str:
    if value.isupper():
        raise FieldError("No shouting")

    return value


class Limited(State):
    name: Annotated[str, Length(min=2, max=5)]
    note: Annotated[str | None, Length(max=10), Control(lines=3)] = None
    other: Annotated[str | None, Length(max=3)] = None
    count: Annotated[int, Bounds(min=1, max=9)] = 5
    ratio: Annotated[float, Bounds(min=0, max=1.5)] = 0.5
    day: Annotated[date | None, Bounds(min=date(2026, 1, 1), max=date(2026, 12, 31))] = None
    clock: Annotated[time, Bounds(min=time(8, 0), max=time(17, 30, 15))] = time(9, 0)
    moment: Annotated[
        datetime,
        Bounds(min=datetime(2026, 1, 1, 8, 0), max=datetime(2026, 1, 1, 18, 0, tzinfo=UTC)),
    ] = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)


LIMITED_WORDS: Mapping[str, str | FieldText] = {
    "name": "Name",
    "note": FieldText(label="Note"),
    "other": "Other",
    "count": "Count",
    "ratio": "Ratio",
    "day": "Day",
    "clock": "Clock",
    "moment": "Moment",
}


def refused(kind: type[State], values: Mapping[str, str | Sequence[str]], /, **given: object):
    result = bind_form(kind, values, **given)  # pyright: ignore[reportArgumentType]
    assert isinstance(result, FormErrors)
    return dict(result.fields)


# -- where the markers stand


type Short = Annotated[str, Length(max=4)]
type Small = Annotated[int | None, Bounds(min=1, max=3)]


# a bare class through a ``type`` alias, at the top so the alias is seen as used
type _BareBounds = Annotated[int, Bounds]
type _BareLength = Annotated[str, Length]


def test_the_markers_are_found_where_haiway_lets_them_stand() -> None:
    class Marked(State):
        plain: Annotated[str, Length(max=4)]
        optional: Annotated[str | None, Length(max=5)] = None
        aliased: Short = ""
        count: Annotated[int, Bounds(min=1, max=3)] = 2
        small: Small = None
        moment: Annotated[datetime, Bounds(min=datetime(2026, 1, 1, tzinfo=UTC))] = datetime(
            2026, 2, 1, tzinfo=UTC
        )

    shapes = {shape.name: shape for shape in field_shapes(Marked)}
    assert shapes["plain"].length == Length(max=4)
    assert shapes["optional"].length == Length(max=5)
    assert shapes["aliased"].length == Length(max=4)
    assert shapes["count"].bounds == Bounds(min=1, max=3)
    assert shapes["small"].bounds == Bounds(min=1, max=3)
    assert shapes["small"].kind == "int"
    assert shapes["moment"].bounds == Bounds(min=datetime(2026, 1, 1, tzinfo=UTC))
    assert shapes["count"].length is None
    assert shapes["plain"].bounds is None
    assert shapes["plain"].control is None


def test_markers_do_not_change_what_haiway_builds() -> None:
    class Marked(State):
        plain: Annotated[str, Length(max=4)]
        optional: Annotated[str | None, Length(max=5)] = None
        count: Annotated[int, Bounds(min=1, max=3)] = 2

    built = Marked(plain="abc", optional="x")
    assert built.to_mapping() == {"plain": "abc", "optional": "x", "count": 2}
    assert Marked(**built.to_mapping()) == built
    # haiway does not enforce them: that is ``bind_form``
    assert Marked(plain="too long for it").plain == "too long for it"
    with pytest.raises(ValidationError, match="count"):
        Marked(plain="a", count="x")  # pyright: ignore[reportArgumentType]


def test_a_marker_which_is_not_the_outermost_annotation_is_refused_by_haiway() -> None:
    with pytest.raises(TypeError, match="outermost"):

        class Nested(State):
            name: Annotated[str, Length(max=3)] | None = None

    with pytest.raises(TypeError, match="outermost"):

        class Items(State):
            words: Sequence[Annotated[str, Length(max=3)]] = ()


# -- the types


@pytest.mark.parametrize(
    ("arguments", "match"),
    [
        ({"min": -1}, r"\.min failed: The min of a Length is not negative"),
        ({"max": 0}, r"\.max failed: The max of a Length is at least 1"),
        ({"min": True}, r"\.min failed: 'bool'"),
        ({"max": True}, r"\.max failed: 'bool'"),
        ({"min": 1.5}, r"\.min failed: 'float'"),
        ({"max": "3"}, r"\.max failed: 'str'"),
    ],
)
def test_a_length_with_a_field_which_breaks_its_rule_is_refused_by_haiway(
    arguments: Mapping[str, object], match: str
) -> None:
    with pytest.raises(ValidationError, match=match):
        Length(**arguments)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    ("arguments", "match"),
    [
        ({}, "A Length needs a min or a max"),
        ({"min": 5, "max": 4}, "The min of a Length is above its max"),
    ],
)
def test_a_length_whose_ends_do_not_go_together_is_refused(
    arguments: Mapping[str, object], match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        Length(**arguments)  # pyright: ignore[reportArgumentType]


def test_every_way_of_making_a_marker_checks_it() -> None:
    with pytest.raises(ValueError, match="needs a min or a max"):
        Length(min=1).updating(min=None)

    with pytest.raises(ValueError, match="above its max"):
        replace(Length(min=1, max=5), min=6)

    with pytest.raises(ValidationError, match="not negative"):
        Length(max=5).updating(min=-1)

    with pytest.raises(ValueError, match="need a min or a max"):
        replace(Bounds(max=3), max=None)

    with pytest.raises(ValueError, match="different kinds"):
        Bounds(min=1).updating(max=date(2026, 1, 1))

    with pytest.raises(ValueError, match="above its max"):
        Bounds(min=1, max=2).updating(min=3)

    with pytest.raises(ValidationError, match="fraction"):
        replace(Bounds(min=time(8)), min=time(8, 0, 0, 1))

    with pytest.raises(ValidationError, match="autocomplete"):
        Control(lines=2).updating(autocomplete=" ")

    with pytest.raises(ValidationError, match="lines"):
        replace(Control(lines=2), lines=0)

    with pytest.raises(ValueError, match="needs a min or a max"):
        Length.from_mapping({})

    with pytest.raises(ValueError, match="different kinds"):
        Bounds.validate({"min": 1, "max": date(2026, 1, 1)})

    with pytest.raises(ValidationError, match="lines"):
        Control.validate({"lines": 0})

    with pytest.raises(ValidationError, match="autocomplete"):
        Control.from_mapping({"autocomplete": " "})

    assert Length(min=1).updating(max=3) == Length(min=1, max=3)
    assert replace(Bounds(min=1), max=2.5) == Bounds(min=1, max=2.5)
    assert Control(lines=2).updating(autocomplete="email") == Control(lines=2, autocomplete="email")


def test_a_marker_takes_its_fields_by_keyword_only() -> None:
    for marker in (Length, Bounds, Control):
        with pytest.raises(TypeError):
            marker(1)  # pyright: ignore[reportCallIssue]


def test_a_length_may_be_empty_at_one_side_and_equal_at_both() -> None:
    assert Length(min=0).max is None
    assert Length(min=3, max=3).min == 3


@pytest.mark.parametrize(
    ("arguments", "match"),
    [
        ({"min": True}, r"\.min failed: 'bool'"),
        ({"min": "1"}, r"\.min failed: 'str'"),
        ({"max": [1]}, r"\.max failed: 'list'"),
        ({"min": float("nan")}, r"\.min failed: A bound is finite"),
        ({"max": float("inf")}, r"\.max failed: A bound is finite"),
        ({"min": time(8, tzinfo=UTC)}, r"\.min failed: A time bound has no time zone"),
        ({"min": time(8), "max": time(9, tzinfo=UTC)}, r"\.max failed: A time bound has no"),
    ],
)
def test_a_bound_which_breaks_its_rule_is_refused_by_haiway(
    arguments: Mapping[str, object], match: str
) -> None:
    with pytest.raises(ValidationError, match=match):
        Bounds(**arguments)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    ("arguments", "match"),
    [
        ({}, "Bounds need a min or a max"),
        ({"min": 1, "max": date(2026, 1, 1)}, "different kinds"),
        ({"min": date(2026, 1, 1), "max": datetime(2026, 1, 2)}, "different kinds"),
        ({"min": time(8), "max": datetime(2026, 1, 2)}, "different kinds"),
        ({"min": 5, "max": 4}, "above its max"),
        ({"min": 5.5, "max": 5}, "above its max"),
        ({"min": date(2026, 2, 1), "max": date(2026, 1, 1)}, "above its max"),
        ({"min": time(9), "max": time(8)}, "above its max"),
        (
            {"min": datetime(2026, 1, 1, 10, tzinfo=UTC), "max": datetime(2026, 1, 1, 9)},
            "above its max",
        ),
    ],
)
def test_bounds_whose_ends_do_not_go_together_are_refused(
    arguments: Mapping[str, object], match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        Bounds(**arguments)  # pyright: ignore[reportArgumentType]


def test_bounds_of_a_naive_and_an_aware_datetime_are_compared_as_utc() -> None:
    assert Bounds(min=datetime(2026, 1, 1, 8), max=datetime(2026, 1, 1, 8, 0, 1, tzinfo=UTC))
    with pytest.raises(ValueError, match="above its max"):
        Bounds(min=datetime(2026, 1, 1, 8, 0, 1), max=datetime(2026, 1, 1, 8, tzinfo=UTC))


def test_bounds_of_one_zone_in_the_hour_the_clocks_repeat_are_compared_as_moments() -> None:
    # on 2026-10-25 Warsaw goes back from 03:00 to 02:00: 02:30 the second time (fold 1) is later
    # than 02:45 the first time, though its wall clock is earlier
    warsaw = ZoneInfo("Europe/Warsaw")
    first = datetime(2026, 10, 25, 2, 45, tzinfo=warsaw)
    second = datetime(2026, 10, 25, 2, 30, tzinfo=warsaw, fold=1)
    assert Bounds(min=first, max=second).max == second
    with pytest.raises(ValueError, match="above its max"):
        Bounds(min=second, max=first)


def test_a_whole_bound_too_large_for_a_float_is_a_bound() -> None:
    huge = 10**400
    assert Bounds(max=huge).max == huge
    assert Bounds(min=-huge, max=0.5).min == -huge

    class Huge(State):
        count: Annotated[int, Bounds(min=-huge, max=huge)] = 0

    assert bind_form(Huge, {"count": str(huge)}) == Huge(count=huge)
    assert refused(Huge, {"count": str(huge + 1)}) == {
        "count": f"Enter a value of at most {number(huge)}"
    }
    assert refused(Huge, {"count": str(-huge - 1)}) == {
        "count": f"Enter a value of at least {number(-huge)}"
    }
    assert 'max="1' + "0" * 400 + '"' in html_of(Huge, {"count": "Count"})["count"]


# -- misplaced markers


def test_a_marker_in_a_place_it_does_not_fit_is_a_type_error() -> None:
    class Number(State):
        count: Annotated[int, Length(max=3)]

    class Texts_(State):
        words: Annotated[Sequence[str], Length(max=3)]

    class Choice(State):
        pick: Annotated[str | None, Length(max=3)]
        flag: Annotated[bool, Bounds(min=0, max=1)] = False

    class Word(State):
        word: Annotated[str, Bounds(min=1, max=2)]

    class Many(State):
        counts: Annotated[Sequence[int], Bounds(min=1)]

    class Wrong(State):
        count: Annotated[int, Bounds(min=1.5)]

    class Date(State):
        day: Annotated[date, Bounds(min=datetime(2026, 1, 1))]

    class Moment(State):
        at: Annotated[datetime, Bounds(min=date(2026, 1, 1))]

    class Clock(State):
        at: Annotated[time, Bounds(min=1)]

    class Twice(State):
        name: Annotated[Annotated[str, Length(max=3)], Length(max=4)]

    class TwiceOptional(State):
        count: Annotated[Annotated[int | None, Bounds(min=1)], Bounds(max=3)] = None

    class Bare(State):
        name: Annotated[str, Length]

    class BareAliased(State):
        count: _BareBounds

    class BareInside(State):
        name: Annotated[_BareLength, Alias("n")] = ""

    for kind, match in (
        (Bare, "the class Length"),
        (BareAliased, "the class Bounds"),
        (BareInside, "the class Length"),
        (Number, "not a single text"),
        (Texts_, "not a single text"),
        (Word, "not a single number"),
        (Many, "not a single number"),
        (Wrong, "not of the kind"),
        (Date, "not of the kind"),
        (Moment, "not of the kind"),
        (Clock, "not of the kind"),
        (Twice, "more than once"),
        (TwiceOptional, "more than once"),
    ):
        with pytest.raises(TypeError, match=match):
            field_shapes(kind)

    # a flag has no bounds, and the choice is no text
    with pytest.raises(TypeError, match="not a single number"):
        field_shapes(Choice)


def test_the_kinds_a_bound_may_have_are_those_of_the_field() -> None:
    class Fine(State):
        whole: Annotated[int, Bounds(max=3)] = 0
        real: Annotated[float, Bounds(min=0, max=0.5)] = 0.0
        day: Annotated[date, Bounds(min=date(2026, 1, 1))] = date(2026, 1, 2)
        at: Annotated[datetime, Bounds(min=datetime(2026, 1, 1))] = datetime(2026, 1, 2, tzinfo=UTC)
        secret: Annotated[str, Sensitive, Length(min=8)] = "12345678"

    assert [shape.length is not None for shape in field_shapes(Fine)] == [False] * 4 + [True]


# -- bind_form


def test_a_text_outside_its_length_is_refused_with_the_limit_in_the_message() -> None:
    assert refused(Limited, {"name": "a"}) == {"name": "Characters: at least 2"}
    assert refused(Limited, {"name": "abcdef"}) == {"name": "Characters: at most 5"}
    assert refused(Limited, {"name": "ab", "note": "x" * 11}) == {"note": "Characters: at most 10"}
    assert refused(Limited, {"name": "ab", "other": "abcd"}) == {"other": "Characters: at most 3"}
    assert isinstance(bind_form(Limited, {"name": "ab"}), Limited)
    assert isinstance(bind_form(Limited, {"name": "abcde"}), Limited)


def test_a_line_break_of_a_text_area_counts_as_one_character() -> None:
    # a text area sends "\r\n", the browser counts one character for it
    class Poem(State):
        text: Annotated[str, Length(max=5)]

    assert isinstance(bind_form(Poem, {"text": "ab\r\ncd"}), Poem)
    assert isinstance(bind_form(Poem, {"text": "a\r\nb\r\nc"}), Poem)
    assert refused(Poem, {"text": "ab\r\ncde"}) == {"text": "Characters: at most 5"}
    # a lone "\r" or "\n" is one character already
    assert refused(Poem, {"text": "abc\n\nd"}) == {"text": "Characters: at most 5"}

    class Longer(State):
        text: Annotated[str, Length(min=5)]

    assert isinstance(bind_form(Longer, {"text": "a\r\nb\r\nc"}), Longer)
    assert refused(Longer, {"text": "a\r\nb\r\n"}) == {"text": "Characters: at least 5"}


def test_a_blank_text_is_absent_before_its_length_is_checked() -> None:
    assert refused(Limited, {"name": "  "}) == {"name": "Enter a value"}
    result = bind_form(Limited, {"name": "ab", "note": "   "})
    assert isinstance(result, Limited)
    assert result.note is None


def test_a_value_outside_its_bounds_is_refused_with_the_bound_in_the_message() -> None:
    assert refused(Limited, {"name": "ab", "count": "0"}) == {
        "count": "Enter a value of at least 1"
    }
    assert refused(Limited, {"name": "ab", "count": "10"}) == {
        "count": "Enter a value of at most 9"
    }
    assert refused(Limited, {"name": "ab", "ratio": "1.6"}) == {
        "ratio": "Enter a value of at most 1.5"
    }
    assert refused(Limited, {"name": "ab", "ratio": "-0.1"}) == {
        "ratio": "Enter a value of at least 0"
    }
    assert refused(Limited, {"name": "ab", "day": "2025-12-31"}) == {
        "day": "Enter 2026-01-01 or later"
    }
    assert refused(Limited, {"name": "ab", "day": "2027-01-01"}) == {
        "day": "Enter 2026-12-31 or earlier"
    }
    assert refused(Limited, {"name": "ab", "clock": "07:59"}) == {"clock": "Enter 08:00 or later"}
    assert refused(Limited, {"name": "ab", "clock": "17:30:16"}) == {
        "clock": "Enter 17:30:15 or earlier"
    }
    ends = {"name": "ab", "count": "9", "ratio": "1.5", "day": "2026-12-31", "clock": "17:30:15"}
    assert isinstance(bind_form(Limited, ends), Limited)
    assert isinstance(bind_form(Limited, {**ends, "count": "1", "day": "2026-01-01"}), Limited)


def test_a_missing_optional_value_is_not_checked_against_its_bounds() -> None:
    assert isinstance(bind_form(Limited, {"name": "ab"}), Limited)


def test_the_bounds_of_a_datetime_are_compared_as_moments() -> None:
    # the naive bound is UTC: 08:00Z; the form is read in the zone of the formats
    assert refused(Limited, {"name": "ab", "moment": "2026-01-01T07:59"}) == {
        "moment": "Enter 2026-01-01 08:00 UTC or later"
    }
    assert refused(Limited, {"name": "ab", "moment": "2026-01-01T18:01"}) == {
        "moment": "Enter 2026-01-01 18:00 UTC or earlier"
    }
    assert isinstance(bind_form(Limited, {"name": "ab", "moment": "2026-01-01T08:00"}), Limited)
    assert isinstance(bind_form(Limited, {"name": "ab", "moment": "2026-01-01T18:00"}), Limited)


@pytest.mark.asyncio
async def test_the_bounds_of_a_datetime_are_read_in_the_time_zone_of_the_formats() -> None:
    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        # 08:30 in Warsaw is 07:30Z, before the bound of 08:00Z
        assert refused(Limited, {"name": "ab", "moment": "2026-01-01T08:30"}) == {
            "moment": "Enter 2026-01-01 09:00 UTC+01:00 or later"
        }
        assert isinstance(bind_form(Limited, {"name": "ab", "moment": "2026-01-01T09:00"}), Limited)
        assert isinstance(bind_form(Limited, {"name": "ab", "moment": "2026-01-01T19:00"}), Limited)
        assert refused(Limited, {"name": "ab", "moment": "2026-01-01T19:01"}) == {
            "moment": "Enter 2026-01-01 19:00 UTC+01:00 or earlier"
        }


class Span(State):
    at: Annotated[
        datetime,
        Bounds(min=datetime(2026, 1, 1, tzinfo=UTC), max=datetime(2026, 12, 31, tzinfo=UTC)),
    ]


class Before(State):
    at: Annotated[datetime, Bounds(max=datetime(2026, 1, 1, tzinfo=UTC))]


class After(State):
    at: Annotated[datetime, Bounds(min=datetime(2026, 1, 1, tzinfo=UTC))]


def test_a_datetime_at_the_ends_of_the_calendar_is_compared_with_its_bounds() -> None:
    # in UTC the first is in the year 0 and the second in the year 10000, which no datetime holds
    early = "0001-01-01T00:00:00+14:00"
    late = "9999-12-31T23:59:59-14:00"
    # the min is checked first: a value above the max is too large, never too small
    assert refused(Span, {"at": early}) == {"at": "Enter 2026-01-01 00:00 UTC or later"}
    assert refused(Span, {"at": late}) == {"at": "Enter 2026-12-31 00:00 UTC or earlier"}
    assert bind_form(Before, {"at": early}) == Before(at=datetime.fromisoformat(early))
    assert bind_form(After, {"at": late}) == After(at=datetime.fromisoformat(late))


@pytest.mark.asyncio
async def test_a_datetime_at_the_start_of_the_calendar_in_the_zone_of_the_formats_is_compared() -> (
    None
):
    # the first wall clock of the calendar in Tokyo is a moment in the year 0 in UTC
    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo", zone_shown=False)):
        assert refused(Span, {"at": "0001-01-01T00:00"}) == {
            "at": "Enter 2026-01-01 09:00 or later"
        }
        bound = bind_form(Before, {"at": "0001-01-01T00:00"})
        assert isinstance(bound, Before)
        assert bound.at.replace(tzinfo=None) == datetime(1, 1, 1)


def test_a_float_bound_is_written_with_every_decimal_it_has() -> None:
    class Tiny(State):
        ratio: Annotated[float, Bounds(min=1e-12, max=0.30000000000000004)]

    assert refused(Tiny, {"ratio": "0"}) == {"ratio": "Enter a value of at least 0.000000000001"}
    assert refused(Tiny, {"ratio": "0.3000000000000001"}) == {
        "ratio": "Enter a value of at most 0.30000000000000004"
    }


@pytest.mark.asyncio
async def test_a_float_bound_with_every_decimal_follows_the_formats_of_the_context() -> None:
    class Tiny(State):
        ratio: Annotated[float, Bounds(min=1e-12)]

    async with ctx.scope("test", Formats(decimal_mark=",")):
        assert refused(Tiny, {"ratio": "0"}) == {
            "ratio": "Enter a value of at least 0,000000000001"
        }


@pytest.mark.asyncio
async def test_a_bound_is_written_in_the_formats_of_the_context() -> None:
    async with ctx.scope("test", Formats(decimal_mark=",", date_order="dmy", date_mark=".")):
        assert refused(Limited, {"name": "ab", "ratio": "2"}) == {
            "ratio": "Enter a value of at most 1,5"
        }
        assert refused(Limited, {"name": "ab", "day": "2025-01-01"}) == {
            "day": "Enter 01.01.2026 or later"
        }


def test_the_messages_come_from_a_verifier_then_the_call_then_the_texts() -> None:
    class Shout(State):
        word: Annotated[str, Length(max=3), Verifier(_no_shouting)]
        count: Annotated[int, Bounds(max=3), Verifier(_shout_count)] = 1

    # a text outside its length is refused before the verifiers run
    assert refused(Shout, {"word": "ABCD"}) == {"word": "Characters: at most 3"}
    assert refused(Shout, {"word": "ABC"}) == {"word": "No shouting"}
    assert refused(Shout, {"word": "abcd"}, messages={"word": "Too long"}) == {"word": "Too long"}
    assert refused(Shout, {"word": "ab", "count": "9"}, messages={"count": "Too many"}) == {
        "count": "Too many"
    }
    # the verifiers run before the bounds check
    assert refused(Shout, {"word": "ab", "count": "2"}) == {"count": "Not two"}
    assert refused(Shout, {"word": "ab", "count": "9"}) == {"count": "Enter a value of at most 3"}


def _shout_count(value: int) -> int:
    if value == 2:
        raise FieldError("Not two")

    return value


@pytest.mark.asyncio
async def test_the_texts_of_the_limits_are_those_of_the_context() -> None:
    words = Texts(
        binding=BindingText(
            too_short="Min {count}",
            too_long="Max {count}",
            too_small="From {min}",
            too_large="To {max}",
            too_early="Since {min}",
            too_late="Until {max}",
        )
    )
    async with ctx.scope("test", words):
        assert refused(Limited, {"name": "a"}) == {"name": "Min 2"}
        assert refused(Limited, {"name": "abcdef"}) == {"name": "Max 5"}
        assert refused(Limited, {"name": "ab", "count": "0"}) == {"count": "From 1"}
        assert refused(Limited, {"name": "ab", "count": "10"}) == {"count": "To 9"}
        assert refused(Limited, {"name": "ab", "ratio": "2"}) == {"ratio": "To 1.5"}
        assert refused(Limited, {"name": "ab", "day": "2025-12-31"}) == {"day": "Since 2026-01-01"}
        assert refused(Limited, {"name": "ab", "day": "2027-01-01"}) == {"day": "Until 2026-12-31"}
        assert refused(Limited, {"name": "ab", "clock": "07:00"}) == {"clock": "Since 08:00"}
        assert refused(Limited, {"name": "ab", "clock": "18:00"}) == {"clock": "Until 17:30:15"}
        assert refused(Limited, {"name": "ab", "moment": "2026-01-01T07:00"}) == {
            "moment": "Since 2026-01-01 08:00 UTC"
        }
        assert refused(Limited, {"name": "ab", "moment": "2026-01-02T07:00"}) == {
            "moment": "Until 2026-01-01 18:00 UTC"
        }


@pytest.mark.asyncio
async def test_a_time_bound_is_written_on_the_clock_of_the_formats() -> None:
    # 24 hours by default, and with its seconds when it has some
    assert refused(Limited, {"name": "ab", "clock": "07:59"}) == {"clock": "Enter 08:00 or later"}
    assert refused(Limited, {"name": "ab", "clock": "17:31"}) == {
        "clock": "Enter 17:30:15 or earlier"
    }

    class Night(State):
        at: Annotated[time, Bounds(min=time(0, 30), max=time(12, 0, 5))]

    async with ctx.scope("test", Formats(clock="12h")):
        assert refused(Limited, {"name": "ab", "clock": "07:59"}) == {
            "clock": "Enter 8:00 AM or later"
        }
        assert refused(Limited, {"name": "ab", "clock": "17:31"}) == {
            "clock": "Enter 5:30:15 PM or earlier"
        }
        # midnight and noon are 12 on a 12-hour clock
        assert refused(Night, {"at": "00:00"}) == {"at": "Enter 12:30 AM or later"}
        assert refused(Night, {"at": "13:00"}) == {"at": "Enter 12:00:05 PM or earlier"}
        # what the control writes is the time of the form, which knows no clock
        html = html_of(Limited, LIMITED_WORDS)["clock"]
        assert 'min="08:00"' in html
        assert 'max="17:30:15"' in html

    async with ctx.scope("test", Formats(clock="24h", time_zone="Asia/Tokyo")):
        # a time of day has no time zone: the zone of the formats does not move it
        assert refused(Night, {"at": "00:00"}) == {"at": "Enter 00:30 or later"}
        assert refused(Night, {"at": "13:00"}) == {"at": "Enter 12:00:05 or earlier"}


def test_the_texts_of_the_limits_name_their_placeholders_and_no_other() -> None:
    for field, placeholders in (
        ("too_short", ("count",)),
        ("too_long", ("count",)),
        ("too_small", ("min",)),
        ("too_large", ("max",)),
        ("too_early", ("min",)),
        ("too_late", ("max",)),
        ("hint_length_min", ("min",)),
        ("hint_length_max", ("max",)),
        ("hint_length_range", ("min", "max")),
        ("hint_length_exact", ("count",)),
        ("hint_number_min", ("min",)),
        ("hint_number_max", ("max",)),
        ("hint_number_range", ("min", "max")),
        ("hint_earliest", ("min",)),
        ("hint_latest", ("max",)),
        ("hint_period", ("min", "max")),
    ):
        every: str = " ".join("{" + placeholder + "}" for placeholder in placeholders)
        assert getattr(BindingText(**{field: every}), field) == every

        with pytest.raises(ValidationError, match=field):
            BindingText(**{field: "No placeholder"})

        with pytest.raises(ValidationError, match=field):
            BindingText(**{field: every + " {other}"})

        # a text of a range uses both of its ends
        if len(placeholders) > 1:
            for placeholder in placeholders:
                with pytest.raises(ValidationError, match=field):
                    BindingText(**{field: "{" + placeholder + "}"})


# -- strip


def test_strip_removes_the_whitespace_around_a_text_before_its_length_is_checked() -> None:
    class Names(State):
        name: Annotated[str, Length(min=3)]
        tags: Sequence[str] = ()
        secret: Annotated[str, Sensitive] = ""
        count: int = 0

    sent = {"name": "  abc  ", "tags": [" a ", "b  "], "secret": "  hush  "}
    kept = bind_form(Names, sent)
    assert isinstance(kept, Names)
    assert (kept.name, kept.tags, kept.secret) == ("  abc  ", (" a ", "b  "), "  hush  ")

    stripped = bind_form(Names, sent, strip=True)
    assert isinstance(stripped, Names)
    assert (stripped.name, stripped.tags) == ("abc", ("a", "b"))
    # a secret is never stripped
    assert stripped.secret == "  hush  "
    assert refused(Names, {"name": "  ab  "}, strip=True) == {"name": "Characters: at least 3"}
    assert isinstance(bind_form(Names, {"name": "  ab  "}), Names)


def test_a_password_has_a_length_and_is_never_stripped() -> None:
    class Login(State):
        password: Annotated[str, Sensitive, Length(min=4)]

    assert refused(Login, {"password": "abc"}, strip=True) == {"password": "Characters: at least 4"}
    result = bind_form(Login, {"password": " abc "}, strip=True)
    assert isinstance(result, Login)
    assert result.password == " abc "


def test_a_multi_line_text_is_read_back_by_form_values() -> None:
    class Letter(State):
        body: Annotated[str, Length(max=20), Control(lines=3)]

    letter = Letter(body="one\ntwo\r\nthree")
    values = form_values(letter)

    assert values == {"body": ("one\ntwo\r\nthree",)}
    assert bind_form(Letter, values) == letter
    html = render(ui.fields_of(Letter, labels={"body": "Body"}, value=letter)["body"])
    assert "<textarea" in html
    assert "one\ntwo\r\nthree" in html


# -- the controls


def html_of(kind: type[State], labels: Mapping[str, str | FieldText], /, **arguments: object):
    fields = ui.fields_of(kind, labels=labels, **arguments)  # pyright: ignore[reportArgumentType]
    return {name: render(node) for name, node in fields.items()}


def test_the_limits_reach_the_controls() -> None:
    html = html_of(Limited, LIMITED_WORDS)

    assert 'minlength="2"' in html["name"]
    # the most a text may have is said by ``bind_form``, not cut by the browser
    assert "maxlength" not in html["name"]
    assert "maxlength" not in html["other"]
    assert "maxlength" not in html["note"]
    assert refused(Limited, {"name": "abcdef"}) == {"name": "Characters: at most 5"}
    assert 'min="1"' in html["count"]
    assert 'max="9"' in html["count"]
    assert 'min="0.0"' in html["ratio"]
    assert 'max="1.5"' in html["ratio"]
    assert 'min="2026-01-01"' in html["day"]
    assert 'max="2026-12-31"' in html["day"]
    assert 'min="08:00"' in html["clock"]
    assert 'max="17:30:15"' in html["clock"]
    # a bound with seconds needs the step of a second
    assert 'step="1"' in html["clock"]
    assert 'min="2026-01-01" max="2026-01-01"' in html["moment"]
    assert 'min="08:00" max="18:00"' in html["moment"]
    assert "step" not in html["moment"]


def test_a_time_with_seconds_shown_or_bounding_gets_the_step_of_a_second() -> None:
    class Times(State):
        clock: time = time(8, 0)
        moment: Annotated[
            datetime,
            Bounds(
                min=datetime(2026, 1, 1, tzinfo=UTC),
                max=datetime(2026, 1, 1, 18, 0, 30, tzinfo=UTC),
            ),
        ] = datetime(2026, 1, 1, tzinfo=UTC)
        free: datetime | None = None

    words: Mapping[str, str | FieldText] = {"clock": "Clock", "moment": "M", "free": "F"}
    assert 'max="18:00:30"' in html_of(Times, words)["moment"]
    assert 'step="1"' in html_of(Times, words)["moment"]
    assert "step" not in html_of(Times, words)["clock"]
    typed = html_of(Times, words, value={"clock": "09:30:15", "moment": "2026-01-01T08:00:05"})
    assert 'step="1"' in typed["clock"]
    # one half of a moment too
    half = html_of(Times, words, value={"free-time": "09:30:15"})["free"]
    assert 'value="09:30:15" step="1"' in half
    assert "step" not in html_of(Times, words, value={"free-time": "09:30"})["free"]
    # a time the browser writes with seconds of zero has none to step through
    assert "step" not in html_of(Times, words, value={"clock": "09:30:00"})["clock"]
    # a submitted text which is no time is shown as it was typed, without a step
    assert "step" not in html_of(Times, words, value={"clock": "half past 9:30:15"})["clock"]


def test_a_text_area_has_the_rows_the_limits_and_the_wiring_of_an_input() -> None:
    class Review(State):
        body: Annotated[str, Length(min=3, max=50), Control(lines=6)] = ""
        title: str = "x"

    html = html_of(
        Review,
        {"body": FieldText(label="Body", hint="Say it", placeholder="Here"), "title": "T"},
        value={"body": "hello", "title": "t"},
        errors={"body": "Too short"},
    )["body"]

    assert "<textarea" in html
    assert 'rows="6"' in html
    assert 'name="body"' in html
    assert 'id="pv-body"' in html
    assert 'minlength="3"' in html
    assert "maxlength" not in html
    assert 'placeholder="Here"' in html
    assert ">hello</textarea>" in html
    assert "Say it" not in html
    assert "Too short" in html
    assert 'aria-describedby="pv-body-error"' in html
    assert "required" not in html
    assert "required" in html_of(Limited, LIMITED_WORDS)["name"]

    class Required(State):
        body: Annotated[str, Control(lines=2)]

    assert "required" in html_of(Required, {"body": "B"})["body"]
    assert "<input" in html_of(Review, {"body": "B", "title": "T"})["title"]


def test_a_counter_is_shown_only_where_the_control_of_a_field_asks_for_it() -> None:
    class Counted(State):
        title: Annotated[str, Length(max=40), Control(counter=True)] = "Hi"
        body: Annotated[str | None, Length(max=2000), Control(lines=2, counter=True)] = None
        plain: Annotated[str, Length(max=40)] = ""

    html = html_of(Counted, {"title": "T", "body": "B", "plain": "P"})
    assert ">2 / 40</span>" in html["title"]
    assert f">0 / {number(2000)}</span>" in html["body"]
    assert 'data-counter="pv-body-count"' in html["body"]
    assert "maxlength" not in html["title"]
    assert "counter" not in html["plain"]


def test_a_counter_counts_as_the_length_of_the_binding() -> None:
    class Short(State):
        text: Annotated[str, Length(max=4), Control(lines=2, counter=True)] = ""

    # an emoji is two characters, as in a browser, and a line break of a form one
    for text, count, taken in (
        ("\U0001f600ab", 4, True),
        ("a\r\nbc", 4, True),
        ("abcde", 5, False),
        ("\U0001f600\U0001f600a", 5, False),
    ):
        fields = ui.fields_of(Short, labels={"text": "T"}, value={"text": [text]})
        assert f">{count} / 4</span>" in render(fields["text"])
        assert isinstance(bind_form(Short, {"text": [text]}), Short) is taken


def test_a_counter_without_a_limit_or_on_another_control_is_refused() -> None:
    class Endless(State):
        value: Annotated[str, Control(counter=True)] = ""

    class Least(State):
        value: Annotated[str, Length(min=3), Control(counter=True)] = ""

    class Number(State):
        value: Annotated[int, Control(counter=True)] = 1

    class Flag(State):
        value: Annotated[bool, Control(counter=True)] = False

    class Choice(State):
        value: Annotated[Literal["a", "b"], Control(counter=True)] = "a"

    class Secret(State):
        value: Annotated[str, Sensitive, Length(max=9), Control(counter=True)] = ""

    for kind in (Endless, Least):
        with pytest.raises(TypeError, match="no Length with a max"):
            ui.fields_of(kind, labels={"value": "V"})

    for kind in (Number, Flag, Choice, Secret):
        with pytest.raises(TypeError, match="counter"):
            ui.fields_of(kind, labels={"value": "V"})


def test_the_id_of_a_counter_is_one_the_check_of_duplicates_knows() -> None:
    class Clash(State):
        body: Annotated[str, Length(max=9), Control(counter=True)] = ""
        other: Annotated[str, Alias("body-count")] = ""

    with pytest.raises(MarkupError, match="body-count"):
        ui.fields_of(Clash, labels={"body": "B", "other": "O"})


def test_a_text_area_writes_the_ids_the_check_of_duplicates_knows() -> None:
    class Clash(State):
        body: Annotated[str, Control(lines=2)] = ""
        other: Annotated[str, Alias("body-hint")] = ""

    with pytest.raises(MarkupError, match="body-hint"):
        ui.fields_of(Clash, labels={"body": "B", "other": "O"})


@pytest.mark.parametrize(
    ("arguments", "match"),
    [
        ({"lines": 0}, r"\.lines failed: The lines of a Control are at least 1"),
        ({"lines": -1}, r"\.lines failed: The lines of a Control are at least 1"),
        ({"lines": True}, r"\.lines failed: 'bool'"),
        ({"lines": 2.5}, r"\.lines failed: 'float'"),
        ({"autocomplete": " "}, r"\.autocomplete failed: The autocomplete of a Control is not"),
        ({"autocomplete": ""}, r"\.autocomplete failed: The autocomplete of a Control is not"),
        ({"autocomplete": 3}, r"\.autocomplete failed: 'int'"),
        ({"picker": "none"}, r"\.picker failed: "),
        ({"picker": True}, r"\.picker failed: "),
    ],
)
def test_a_control_with_a_field_which_breaks_its_rule_is_refused_by_haiway(
    arguments: Mapping[str, object], match: str
) -> None:
    with pytest.raises(ValidationError, match=match):
        Control(**arguments)  # pyright: ignore[reportArgumentType]


def test_a_control_has_no_autofocus_which_is_chosen_by_the_call() -> None:
    assert [attribute.name for attribute in Control.__FIELDS__] == [
        "lines",
        "autocomplete",
        "picker",
        "counter",
    ]
    with pytest.raises(TypeError):
        Control(autofocus=True)  # pyright: ignore[reportCallIssue]


def test_a_control_may_hold_any_of_its_settings_together_or_none() -> None:
    assert Control(lines=1).lines == 1
    assert Control(autocomplete="email").autocomplete == "email"
    both = Control(lines=2, autocomplete="street-address")
    assert (both.lines, both.autocomplete) == (2, "street-address")
    # nothing set changes nothing
    assert Control() == Control(lines=None, autocomplete=None, picker=None)


def _all_labelled(kind: type[State], /, **given: str | FieldText) -> Mapping[str, str | FieldText]:
    return {attribute.name: "L" for attribute in kind.__FIELDS__} | given


def test_a_control_which_its_control_cannot_take_is_a_type_error_where_the_control_is_chosen() -> (
    None
):
    class Secret(State):
        word: Annotated[str, Sensitive, Control(lines=2)] = ""

    class Number(State):
        count: Annotated[int, Control(lines=2)] = 0

    class Ident(State):
        ident: Annotated[UUID | None, Control(lines=2)] = None

    class Day(State):
        day: Annotated[date | None, Control(lines=2, autocomplete="bday")] = None

    class Pick(State):
        pick: Annotated[Literal["a", "b"], Control(lines=2)] = "a"

    class Many(State):
        words: Annotated[Sequence[str], Control(lines=2)] = ()

    class Flag(State):
        on: Annotated[bool, Control(autocomplete="off")] = False

    class Group(State):
        picks: Annotated[Sequence[Literal["a", "b"]], Control(autocomplete="off")] = ()

    class Tags(State):
        tags: Annotated[Sequence[str], Control(autocomplete="off")] = ()

    class Clock(State):
        at: Annotated[time, Control(picker="calendar")] = time(8, 0)

    class Moments(State):
        at: Annotated[Sequence[datetime], Control(picker="native")] = ()

    class Area(State):
        body: Annotated[str, Control(lines=2, picker="calendar")] = ""

    class Days(State):
        days: Annotated[Sequence[date], Control(picker="calendar")] = ()

    class Check(State):
        on: Annotated[bool, Control(picker="calendar")] = False

    options = FieldText(label="L", options=["a", "b"])
    for kind, labels, match in (
        (Clock, {}, "Clock.at has a Control with picker, which an input does not take"),
        (Moments, {}, "Moments.at has a Control with picker, which a list of values does not take"),
        (Area, {}, "Area.body has a Control with picker, which a text area does not take"),
        (Days, {}, "Days.days has a Control with picker, which a list of values does not take"),
        (Check, {}, "Check.on has a Control with picker, which a checkbox does not take"),
        (Secret, {}, "Secret.word has a Control with lines, which a password does not take"),
        (Number, {}, "Number.count has a Control with lines, which an input does not take"),
        (Ident, {}, "Ident.ident has a Control with lines, which an input does not take"),
        (Day, {}, "Day.day has a Control with lines, which an input does not take"),
        (Pick, {}, "Pick.pick has a Control with lines, which a select does not take"),
        (
            Many,
            {"words": options},
            "Many.words has a Control with lines, which a group of checkboxes does not take",
        ),
        (Flag, {}, "Flag.on has a Control with autocomplete, which a checkbox does not take"),
        (Group, {}, "Group.picks has a Control with autocomplete, which a group of checkboxes"),
        (Tags, {"tags": options}, "Tags.tags has a Control with autocomplete, which a group"),
    ):
        with pytest.raises(TypeError, match=match):
            ui.fields_of(kind, labels=_all_labelled(kind, **labels))

        with pytest.raises(TypeError, match=match):
            ui.model_form(kind, endpoint="/k", labels=_all_labelled(kind, **labels))

        # ``bind_form`` and ``form_values`` do not read a ``Control``
        assert field_shapes(kind)[0].control is not None
        built = kind()  # pyright: ignore[reportCallIssue]
        assert bind_form(kind, form_values(built)) == built


def test_a_control_with_a_picker_writes_the_calendar_of_a_datetime_field() -> None:
    first, last = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 12, 31, tzinfo=UTC)

    class Plan(State):
        due: Annotated[datetime | None, Bounds(min=first, max=last), Control(picker="calendar")]

    html = html_of(Plan, {"due": FieldText(label="Due", hint="Soon")}, value={"due-time": "08:05"})
    assert html["due"] == render(
        ui.datetime_field(
            "Due",
            name="due",
            value={"due-time": "08:05"},
            hint="Soon",
            min=first,
            max=last,
            required=True,
            picker="calendar",
        )
    )


@pytest.mark.parametrize("day", [None, date(2026, 3, 10)])
def test_a_control_with_a_picker_writes_the_calendar_of_a_date_field(day: date | None) -> None:
    class Plan(State):
        due: Annotated[
            date | None,
            Bounds(min=date(2026, 1, 1), max=date(2026, 12, 31)),
            Control(picker="calendar", autocomplete="off"),
        ] = None
        plain: Annotated[date | None, Control(picker="native")] = None

    html = html_of(
        Plan, {"due": FieldText(label="Due", hint="Soon"), "plain": "Plain"}, value=Plan(due=day)
    )
    assert html["due"] == render(
        ui.date_field(
            "Due",
            name="due",
            value=day,
            hint="Soon",
            min=date(2026, 1, 1),
            max=date(2026, 12, 31),
            autocomplete="off",
            picker="calendar",
        )
    )
    assert html["plain"] == render(ui.date_field("Plain", name="plain"))
    form = render(
        ui.model_form(Plan, endpoint="/p", labels={"due": "Due", "plain": "Plain"}, id="plan")
    )
    assert form.count('role="grid"') == 1
    assert 'popovertarget="plan-due-calendar"' in form


def test_the_ids_of_a_calendar_belong_to_its_field() -> None:
    class Clash(State):
        due: Annotated[date | None, Control(picker="calendar")] = None
        other: Annotated[str, Alias("due-calendar")] = ""

    with pytest.raises(MarkupError, match="due-calendar"):
        ui.fields_of(Clash, labels={"due": "D", "other": "O"})


def test_a_control_given_twice_is_a_type_error_everywhere() -> None:
    class Twice(State):
        name: Annotated[str, Control(lines=2), Control(autocomplete="name")] = ""

    with pytest.raises(TypeError, match="Control more than once"):
        field_shapes(Twice)
    with pytest.raises(TypeError, match="Control more than once"):
        bind_form(Twice, {})
    with pytest.raises(TypeError, match="Control more than once"):
        form_values(Twice())
    with pytest.raises(TypeError, match="Control more than once"):
        ui.fields_of(Twice, labels={"name": "L"})


class Inputs(State):
    text: Annotated[str, Control(autocomplete="name")] = ""
    secret: Annotated[str, Sensitive, Control(autocomplete="new-password")] = ""
    count: Annotated[int, Control(autocomplete="off")] = 0
    ratio: float = 0.0
    day: Annotated[date | None, Control(autocomplete="bday")] = None
    clock: time = time(8, 0)
    moment: datetime = datetime(2026, 1, 1, tzinfo=UTC)
    ident: Annotated[UUID | None, Control(autocomplete="off")] = None
    area: Annotated[str, Control(lines=2, autocomplete="street-address")] = ""
    pick: Annotated[Literal["a", "b"], Control(autocomplete="off")] = "a"
    keyed: Annotated[str, Alias("keyed-name")] = ""
    offered: str = "x"
    flag: Annotated[bool, Control()] = False
    picks: Annotated[Sequence[Literal["a", "b"]], Control()] = ()
    tags: Sequence[str] = ()


def _inputs_labelled() -> Mapping[str, str | FieldText]:
    options = FieldText(label="L", options=["x", "y"])
    return _all_labelled(Inputs, offered=options, tags=options)


# every field of ``Inputs`` whose control takes the focus, and the tag of that control
FOCUSABLE: Mapping[str, str] = {
    "text": "<input",
    "secret": "<input",
    "count": "<input",
    "ratio": "<input",
    "day": "<input",
    "clock": "<input",
    "moment": "<input",
    "ident": "<input",
    "area": "<textarea",
    "pick": "<select",
    "keyed": "<input",
    "offered": "<select",
}


def test_a_control_fits_the_inputs_the_text_area_and_the_selects() -> None:
    assert field_shapes(Inputs)[0].control is not None
    html = html_of(Inputs, _inputs_labelled())
    for name in ("text", "secret", "count", "day", "ident", "area"):
        assert "autocomplete=" in html[name]

    assert "<select" in html["pick"]
    assert 'autocomplete="off"' in html["pick"]
    # a ``Control`` with nothing set fits any control, and writes nothing
    assert "autocomplete" not in html["flag"]
    assert "autocomplete" not in html["picks"]
    # no control takes the focus unless the call names one
    assert not any("autofocus" in written for written in html.values())


@pytest.mark.parametrize("name", list(FOCUSABLE))
def test_autofocus_names_the_one_control_which_takes_the_focus(name: str) -> None:
    html = html_of(Inputs, _inputs_labelled(), autofocus=name)

    assert FOCUSABLE[name] in html[name]
    assert html[name].count(" autofocus") == 1
    assert [field for field, written in html.items() if "autofocus" in written] == [name]


def test_autofocus_names_a_field_by_its_name_or_its_form_key() -> None:
    by_key = html_of(Inputs, _inputs_labelled(), autofocus="keyed-name")

    assert by_key == html_of(Inputs, _inputs_labelled(), autofocus="keyed")
    assert "autofocus" in by_key["keyed"]
    assert 'name="keyed-name"' in by_key["keyed"]


def test_a_model_form_gives_the_focus_to_the_control_autofocus_names() -> None:
    html = render(
        ui.model_form(
            Inputs, endpoint="/k", labels=_inputs_labelled(), autofocus="area", id="inputs"
        )
    )

    assert html.count(" autofocus") == 1
    assert '<textarea id="inputs-area"' in html
    assert html.index(" autofocus") > html.index('<textarea id="inputs-area"')
    assert html.index(" autofocus") < html.index("</textarea>")
    assert "autofocus" not in render(
        ui.model_form(Inputs, endpoint="/k", labels=_inputs_labelled())
    )


def test_the_summary_of_a_refused_model_form_comes_before_the_control_autofocus_names() -> None:
    refused = render(
        ui.model_form(
            Inputs,
            endpoint="/k",
            labels=_inputs_labelled(),
            errors=FormErrors(fields={"area": "Too short"}),
            autofocus="area",
            id="inputs",
        )
    )
    # the summary takes the focus: its autofocus is the first, before the named control's
    assert refused.count(" autofocus") == 2
    assert refused.index(" autofocus") < refused.index('<textarea id="inputs-area"')

    # a refusal of the form alone has no summary, and leaves the focus on the named control
    alone = render(
        ui.model_form(
            Inputs,
            endpoint="/k",
            labels=_inputs_labelled(),
            errors=FormErrors(fields={}, form="Try again later"),
            autofocus="area",
            id="inputs",
        )
    )
    assert alone.count(" autofocus") == 1
    assert alone.index(" autofocus") > alone.index('<textarea id="inputs-area"')


@pytest.mark.parametrize(
    ("name", "match"),
    [
        ("nope", "autofocus of Inputs names no field: nope"),
        ("Text", "autofocus of Inputs names no field: Text"),
        ("", "autofocus of Inputs names no field: $"),
        ("flag", "Inputs.flag is given autofocus, which a checkbox does not take"),
        ("picks", "Inputs.picks is given autofocus, which a group of checkboxes does not take"),
        ("tags", "Inputs.tags is given autofocus, which a group of checkboxes does not take"),
    ],
)
def test_autofocus_on_no_field_or_one_which_cannot_take_the_focus_is_a_type_error(
    name: str, match: str
) -> None:
    with pytest.raises(TypeError, match=match):
        ui.fields_of(Inputs, labels=_inputs_labelled(), autofocus=name)

    with pytest.raises(TypeError, match=match):
        ui.model_form(Inputs, endpoint="/k", labels=_inputs_labelled(), autofocus=name)


def test_a_control_reaches_the_select_which_options_make_but_lines_do_not() -> None:
    class Texts_(State):
        area: Annotated[str, Control(lines=2)] = ""
        text: Annotated[str, Control(autocomplete="country")] = ""
        count: int = 1

    words = {"area": "A", "text": "T", "count": "C"}
    ui.fields_of(Texts_, labels=words)
    with pytest.raises(TypeError, match=r"Texts_\.area has a Control with lines, which a select"):
        ui.fields_of(Texts_, labels={**words, "area": FieldText(label="A", options=["1", "2"])})

    html = html_of(
        Texts_,
        {
            **words,
            "text": FieldText(label="T", options=["pl", "de"]),
            "count": FieldText(label="C", options=["1", "2"]),
        },
        autofocus="count",
    )
    assert "<select" in html["text"]
    assert 'autocomplete="country"' in html["text"]
    assert "autofocus" not in html["text"]
    assert "<select" in html["count"]
    assert "autofocus" in html["count"]


def test_autocomplete_and_autofocus_reach_the_input_and_the_password() -> None:
    class Login(State):
        email: Annotated[str, Control(autocomplete="email")]
        password: Annotated[
            str, Sensitive, Length(min=8, max=64), Control(autocomplete="current-password")
        ]
        age: Annotated[int, Control(autocomplete="off")] = 0

    words: Mapping[str, str | FieldText] = {"email": "Email", "password": "Password", "age": "Age"}
    html = html_of(Login, words, autofocus="email")

    assert 'autocomplete="email"' in html["email"]
    assert "autofocus" in html["email"]
    assert 'autocomplete="current-password"' in html["password"]
    assert "autofocus" not in html["password"]
    assert 'type="password"' in html["password"]
    assert 'minlength="8"' in html["password"]
    assert "maxlength" not in html["password"]
    assert 'autocomplete="off"' in html["age"]
    assert "autofocus" in html_of(Login, words, autofocus="password")["password"]


def test_a_text_area_writes_autocomplete_and_autofocus_only_when_given() -> None:
    class Note(State):
        body: Annotated[str, Control(lines=3)] = ""
        address: Annotated[str, Control(lines=2, autocomplete="street-address")]

    html = html_of(Note, {"body": "Body", "address": "Address"}, autofocus="address")

    assert "<textarea" in html["body"]
    assert "autocomplete" not in html["body"]
    assert "autofocus" not in html["body"]
    assert "<textarea" in html["address"]
    assert 'rows="2"' in html["address"]
    assert 'autocomplete="street-address"' in html["address"]
    assert "autofocus" in html["address"]


def test_the_words_of_a_field_are_words_only() -> None:
    assert [attribute.name for attribute in FieldText.__FIELDS__] == [
        "label",
        "hint",
        "placeholder",
        "options",
    ]
    for name in ("lines", "autocomplete", "autofocus"):
        with pytest.raises(TypeError):
            FieldText(label="L", **{name: 1})  # pyright: ignore[reportCallIssue]


def test_a_select_takes_no_limit_but_bind_form_keeps_it() -> None:
    class Pick(State):
        name: Annotated[str, Length(max=3)]

    html = html_of(Pick, {"name": FieldText(label="Name", options=["abc"])})["name"]

    assert "<select" in html
    assert "maxlength" not in html
    assert refused(Pick, {"name": "abcd"}) == {"name": "Characters: at most 3"}


# -- the prefix


def test_the_ids_of_fields_of_have_the_prefix() -> None:
    class Two(State):
        name: str
        body: Annotated[str, Control(lines=2)] = ""

    words = {"name": "Name", "body": FieldText(label="Body")}
    plain = html_of(Two, words)
    first = html_of(Two, words, prefix="first")
    second = html_of(Two, words, prefix="second")

    assert 'id="pv-name"' in plain["name"]
    assert 'id="first-name"' in first["name"]
    assert 'for="first-name"' in first["name"]
    assert 'id="first-body"' in first["body"]
    assert 'id="second-body"' in second["body"]
    assert "first-body-hint" not in second["body"]


def test_the_duplicate_check_of_ids_knows_the_prefix() -> None:
    class Clash(State):
        name: str = ""
        other: Annotated[str, Alias("name-hint")] = ""

    with pytest.raises(MarkupError, match="first-name-hint"):
        ui.fields_of(Clash, labels={"name": "N", "other": "O"}, prefix="first")


def test_a_prefix_which_is_no_id_is_refused() -> None:
    class One(State):
        name: str

    for prefix in ("", "1st", "a b", '"><x'):
        with pytest.raises(MarkupError, match="Field prefix"):
            ui.fields_of(One, labels={"name": "N"}, prefix=prefix)


# -- model_form


def test_a_model_form_puts_its_children_between_the_controls_and_the_actions() -> None:
    class Entry(State):
        title: str
        body: str = ""

    html = render(
        ui.model_form(
            Entry,
            ui.hidden(name="page", value="2"),
            "A note",
            endpoint="/entries",
            labels={"title": "Title", "body": "Body"},
            actions=ui.button("Other", "button"),
            submit_label="Add",
        )
    )

    assert (
        html.index('id="pv-title"')
        < html.index('id="pv-body"')
        < html.index('name="page"')
        < html.index("A note")
        < html.index(">Add<")
        < html.index(">Other<")
    )


def test_a_model_form_takes_no_reset() -> None:
    class Entry(State):
        title: str

    with pytest.raises(TypeError, match="reset"):
        ui.model_form(Entry, endpoint="/e", labels={"title": "T"}, reset=True)  # pyright: ignore[reportCallIssue]


# -- UTF-16 code units, the sub-second bounds, the seconds of a bound, the words


def test_the_length_counts_utf16_code_units_as_the_browser_does() -> None:
    class Emoji(State):
        text: Annotated[str, Length(min=3, max=4)]

    # an emoji outside the Basic Multilingual Plane is two code units
    assert isinstance(bind_form(Emoji, {"text": "\U0001f600\U0001f600"}), Emoji)  # 4 at the max
    assert refused(Emoji, {"text": "\U0001f600\U0001f600a"}) == {"text": "Characters: at most 4"}
    assert isinstance(bind_form(Emoji, {"text": "\U0001f600a"}), Emoji)  # 3 at the min
    assert refused(Emoji, {"text": "\U0001f600"}) == {"text": "Characters: at least 3"}
    # a character of the plane is one
    assert isinstance(bind_form(Emoji, {"text": "zażó"}), Emoji)


def test_a_bound_with_a_fraction_of_a_second_is_refused() -> None:
    with pytest.raises(ValidationError, match="fraction"):
        Bounds(min=time(8, 0, 0, 1))

    with pytest.raises(ValidationError, match="fraction"):
        Bounds(max=datetime(2026, 1, 1, 8, 0, 0, 5, tzinfo=UTC))

    assert Bounds(min=time(8, 0, 1)).min == time(8, 0, 1)


def test_the_message_of_a_datetime_bound_keeps_its_seconds() -> None:
    class Moment(State):
        at: Annotated[datetime, Bounds(min=datetime(2026, 1, 1, 8, 5, 30, tzinfo=UTC))]

    assert refused(Moment, {"at": "2026-01-01T08:00"}) == {
        "at": "Enter 2026-01-01 08:05:30 UTC or later"
    }


@pytest.mark.asyncio
async def test_the_message_of_a_datetime_bound_with_seconds_follows_the_clock_of_the_formats() -> (
    None
):
    class Moment(State):
        at: Annotated[datetime, Bounds(min=datetime(2026, 1, 1, 15, 5, 30, tzinfo=UTC))]

    async with ctx.scope("test", Formats(clock="12h", zone_shown=False)):
        assert refused(Moment, {"at": "2026-01-01T08:00"}) == {
            "at": "Enter 2026-01-01 3:05:30 PM or later"
        }


@pytest.mark.asyncio
async def test_the_seconds_of_a_datetime_bound_are_those_of_its_wall_clock() -> None:
    class Moment(State):
        at: Annotated[datetime, Bounds(min=datetime(1960, 1, 1, 12, 0))]

    # Monrovia was 44 minutes and 30 seconds behind UTC in 1960: 12:00Z is 11:15:30 there
    async with ctx.scope("test", Formats(time_zone="Africa/Monrovia", zone_shown=False)):
        html = html_of(Moment, {"at": "At"})["at"]
        assert 'min="1960-01-01"' in html
        assert 'step="1"' in html
        assert refused(Moment, {"at": "1960-01-01T11:15:10"}) == {
            "at": "Enter 1960-01-01 11:15:30 or later"
        }


# the last moment of the calendar in UTC is 08:59 of the year 10000 in Tokyo; the first one is
# 0000-12-31 19:03:58 in New York, which kept its local mean time then
class Late(State):
    at: Annotated[datetime, Bounds(min=datetime(2026, 1, 1), max=datetime(9999, 12, 31, 20, 0))]


class Early(State):
    at: Annotated[datetime, Bounds(min=datetime(1, 1, 1, 2, 0), max=datetime(2026, 1, 1))]


# bounds whose moment is outside the calendar in UTC as well
class Edges(State):
    at: Annotated[
        datetime,
        Bounds(
            min=datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=14))),
            max=datetime(9999, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=-14))),
        ),
    ]


@pytest.mark.asyncio
async def test_a_datetime_bound_past_an_end_of_the_calendar_on_the_wall_clock_is_not_written() -> (
    None
):
    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo")):
        html = html_of(Late, {"at": "At"})["at"]
        assert 'min="2026-01-01"' in html
        assert "max=" not in html

    async with ctx.scope("test", Formats(time_zone="America/New_York")):
        html = html_of(Early, {"at": "At"})["at"]
        assert "min=" not in html
        assert 'max="2025-12-31"' in html

    html = html_of(Edges, {"at": "At"})["at"]
    assert "min=" not in html
    assert "max=" not in html
    # in UTC the bounds of Late and Early have a wall clock
    assert 'max="9999-12-31"' in html_of(Late, {"at": "At"})["at"]
    assert 'min="0001-01-01"' in html_of(Early, {"at": "At"})["at"]


@pytest.mark.asyncio
async def test_a_datetime_bound_past_an_end_of_the_calendar_on_the_wall_clock_is_said_in_utc() -> (
    None
):
    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo", clock="12h")):
        assert refused(Late, {"at": "9999-12-31T23:59:00+00:00"}) == {
            "at": "Enter 9999-12-31 8:00 PM UTC or earlier"
        }
        # a bound on the calendar of the zone is said in the zone
        assert refused(Late, {"at": "2026-01-01T08:00"}) == {
            "at": "Enter 2026-01-01 9:00 AM UTC+09:00 or later"
        }

    async with ctx.scope("test", Formats(time_zone="America/New_York", date_order="dmy")):
        assert refused(Early, {"at": "0001-01-01T01:00:00+00:00"}) == {
            "at": "Enter 01-01-0001 02:00 UTC or later"
        }

    # said in UTC, the zone is shown even where the Formats hide it
    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo", zone_shown=False)):
        assert refused(Late, {"at": "9999-12-31T23:59:00+00:00"}) == {
            "at": "Enter 9999-12-31 20:00 UTC or earlier"
        }


def test_a_datetime_bound_outside_the_calendar_in_utc_is_said_as_it_is() -> None:
    # the offset of the value puts it before the min and after the max
    assert refused(Edges, {"at": "0001-01-01T00:00:00+23:59"}) == {
        "at": "Enter 0001-01-01 00:00+14:00 or later"
    }
    assert refused(Edges, {"at": "9999-12-31T23:00:00-23:59"}) == {
        "at": "Enter 9999-12-31 23:59:59-14:00 or earlier"
    }
    assert isinstance(bind_form(Edges, {"at": "0001-01-01T00:00:00+14:00"}), Edges)


@pytest.mark.asyncio
async def test_the_count_of_a_length_is_written_in_the_formats_of_the_context() -> None:
    class Long(State):
        text: Annotated[str, Length(min=1_000)]

    async with ctx.scope("test", Formats(group_mark=",")):
        assert refused(Long, {"text": "a"}) == {"text": "Characters: at least 1,000"}


def test_an_option_which_the_limits_always_refuse_is_an_error() -> None:
    class Pick(State):
        name: Annotated[str, Length(max=3)]
        count: Annotated[int, Bounds(min=1, max=3)] = 1

    ok = {"name": FieldText(label="Name", options=["abc", "d"]), "count": "Count"}
    ui.fields_of(Pick, labels=ok)

    with pytest.raises(MarkupError, match="abcd"):
        ui.fields_of(Pick, labels={**ok, "name": FieldText(label="Name", options=["abc", "abcd"])})

    with pytest.raises(MarkupError, match="'5'"):
        ui.fields_of(
            Pick, labels={**ok, "count": FieldText(label="Count", options=["1", "2", "5"])}
        )

    with pytest.raises(MarkupError, match="' 0 '"):
        ui.fields_of(Pick, labels={**ok, "count": FieldText(label="Count", options=["1", " 0 "])})

    # an option which is no whole number is not judged by the bounds
    ui.fields_of(Pick, labels={**ok, "count": FieldText(label="Count", options=["1", "many"])})

    # an option which cannot be chosen is not offered
    ui.fields_of(
        Pick,
        labels={
            **ok,
            "name": FieldText(label="Name", options=[Option(value="abcd", disabled=True)]),
        },
    )


# -- the hints of the limits


def hint_of(html: str, /) -> str | None:
    # the text of the hint of a control, ``None`` where it has none
    found = re.search(r'id="[^"]*-hint"[^>]*>([^<]*)</span>', html)
    return None if found is None else found.group(1)


class Hinted(State):
    fewest: Annotated[str, Length(min=2)] = "xx"
    most: Annotated[str, Length(max=80)] = ""
    one: Annotated[str, Length(max=1)] = ""
    between: Annotated[str, Length(min=2, max=5)] = "xx"
    exact: Annotated[str, Length(min=4, max=4)] = "xxxx"
    exactly_one: Annotated[str, Length(min=1, max=1)] = "x"
    up_to: Annotated[str, Length(min=0, max=40)] = ""
    any_length: Annotated[str, Length(min=0)] = ""
    least: Annotated[int, Bounds(min=1)] = 1
    largest: Annotated[int, Bounds(max=1_000)] = 1
    count: Annotated[int, Bounds(min=-3, max=9)] = 1
    same: Annotated[int, Bounds(min=7, max=7)] = 7
    share: Annotated[float, Bounds(min=0.25)] = 1.0
    whole: Annotated[float, Bounds(max=2)] = 1.0
    ratio: Annotated[float, Bounds(min=1e-12, max=0.30000000000000004)] = 0.1
    since: Annotated[date | None, Bounds(min=date(2026, 1, 1))] = None
    until: Annotated[date | None, Bounds(max=date(2026, 12, 31))] = None
    year: Annotated[date | None, Bounds(min=date(2026, 1, 1), max=date(2026, 12, 31))] = None
    opens: Annotated[time | None, Bounds(min=time(8, 0))] = None
    closes: Annotated[time | None, Bounds(max=time(17, 30, 15))] = None
    hours: Annotated[time | None, Bounds(min=time(0, 30), max=time(12, 0, 5))] = None
    after: Annotated[datetime | None, Bounds(min=datetime(2026, 1, 1, 8, 0))] = None
    before: Annotated[datetime | None, Bounds(max=datetime(2026, 1, 1, 18, 0, 30, tzinfo=UTC))] = (
        None
    )
    window: Annotated[
        datetime | None,
        Bounds(min=datetime(2026, 1, 1, 8, 0), max=datetime(2026, 1, 1, 18, 0, tzinfo=UTC)),
    ] = None
    plain: str = ""
    amount: int = 0
    flag: bool = False
    ident: UUID | None = None
    choice: Literal["a", "b"] = "a"
    moment: datetime | None = None


HINTED_WORDS: Mapping[str, str | FieldText] = {
    shape.name: shape.name.title() for shape in field_shapes(Hinted)
}


@pytest.mark.parametrize(
    ("name", "hint"),
    [
        ("fewest", "Characters: at least 2"),
        ("most", "Characters: at most 80"),
        ("one", "Characters: at most 1"),
        ("between", "Characters: 2 to 5"),
        ("exact", "Characters: exactly 4"),
        ("exactly_one", "Characters: exactly 1"),
        # a min of 0 refuses nothing, so it is no end to state
        ("up_to", "Characters: at most 40"),
        ("least", "At least 1"),
        ("largest", f"At most {number(1_000)}"),
        ("count", "From -3 to 9"),
        # equal bounds are a range
        ("same", "From 7 to 7"),
        ("share", "At least 0.25"),
        # an int bound on a float field is written exactly
        ("whole", "At most 2"),
        # a float bound with every decimal it has
        ("ratio", "From 0.000000000001 to 0.30000000000000004"),
        ("since", "Earliest: 2026-01-01"),
        ("until", "Latest: 2026-12-31"),
        ("year", "From 2026-01-01 to 2026-12-31"),
        ("opens", "Earliest: 08:00"),
        # with its seconds when it has some
        ("closes", "Latest: 17:30:15"),
        ("hours", "From 00:30 to 12:00:05"),
        ("after", "Earliest: 2026-01-01 08:00 UTC"),
        ("before", "Latest: 2026-01-01 18:00:30 UTC"),
        ("window", "From 2026-01-01 08:00 UTC to 2026-01-01 18:00 UTC"),
    ],
)
def test_a_field_with_limits_and_no_hint_is_hinted_at_its_limits(name: str, hint: str) -> None:
    assert hint_of(html_of(Hinted, HINTED_WORDS)[name]) == hint


@pytest.mark.parametrize(
    "name", ["plain", "amount", "flag", "ident", "choice", "moment", "any_length"]
)
def test_a_field_without_limits_has_no_hint(name: str) -> None:
    html = html_of(Hinted, HINTED_WORDS)[name]

    assert "-hint" not in html
    assert "aria-describedby" not in html


@pytest.mark.parametrize(
    ("name", "sent", "hint", "message"),
    [
        (
            "ratio",
            "0",
            "From 0,000000000001 to 0,30000000000000004",
            "Enter a value of at least 0,000000000001",
        ),
        ("whole", "3", "At most 2", "Enter a value of at most 2"),
        ("year", "2025-12-31", "From 01.01.2026 to 31.12.2026", "Enter 01.01.2026 or later"),
        ("closes", "18:00", "Latest: 5:30:15 PM", "Enter 5:30:15 PM or earlier"),
        ("hours", "00:00", "From 12:30 AM to 12:00:05 PM", "Enter 12:30 AM or later"),
        (
            "after",
            "2026-01-01T08:00",
            "Earliest: 01.01.2026 5:00 PM UTC+09:00",
            "Enter 01.01.2026 5:00 PM UTC+09:00 or later",
        ),
        (
            "before",
            "2026-01-02T08:00",
            "Latest: 02.01.2026 3:00:30 AM UTC+09:00",
            "Enter 02.01.2026 3:00:30 AM UTC+09:00 or earlier",
        ),
    ],
)
@pytest.mark.asyncio
async def test_a_hint_writes_a_bound_as_the_refusal_does(
    name: str, sent: str, hint: str, message: str
) -> None:
    formats = Formats(
        clock="12h", time_zone="Asia/Tokyo", decimal_mark=",", date_order="dmy", date_mark="."
    )
    async with ctx.scope("test", formats):
        assert refused(Hinted, {name: sent}) == {name: message}
        assert hint_of(html_of(Hinted, HINTED_WORDS)[name]) == hint


@pytest.mark.asyncio
async def test_the_hint_of_a_time_follows_the_clock_of_the_formats() -> None:
    async with ctx.scope("test", Formats(clock="12h")):
        html = html_of(Hinted, HINTED_WORDS)
        assert hint_of(html["opens"]) == "Earliest: 8:00 AM"
        assert hint_of(html["closes"]) == "Latest: 5:30:15 PM"
        # midnight and noon are 12 on a 12-hour clock
        assert hint_of(html["hours"]) == "From 12:30 AM to 12:00:05 PM"

    async with ctx.scope("test", Formats(clock="24h", time_zone="Asia/Tokyo")):
        # a time of day has no time zone: the zone of the formats does not move it
        assert hint_of(html_of(Hinted, HINTED_WORDS)["hours"]) == "From 00:30 to 12:00:05"


@pytest.mark.asyncio
async def test_the_hint_of_a_datetime_is_in_the_time_zone_of_the_formats() -> None:
    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo")):
        assert hint_of(html_of(Hinted, HINTED_WORDS)["window"]) == (
            "From 2026-01-01 17:00 UTC+09:00 to 2026-01-02 03:00 UTC+09:00"
        )
        # a bound past an end of the calendar on the wall clock of the zone is said in UTC
        assert hint_of(html_of(Late, {"at": "At"})["at"]) == (
            "From 2026-01-01 09:00 UTC+09:00 to 9999-12-31 20:00 UTC"
        )

    # outside the calendar in UTC as well, as it is
    assert hint_of(html_of(Edges, {"at": "At"})["at"]) == (
        "From 0001-01-01 00:00+14:00 to 9999-12-31 23:59:59-14:00"
    )


@pytest.mark.asyncio
async def test_the_count_of_a_hint_is_written_in_the_formats_of_the_context() -> None:
    class Long(State):
        text: Annotated[str, Length(min=1_000, max=20_000)]

    async with ctx.scope("test", Formats(group_mark=",")):
        assert hint_of(html_of(Hinted, HINTED_WORDS)["largest"]) == "At most 1,000"
        assert hint_of(html_of(Long, {"text": "T"})["text"]) == "Characters: 1,000 to 20,000"


class Wired(State):
    name: Annotated[str, Length(max=3)]
    password: Annotated[str, Sensitive, Length(min=8)]
    body: Annotated[str, Length(min=3), Control(lines=4)] = "abc"
    pick: Annotated[str, Length(max=3)] = "abc"
    count: Annotated[int, Bounds(min=1, max=3)] = 1
    day: Annotated[date | None, Bounds(min=date(2026, 1, 1))] = None


WIRED_WORDS: Mapping[str, str | FieldText] = {
    "name": "Name",
    "password": "Password",
    "body": "Body",
    "pick": FieldText(label="Pick", options=["abc", "d"]),
    "count": FieldText(label="Count", options=["1", "2"]),
    "day": "Day",
}


def _given_hint(words: str | FieldText, hint: str, /) -> FieldText:
    if isinstance(words, str):
        return FieldText(label=words, hint=hint)

    return words.updating(hint=hint)


@pytest.mark.parametrize("name", ["name", "password", "body", "day"])
def test_the_hint_of_the_limits_is_written_and_wired_as_a_hint_of_the_application(
    name: str,
) -> None:
    hinted = html_of(Wired, WIRED_WORDS)[name]
    hint = hint_of(hinted)
    assert hint is not None
    given = html_of(Wired, {**WIRED_WORDS, name: _given_hint(WIRED_WORDS[name], hint)})[name]

    assert hinted == given
    assert f'aria-describedby="pv-{name}-hint"' in hinted
    # an error replaces the hint of the limits as it does any hint
    failed = html_of(Wired, WIRED_WORDS, errors={name: "Wrong"})[name]
    assert hint_of(failed) is None
    assert f'aria-describedby="pv-{name}-error"' in failed


def test_a_password_states_its_length() -> None:
    html = html_of(Wired, WIRED_WORDS)["password"]

    assert 'type="password"' in html
    assert hint_of(html) == "Characters: at least 8"


@pytest.mark.parametrize("name", ["pick", "count"])
def test_a_select_made_from_options_has_no_hint_of_its_limits(name: str) -> None:
    html = html_of(Wired, WIRED_WORDS)[name]

    assert "<select" in html
    assert "-hint" not in html
    assert "aria-describedby" not in html


@pytest.mark.parametrize("name", ["pick", "count"])
def test_a_select_made_from_options_shows_a_hint_of_the_application(name: str) -> None:
    words = {**WIRED_WORDS, name: _given_hint(WIRED_WORDS[name], "Pick one")}

    assert hint_of(html_of(Wired, words)[name]) == "Pick one"


def test_a_hint_of_the_application_wins_whole() -> None:
    html = html_of(Wired, {**WIRED_WORDS, "name": FieldText(label="Name", hint="Your initials")})

    assert hint_of(html["name"]) == "Your initials"
    assert "Characters" not in html["name"]
    # the id of the hint and the reference to it, nothing more
    assert html["name"].count("-hint") == 2


def test_a_model_form_hints_at_the_limits_of_its_fields() -> None:
    html = render(ui.model_form(Wired, endpoint="/wired", labels=WIRED_WORDS, id="wired"))

    assert '<span id="wired-name-hint"' in html
    assert "Characters: at most 3" in html
    assert "Characters: at least 8" in html


@pytest.mark.asyncio
async def test_the_hints_of_the_limits_are_those_of_the_context() -> None:
    words = Texts(
        binding=BindingText(
            hint_length_min="Min {min}",
            hint_length_max="Max {max}",
            hint_length_range="{min}-{max} chars",
            hint_length_exact="Just {count}",
            hint_number_min="From {min} up",
            hint_number_max="Up to {max}",
            hint_number_range="{min}..{max}",
            hint_earliest="Since {min}",
            hint_latest="Until {max}",
            hint_period="{min} - {max}",
        )
    )
    async with ctx.scope("test", words):
        html = html_of(Hinted, HINTED_WORDS)
        assert hint_of(html["fewest"]) == "Min 2"
        assert hint_of(html["most"]) == "Max 80"
        assert hint_of(html["between"]) == "2-5 chars"
        assert hint_of(html["exact"]) == "Just 4"
        assert hint_of(html["least"]) == "From 1 up"
        assert hint_of(html["whole"]) == "Up to 2"
        assert hint_of(html["count"]) == "-3..9"
        assert hint_of(html["since"]) == "Since 2026-01-01"
        assert hint_of(html["closes"]) == "Until 17:30:15"
        assert hint_of(html["year"]) == "2026-01-01 - 2026-12-31"
