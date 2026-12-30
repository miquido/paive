import copy
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from datetime import UTC, date, datetime, time, timedelta, timezone
from enum import Enum, IntEnum, StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

import pytest
from haiway import Alias, Sensitive, State, Verifier, ctx

from paive import Bounds, FieldError, FieldMessage, Formats, FormErrors, bind_form, form_values, ui
from paive.binding import field_shapes
from paive.components import FieldText
from paive.markup import htmx, render
from tests._browser import sent_by


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class Everything(State):
    text: str
    count: int
    ratio: float
    day: date
    moment: datetime
    clock: time
    ident: UUID
    color: Color
    level: Literal["low", "high"]
    rank: Literal[1, 2]


EVERYTHING = {
    "text": "hello",
    "count": " 4 ",
    "ratio": "2.5",
    "day": "2026-01-31",
    "moment": "2026-01-31T10:30:00",
    "clock": "10:30",
    "ident": "12345678-1234-5678-1234-567812345678",
    "color": "blue",
    "level": "high",
    "rank": "2",
}


def test_every_supported_scalar_is_coerced() -> None:
    result = bind_form(Everything, EVERYTHING)

    assert isinstance(result, Everything)
    assert result.text == "hello"
    assert result.count == 4
    assert result.ratio == 2.5
    assert result.day == date(2026, 1, 31)
    # a text without an offset is the wall clock of the time zone of the formats, UTC by default
    assert result.moment == datetime(2026, 1, 31, 10, 30, tzinfo=UTC)
    assert result.clock == time(10, 30)
    assert result.ident == UUID("12345678-1234-5678-1234-567812345678")
    assert result.color is Color.BLUE
    assert result.level == "high"
    assert result.rank == 2


class Tags(State):
    tags: Sequence[str]
    ids: AbstractSet[int] = frozenset()
    note: str | None = None


def test_str_value_is_one_value() -> None:
    result = bind_form(Tags, {"tags": "abc"})

    assert isinstance(result, Tags)
    assert tuple(result.tags) == ("abc",)


def test_repeated_keys_make_a_sequence_and_scalar_takes_the_last() -> None:
    result = bind_form(
        Tags, {"tags": ["a", "", "b"], "ids": ["1", "2"], "note": ["x", "", "y", ""]}
    )

    assert isinstance(result, Tags)
    assert tuple(result.tags) == ("a", "b")
    assert set(result.ids) == {1, 2}
    assert result.note == "y"


def test_blank_is_absent() -> None:
    assert bind_form(Tags, {"tags": ["", ""]}) == FormErrors(fields={"tags": "Enter a value"})

    result = bind_form(Tags, {"tags": "a", "note": "", "ids": [""]})
    assert isinstance(result, Tags)
    assert result.note is None
    assert set(result.ids) == set()


class Consent(State):
    agree: bool
    name: str


def test_bool_is_present_or_absent() -> None:
    on = bind_form(Consent, {"agree": "on", "name": "n"})
    off = bind_form(Consent, {"name": "n", "csrf": "ignored", "go": "Send"})
    blank = bind_form(Consent, {"agree": "", "name": "n"})

    assert on == Consent(agree=True, name="n")
    assert off == Consent(agree=False, name="n")
    assert blank == Consent(agree=False, name="n")


def test_errors_are_collected_in_field_order() -> None:
    result = bind_form(
        Everything,
        {**EVERYTHING, "rank": "9", "count": "x", "ratio": "y", "text": "", "color": "green"},
    )

    assert isinstance(result, FormErrors)
    assert list(result.fields.items()) == [
        ("text", "Enter a value"),
        ("count", "Enter a whole number"),
        ("ratio", "Enter a number"),
        ("color", "Choose one of the options"),
        ("rank", "Choose one of the options"),
    ]
    assert result.form is None


def test_default_messages_by_kind() -> None:
    result = bind_form(
        Everything,
        {
            **EVERYTHING,
            "day": "no",
            "moment": "no",
            "clock": "no",
            "ident": "no",
            "level": "",
        },
    )

    assert isinstance(result, FormErrors)
    assert dict(result.fields) == {
        "day": "Enter a date",
        "moment": "Enter a date and time",
        "clock": "Enter a time",
        "ident": "Enter a valid value",
        "level": "Choose an option",
    }


class Defaults(State):
    name: str
    age: int = 18
    nick: str | None = None


def test_defaults_are_applied() -> None:
    assert bind_form(Defaults, {"name": "a"}) == Defaults(name="a")


def test_messages_override_defaults() -> None:
    result = bind_form(
        Defaults,
        {"age": "x"},
        messages={"name": "Tell us your name", "age": "Age is a number"},
    )

    assert isinstance(result, FormErrors)
    assert dict(result.fields) == {"name": "Tell us your name", "age": "Age is a number"}


def _positive(value: int) -> int:
    if value <= 0:
        raise FieldError("Must be positive")

    return value


class Verified(State):
    amount: Annotated[int, Verifier(_positive)]
    other: int


def test_field_error_from_a_verifier_wins_over_messages() -> None:
    result = bind_form(
        Verified,
        {"amount": "0", "other": "x"},
        messages={"amount": "ignored"},
    )

    assert isinstance(result, FormErrors)
    assert dict(result.fields) == {"amount": "Must be positive", "other": "Enter a whole number"}


class Checked(State):
    first: int
    second: int

    def __init__(self, *, first: int, second: int) -> None:
        if first == 0:
            raise FieldError("First is zero", field="first")

        if second == 0:
            raise FieldError("Second is zero", field="nonexistent")

        if first == second:
            raise FieldError("Must differ")

        if first > second:
            raise RuntimeError("bug")

        super().__init__(first=first, second=second)


def test_field_error_from_init() -> None:
    assert bind_form(Checked, {"first": "0", "second": "1"}) == FormErrors(
        fields={"first": "First is zero"}
    )
    assert bind_form(Checked, {"first": "1", "second": "1"}) == FormErrors(
        fields={}, form="Must differ"
    )
    assert bind_form(Checked, {"first": "1", "second": "0"}) == FormErrors(
        fields={}, form="Second is zero"
    )
    assert bind_form(Checked, {"first": "1", "second": "2"}) == Checked(first=1, second=2)


def test_other_exception_from_init_propagates() -> None:
    with pytest.raises(RuntimeError, match="bug"):
        bind_form(Checked, {"first": "2", "second": "1"})


class Hooked(State):
    amount: Annotated[int, Verifier(_positive)]


class Wrapped(State):
    amount: int
    other: int

    def __init__(self, *, amount: int, other: int) -> None:
        # the verifier of ``Hooked`` fails here, as a ValidationError around the FieldError
        Hooked(amount=amount - 1)
        super().__init__(amount=amount, other=other)


def test_validation_error_with_field_error_cause_takes_the_path() -> None:
    assert bind_form(Wrapped, {"amount": "1", "other": "1"}) == FormErrors(
        fields={"amount": "Must be positive"}
    )
    assert bind_form(Wrapped, {"amount": "2", "other": "1"}) == Wrapped(amount=2, other=1)


def test_alias_is_the_form_key() -> None:
    class Person(State):
        full_name: Annotated[str, Alias("fullName")]

    assert bind_form(Person, {"fullName": "Ann"}) == Person(full_name="Ann")
    assert bind_form(Person, {"full_name": "Ann"}) == FormErrors(
        fields={"fullName": "Enter a value"}
    )
    assert bind_form(Person, {}, messages={"full_name": "Name?"}) == FormErrors(
        fields={"fullName": "Name?"}
    )


class Nested(State):
    inner: Sequence[Defaults]


class Mapped(State):
    data: Mapping[str, str]


class Union2(State):
    value: int | str


class Lists(State):
    flags: Sequence[bool]


@pytest.mark.parametrize("kind", [Nested, Mapped, Union2, Lists])
def test_unsupported_field_type_is_refused(kind: type[State]) -> None:
    with pytest.raises(TypeError, match=r"\.(inner|data|value|flags)\b"):
        bind_form(kind, {})

    with pytest.raises(TypeError):  # every call, not only the first
        bind_form(kind, {})


def test_unknown_messages_key_is_refused() -> None:
    with pytest.raises(TypeError, match="nope"):
        bind_form(Defaults, {"name": "a"}, messages={"nope": "x"})


def test_form_errors_with_nothing_is_refused() -> None:
    with pytest.raises(ValueError, match="FormErrors"):
        FormErrors(fields={})

    assert FormErrors(fields={}, form="x").form == "x"


@pytest.mark.asyncio
async def test_values_of_read_form_values_and_a_plain_dict() -> None:
    from starlette.requests import Request

    from paive import read_form, read_form_values
    from tests._asgi import request_of

    body = b"tags=a&tags=b&note=x&note=y&csrf=1"

    async def receive() -> Mapping[str, object]:
        return {"type": "http.request", "body": body, "more_body": False}

    def request() -> Request:
        return request_of(
            method="POST",
            headers={"content-type": "application/x-www-form-urlencoded"},
            receive=receive,
        )

    many = await read_form_values(request(), limit=1024)
    assert many is not None
    result = bind_form(Tags, many)
    assert isinstance(result, Tags)
    assert tuple(result.tags) == ("a", "b")
    assert result.note == "y"

    single = await read_form(request(), limit=1024)
    assert single is not None
    assert bind_form(Tags, single) == Tags(tags=("b",), note="y")

    assert bind_form(Tags, {"tags": "z"}) == Tags(tags=("z",))


def _must_be_set(value: bool) -> bool:
    if not value:
        raise FieldError("You must agree")

    return value


def _reject(value: bool) -> bool:
    if not value:
        raise ValueError("no")

    return value


class Terms(State):
    agree: Annotated[bool, Verifier(_must_be_set)]


class Plain(State):
    agree: Annotated[bool, Verifier(_reject)] = True


def _buggy(value: bool) -> bool:
    raise AttributeError("a bug")


class Buggy(State):
    agree: Annotated[bool, Verifier(_buggy)]


def test_a_bool_goes_through_its_verifiers() -> None:
    assert bind_form(Terms, {"agree": "on"}) == Terms(agree=True)
    assert bind_form(Terms, {}) == FormErrors(fields={"agree": "You must agree"})
    # absent is False whatever the default, and the failure is the default message
    assert bind_form(Plain, {}) == FormErrors(fields={"agree": "Enter a valid value"})
    assert bind_form(Plain, {"agree": "1"}) == Plain(agree=True)
    assert bind_form(Plain, {}, messages={"agree": "Tick it"}) == FormErrors(
        fields={"agree": "Tick it"}
    )


def test_an_unexpected_exception_of_a_verifier_propagates() -> None:
    with pytest.raises(AttributeError):
        bind_form(Buggy, {"agree": "on"})


def test_an_optional_bool_is_refused() -> None:
    class Maybe(State):
        agree: bool | None = None

    class Annotated_(State):
        agree: Annotated[bool | None, "x"] = None

    for kind in (Maybe, Annotated_):
        with pytest.raises(TypeError, match="agree"):
            bind_form(kind, {})


class Numbers(State):
    whole: int = 0
    real: float = 0.0


@pytest.mark.parametrize("text", ["1_000", "٣", "1e3", "1.5", "+", "-", "0x1", "١٢"])
def test_an_integer_is_ascii_digits_with_a_sign(text: str) -> None:
    assert bind_form(Numbers, {"whole": text}) == FormErrors(
        fields={"whole": "Enter a whole number"}
    )


@pytest.mark.parametrize(("text", "expected"), [("12", 12), (" -7 ", -7), ("+3", 3), ("007", 7)])
def test_an_integer_may_have_a_sign_and_whitespace(text: str, expected: int) -> None:
    assert bind_form(Numbers, {"whole": text}) == Numbers(whole=expected)


@pytest.mark.parametrize("text", ["nan", "inf", "-inf", "Infinity", "1e400", "1_0", "٣", "1e", "."])
def test_a_float_is_ascii_notation_and_finite(text: str) -> None:
    assert bind_form(Numbers, {"real": text}) == FormErrors(fields={"real": "Enter a number"})


@pytest.mark.parametrize(
    ("text", "expected"), [("2.5", 2.5), (" 1e3 ", 1000.0), ("-.5", -0.5), ("3.", 3.0), ("4", 4.0)]
)
def test_a_float_may_be_decimal_or_exponent(text: str, expected: float) -> None:
    assert bind_form(Numbers, {"real": text}) == Numbers(real=expected)


def test_numbers_of_a_sequence_are_checked_each() -> None:
    assert bind_form(Tags, {"tags": "a", "ids": ["1", "1_0"]}) == FormErrors(
        fields={"ids": "Enter a whole number"}
    )


def test_whitespace_only_is_absent_and_other_values_are_unchanged() -> None:
    assert bind_form(Tags, {"tags": ["  ", "\t\n"]}) == FormErrors(fields={"tags": "Enter a value"})
    result = bind_form(Tags, {"tags": [" a ", " "], "note": "  "})
    assert isinstance(result, Tags)
    assert tuple(result.tags) == (" a ",)
    assert result.note is None
    assert bind_form(Consent, {"agree": " ", "name": " n "}) == Consent(agree=False, name=" n ")


def test_form_errors_are_never_empty_by_any_way() -> None:
    errors = FormErrors(fields={"a": "x"})
    with pytest.raises(ValueError, match="FormErrors"):
        errors.updating(fields={})

    with pytest.raises(ValueError, match="FormErrors"):
        copy.replace(errors, fields={})

    assert errors.updating(form="y") == FormErrors(fields={"a": "x"}, form="y")
    assert copy.replace(errors, form="y") == FormErrors(fields={"a": "x"}, form="y")
    assert FormErrors(fields={}, form="y").updating(fields={"b": "z"}).fields == {"b": "z"}


def test_form_errors_messages_are_the_fields_in_their_order() -> None:
    errors = FormErrors(fields={"b": "second", "a": "first"}, form="whole")
    assert errors.messages == (
        FieldMessage(field="b", message="second"),
        FieldMessage(field="a", message="first"),
    )
    assert FormErrors(fields={}, form="whole").messages == ()
    # derived, never stored: it follows every way of making a copy and is not a field
    assert "messages" not in errors.to_mapping()
    assert errors.updating(fields={"c": "third"}).messages == (
        FieldMessage(field="c", message="third"),
    )
    assert copy.replace(errors, fields={"d": "x"}).messages == (
        FieldMessage(field="d", message="x"),
    )
    assert errors == FormErrors(fields={"b": "second", "a": "first"}, form="whole")
    with pytest.raises(AttributeError):
        errors.messages = ()  # pyright: ignore[reportAttributeAccessIssue]


class Optionals(State):
    day: date | None = None
    count: int | None = None
    moment: datetime | None = None
    ident: UUID | None = None
    color: Color | None = None


@pytest.mark.parametrize(
    ("key", "text", "message"),
    [
        ("day", "2000-13-45", "Enter a date"),
        ("day", "garbage", "Enter a date"),
        ("count", "x", "Enter a whole number"),
        ("moment", "yesterday", "Enter a date and time"),
        ("ident", "nope", "Enter a valid value"),
        ("color", "green", "Choose one of the options"),
    ],
)
def test_an_invalid_optional_field_is_an_error_not_a_crash(
    key: str, text: str, message: str
) -> None:
    # haiway refuses a union with a group of the failure of each alternative
    assert bind_form(Optionals, {key: text}) == FormErrors(fields={key: message})


def test_an_optional_field_takes_the_message_of_its_verifier() -> None:
    def verified(value: str | None) -> str | None:
        if value is not None and "@" not in value:
            raise FieldError("Needs an @")

        return value

    class Contact(State):
        email: Annotated[str | None, Verifier(verified)] = None

    assert bind_form(Contact, {"email": "x"}) == FormErrors(fields={"email": "Needs an @"})
    assert bind_form(Contact, {"email": "a@b"}) == Contact(email="a@b")
    assert bind_form(Contact, {}) == Contact()


def test_a_group_holding_a_programming_error_propagates() -> None:
    def broken(value: str | None) -> str | None:
        raise ExceptionGroup("broken", [AttributeError("nope"), ValueError("x")])

    class Broken(State):
        text: Annotated[str | None, Verifier(broken)] = None

    with pytest.raises(ExceptionGroup):
        bind_form(Broken, {"text": "x"})


class Moments(State):
    at: datetime
    later: datetime | None = None
    several: Sequence[datetime] = ()


@pytest.mark.asyncio
async def test_a_datetime_without_an_offset_is_read_in_the_time_zone_of_the_formats() -> None:
    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        result = bind_form(
            Moments,
            {
                "at": "2026-01-31T10:30",
                "later": "2026-07-01T10:30:15",
                "several": ["2026-01-31T10:30", "2026-01-31T10:30+00:00"],
            },
        )

    assert isinstance(result, Moments)
    # the offset is the one of that moment: winter and summer time
    assert result.at == datetime(2026, 1, 31, 9, 30, tzinfo=UTC)
    assert result.at.utcoffset() == timedelta(hours=1)
    assert result.later == datetime(2026, 7, 1, 8, 30, 15, tzinfo=UTC)
    assert result.later is not None
    assert result.later.utcoffset() == timedelta(hours=2)
    # a text with an offset keeps it
    assert result.several[0] == datetime(2026, 1, 31, 9, 30, tzinfo=UTC)
    assert result.several[1] == datetime(2026, 1, 31, 10, 30, tzinfo=UTC)
    assert result.several[1].tzinfo == timezone.utc  # noqa: UP017


@pytest.mark.asyncio
async def test_the_datetime_field_and_bind_form_round_trip() -> None:
    at = datetime(2026, 7, 1, 8, 30, tzinfo=UTC)
    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        html = render(ui.datetime_field("At", name="at", value=at))
        assert 'name="at-date" type="date" value="2026-07-01"' in html
        assert 'name="at-time" type="time" value="10:30"' in html
        result = bind_form(Moments, {"at-date": "2026-07-01", "at-time": "10:30"})

    assert isinstance(result, Moments)
    assert result.at == at


def test_a_moment_is_read_from_a_date_and_a_time() -> None:
    sent = {"at-date": [" 2026-01-31 "], "at-time": ["", "08:05:09"], "later-date": "", "x": "1"}
    assert bind_form(Moments, sent) == Moments(at=datetime(2026, 1, 31, 8, 5, 9, tzinfo=UTC))
    # one text is read as before, and the two win over it
    assert bind_form(Moments, {"at": "2026-01-31T08:05", "at-date": "2026-02-01"}) == FormErrors(
        fields={"at": "Enter the time too"}
    )


@pytest.mark.parametrize("blank", [{}, {"at-date": ""}, {"at-date": "", "at-time": " "}])
def test_both_halves_blank_are_a_blank_field(blank: Mapping[str, str]) -> None:
    assert bind_form(Moments, blank) == FormErrors(fields={"at": "Enter a value"})

    class Optional(State):
        at: datetime | None = datetime(2026, 1, 1, tzinfo=UTC)

    assert bind_form(Optional, blank) == Optional()


@pytest.mark.parametrize("dropped", [True, False])
def test_one_half_of_a_moment_is_refused_and_says_which_one_is_missing(dropped: bool) -> None:
    def sent(**values: str) -> Mapping[str, str]:
        # as the readers of a form give it, without the blank values and with them
        return {
            name.replace("_", "-"): value for name, value in values.items() if value or not dropped
        }

    only_date = sent(at_date="2026-01-31", at_time="", later_date="", later_time="08:05")
    assert bind_form(Moments, only_date) == FormErrors(
        fields={"at": "Enter the time too", "later": "Enter the date too"}
    )
    assert bind_form(Moments, only_date, messages={"at": "When?", "later": "Which day?"}) == (
        FormErrors(fields={"at": "When?", "later": "Which day?"})
    )


@pytest.mark.parametrize(
    "sent",
    [{"at-date": "31.01.2026", "at-time": "08:05"}, {"at-date": "2026-02-30", "at-time": "8"}],
)
def test_halves_which_are_no_date_and_time_are_refused(sent: Mapping[str, str]) -> None:
    assert bind_form(Moments, sent) == FormErrors(fields={"at": "Enter a date and time"})


@pytest.mark.asyncio
async def test_the_two_halves_are_checked_against_the_clocks_and_the_bounds() -> None:
    class Bounded(State):
        at: Annotated[datetime, Bounds(min=datetime(2026, 1, 1, 8, 0, tzinfo=UTC))]

    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw", zone_shown=False)):
        for day, clock, message in (
            ("2026-10-25", "02:30", "This time occurs twice on that day"),
            ("2026-03-29", "02:30", "This time does not exist on that day"),
            ("2026-01-01", "08:59", "Enter 2026-01-01 09:00 or later"),
        ):
            refused = bind_form(Bounded, {"at-date": day, "at-time": clock})
            assert isinstance(refused, FormErrors)
            assert refused.fields["at"].startswith(message)

        bound = bind_form(Bounded, {"at-date": "2026-01-01", "at-time": "09:00"})
        assert isinstance(bound, Bounded)
        assert bound.at == datetime(2026, 1, 1, 8, 0, tzinfo=UTC)


def test_the_moments_of_a_list_are_one_text_each() -> None:
    at = {"at": "2026-01-31T08:05"}
    assert bind_form(Moments, {**at, "several-date": "", "several-time": ""}) == bind_form(
        Moments, at
    )
    # not dropped without a word
    assert bind_form(
        Moments, {**at, "several-date": ["2026-01-31"], "several-time": ["08:05"]}
    ) == FormErrors(fields={"several": "Enter a date and time"})


class Visit(State):
    at: datetime
    note: str = ""


class Trip(State):
    visit: Annotated[Visit, Alias("stop")]
    back: Visit | None = None


def test_a_nested_moment_is_sent_under_its_dotted_key() -> None:
    stop = {"stop.at-date": "2026-01-31", "stop.at-time": "08:05"}
    visit = Visit(at=datetime(2026, 1, 31, 8, 5, tzinfo=UTC))
    assert bind_form(Trip, stop) == Trip(visit=visit)
    # blank halves leave an optional one out, a half does not
    blank = {"back.at-date": "", "back.at-time": ""}
    assert bind_form(Trip, {**stop, **blank}) == Trip(visit=visit)
    assert bind_form(Trip, {**stop, **blank, "back.at-time": "08:05"}) == FormErrors(
        fields={"back.at": "Enter the date too"}
    )


def test_a_field_sent_as_a_half_of_a_moment_is_refused() -> None:
    class Clash(State):
        at: datetime
        day: Annotated[str, Alias("at-date")] = ""

    with pytest.raises(TypeError, match="under the same key: at-date"):
        bind_form(Clash, {})


def test_an_invalid_datetime_is_still_refused() -> None:
    assert bind_form(Moments, {"at": "yesterday"}) == FormErrors(
        fields={"at": "Enter a date and time"}
    )


WARSAW = Formats(time_zone="Europe/Warsaw")


@pytest.mark.asyncio
async def test_a_time_the_clocks_show_twice_is_refused() -> None:
    async with ctx.scope("test", WARSAW):
        result = bind_form(Moments, {"at": "2026-10-25T02:30"})

    assert result == FormErrors(
        fields={
            "at": "This time occurs twice on that day because the clocks go back - "
            "enter another time."
        }
    )


@pytest.mark.asyncio
async def test_a_time_the_clocks_skip_is_refused() -> None:
    async with ctx.scope("test", WARSAW):
        result = bind_form(Moments, {"at": "2026-03-29T02:30"})

    assert result == FormErrors(
        fields={"at": "This time does not exist on that day because the clocks go forward."}
    )


@pytest.mark.asyncio
async def test_the_times_next_to_a_change_of_the_clocks_are_bound() -> None:
    async with ctx.scope("test", WARSAW):
        before = bind_form(Moments, {"at": "2026-03-29T01:59"})
        after = bind_form(Moments, {"at": "2026-03-29T03:00"})
        back_before = bind_form(Moments, {"at": "2026-10-25T01:59"})
        back_after = bind_form(Moments, {"at": "2026-10-25T03:00"})
        another_day = bind_form(Moments, {"at": "2026-10-24T02:30"})

    assert isinstance(before, Moments)
    assert before.at == datetime(2026, 3, 29, 0, 59, tzinfo=UTC)
    assert isinstance(after, Moments)
    assert after.at == datetime(2026, 3, 29, 1, 0, tzinfo=UTC)
    assert isinstance(back_before, Moments)
    assert back_before.at == datetime(2026, 10, 24, 23, 59, tzinfo=UTC)
    assert isinstance(back_after, Moments)
    assert back_after.at == datetime(2026, 10, 25, 2, 0, tzinfo=UTC)
    assert isinstance(another_day, Moments)
    assert another_day.at == datetime(2026, 10, 24, 0, 30, tzinfo=UTC)


@pytest.mark.asyncio
async def test_a_text_with_an_offset_is_not_checked_against_the_clocks() -> None:
    async with ctx.scope("test", WARSAW):
        result = bind_form(
            Moments, {"at": "2026-10-25T02:30+01:00", "later": "2026-03-29T02:30+00:00"}
        )

    assert isinstance(result, Moments)
    assert result.at == datetime(2026, 10, 25, 1, 30, tzinfo=UTC)
    assert result.later == datetime(2026, 3, 29, 2, 30, tzinfo=UTC)


@pytest.mark.asyncio
async def test_the_times_of_a_sequence_are_each_checked_and_utc_has_no_such_time() -> None:
    async with ctx.scope("test", WARSAW):
        result = bind_form(Moments, {"at": "2026-01-31T10:00", "several": ["2026-10-25T02:30"]})

    assert isinstance(result, FormErrors)
    assert set(result.fields) == {"several"}

    result = bind_form(Moments, {"at": "2026-10-25T02:30"})
    assert isinstance(result, Moments)
    assert result.at == datetime(2026, 10, 25, 2, 30, tzinfo=UTC)


@pytest.mark.asyncio
async def test_the_messages_of_the_call_come_before_the_words_of_the_clocks() -> None:
    async with ctx.scope("test", WARSAW):
        result = bind_form(Moments, {"at": "2026-10-25T02:30"}, messages={"at": "Pick another"})

    assert result == FormErrors(fields={"at": "Pick another"})


# -- a plain enumeration, and the form which is built from a State


class Planet(Enum):
    EARTH = 3
    MARS = 4
    PAIR = (1, 2)


class Level(IntEnum):
    LOW = 1
    HIGH = 2


class Mood(Enum):
    GLAD = "glad"
    SAD = "sad"


class Choosing(State):
    planet: Planet
    level: Level
    mood: Mood | None = None
    moods: Sequence[Mood] = ()


def test_a_plain_enumeration_binds_by_the_text_of_its_value() -> None:
    sent = {"planet": "4", "level": "2", "mood": "sad", "moods": ["glad"]}
    assert bind_form(Choosing, sent) == Choosing(
        planet=Planet.MARS, level=Level.HIGH, mood=Mood.SAD, moods=(Mood.GLAD,)
    )
    assert bind_form(Choosing, {"planet": "(1, 2)", "level": "1"}) == Choosing(
        planet=Planet.PAIR, level=Level.LOW
    )
    assert bind_form(Choosing, {"planet": "Mars", "level": "1"}) == FormErrors(
        fields={"planet": "Choose one of the options"}
    )


def test_choices_which_a_form_sends_as_one_text_are_refused() -> None:
    class Twice(State):
        mixed: Literal[1, "1"]

    with pytest.raises(TypeError, match="mixed"):
        bind_form(Twice, {"mixed": "1"})


type Shown = Mood | Literal["all"]


class Filters(State):
    first: Mood | Literal["all"]
    last: Literal["all", 0] | Level
    named: Shown = "all"
    maybe: Mood | Literal["all"] | None = None
    several: Sequence[Mood | Literal["all"]] = ()
    some: AbstractSet[Literal["x"] | Literal["y"]] = frozenset()


def test_a_union_of_choices_has_the_choices_of_each_in_their_order() -> None:
    assert {shape.name: tuple(shape.choices) for shape in field_shapes(Filters)} == {
        "first": ("glad", "sad", "all"),
        "last": ("all", "0", "1", "2"),
        "named": ("glad", "sad", "all"),
        "maybe": ("glad", "sad", "all"),
        "several": ("glad", "sad", "all"),
        "some": ("x", "y"),
    }


def test_a_union_of_choices_is_read_and_written() -> None:
    sent = {
        "first": ("sad",),
        "last": ("0",),
        "named": ("glad",),
        "maybe": ("all",),
        "several": ("glad", "all"),
        "some": ("x", "y"),
    }
    filters = Filters(
        first=Mood.SAD,
        last=0,
        named=Mood.GLAD,
        maybe="all",
        several=("all", Mood.GLAD),
        some={"y", "x"},
    )
    bound = bind_form(Filters, sent)
    assert isinstance(bound, Filters)
    # the members of the enumerations, not their texts
    assert (bound.first, bound.last, bound.named) == (Mood.SAD, 0, Mood.GLAD)
    assert (bound.maybe, bound.several, bound.some) == ("all", (Mood.GLAD, "all"), {"x", "y"})
    written = form_values(filters)
    assert {key: written[key] for key in sent} == sent
    assert bind_form(Filters, {"first": "all", "last": "2"}) == Filters(
        first="all", last=Level.HIGH
    )
    assert bind_form(Filters, {"first": "GLAD", "last": "3"}) == FormErrors(
        fields={"first": "Choose one of the options", "last": "Choose one of the options"}
    )


@pytest.mark.parametrize(
    ("annotation", "match"),
    [
        (Mood | Literal["all", "sad"], "same text"),
        (Literal["1"] | Level, "same text"),
        (Mood | Literal[" "], "as a blank"),
        (Mood | str, "cannot read"),
        (Mood | Literal["all"] | int, "cannot read"),
        (Mood | Literal[True], "cannot read"),
        (Sequence[Mood] | Literal["all"], "cannot read"),
        (Sequence[Mood | Literal["all"] | None], "cannot read"),
    ],
)
def test_a_union_which_is_not_of_choices_told_apart_is_refused(annotation: Any, match: str) -> None:
    kind = type("Kind", (State,), {"__annotations__": {"x": annotation}, "__module__": __name__})
    with pytest.raises(TypeError, match=rf"Kind\.x .*{match}"):
        bind_form(kind, {"x": "all"})


class Account(State):
    name: str
    secret: Annotated[str | None, Sensitive] = None
    count: int = 3
    ratio: float = 0.5
    active: bool = False
    day: date = date(2026, 1, 31)
    clock: time = time(8, 5)
    moment: datetime = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    ident: UUID = UUID(int=7)
    level: Level = Level.LOW
    kind: Literal["a", "b"] = "a"
    rank: Literal[1, 2] = 1
    planet: Planet = Planet.EARTH
    mood: Mood | None = None
    moods: Sequence[Mood] = ()
    ranks: AbstractSet[Literal[1, 2]] = frozenset()
    tags: Sequence[str] = ()
    team: str = ""
    due: date | None = None
    note: str | None = None
    colour: Color = Color.RED
    limit: int | None = None
    weight: float | None = None
    owner: UUID | None = None
    alarm: time | None = None
    seen: datetime | None = None
    seats: int = 1
    ticket: UUID = UUID(int=1)


def words_of(kind: type[State], /, **given: str | FieldText) -> Mapping[str, str | FieldText]:
    return {
        **{attribute.name: attribute.name.title() for attribute in kind.__FIELDS__},
        **given,
    }


ACCOUNT_WORDS = words_of(
    Account,
    tags=FieldText(label="Tags", options=["a", "b", "c"]),
    team=FieldText(label="Team", options=["dev", "ops"]),
    seats=FieldText(label="Seats", options=["1", "2", "3"]),
    ticket=FieldText(
        label="Ticket", options=[str(UUID(int=1)), "12345678-1234-5678-1234-567812345678"]
    ),
)


def test_form_values_are_what_bind_form_reads() -> None:
    account = Account(
        name="Ann",
        secret="hunter2",
        count=4,
        ratio=2.0,
        active=True,
        clock=time(8, 5, 30),
        level=Level.HIGH,
        planet=Planet.PAIR,
        mood=Mood.SAD,
        moods=(Mood.SAD, Mood.GLAD),
        ranks=frozenset({2, 1}),
        tags=("x", "y"),
        due=date(2026, 2, 1),
    )

    values = form_values(account)

    assert values == {
        "name": ("Ann",),
        "count": ("4",),
        "ratio": ("2.0",),
        "active": ("true",),
        "day": ("2026-01-31",),
        "clock": ("08:05:30",),
        "moment": ("2026-01-31T08:05",),
        "ident": ("00000000-0000-0000-0000-000000000007",),
        "level": ("2",),
        "kind": ("a",),
        "rank": ("1",),
        "planet": ("(1, 2)",),
        "mood": ("sad",),
        "moods": ("glad", "sad"),
        "ranks": ("1", "2"),
        "tags": ("x", "y"),
        "team": ("",),
        "due": ("2026-02-01",),
        "colour": ("red",),
        "seats": ("1",),
        "ticket": ("00000000-0000-0000-0000-000000000001",),
        # the keys of the lists, as their groups of checkboxes send them
        "pv-lists": ("moods", "ranks", "tags"),
    }
    # a secret is left out, so what a form shows binds to the rest, the secret at its default
    assert bind_form(Account, values) == account.updating(secret=None, moods=(Mood.GLAD, Mood.SAD))


def test_form_values_leave_out_what_a_form_does_not_send() -> None:
    values = form_values(Account(name="Ann", secret="hunter2"))

    assert "active" not in values
    assert "note" not in values
    assert "secret" not in values
    assert "mood" not in values


def test_form_values_are_keyed_by_the_alias() -> None:
    class Person(State):
        full_name: Annotated[str, Alias("fullName")]

    assert form_values(Person(full_name="Ann")) == {"fullName": ("Ann",)}


@pytest.mark.asyncio
async def test_form_values_write_the_wall_clock_of_the_zone() -> None:
    at = datetime(2026, 7, 1, 10, 30, tzinfo=UTC)
    async with ctx.scope("test", WARSAW):
        values = form_values(Account(name="Ann", moment=at))

        assert values["moment"] == ("2026-07-01T12:30",)
        assert bind_form(Account, values) == Account(name="Ann", moment=at)


class Unreadable(State):
    inner: Sequence[Account]


class Mixed(State):
    either: str | int


@pytest.mark.parametrize("kind", [Unreadable, Mixed, Mapped])
def test_a_state_which_cannot_be_bound_is_refused_in_every_direction(kind: type[State]) -> None:
    with pytest.raises(TypeError) as bound:
        bind_form(kind, {})

    with pytest.raises(TypeError) as shown:
        form_values(kind.__new__(kind))

    with pytest.raises(TypeError) as built:
        ui.fields_of(kind, labels={})

    assert str(bound.value) == str(shown.value) == str(built.value)


def test_a_form_shown_and_sent_binds_to_what_it_showed() -> None:
    account = Account(
        name="Ann",
        count=-4,
        ratio=0.1,
        active=True,
        day=date(2024, 2, 29),
        clock=time(23, 59, 59),
        moment=datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC),
        ident=UUID("12345678-1234-5678-1234-567812345678"),
        level=Level.HIGH,
        kind="b",
        rank=2,
        planet=Planet.PAIR,
        mood=Mood.GLAD,
        moods=(Mood.SAD,),
        ranks=frozenset({1, 2}),
        tags=("a", "b"),
        team="ops",
        due=date(2030, 1, 1),
        note="a < b & c",
        colour=Color.BLUE,
        limit=5,
        weight=2.25,
        owner=UUID(int=9),
        alarm=time(6, 30),
        seen=datetime(2026, 5, 6, 7, 8, 9, tzinfo=UTC),
        seats=3,
        ticket=UUID("12345678-1234-5678-1234-567812345678"),
    )

    for shown in (account, Account(name="Zed")):
        html = render(htmx.form(*ui.fields_of(Account, labels=ACCOUNT_WORDS, value=shown).values()))

        assert bind_form(Account, sent_by(html)) == shown


@pytest.mark.asyncio
async def test_a_form_shown_and_sent_binds_in_another_zone() -> None:
    account = Account(name="Ann", moment=datetime(2026, 7, 1, 10, 30, tzinfo=UTC))
    async with ctx.scope("test", WARSAW):
        html = render(
            htmx.form(*ui.fields_of(Account, labels=ACCOUNT_WORDS, value=account).values())
        )

        assert bind_form(Account, sent_by(html)) == account


def test_no_form_shows_a_secret() -> None:
    typed = {"name": "Ann", "secret": "hunter2"}

    for shown in (Account(name="Ann", secret="hunter2"), typed, None):
        html = render(htmx.form(*ui.fields_of(Account, labels=ACCOUNT_WORDS, value=shown).values()))

        assert "hunter2" not in html
        assert 'type="password"' in html


def test_a_sequence_of_choices_is_sent_once_in_the_order_of_the_choices() -> None:
    shown = Account(name="Ann", moods=(Mood.SAD, Mood.GLAD, Mood.SAD), tags=("b", "a", "b"))

    assert form_values(shown)["moods"] == ("glad", "sad")
    html = render(htmx.form(*ui.fields_of(Account, labels=ACCOUNT_WORDS, value=shown).values()))
    # what the form shows is what form_values says, so what it sends binds the same way
    assert tuple(sent_by(html)["moods"]) == form_values(shown)["moods"]
    assert bind_form(Account, sent_by(html)) == shown.updating(
        moods=(Mood.GLAD, Mood.SAD), tags=("a", "b")
    )


def test_a_sequence_of_texts_with_options_is_sent_in_the_order_of_the_options() -> None:
    shown = Account(name="Ann", tags=("c", "a", "c"))
    html = render(htmx.form(*ui.fields_of(Account, labels=ACCOUNT_WORDS, value=shown).values()))

    assert tuple(sent_by(html)["tags"]) == ("a", "c")


@pytest.mark.asyncio
async def test_a_moment_in_a_repeated_hour_of_the_zone_is_refused_when_sent_back() -> None:
    # the clocks of Warsaw show 02:30 twice on 2026-10-25
    at = datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    async with ctx.scope("test", WARSAW):
        values = form_values(Account(name="Ann", moment=at))

        assert values["moment"] == ("2026-10-25T02:30",)
        assert isinstance(bind_form(Account, values), FormErrors)


def test_a_datetime_without_a_time_zone_is_read_back_aware() -> None:
    naive = datetime(2026, 1, 2, 3, 4)
    read = bind_form(Account, form_values(Account(name="Ann", moment=naive)))

    assert isinstance(read, Account)
    assert read.moment == naive.replace(tzinfo=UTC)
    assert read.moment != naive


def test_a_time_with_a_time_zone_is_read_back_without_one() -> None:
    aware = time(6, 30, tzinfo=UTC)
    read = bind_form(Account, form_values(Account(name="Ann", clock=aware)))

    assert isinstance(read, Account)
    assert read.clock == time(6, 30)
    assert read.clock.tzinfo is None


def test_an_optional_field_without_a_default_is_required() -> None:
    class Needed(State):
        when: date | None

    assert bind_form(Needed, form_values(Needed(when=None))) == FormErrors(
        fields={"when": "Enter a value"}
    )


def test_a_choice_which_a_form_sends_as_a_blank_is_refused() -> None:
    class Blank(State):
        pick: Literal["", "a"]

    with pytest.raises(TypeError, match="pick"):
        bind_form(Blank, {})

    with pytest.raises(TypeError, match="pick"):
        ui.fields_of(Blank, labels={"pick": "Pick"})


def test_a_field_is_named_by_its_name_or_its_key_but_not_both() -> None:
    class Person(State):
        full_name: Annotated[str, Alias("fullName")]

    with pytest.raises(TypeError, match="twice"):
        bind_form(Person, {}, messages={"full_name": "a", "fullName": "b"})

    with pytest.raises(TypeError, match="twice"):
        ui.fields_of(Person, labels={"full_name": "a", "fullName": "b"})

    with pytest.raises(TypeError, match="twice"):
        ui.fields_of(Person, labels={"full_name": "a"}, errors={"full_name": "a", "fullName": "b"})


def test_a_str_is_a_single_line_in_a_form() -> None:
    shown = Account(name="first\nsecond")
    html = render(htmx.form(*ui.fields_of(Account, labels=ACCOUNT_WORDS, value=shown).values()))

    # a browser drops the line breaks of what a text input holds
    assert bind_form(Account, sent_by(html)) == shown.updating(name="firstsecond")
