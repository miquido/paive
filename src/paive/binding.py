"""Bind a submitted form to a haiway ``State``, collecting every error of its fields.

``bind_form`` takes what ``read_form``, ``read_form_values`` or ``MultipartForm.fields`` return
and builds the ``State`` from it - or answers every failure at once, as the messages to show::

    values = await read_form_values(request, limit=16_384)
    if values is None:
        return fragment_response(..., status_code=413)

    match bind_form(Signup, values):
        case FormErrors() as errors:
            return fragment_response(
                htmx.fragment(
                    ui.message(errors.form, tone="error") if errors.form else (),
                    ui.error_summary(errors.fields),
                ),
                status_code=422,
            )

        case signup:
            ...

``errors.fields`` is what ``ui.error_summary`` takes, and it renders nothing when it is empty:
a failure of the form as a whole is in ``errors.form``, shown by ``ui.message`` above.
"""

import re
from collections.abc import Callable, Mapping, MutableMapping, MutableSequence, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date, datetime, time
from enum import Enum
from functools import cache
from math import isfinite
from types import NoneType, UnionType
from typing import Annotated, Any, Final, Literal, Self, Union, get_args, get_origin, get_type_hints
from uuid import UUID

from haiway import State, ValidationError

from paive._context import state_of
from paive._moments import (
    WallClock,
    clock_text,
    day_text,
    local_moment,
    moment_text,
    wall_clock,
    zoned_moment,
)
from paive.texts import BindingText, Texts

__all__ = (
    "FieldError",
    "FormErrors",
    "bind_form",
    "form_values",
)


class FieldError(ValueError):
    """A failure to show the user: raise it from a ``Verifier`` of a ``State`` field, or from its
    ``__init__``.

    Parameters
    ----------
    message : str
        What the user is told.
    field : str | None
        The form field the failure belongs to. Used when raised from ``__init__``, where the field
        is not known otherwise; without it the failure is one of the form as a whole.
    """

    def __init__(
        self,
        message: str,
        /,
        *,
        field: str | None = None,
    ) -> None:
        """Make the failure.

        Parameters
        ----------
        message : str
            What the user is told.
        field : str | None
            The form field the failure belongs to; ``None`` for a failure of the form as a whole.
        """
        super().__init__(message)
        self.message: str = message
        self.field: str | None = field


class FormErrors(State):
    """What ``bind_form`` answers when the form is not valid.

    Parameters
    ----------
    fields : Mapping[str, str]
        The message of each failed field by the name of its form field, in the order of the
        fields of the ``State``. Pass it to ``ui.error_summary``.
    form : str | None
        A failure of the form as a whole.

    Never both empty: every way of making one checks it, ``updating`` and ``copy.replace``
    included.
    """

    fields: Mapping[str, str]
    form: str | None = None

    def __init__(
        self,
        *,
        fields: Mapping[str, str],
        form: str | None = None,
    ) -> None:
        """Make the errors of a form.

        Parameters
        ----------
        fields : Mapping[str, str]
            The message of each failed field by the name of its form field.
        form : str | None
            A failure of the form as a whole.

        Raises
        ------
        ValueError
            When there is neither a failed field nor a failure of the form.
        """
        if not fields and form is None:
            raise ValueError("FormErrors needs a failed field or a failure of the form")

        super().__init__(fields=fields, form=form)

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so it is never empty."""
        return type(self)(**{**self.to_mapping(), **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


# what a field holds, which decides the way its message is worded
type FieldKind = Literal[
    "text", "int", "float", "bool", "date", "datetime", "time", "uuid", "choice"
]

_SCALARS: Mapping[type, FieldKind] = {
    str: "text",
    int: "int",
    float: "float",
    bool: "bool",
    date: "date",
    datetime: "datetime",
    time: "time",
    UUID: "uuid",
}


# what is said of a value which is not valid, by what the field holds - ``invalid`` for the rest
_INVALID: Mapping[FieldKind, Callable[[BindingText], str]] = {
    "int": lambda words: words.invalid_int,
    "float": lambda words: words.invalid_float,
    "date": lambda words: words.invalid_date,
    "datetime": lambda words: words.invalid_datetime,
    "time": lambda words: words.invalid_time,
    "choice": lambda words: words.invalid_choice,
}

# the text of a number, as a form sends it: ASCII only, no digit separators, no names
_INTEGER = re.compile(r"[+-]?[0-9]+", re.ASCII)
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", re.ASCII)


# what a checkbox sends while it is checked (internal): the one owner of the text
CHECKED: Final = "true"


@dataclass(frozen=True, slots=True)
class FieldShape:
    """What a form holds of one field of a ``State`` (internal, shared with the components)."""

    name: str
    key: str
    kind: FieldKind
    many: bool
    # a secret: shown by no form, echoed by none
    sensitive: bool
    # the default of the field, ``None`` when it has none
    default: Callable[[], Any] | None
    # the values of a ``Literal`` and of an enumeration by the text a form sends: haiway takes no
    # text for an integer ``Literal`` or a plain ``Enum``. Empty for any other field
    choices: Mapping[str, Any]

    @property
    def required(self) -> bool:
        """Without a default, a form which lacks the field is refused - ``X | None`` included."""
        return self.default is None


def _unwrapped(annotation: Any) -> Any:
    while get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]

    return annotation


def _without_none(annotation: Any) -> Any:
    annotation = _unwrapped(annotation)
    if get_origin(annotation) not in (Union, UnionType):
        return annotation

    options: Sequence[Any] = [option for option in get_args(annotation) if option is not NoneType]
    if len(options) == 1:
        return _unwrapped(options[0])

    return annotation


def _scalar_kind(annotation: Any) -> FieldKind | None:
    annotation = _unwrapped(annotation)
    if isinstance(annotation, type):
        scalar: type[Any] = annotation
        if issubclass(scalar, Enum):
            return "choice"

        return _SCALARS.get(scalar)

    if get_origin(annotation) is Literal:
        values: Sequence[Any] = get_args(annotation)
        if values and all(type(value) in (str, int) for value in values):
            return "choice"

    return None


def _optional(annotation: Any) -> bool:
    annotation = _unwrapped(annotation)
    return get_origin(annotation) in (Union, UnionType) and NoneType in get_args(annotation)


def _kind_of(annotation: Any) -> tuple[FieldKind, bool] | None:
    annotation = _without_none(annotation)
    if get_origin(annotation) in (Sequence, AbstractSet):
        items: Sequence[Any] = get_args(annotation)
        kind: FieldKind | None = _scalar_kind(items[0]) if len(items) == 1 else None
        return None if kind is None or kind == "bool" else (kind, True)

    kind = _scalar_kind(annotation)
    return None if kind is None else (kind, False)


def _choices(kind: type[State], name: str, annotation: Any, /) -> Mapping[str, Any]:
    annotation = _without_none(annotation)
    if get_origin(annotation) in (Sequence, AbstractSet):
        annotation = _unwrapped(get_args(annotation)[0])

    values: Sequence[Any]
    if get_origin(annotation) is Literal:
        values = get_args(annotation)
        texts: Sequence[str] = [str(value) for value in values]

    elif isinstance(annotation, type) and issubclass(annotation, Enum):
        enumeration: type[Enum] = annotation
        values = list(enumeration)
        # the text of a member is the one of its value, as for a ``Literal``
        texts = [str(member.value) for member in enumeration]

    else:
        return {}

    if any(not text.strip() for text in texts):
        raise TypeError(f"{kind.__qualname__}.{name} has a choice which a form sends as a blank")

    if len(set(texts)) != len(texts):
        raise TypeError(
            f"{kind.__qualname__}.{name} has choices which a form sends as the same text"
        )

    return dict(zip(texts, values, strict=True))


@cache
def field_shapes(kind: type[State]) -> Sequence[FieldShape]:
    """The fields ``bind_form`` reads from a form, in the order of ``kind`` (internal).

    Raises
    ------
    TypeError
        For a field of a type ``bind_form`` cannot read from a form.
    """
    hints: Mapping[str, Any] = get_type_hints(kind, include_extras=True)
    shapes: MutableSequence[FieldShape] = []
    for attribute in kind.__FIELDS__:
        resolved: tuple[FieldKind, bool] | None = _kind_of(hints.get(attribute.name))
        if resolved is None:
            raise TypeError(
                f"{kind.__qualname__}.{attribute.name} has a type bind_form cannot read from a form"
            )

        if resolved[0] == "bool" and _optional(hints.get(attribute.name)):
            raise TypeError(
                f"{kind.__qualname__}.{attribute.name} is an optional bool: "
                "a checkbox has two states, make it a bool"
            )

        shapes.append(
            FieldShape(
                name=attribute.name,
                key=attribute.key,
                kind=resolved[0],
                many=resolved[1],
                sensitive=attribute.redaction is not None,
                default=attribute.default if attribute.default.available else None,
                choices=_choices(kind, attribute.name, hints[attribute.name]),
            )
        )

    return tuple(shapes)


def shape_named(shapes: Sequence[FieldShape], name: str, /) -> FieldShape | None:
    """The field a text names, by its name or else its form key (internal): the one rule of it."""
    return next((shape for shape in shapes if shape.name == name), None) or next(
        (shape for shape in shapes if shape.key == name), None
    )


def given_by_field[Item](
    kind: type[State],
    shapes: Sequence[FieldShape],
    given: Mapping[str, Item],
    /,
    *,
    what: str,
) -> Mapping[str, Item]:
    """What is given by the name or the form key of fields, by the name of each (internal).

    Raises
    ------
    TypeError
        When a key names no field, or one field is named twice, by its name and by its key.
    """
    if unknown := sorted(name for name in given if shape_named(shapes, name) is None):
        raise TypeError(f"{what} of {kind.__qualname__} name no field: {', '.join(unknown)}")

    found: MutableMapping[str, Item] = {}
    for name, item in given.items():
        shape: FieldShape = shape_named(shapes, name)  # pyright: ignore[reportAssignmentType]
        if shape.name in found:
            raise TypeError(
                f"{what} of {kind.__qualname__} name {shape.name} twice, by its name and its key"
            )

        found[shape.name] = item

    return found


def submitted_texts(value: str | Sequence[str] | None, /) -> Sequence[str]:
    # what a form sent under a key, blanks left out - ``bind_form`` reads this (internal)
    match value:
        case None:
            return ()

        case str():
            return (value,) if value.strip() else ()

        case values:
            return tuple(item for item in values if item.strip())


def _text_of(shape: FieldShape, item: Any, /) -> str:
    # what a form sends for one value of the field, as ``bind_form`` reads it back
    match shape.kind:
        case "float":
            return repr(float(item))

        case "date":
            return day_text(item) or ""

        case "time":
            return clock_text(item, seconds=item.second != 0)

        case "datetime":
            # the wall clock of the ``time_zone`` of the ``Formats``, as ``ui.datetime_field``
            at: datetime = local_moment(item).replace(tzinfo=None)
            return moment_text(at, seconds=at.second != 0)

        case "choice":
            return next((text for text, value in shape.choices.items() if value == item), str(item))

        case _:
            return str(item)


def field_texts(shape: FieldShape, value: Any, /) -> Sequence[str]:
    """What a form showing ``value`` in the field sends under its key: nothing for none (internal).

    A ``bool`` sends ``CHECKED`` while it is ``True``, as a checkbox, and nothing otherwise. A
    choice - one of a sequence or a set too - is written in the order of the choices and once, as
    the group of controls which shows it sends it; a set of anything else is sorted by its texts.
    """
    if value is None:
        return ()

    if shape.kind == "bool":
        return (CHECKED,) if value else ()

    if not shape.many:
        return (_text_of(shape, value),)

    texts: Sequence[str] = tuple(_text_of(shape, item) for item in value)
    if shape.kind == "choice":
        # the controls of a choice send each option once, in the order of the options
        return tuple(text for text in shape.choices if text in texts)

    # a set has no order of its own
    return tuple(sorted(texts)) if isinstance(value, AbstractSet) else texts


def form_values(state: State, /) -> Mapping[str, Sequence[str]]:
    """The values a form showing ``state`` sends: what ``bind_form`` reads, for what a form holds.

    The keys are the form keys (the alias of a field, else its name), the values the texts of the
    controls ``ui.fields_of`` writes: numbers as written, ``float`` by ``repr``, a ``date`` as
    ``2026-01-31``, a ``time`` as ``08:05`` (``:SS`` when it has seconds), a ``datetime`` as the
    wall clock of the ``time_zone`` of the ``Formats`` of the context, an enumeration or a
    ``Literal`` as the text of its value. A ``bool`` is ``"true"`` while it is ``True`` and left out
    otherwise, as a checkbox sends nothing when unchecked, and so is a field which holds ``None``.
    A choice in a ``Sequence`` or a ``Set`` is written once, in the order of the choices; any other
    set in the order of its texts.

    A field marked ``Sensitive`` is left out: a secret is shown by no form. A form which shows it
    sends nothing for it, and ``bind_form`` takes its default.

    ``bind_form(type(state), form_values(state))`` is ``state`` again, but for what a form cannot
    hold:

    - the fractions of a second of a ``time`` and a ``datetime``, and the time zone of a ``time``
      (read back without one)
    - a ``datetime`` without a time zone, which is read back aware, as UTC taken in the zone of the
      ``Formats``; and one in an hour which the clocks of that zone repeat or skip, which
      ``bind_form`` refuses
    - a blank text, which is absent, so a required field fails and an optional one is its default
    - a field which is optional (``X | None``) with a default other than ``None``, holding
      ``None``, which reads back as the default; and one without a default (``X | None`` is
      required), which a form cannot send empty
    - a secret
    - a ``Sequence[str]`` which ``ui.fields_of`` shows as a group given ``options``: the order is
      the one of the options, and a repeated text is sent once

    Parameters
    ----------
    state : State
        The ``State`` a form shows.

    Returns
    -------
    Mapping[str, Sequence[str]]
        The texts sent under each key.

    Raises
    ------
    TypeError
        When a field of ``state`` has a type ``bind_form`` cannot read from a form.
    """
    values: MutableMapping[str, Sequence[str]] = {}
    for shape in field_shapes(type(state)):
        if shape.sensitive:
            continue

        if texts := field_texts(shape, getattr(state, shape.name)):
            values[shape.key] = texts

    return values


def _checked(shape: FieldShape, text: Any, /) -> Any:
    # haiway reads more than a form sends (digit separators, other scripts, names of numbers),
    # and no number from a text at all: a number is read here, from what a form sends only
    if not isinstance(text, str):
        return text

    candidate: str = text.strip()
    if shape.kind == "int":
        if _INTEGER.fullmatch(candidate) is None:
            raise ValueError("Not a whole number")

        return int(candidate)

    if shape.kind == "float":
        if _DECIMAL.fullmatch(candidate) is None or not isfinite(number := float(candidate)):
            raise ValueError("Not a number")

        return number

    return text


def _message(
    shape: FieldShape,
    cause: BaseException | None,
    messages: Mapping[str, str],
) -> str:
    # ``messages`` by the name of the field
    if isinstance(cause, ValidationError):
        cause = cause.cause

    if isinstance(cause, FieldError):
        return cause.message

    if (given := messages.get(shape.name)) is not None:
        return given

    words: BindingText = state_of(Texts).binding
    if cause is None:
        return words.missing_choice if shape.kind == "choice" else words.missing

    if isinstance(cause, _WallClockError):
        return (
            words.ambiguous_datetime if cause.problem == "ambiguous" else words.nonexistent_datetime
        )

    return _INVALID.get(shape.kind, lambda words: words.invalid)(words)


def _failure(
    error: BaseException,
    shapes: Sequence[FieldShape],
) -> FormErrors | None:
    cause: BaseException | None = error
    path: str | None = None
    if isinstance(error, ValidationError):
        cause = error.cause
        path = error.path[0].lstrip(".") if error.path else None

    if not isinstance(cause, FieldError):
        return None

    target: FieldShape | None = (
        shape_named(shapes, cause.field) if cause.field is not None else None
    )
    if target is None and path is not None:
        target = shape_named(shapes, path)

    if target is None:
        return FormErrors(fields={}, form=cause.message)

    return FormErrors(fields={target.key: cause.message})


def _leaves(error: BaseException, /) -> Sequence[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(
            leaf
            for inner in error.exceptions  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
            for leaf in _leaves(inner)  # pyright: ignore[reportUnknownArgumentType]
        )

    return (error,)


def _input_failure(error: Exception, /) -> BaseException | None:
    # what a field refused - haiway answers a union (``date | None``) with a group of the failure
    # of each alternative; a ``FieldError`` in it is the one to show. ``None`` for anything else,
    # a programming error which propagates
    leaves: Sequence[BaseException] = _leaves(error)
    if not all(isinstance(leaf, (ValueError, TypeError, ValidationError)) for leaf in leaves):
        return None

    for leaf in leaves:
        cause: BaseException = leaf.cause if isinstance(leaf, ValidationError) else leaf
        if isinstance(cause, FieldError):
            return cause

    return leaves[0]


class _WallClockError(ValueError):
    # a date and time which the clocks of the zone show twice or never; said by ``_message``, so
    # the ``messages`` of the call come first, as for any other invalid value
    def __init__(self, problem: WallClock, /) -> None:
        super().__init__(f"The time is {problem} in the time zone")
        self.problem: WallClock = problem


def _zoned(text: Any, /) -> Any:
    # a ``datetime-local`` text has no offset: it is the wall clock of the ``time_zone`` of the
    # ``Formats`` of the context (the one ``ui.datetime_field`` writes in), so it is written again
    # with the offset of that moment. A text with an offset, or one which is no datetime, is kept
    # as it was sent - the second is refused by the field itself. A time which is ambiguous in that
    # zone (the clocks go back) or does not exist in it (they go forward) is refused
    if not isinstance(text, str):
        return text

    try:
        at: datetime = datetime.fromisoformat(text.strip())

    except ValueError:
        return text

    if at.tzinfo is not None:
        return text

    # a wall clock time the clocks make twice, or skip, is no single moment: not guessed
    if (problem := wall_clock(at)) is not None:
        raise _WallClockError(problem)

    return zoned_moment(at).isoformat()


class _Missing(Exception):
    """A required field which the form does not hold."""


def _read_field(
    shape: FieldShape,
    attribute: Any,
    value: str | Sequence[str] | None,
    /,
) -> Mapping[str, Any]:
    # what the field adds to the state, nothing when it is absent and optional - raises what
    # bind_form collects as the failure of the field
    present: Sequence[str] = submitted_texts(value)
    if shape.kind == "bool":
        # absent is False, whatever the default - a checkbox sends nothing when unchecked
        return {shape.name: attribute.validate(bool(present))}

    if not present:
        if shape.required:
            raise _Missing

        return {}

    texts: Sequence[Any] = [_checked(shape, shape.choices.get(text, text)) for text in present]

    if shape.kind == "datetime":
        texts = [_zoned(text) for text in texts]

    return {shape.name: attribute.validate(texts if shape.many else texts[-1])}


def bind_form[S: State](
    kind: type[S],
    values: Mapping[str, str | Sequence[str]],
    /,
    *,
    messages: Mapping[str, str] | None = None,
) -> S | FormErrors:
    """Build ``kind`` from the values of a submitted form, or answer every error of it.

    The form is read by the fields of ``kind``, through their keys (the alias, else the name);
    keys of ``values`` which are no field - buttons, tokens - are ignored. A blank value - empty
    or whitespace only - counts as absent; any other value is passed on unchanged. A scalar
    given several times takes the last value which is not blank, a sequence takes them all. A
    ``bool`` is ``True`` when it is present, as a checkbox is, and never required; it is
    ``False`` when absent, whatever its default. An absent optional field is left out, so its
    default applies.

    An ``int`` is read from ASCII digits with an optional sign, surrounded by whitespace at most:
    ``1_000``, ``٣`` or ``1e3`` are refused. A ``float`` is read from ASCII decimal or exponent
    notation and must be finite: ``nan``, ``inf``, ``1e400`` or ``1_0`` are refused.

    Supported are ``str``, ``int``, ``float``, ``bool``, ``date``, ``datetime``, ``time``,
    ``UUID``, enumerations and ``Literal`` of ``str`` or ``int``, each of them optional too (but
    ``bool``: a checkbox has two states), and ``Sequence`` or ``Set`` of them (but ``bool``). Any
    other field, and an optional ``bool``, makes the call raise ``TypeError``, as does a key of
    ``messages`` which is no field.

    Every failing field is collected. The message of one is, first that applies: the message of
    a ``FieldError`` raised by a verifier of the field, ``messages`` of its name (the form key or
    the name of the field), or the ``BindingText`` of ``Texts`` by the kind of the field. A
    ``FieldError`` raised by the ``__init__`` of ``kind`` is answered the same way - for its
    ``field``, else for the form as a whole. A verifier of a field is caught for ``ValueError``,
    ``TypeError`` and haiway's ``ValidationError`` only - ``bool`` fields included, and the group
    of them which an optional field fails with - and ``__init__`` of ``kind`` for ``FieldError``
    and ``ValidationError`` caused by one; any other exception (an ``AttributeError`` of a buggy
    verifier, say) propagates, as a programming error.

    Parameters
    ----------
    kind : type[S]
        The ``State`` to build.
    values : Mapping[str, str | Sequence[str]]
        What ``read_form``, ``read_form_values`` or ``MultipartForm.fields`` return. A ``str``
        is one value.
    messages : Mapping[str, str] | None
        Messages to show instead of the defaults, by field.

    Returns
    -------
    S | FormErrors
        The state, or the errors to show.
    """
    shapes: Sequence[FieldShape] = field_shapes(kind)
    given: Mapping[str, str] = given_by_field(kind, shapes, messages or {}, what="messages")

    attributes = {attribute.name: attribute for attribute in kind.__FIELDS__}
    validated: MutableMapping[str, Any] = {}
    failed: MutableMapping[str, str] = {}
    for shape in shapes:
        try:
            outcome: Mapping[str, Any] = _read_field(
                shape, attributes[shape.name], values.get(shape.key)
            )

        except _Missing:
            failed[shape.key] = _message(shape, None, given)
            continue

        except Exception as exc:
            if (cause := _input_failure(exc)) is None:
                raise

            failed[shape.key] = _message(shape, cause, given)
            continue

        validated.update(outcome)

    if failed:
        return FormErrors(fields=failed)

    try:
        return kind(**validated)

    except (FieldError, ValidationError) as exc:
        if (errors := _failure(exc, shapes)) is None:
            raise

        return errors
