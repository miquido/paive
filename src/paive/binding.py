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
                    ui.error_summary(*errors.messages),
                ),
                status_code=422,
            )

        case signup:
            ...

``*errors.messages`` is what ``ui.error_summary`` takes, and it renders nothing when it is empty:
a failure of the form as a whole is in ``errors.form``, shown by ``ui.message`` above.
"""

import re
from collections.abc import Callable, Mapping, MutableMapping, MutableSequence, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from functools import cache, partial
from math import isfinite
from types import NoneType, UnionType
from typing import (
    Annotated,
    Any,
    Final,
    Literal,
    Self,
    TypeAliasType,
    TypeIs,
    Union,
    cast,
    get_args,
    get_origin,
    get_type_hints,
)
from uuid import UUID

from haiway import State, ValidationError, Validator, Verifier
from haiway.attributes import Attribute

from paive._context import state_of
from paive._hooks import LISTS
from paive._moments import (
    WallClock,
    clock_text,
    day_text,
    instant,
    local_moment,
    moment_text,
    shown_moment,
    wall_clock,
    wants_seconds,
    zoned_moment,
)
from paive._zones import UTC_ZONE
from paive.formatting import Formats, day, decimal, formats_of, moment, number, time_of_day
from paive.texts import BindingText, Texts

__all__ = (
    "Bounds",
    "Control",
    "FieldError",
    "FieldMessage",
    "FormErrors",
    "Length",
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
        The form field the failure belongs to, by its name or its form key. Used when raised from
        ``__init__``, where the field is not known otherwise; without it - or naming no field of
        the form - the failure is one of the form as a whole. A field of a nested ``State`` is
        named dotted (``"address.street"``) from the ``__init__`` of the one which holds it, and
        as it is (``"street"``) from the ``__init__`` of the nested one.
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
            The form field the failure belongs to, dotted for a field of a nested ``State``;
            ``None`` for a failure of the form as a whole.
        """
        super().__init__(message)
        self.message: str = message
        self.field: str | None = field


class FieldMessage(State):
    """The error of one form field, the item of ``ui.error_summary``.

    Parameters
    ----------
    field : str
        The name of the form field.
    message : str
        What the user is told.
    """

    field: str
    message: str


class FormErrors(State):
    """What ``bind_form`` answers when the form is not valid.

    Parameters
    ----------
    fields : Mapping[str, str]
        The message of each failed field by the name of its form field, in the order of the
        fields of the ``State``; a field of a nested ``State`` by its dotted key
        (``address.street``), in the place of the nested field. ``messages`` is the same as
        ``FieldMessage``s.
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

    @property
    def messages(self) -> Sequence[FieldMessage]:
        """The failed ``fields`` as a ``FieldMessage`` each, in their order."""
        return tuple(
            FieldMessage(field=field, message=message) for field, message in self.fields.items()
        )

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so it is never empty."""
        return type(self)(**{**self.to_mapping(), **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


def _fewest(value: int | None) -> int | None:
    # what the type cannot say: a count is not negative
    if value is not None and value < 0:
        raise ValueError("The min of a Length is not negative")

    return value


def _most(value: int | None) -> int | None:
    # an empty text is refused as absent before its length is counted: a max of 0 allows nothing
    if value is not None and value < 1:
        raise ValueError("The max of a Length is at least 1")

    return value


class Length(State):
    """The number of characters a single text may have: metadata of a field of a ``State``.

    Declared with ``Annotated``, which haiway requires to be the outermost annotation of a field:
    ``name: Annotated[str, Length(max=80)]``, and for an optional field ``Annotated[str | None,
    Length(max=80)] = None`` (``Annotated[str, Length(max=80)] | None`` is refused by haiway with a
    ``TypeError``). It belongs to a single ``str`` - a ``Sensitive`` one, a password, included - and
    nothing else. ``bind_form`` refuses a text outside it, counting as the browser does for
    ``minlength`` and ``maxlength``: the UTF-16 code units of the text (a character outside the
    Basic Multilingual Plane, an emoji say, is two) with every ``"\\r\\n"`` counted as one. And
    ``ui.fields_of`` gives the control ``minlength`` - and no ``maxlength``: the browser would cut
    a longer text as it is typed or pasted, where ``bind_form`` says it is too long. Where the
    ``FieldText`` of the field gives no ``hint``, ``ui.fields_of`` writes one from the limits, in
    the ``hint_length_*`` words of ``Texts.binding`` (a ``min`` of 0, which refuses nothing, is not
    stated).

    A ``State``: every way of making one checks it, ``updating`` and ``copy.replace`` included.

    Parameters
    ----------
    min : int | None
        The fewest UTF-16 code units, not negative.
    max : int | None
        The most UTF-16 code units, at least 1 and not below ``min``.
    """

    min: Annotated[int | None, Verifier(_fewest)] = None
    max: Annotated[int | None, Verifier(_most)] = None

    def __init__(
        self,
        *,
        min: int | None = None,  # noqa: A002
        max: int | None = None,  # noqa: A002
    ) -> None:
        """Make the length.

        Parameters
        ----------
        min : int | None
            The fewest UTF-16 code units.
        max : int | None
            The most UTF-16 code units.

        Raises
        ------
        ValidationError
            When a field breaks its rule, as for any ``State``: one which is not a whole number (a
            ``bool`` is none), ``min`` negative or ``max`` below 1.
        ValueError
            When both are ``None``, or ``min`` is above ``max``.
        """
        super().__init__(min=min, max=max)
        # the fields are verified one by one - how they stand to each other is checked here
        if self.min is None and self.max is None:
            raise ValueError("A Length needs a min or a max")

        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("The min of a Length is above its max")

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so it is checked."""
        return type(self)(**{**self.to_mapping(), **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


def _verified_bound[Bound: int | float | date | time | datetime | None](value: Bound) -> Bound:
    # what the type of a bound cannot say: a number is finite, a time or a datetime has no fraction
    # of a second (no form sends one), and a time has no time zone (it is compared on its wall
    # clock). An ``int`` is always finite, and too large for a float to hold it may be
    if isinstance(value, float) and not isfinite(value):
        raise ValueError("A bound is finite")

    if isinstance(value, time | datetime) and value.microsecond:
        raise ValueError("A time or datetime bound has no fraction of a second")

    if isinstance(value, time) and value.tzinfo is not None:
        raise ValueError("A time bound has no time zone")

    return value


class Bounds(State):
    """The smallest and the largest value of a number, date, time or datetime: metadata of a field.

    Declared with ``Annotated``, outermost, as ``Length``:
    ``age: Annotated[int, Bounds(min=0, max=150)]``. The
    bounds are of the kind of the field - an ``int`` field takes ``int`` bounds, a ``float`` one
    ``int`` or ``float``, a ``date`` field ``date`` (no ``datetime``), a ``time`` field ``time``, a
    ``datetime`` field ``datetime`` (one without a time zone is UTC). A ``time`` or ``datetime``
    bound has no fraction of a second, as no form can send one. ``bind_form`` refuses a value
    outside them, and ``ui.fields_of`` gives the control ``min`` and ``max`` (a ``datetime`` as the
    wall clock of the ``time_zone`` of the ``Formats``; not that end where its wall clock is past
    an end of the calendar, which the input cannot hold - the message of a refusal then writes the
    bound in UTC, or as it is given where it is past the calendar in UTC too). Where the
    ``FieldText`` of the field gives no ``hint``, ``ui.fields_of`` writes one from the bounds, in
    the ``hint_number_*`` words of ``Texts.binding`` for a number and ``hint_earliest``,
    ``hint_latest`` and ``hint_period`` for the rest, each bound written as a refusal writes it.

    A ``State``: every way of making one checks it, ``updating`` and ``copy.replace`` included.

    Parameters
    ----------
    min : int | float | date | time | datetime | None
        The smallest value.
    max : int | float | date | time | datetime | None
        The largest value, not below ``min``.
    """

    min: Annotated[int | float | date | time | datetime | None, Verifier(_verified_bound)] = None
    max: Annotated[int | float | date | time | datetime | None, Verifier(_verified_bound)] = None

    def __init__(
        self,
        *,
        min: int | float | date | time | datetime | None = None,  # noqa: A002
        max: int | float | date | time | datetime | None = None,  # noqa: A002
    ) -> None:
        """Make the bounds.

        Parameters
        ----------
        min : int | float | date | time | datetime | None
            The smallest value.
        max : int | float | date | time | datetime | None
            The largest value.

        Raises
        ------
        ValidationError
            When a field breaks its rule, as for any ``State``: a bound of none of those types (a
            ``bool`` is none), a ``float`` which is not finite, a ``time`` with a time zone, or a
            ``time`` or ``datetime`` with a ``microsecond``.
        ValueError
            When both are ``None``, the two are of different kinds, or ``min`` is above ``max``.
        """
        super().__init__(min=min, max=max)
        # the fields are verified one by one - how they stand to each other is checked here
        if self.min is None and self.max is None:
            raise ValueError("Bounds need a min or a max")

        kinds: AbstractSet[FieldKind] = {
            _bound_kind(bound) for bound in (self.min, self.max) if bound is not None
        }
        if not any(kinds <= set(takes) for takes in _BOUND_KINDS.values()):
            raise ValueError("The min and the max of Bounds are of different kinds")

        if self.min is not None and self.max is not None and _above(self.min, self.max):
            raise ValueError("The min of Bounds is above its max")

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so it is checked."""
        return type(self)(**{**self.to_mapping(), **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


def _above(value: Any, limit: Any, /) -> bool:
    # whether ``value`` is past ``limit`` from below, compared as the field does: a datetime as a
    # moment (without a time zone it is UTC), a time on its wall clock
    if isinstance(value, datetime):
        return instant(value) > instant(limit)

    if isinstance(value, time):
        return value.replace(tzinfo=None) > limit.replace(tzinfo=None)

    return value > limit


def _rows(value: int | None) -> int | None:
    if value is not None and value < 1:
        raise ValueError("The lines of a Control are at least 1")

    return value


def _autocomplete(value: str | None) -> str | None:
    if value is not None and not value.strip():
        raise ValueError("The autocomplete of a Control is not blank")

    return value


class Control(State):
    """How the control of a field is written, where it is not a word: metadata of a field.

    Declared with ``Annotated``, outermost, as ``Length``:
    ``bio: Annotated[str, Control(lines=4)]``,
    ``email: Annotated[str, Control(autocomplete="email")]``,
    ``due: Annotated[date, Control(picker="calendar")]``. ``ui.fields_of`` and ``ui.model_form``
    read it; ``bind_form`` and ``form_values`` do not: they read and write a value the same with
    or without one. The words of a control (label, hint, placeholder, options) stay in
    ``FieldText``.

    ``lines`` makes the control of a single ``str`` which is not ``Sensitive`` a ``ui.text_area``
    of that many rows. ``autocomplete`` belongs to a field whose control is an input, a text area
    or a select - a single ``str`` (a password too), number, ``UUID``, date, time or datetime, a
    single choice, or a single ``str``, ``int`` or ``UUID`` given ``options`` by its ``FieldText``
    - and not to a checkbox or a group of them. ``picker`` belongs to a single ``date`` or
    ``datetime`` and is the one of ``ui.date_field`` and ``ui.datetime_field``. What the control of
    its field cannot take is a ``TypeError`` of ``ui.fields_of`` and ``ui.model_form``, which know
    the control: ``lines`` on anything but a text area (a field which ``options`` make a select
    included), ``autocomplete`` on a checkbox or a group, ``picker`` on anything but a single date
    or datetime, ``counter`` on anything but the input or the text area of a text with a ``Length``
    which has a ``max``. A ``Control`` with nothing set changes nothing. Which control takes the
    focus is no part of the type: it is the ``autofocus`` of the call of ``ui.fields_of`` or
    ``ui.model_form``.

    A ``State``: every way of making one checks it, ``updating`` and ``copy.replace`` included.

    Parameters
    ----------
    lines : int | None
        The rows of a multi-line text. At least 1.
    autocomplete : str | None
        The ``autocomplete`` of the control (``"email"``, ``"current-password"``), not blank.
    picker : Literal["native", "calendar"] | None
        What the days of a date are chosen from, as the ``picker`` of ``ui.date_field``:
        ``"calendar"``, the one of the library, or ``"native"``, the one of the browser, as when not
        given.
    counter : bool
        Whether the characters typed are counted against the ``max`` of the ``Length`` of the field
        (``62 / 280``), as the ``counter`` of ``ui.field`` and ``ui.text_area``.
    """

    lines: Annotated[int | None, Verifier(_rows)] = None
    autocomplete: Annotated[str | None, Verifier(_autocomplete)] = None
    picker: Literal["native", "calendar"] | None = None
    counter: bool = False


# what a field holds, which decides the way its message is worded
type FieldKind = Literal[
    "text", "int", "float", "bool", "date", "datetime", "time", "uuid", "choice"
]

# the kinds of bound a field of each kind takes: the one table of it, for ``Bounds`` and the fields
_BOUND_KINDS: Mapping[FieldKind, Sequence[FieldKind]] = {
    "int": ("int",),
    "float": ("int", "float"),
    "date": ("date",),
    "time": ("time",),
    "datetime": ("datetime",),
}


def _bound_kind(value: int | float | date | time | datetime, /) -> FieldKind:
    # what a bound is, as the kind of the field which holds such a value; haiway refuses a ``bool``
    match value:
        case int():
            return "int"

        case float():
            return "float"

        case datetime():
            return "datetime"

        case date():
            return "date"

        case time():
            return "time"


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

# what the names, and the ids, of the two inputs of ``ui.datetime_field`` add to the one of the
# field (internal): ``at-date`` and ``at-time``. No name of a field holds a ``-``, only an alias may
DATE_PART: Final = "-date"
TIME_PART: Final = "-time"


@dataclass(frozen=True, slots=True)
class Refused:
    """A field which the form may not leave blank: blank, it fails as missing (internal)."""


@dataclass(frozen=True, slots=True)
class Preset:
    """A field which a blank reads as ``value()``, which its control shows before any input
    (internal): the default of the field, or its value in the default of a nested ``State`` which
    holds it.
    """

    value: Callable[[], Any]


@dataclass(frozen=True, slots=True)
class Clearable:
    """A field inside a nested ``State`` which a form leaves ``None`` when every field of it is
    blank (internal): its control is not required and shows nothing before any input. When the
    nested ``State`` is filled in part, a blank reads as ``blank`` says.
    """

    blank: Refused | Preset


# what a blank control of a field is read as - for every field but a ``bool``, which is ``False``
# when blank (a checkbox sends nothing when unchecked) and whose ``Preset`` only says what it shows
type Blank = Refused | Preset | Clearable


@dataclass(frozen=True, slots=True)
class FieldShape:
    """What a form holds of one field of a ``State`` (internal, shared with the components).

    A field of a nested ``State`` has the dotted name and key of its path (``address.street``).
    """

    name: str
    key: str
    kind: FieldKind
    many: bool
    # a secret: shown by no form, echoed by none
    sensitive: bool
    blank: Blank
    # the values of a ``Literal`` and of an enumeration by the text a form sends: haiway takes no
    # text for an integer ``Literal`` or a plain ``Enum``. Empty for any other field
    choices: Mapping[str, Any]
    # the limits declared on the type with ``Annotated``, raw: nothing of the context is in here
    length: Length | None
    bounds: Bounds | None
    # how the control is written, declared on the type with ``Control``
    control: Control | None

    @property
    def parts(self) -> Sequence[str]:
        """What the keys a form sends the field under add to ``key``: nothing, and for a
        ``datetime`` the two of ``ui.datetime_field`` as well.
        """
        return ("", DATE_PART, TIME_PART) if self.kind == "datetime" else ("",)

    @property
    def required(self) -> bool:
        """Whether a form which leaves the field blank is refused - ``X | None`` included."""
        return isinstance(self.blank, Refused)

    @property
    def listed(self) -> bool:
        """Whether the field is a list which the key ``pv-lists`` can name: a ``Sequence`` or a
        ``Set`` which is not a secret - no form shows a secret, so none sends its key.
        """
        return self.many and not self.sensitive


def unwrapped(annotation: Any) -> Any:
    # the type itself: no ``Annotated`` around it, no ``type`` alias which stands for it
    while True:
        if get_origin(annotation) is Annotated:
            annotation = get_args(annotation)[0]

        elif isinstance(annotation, TypeAliasType):
            annotation = annotation.__value__

        else:
            return annotation


def _without_none(annotation: Any) -> Any:
    annotation = unwrapped(annotation)
    if get_origin(annotation) not in (Union, UnionType):
        return annotation

    options: Sequence[Any] = [option for option in get_args(annotation) if option is not NoneType]
    # the union of one type is the type itself
    return unwrapped(Union[tuple(options)])  # noqa: UP007 - made at runtime


def _choice_values(annotation: Any, /) -> Sequence[Any] | None:
    # the values a field of choices takes, in the order they are declared: those of an enumeration,
    # of a ``Literal`` of ``str`` or ``int``, or of a union of nothing but these. ``None`` for any
    # other type
    annotation = unwrapped(annotation)
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        enumeration: type[Enum] = annotation
        return tuple(enumeration)

    if get_origin(annotation) is Literal:
        values: Sequence[Any] = get_args(annotation)
        return values if values and all(type(value) in (str, int) for value in values) else None

    if get_origin(annotation) not in (Union, UnionType):
        return None

    joined: MutableSequence[Any] = []
    for option in get_args(annotation):
        choices: Sequence[Any] | None = _choice_values(option)
        if choices is None:
            return None

        joined.extend(choices)

    return joined


def _scalar_kind(annotation: Any) -> FieldKind | None:
    if _choice_values(annotation) is not None:
        return "choice"

    annotation = unwrapped(annotation)
    return _SCALARS.get(annotation) if isinstance(annotation, type) else None


def optional_type(annotation: Any) -> bool:
    annotation = unwrapped(annotation)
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
        annotation = get_args(annotation)[0]

    values: Sequence[Any] = _choice_values(annotation) or ()
    # the text of a member of an enumeration is the one of its value, as for a ``Literal``
    texts: Sequence[str] = [
        str(value.value if isinstance(value, Enum) else value) for value in values
    ]
    if any(not text.strip() for text in texts):
        raise TypeError(f"{kind.__qualname__}.{name} has a choice which a form sends as a blank")

    if len(set(texts)) != len(texts):
        raise TypeError(
            f"{kind.__qualname__}.{name} has choices which a form sends as the same text"
        )

    return dict(zip(texts, values, strict=True))


def _extras(annotation: Any, /) -> Sequence[Any]:
    # the metadata of an ``Annotated``, through the ``type`` aliases which stand for one and the
    # ``Annotated`` (or alias of one) it wraps, as haiway reads them
    while isinstance(annotation, TypeAliasType):
        annotation = annotation.__value__

    if get_origin(annotation) is not Annotated:
        return ()

    inner, *extras = get_args(annotation)
    return (*_extras(inner), *extras)


def _rules(annotation: Any, /) -> Sequence[Any]:
    # what refuses or changes a value of the type: the limits, and the functions of the others, as
    # two ``Verifier`` of one function are not equal
    rules: MutableSequence[Any] = []
    for extra in _extras(annotation):
        match extra:
            case Validator():
                rules.append(cast(Validator[Any], extra).validator)

            case Verifier():
                rules.append(cast(Verifier[Any], extra).verifier)

            case Length() | Bounds():
                rules.append(extra)

            case _:
                pass  # says nothing of the values

    return rules


def _marked[Marker](
    kind: type[State], name: str, extras: Sequence[Any], marker: type[Marker], /
) -> Marker | None:
    # the one place the markers are read from: the extras of the field which haiway keeps, which
    # are instances only - a bare class (``Annotated[str, Length]``) would declare nothing
    found: Sequence[Marker] = kind.attribute_annotations(name, marker)
    if marker in extras:
        raise TypeError(
            f"{kind.__qualname__}.{name} is marked with the class {marker.__name__}, not a "
            f"{marker.__name__}(...)"
        )

    if len(found) > 1:
        raise TypeError(
            f"{kind.__qualname__}.{name} is marked with {marker.__name__} more than once"
        )

    return found[0] if found else None


def _declared_markers(
    kind: type[State], name: str, annotation: Any, field: FieldKind, /, *, many: bool
) -> tuple[Length | None, Bounds | None, Control | None]:
    # what the markers of a field declare, if the limits fit it - raises ``TypeError`` if not. A
    # ``Control`` is checked where its control is chosen, which the words of the field decide too
    where: str = f"{kind.__qualname__}.{name}"
    extras: Sequence[Any] = _extras(annotation)
    length: Length | None = _marked(kind, name, extras, Length)
    bounds: Bounds | None = _marked(kind, name, extras, Bounds)
    control: Control | None = _marked(kind, name, extras, Control)
    if length is not None and (field != "text" or many):
        raise TypeError(f"{where} has a Length and is not a single text")

    if bounds is not None:
        takes: Sequence[FieldKind] | None = _BOUND_KINDS.get(field)
        if takes is None or many:
            raise TypeError(
                f"{where} has Bounds and is not a single number, date, time or datetime"
            )

        for bound in (bounds.min, bounds.max):
            if bound is not None and _bound_kind(bound) not in takes:
                raise TypeError(f"{where} has Bounds which are not of the kind of the field")

    return length, bounds, control


def _leaf_shape(
    kind: type[State],
    attribute: Attribute,
    annotation: Any,
    /,
    *,
    name: str,
    key: str,
    blank: Blank,
) -> FieldShape:
    resolved: tuple[FieldKind, bool] | None = _kind_of(annotation)
    if resolved is None:
        raise TypeError(
            f"{kind.__qualname__}.{attribute.name} has a type bind_form cannot read from a form"
        )

    if resolved[0] == "bool" and optional_type(annotation):
        raise TypeError(
            f"{kind.__qualname__}.{attribute.name} is an optional bool: "
            "a checkbox has two states, make it a bool"
        )

    field, many = resolved
    length, bounds, control = _declared_markers(kind, attribute.name, annotation, field, many=many)
    return FieldShape(
        name=name,
        key=key,
        kind=field,
        many=many,
        sensitive=attribute.redaction is not None,
        blank=blank,
        choices=_choices(kind, attribute.name, annotation),
        length=length,
        bounds=bounds,
        control=control,
    )


# the most ``State``s nested one in another below the one a form is bound to. The fields a form
# holds come from the types alone, never from what is sent: no input makes a form deeper or wider
_MOST_NESTED: Final = 8


@dataclass(frozen=True, slots=True)
class _Leaf:
    # a field which is no ``State``: one control of the form
    attribute: Attribute
    shape: FieldShape


@dataclass(frozen=True, slots=True)
class _Nested:
    # a field which is itself a ``State`` (``S``, ``S | None``): the form holds the fields of it
    attribute: Attribute
    # the dotted start of the names and of the keys of its fields: ``address.``
    names: str
    keys: str
    kind: type[State]
    # what the field is when every field of it is blank: ``None`` (its default is ``None``), or
    # read from its fields as any other time
    blank: Literal["none", "fields"]
    members: Sequence[_Leaf | _Nested]


@dataclass(frozen=True, slots=True)
class _Form:
    # what a form bound to a ``State`` holds: its fields as a tree, by which ``bind_form`` reads a
    # nested ``State`` level by level and ``form_values`` writes one, and the controls of the form
    # in their order, which the rest reads
    members: Sequence[_Leaf | _Nested]
    shapes: Sequence[FieldShape]


def _is_state(annotation: Any, /) -> TypeIs[type[State]]:
    return isinstance(annotation, type) and issubclass(annotation, State)


def _nested_kind(kind: type[State], name: str, annotation: Any, /) -> type[State] | None:
    # the ``State`` a field is, alone or with ``None``; ``None`` for a field of any other type. A
    # ``State`` which a form could not tell from another type, or hold more of than one, is refused
    bare: Any = _without_none(annotation)
    if _is_state(bare):
        return bare

    if get_origin(bare) in (Union, UnionType) and any(
        _is_state(unwrapped(option)) for option in get_args(bare)
    ):
        raise TypeError(
            f"{kind.__qualname__}.{name} is a State or another type, which a form cannot tell apart"
        )

    if get_origin(bare) in (Sequence, AbstractSet) and any(
        _is_state(_without_none(item)) for item in get_args(bare)
    ):
        raise TypeError(
            f"{kind.__qualname__}.{name} is a sequence or a set of a State: a form cannot hold it"
        )

    return None


def _value_in(default: Callable[[], Any], name: str, /) -> Any:
    # the field ``name`` of the ``State`` a default makes
    return getattr(default(), name)


def _members_of(
    kind: type[State],
    within: Sequence[type[State]],
    /,
    *,
    names: str,
    keys: str,
    preset: Callable[[], Any] | None,
    clearable: bool,
) -> Sequence[_Leaf | _Nested]:
    # the fields of ``kind`` as a form holds them. ``within``: the ``State``s it is nested in,
    # outermost first; ``names`` and ``keys``: the dotted start of the names and keys of its
    # fields; ``preset``: the default which makes ``kind`` where a nested field with a default
    # instance holds it - so every field below reads its value in that instance when blank;
    # ``clearable``: whether it is inside a nested field which the form leaves ``None``
    hints: Mapping[str, Any] = get_type_hints(kind, include_extras=True)
    members: MutableSequence[_Leaf | _Nested] = []
    for attribute in kind.__FIELDS__:
        annotation: Any = hints.get(attribute.name)
        default: Callable[[], Any] | None = (
            attribute.default if preset is None else partial(_value_in, preset, attribute.name)
        )
        nested: type[State] | None = _nested_kind(kind, attribute.name, annotation)
        if nested is None:
            blank: Refused | Preset = Refused() if default is None else Preset(default)
            members.append(
                _Leaf(
                    attribute,
                    _leaf_shape(
                        kind,
                        attribute,
                        annotation,
                        name=names + attribute.name,
                        key=keys + attribute.key,
                        blank=Clearable(blank) if clearable else blank,
                    ),
                )
            )
            continue

        where: str = f"{kind.__qualname__}.{attribute.name}"
        if nested is kind or nested in within:
            raise TypeError(f"{where} holds a {nested.__qualname__} inside itself: no form ends")

        if len(within) >= _MOST_NESTED:
            raise TypeError(f"{where} nests States more than {_MOST_NESTED} deep")

        if attribute.redaction is not None:
            raise TypeError(f"{where} is a State marked Sensitive: mark the fields of it instead")

        extras: Sequence[Any] = _extras(annotation)
        for marker in (Length, Bounds, Control):
            if _marked(kind, attribute.name, extras, marker) is not None:
                raise TypeError(
                    f"{where} is a State marked with {marker.__name__}: mark the fields of it "
                    "instead"
                )

        # the default is made once here, to know whether it is ``None`` or an instance
        cleared: bool = default is not None and default() is None
        inner_names: str = f"{names}{attribute.name}."
        inner_keys: str = f"{keys}{attribute.key}."
        members.append(
            _Nested(
                attribute=attribute,
                names=inner_names,
                keys=inner_keys,
                kind=nested,
                blank="none" if cleared else "fields",
                members=_members_of(
                    nested,
                    (*within, kind),
                    names=inner_names,
                    keys=inner_keys,
                    preset=None if cleared else default,
                    clearable=clearable or cleared,
                ),
            )
        )

    return tuple(members)


def _shapes(members: Sequence[_Leaf | _Nested], /) -> Sequence[FieldShape]:
    # the controls of the fields, a nested field replaced by the controls of its fields
    shapes: MutableSequence[FieldShape] = []
    for member in members:
        match member:
            case _Leaf(shape=shape):
                shapes.append(shape)

            case _Nested(members=inner):
                shapes.extend(_shapes(inner))

    return tuple(shapes)


@cache
def _form(kind: type[State], /) -> _Form:
    # the one record of the form bound to ``kind``, checked as it is made
    members: Sequence[_Leaf | _Nested] = _members_of(
        kind, (), names="", keys="", preset=None, clearable=False
    )
    shapes: Sequence[FieldShape] = _shapes(members)
    keys: Sequence[str] = [shape.key + part for shape in shapes for part in shape.parts]
    if twice := sorted({key for key in keys if keys.count(key) > 1}):
        raise TypeError(
            f"{kind.__qualname__} has fields a form sends under the same key: {', '.join(twice)}"
        )

    # a text which names one field by its name and another by its key would name either
    if crossed := sorted(
        shape.name
        for shape in shapes
        if any(other is not shape and other.key == shape.name for other in shapes)
    ):
        raise TypeError(
            f"{kind.__qualname__} has fields named as another is sent: {', '.join(crossed)}"
        )

    # the key the list controls send the keys of their lists under is no field of any form
    if LISTS in keys:
        raise TypeError(f"{kind.__qualname__} has a field sent under {LISTS}, the key of the lists")

    return _Form(members=members, shapes=shapes)


def field_shapes(kind: type[State]) -> Sequence[FieldShape]:
    """The fields ``bind_form`` reads from a form, in the order of ``kind`` (internal).

    A field which is itself a ``State`` is not one: its fields are, in their order and under
    dotted names and keys, and so on down.

    Raises
    ------
    TypeError
        For a field of a type ``bind_form`` cannot read from a form, a ``Length`` or ``Bounds``
        marker which does not fit it, one marker given twice, or a marker given as its class
        (``Annotated[str, Length]``) instead of a value of it; for a nested ``State`` which holds
        itself, is nested deeper than ``_MOST_NESTED``, is in a sequence, a set or a union with
        anything but ``None``, or is marked; for two fields sent under the same key; for a
        field whose name is the key of another; and for a field sent under ``LISTS``.
    """
    return _form(kind).shapes


def shape_named(
    shapes: Sequence[FieldShape], text: str, /, *, names: str = "", keys: str = ""
) -> FieldShape | None:
    """The field a text names, by its name or else its form key (internal): the one rule of it.

    ``names`` and ``keys`` start the name and the key the text is read as: the dotted path of a
    nested ``State``, for a text which names a field of it from inside it.
    """
    return next((shape for shape in shapes if shape.name == names + text), None) or next(
        (shape for shape in shapes if shape.key == keys + text), None
    )


def declared_alike(kind: type[State], other: type[State], name: str, /) -> bool:
    """Whether the field ``name`` of both has one type, limits and rules (internal)."""
    mine: Any = get_type_hints(kind, include_extras=True)[name]
    theirs: Any = get_type_hints(other, include_extras=True)[name]
    return unwrapped(mine) == unwrapped(theirs) and _rules(mine) == _rules(theirs)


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


def _submitted_moment(
    values: Mapping[str, str | Sequence[str]], key: str, /
) -> tuple[str | None, str | None] | None:
    # what the date input and the time input of the field ``key`` sent, ``None`` for a blank one;
    # ``None`` when the form holds neither, as one which sends the moment as one text does
    keys: Sequence[str] = (key + DATE_PART, key + TIME_PART)
    if not any(part in values for part in keys):
        return None

    day, clock = (submitted_texts(values.get(part)) for part in keys)
    return (day[-1].strip() if day else None, clock[-1].strip() if clock else None)


def shown_moment_parts(
    values: Mapping[str, str | Sequence[str]], key: str, /
) -> tuple[date | None, time | None]:
    """The date and the time which the two inputs of ``ui.datetime_field`` show of a submission.

    Read as ``bind_form`` reads them (internal): the two texts of the field, each on its own, or the
    one of a whole moment, on the wall clock of the ``time_zone`` of the ``Formats``. ``None`` for a
    part which is blank or which no input can hold.
    """
    parts: tuple[str | None, str | None] | None = _submitted_moment(values, key)
    if parts is None:
        whole: datetime | None = _read_or_none(
            datetime.fromisoformat, next(reversed(submitted_texts(values.get(key))), None)
        )
        if whole is not None and whole.tzinfo is not None:
            whole = shown_moment(whole)

        return (None, None) if whole is None else (whole.date(), whole.time())

    day, clock = parts
    return _read_or_none(date.fromisoformat, day), _read_or_none(time.fromisoformat, clock)


def _read_or_none[Value](read: Callable[[str], Value], text: str | None, /) -> Value | None:
    if text is None:
        return None

    try:
        return read(text.strip())

    except ValueError:
        return None


def shown_text(shape: FieldShape, item: Any, /) -> str:
    """What a form sends for one value of the field, as ``bind_form`` reads it back (internal).

    A ``datetime`` is the wall clock it is shown at already, without a time zone: ``shown_moment``
    of it.
    """
    match shape.kind:
        case "float":
            return repr(float(item))

        case "date":
            return day_text(item) or ""

        case "time":
            return clock_text(item, seconds=wants_seconds(None, item))

        case "datetime":
            return moment_text(item, seconds=wants_seconds(None, item))

        case "choice":
            return next((text for text, value in shape.choices.items() if value == item), str(item))

        case _:
            return str(item)


def _text_of(shape: FieldShape, item: Any, /) -> str:
    # a ``datetime`` is shown at the wall clock of the ``time_zone`` of the ``Formats``, as
    # ``ui.datetime_field`` shows it
    if shape.kind == "datetime":
        return shown_text(shape, local_moment(item).replace(tzinfo=None))

    return shown_text(shape, item)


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
    wall clock of the ``time_zone`` of the ``Formats`` of the context in one text
    (``2026-01-31T08:05``), which ``bind_form`` reads as the two texts of ``ui.datetime_field``, an
    enumeration or a ``Literal`` as the text of its value. A ``bool`` is ``"true"`` while it is
    ``True`` and left out otherwise, as a checkbox sends nothing when unchecked, and so is a field
    which holds ``None``. A choice in a ``Sequence`` or a ``Set`` is written once, in the order of
    the choices; any other set in the order of its texts. A nested ``State`` writes its fields under
    their dotted keys (``address.street``), as ``bind_form`` reads them; a nested field which holds
    ``None`` writes nothing. Under ``pv-lists`` it writes the key of every ``Sequence`` and ``Set``
    field which is not ``Sensitive``, in the order of the fields - those inside a nested field which
    holds ``None`` included -, as the list controls of a form send it: so an empty list reads back
    empty, whatever its default.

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
    - a ``Sequence`` or ``Set`` which is optional, holding ``None``, which reads back empty; and an
      empty one without a default, which fails as missing
    - a secret
    - a ``Sequence[str]`` which ``ui.fields_of`` shows as a group given ``options``: the order is
      the one of the options, and a repeated text is sent once
    - a nested field with a default of ``None`` (``billing: Address | None = None``) holding a
      ``State`` of which nothing is sent - every field of it blank, ``None``, ``False`` or a
      secret -, which reads back as ``None``
    - a field below a nested field whose default is an instance (``prefs: Prefs = Prefs()``)
      which sends nothing - ``None``, a blank text, a secret, but a ``bool`` -, which reads back as
      its value in that instance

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
        When a field of ``state`` has a type ``bind_form`` cannot read from a form, or a ``Length``
        or ``Bounds`` marker which does not fit its field, or one marker given twice, or is a
        nested ``State`` which a form cannot hold, or two fields have the same key or the name of
        one is the key of another (see ``bind_form``).
    """
    form: _Form = _form(type(state))
    values: MutableMapping[str, Sequence[str]] = {}
    _write(form.members, state, values)
    # every list control sends the key of its list, a row or a box checked or not - those of a
    # nested field which holds ``None`` too, as its controls are in the form all the same
    if listed := tuple(shape.key for shape in form.shapes if shape.listed):
        values[LISTS] = listed

    return values


def _write(
    members: Sequence[_Leaf | _Nested], state: State, values: MutableMapping[str, Sequence[str]], /
) -> None:
    for member in members:
        held: Any = getattr(state, member.attribute.name)
        match member:
            case _Leaf(shape=shape):
                if not shape.sensitive and (texts := field_texts(shape, held)):
                    values[shape.key] = texts

            case _Nested(members=inner):
                if held is not None:
                    _write(inner, held, values)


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
    given: str | None,
) -> str:
    # ``given``: the message of the call for the field
    if isinstance(cause, ValidationError):
        cause = cause.cause

    if isinstance(cause, FieldError):
        return cause.message

    if given is not None:
        return given

    words: BindingText = state_of(Texts).binding
    if cause is None:
        return words.missing_choice if shape.kind == "choice" else words.missing

    if isinstance(cause, _LimitError):
        return _limit_message(shape, cause, words)

    if isinstance(cause, _MomentError):
        return _moment_message(cause.problem, words)

    return _INVALID.get(shape.kind, lambda words: words.invalid)(words)


def _failure(
    error: FieldError | ValidationError, members: Sequence[_Leaf | _Nested], at: _Nested | None, /
) -> FormErrors | None:
    # the failure of making a ``State`` - its ``__init__``, or a verifier of a nested field of it -
    # for the field it names, by its name or key within that ``State``, else of the form as a whole;
    # ``None`` for a programming error, which propagates
    path: str | None = None
    failure: BaseException | None = error
    if isinstance(error, ValidationError):
        path = error.path[0].lstrip(".") if error.path else None
        failure = _input_failure(error.cause)

    if not isinstance(failure, FieldError):
        # only a verifier of a nested field refuses what the form sent; a value a field of
        # ``kind`` refuses here is its default, a programming error which propagates
        nested: bool = any(
            isinstance(member, _Nested) and member.attribute.name == path for member in members
        )
        return (
            FormErrors(fields={}, form=state_of(Texts).binding.invalid)
            if nested and failure is not None
            else None
        )

    shapes: Sequence[FieldShape] = _shapes(members)
    names, keys = ("", "") if at is None else (at.names, at.keys)
    for text in (failure.field, path):
        if (
            text is not None
            and (target := shape_named(shapes, text, names=names, keys=keys)) is not None
        ):
            return FormErrors(fields={target.key: failure.message})

    return FormErrors(fields={}, form=failure.message)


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


# a text too short or too long for its ``Length``, a value below or above its ``Bounds``
type _Limit = Literal["too_short", "too_long", "below", "above"]


class _LimitError(ValueError):
    # a text or a value outside what ``Length`` or ``Bounds`` declare; said by ``_message``, so the
    # ``messages`` of the call come first and the bound is written when the message is
    def __init__(self, limit: _Limit, bound: Any, /) -> None:
        super().__init__(f"The value is outside its limit ({limit})")
        self.limit: _Limit = limit
        self.bound: Any = bound


def _bound_moment(bound: datetime, /) -> str:
    # on the wall clock of the zone of the ``Formats`` of the context, or else - where that is past
    # an end of the calendar - in UTC, with the zone shown, in the other conventions of the
    # ``Formats``; the seconds are written when the wall clock written has some. A bound with a
    # time zone of its own, less than a day from an end of the calendar, can be past it in UTC too:
    # it is written as it is
    marks: Formats = formats_of(None)
    for zone in (marks, marks.updating(time_zone=UTC_ZONE, zone_shown=True)):
        if (shown := shown_moment(bound, formats=zone)) is not None:
            return moment(bound, seconds=wants_seconds(None, shown), formats=zone)

    return bound.isoformat(sep=" ", timespec="seconds" if wants_seconds(None, bound) else "minutes")


def _bound_text(shape: FieldShape, bound: Any, /) -> str:
    # a bound as the person reads it, in the conventions of the ``Formats`` of the context
    match shape.kind:
        case "int":
            return number(bound)

        case "float":
            # an ``int`` bound exactly, a ``float`` one to the decimals of its shortest text, so
            # neither reads as another number
            if isinstance(bound, int):
                return number(bound)

            exponent: int | str = Decimal(repr(bound)).as_tuple().exponent
            return decimal(bound, places=max(0, -int(exponent)))

        case "date":
            return day(bound)

        case "datetime":
            return _bound_moment(bound)

        case "time":
            # on the clock of the ``Formats``, as the time of day of a moment
            return time_of_day(bound, seconds=wants_seconds(None, bound))

        case _:
            raise AssertionError(f"{shape.kind} has no bounds")


@dataclass(frozen=True, slots=True)
class _BoundWords:
    # the words of the ``Bounds`` of one kind of field: the refusals of a value below and above
    # them (``{min}``, ``{max}``), and the hints of bounds with a min, a max and both
    below: str
    above: str
    at_least: str
    at_most: str
    between: str


def _bound_words(shape: FieldShape, words: BindingText, /) -> _BoundWords:
    # the one choice of the words of a field's ``Bounds``, for its refusals and its hint alike: a
    # number is small or large, a date, a time or a datetime early or late
    match shape.kind:
        case "int" | "float":
            return _BoundWords(
                below=words.too_small,
                above=words.too_large,
                at_least=words.hint_number_min,
                at_most=words.hint_number_max,
                between=words.hint_number_range,
            )

        case "date" | "time" | "datetime":
            return _BoundWords(
                below=words.too_early,
                above=words.too_late,
                at_least=words.hint_earliest,
                at_most=words.hint_latest,
                between=words.hint_period,
            )

        case "text" | "bool" | "uuid" | "choice":
            raise AssertionError(f"{shape.kind} has no bounds")


def _limit_message(shape: FieldShape, cause: _LimitError, words: BindingText, /) -> str:
    match cause.limit:
        case "too_short":
            return words.too_short.format(count=number(cause.bound))

        case "too_long":
            return words.too_long.format(count=number(cause.bound))

        case "below":
            return _bound_words(shape, words).below.format(min=_bound_text(shape, cause.bound))

        case "above":
            return _bound_words(shape, words).above.format(max=_bound_text(shape, cause.bound))


def _span(
    low: str | None, high: str | None, /, *, at_least: str, at_most: str, between: str
) -> str | None:
    # the hint of the ends a limit has, in the template of the ends it has; none without either
    match low, high:
        case None, None:
            return None

        case str(), None:
            return at_least.format(min=low)

        case None, str():
            return at_most.format(max=high)

        case str(), str():
            return between.format(min=low, max=high)


def limits_hint(shape: FieldShape, words: BindingText, /) -> str | None:
    """The hint of the ``Length`` or ``Bounds`` of a field, ``None`` for one without (internal).

    Written as a refusal writes the limit: a count by ``number``, a bound by ``_bound_text``, in
    the ``Formats`` of the context. A ``Length`` with a ``min`` of 0 has no lower end to state - it
    refuses nothing - so ``Length(min=0)`` has no hint.
    """
    match shape.length, shape.bounds:
        case None, None:
            return None

        case Length() as length, None:
            if length.min is not None and length.min == length.max:
                return words.hint_length_exact.format(count=number(length.min))

            return _span(
                # a min of 0 refuses nothing: no lower end to state
                None if length.min in (None, 0) else number(length.min),
                None if length.max is None else number(length.max),
                at_least=words.hint_length_min,
                at_most=words.hint_length_max,
                between=words.hint_length_range,
            )

        case None, Bounds() as bounds:
            family: _BoundWords = _bound_words(shape, words)
            return _span(
                None if bounds.min is None else _bound_text(shape, bounds.min),
                None if bounds.max is None else _bound_text(shape, bounds.max),
                at_least=family.at_least,
                at_most=family.at_most,
                between=family.between,
            )

        case Length(), Bounds():
            raise AssertionError(f"{shape.name} has a Length and Bounds")


_UTF16_UNIT: Final = 2  # bytes of a UTF-16 code unit


def text_length(text: str, /) -> int:
    """The characters of a text as a ``Length`` counts them (internal): as the browser does.

    The UTF-16 code units, a line break of a text area (sent as ``"\\r\\n"``) as one.
    """
    return len(text.replace("\r\n", "\n").encode("utf-16-le")) // _UTF16_UNIT


def _checked_length(length: Length, text: str, /) -> None:
    count: int = text_length(text)
    if length.min is not None and count < length.min:
        raise _LimitError("too_short", length.min)

    if length.max is not None and count > length.max:
        raise _LimitError("too_long", length.max)


def _checked_bounds(bounds: Bounds, value: Any, /) -> None:
    if bounds.min is not None and _above(bounds.min, value):
        raise _LimitError("below", bounds.min)

    if bounds.max is not None and _above(value, bounds.max):
        raise _LimitError("above", bounds.max)


def limits_refuse(shape: FieldShape, text: str, /) -> bool:
    """Whether ``bind_form`` refuses ``text`` for the ``Length`` or ``Bounds`` of a field.

    For the one text of an option of a select, which a form sends as it is: a text for the
    ``Length`` of a ``str``, a whole number for the ``Bounds`` of an ``int``. A text which is no
    number is not judged here.
    """
    try:
        if shape.length is not None:
            _checked_length(shape.length, text)

        if shape.bounds is not None and shape.kind == "int":
            _checked_bounds(shape.bounds, _checked(shape, text))

    except _LimitError:
        return True

    except ValueError:
        # a text which is no whole number, which ``bind_form`` refuses as such
        return False

    return False


# what keeps a date and a time from being one moment: one of them is not given, or the clocks of the
# zone show the two together twice or never
type _MomentProblem = Literal["dateless", "timeless"] | WallClock


class _MomentError(ValueError):
    # said by ``_message``, so the ``messages`` of the call come first, as for any other invalid
    # value
    def __init__(self, problem: _MomentProblem, /) -> None:
        super().__init__(f"The date and time are {problem}")
        self.problem: _MomentProblem = problem


def _moment_message(problem: _MomentProblem, words: BindingText, /) -> str:
    match problem:
        case "dateless":
            return words.missing_date

        case "timeless":
            return words.missing_time

        case "ambiguous":
            return words.ambiguous_datetime

        case "nonexistent":
            return words.nonexistent_datetime


def _sent_texts(shape: FieldShape, values: Mapping[str, str | Sequence[str]], /) -> Sequence[str]:
    # what the form sent for the field, blanks left out: the texts under its key, or the moment its
    # two inputs hold, joined - one of them alone is refused
    parts: tuple[str | None, str | None] | None = (
        _submitted_moment(values, shape.key) if shape.kind == "datetime" else None
    )
    match parts:
        case None:
            return submitted_texts(values.get(shape.key))

        case None, None:
            return ()

        case _, None:
            raise _MomentError("timeless")

        case None, _:
            raise _MomentError("dateless")

        case day, clock:
            if shape.many:
                # which date and which time belong together cannot be told once blanks are dropped
                raise ValueError("The moments of a list are sent as one text each")

            return (f"{day}T{clock}",)


def _sends_nothing(shape: FieldShape, values: Mapping[str, str | Sequence[str]], /) -> bool:
    try:
        return not _sent_texts(shape, values)

    except ValueError:
        return False


def _zoned(text: Any, /) -> Any:
    # a text of a wall clock has no offset: it is the one of the ``time_zone`` of the ``Formats``
    # of the context (the one ``ui.datetime_field`` writes in), so it is written again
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
        raise _MomentError(problem)

    return zoned_moment(at).isoformat()


class _Missing(Exception):
    """A required field which the form does not hold."""


def _read_field(
    leaf: _Leaf,
    values: Mapping[str, str | Sequence[str]],
    /,
    *,
    listed: AbstractSet[str],
    strip: bool,
) -> Any:
    # the value of the field - raises what bind_form collects as its failure
    shape: FieldShape = leaf.shape
    present: Sequence[str] = _sent_texts(shape, values)
    if strip and shape.kind == "text" and not shape.sensitive:
        present = tuple(text.strip() for text in present)

    if shape.kind == "bool":
        # absent is False, whatever the default - a checkbox sends nothing when unchecked
        return leaf.attribute.validate(bool(present))

    if not present:
        # inside a nested ``State`` which is ``None`` when blank, read here only when it is not
        blank: Refused | Preset = (
            shape.blank.blank if isinstance(shape.blank, Clearable) else shape.blank
        )
        match blank:
            case Refused():
                raise _Missing

            case Preset(value=preset):
                # a list whose control sent its key and no value was cleared, not left out
                if shape.listed and shape.key in listed:
                    return leaf.attribute.validate(())

                return preset()

    texts: Sequence[Any] = [_checked(shape, shape.choices.get(text, text)) for text in present]

    if shape.kind == "datetime":
        texts = [_zoned(text) for text in texts]

    if shape.length is not None:
        _checked_length(shape.length, texts[-1])

    validated: Any = leaf.attribute.validate(texts if shape.many else texts[-1])
    if shape.bounds is not None and validated is not None:
        _checked_bounds(shape.bounds, validated)

    return validated


def _read_leaf(
    leaf: _Leaf,
    values: Mapping[str, str | Sequence[str]],
    /,
    *,
    given: Mapping[str, str],
    listed: AbstractSet[str],
    strip: bool,
) -> Mapping[str, Any] | FormErrors:
    # what a field which is no ``State`` adds to its ``State``, or its failure
    cause: BaseException | None
    try:
        return {leaf.attribute.name: _read_field(leaf, values, listed=listed, strip=strip)}

    except _Missing:
        cause = None

    except Exception as exc:
        if (cause := _input_failure(exc)) is None:
            raise

    message: str = _message(leaf.shape, cause, given.get(leaf.shape.name))
    return FormErrors(fields={leaf.shape.key: message})


def _read_nested(
    nested: _Nested,
    values: Mapping[str, str | Sequence[str]],
    /,
    *,
    given: Mapping[str, str],
    listed: AbstractSet[str],
    strip: bool,
) -> Mapping[str, Any] | FormErrors:
    # what a nested ``State`` adds to the one which holds it, or the failures of its fields
    match nested.blank:
        case "none":
            # every field of it blank - an unchecked checkbox included - is ``None``; the keys of
            # its lists in ``listed`` say nothing of it, as their controls send them always
            if all(_sends_nothing(shape, values) for shape in _shapes(nested.members)):
                return {nested.attribute.name: None}

        case "fields":
            pass

    match _bound(
        nested.kind, nested.members, values, at=nested, given=given, listed=listed, strip=strip
    ):
        case FormErrors() as errors:
            return errors

        case state:
            return {nested.attribute.name: state}


def _bound[S: State](
    kind: type[S],
    members: Sequence[_Leaf | _Nested],
    values: Mapping[str, str | Sequence[str]],
    /,
    *,
    at: _Nested | None,
    given: Mapping[str, str],
    listed: AbstractSet[str],
    strip: bool,
) -> S | FormErrors:
    # ``kind`` read from the form: the ``State`` of the form, or the one of the nested field ``at``
    validated: MutableMapping[str, Any] = {}
    failed: MutableMapping[str, str] = {}
    form: str | None = None
    for member in members:
        match member:
            case _Leaf():
                outcome: Mapping[str, Any] | FormErrors = _read_leaf(
                    member, values, given=given, listed=listed, strip=strip
                )

            case _Nested():
                outcome = _read_nested(member, values, given=given, listed=listed, strip=strip)

        match outcome:
            case FormErrors() as errors:
                failed.update(errors.fields)
                # one text: the first failure of the form, in the order of the fields
                form = errors.form if form is None else form

            case read:
                validated.update(read)

    if failed or form is not None:
        return FormErrors(fields=failed, form=form)

    try:
        return kind(**validated)

    except (FieldError, ValidationError) as exc:
        if (errors := _failure(exc, members, at)) is None:
            raise

        return errors


def bind_form[S: State](
    kind: type[S],
    values: Mapping[str, str | Sequence[str]],
    /,
    *,
    messages: Mapping[str, str] | None = None,
    strip: bool = False,
) -> S | FormErrors:
    """Build ``kind`` from the values of a submitted form, or answer every error of it.

    The form is read by the fields of ``kind``, through their keys (the alias, else the name);
    keys of ``values`` which are no field - buttons, tokens - are ignored. A blank value - empty
    or whitespace only - counts as absent; any other value is passed on unchanged. A scalar
    given several times takes the last value which is not blank, a sequence takes them all. A
    ``bool`` is ``True`` when it is present, as a checkbox is, and never required; it is
    ``False`` when absent, whatever its default. An absent optional field is left out, so its
    default applies.

    A ``datetime`` is read from the two inputs of ``ui.datetime_field``, a date under its key and
    ``-date`` and a time under its key and ``-time`` (``at-date``, ``at-time``), or from one text
    under the key itself (``at=2026-01-31T08:05``), as ``form_values`` and an address write it: the
    two win where the form holds either, blank or not. Both blank is a blank field; one alone is
    refused, by ``missing_date`` or ``missing_time`` of ``Texts.binding``, never completed. A
    ``Sequence`` of them is read from one text each, as a ``ui.value_list`` sends it.

    A ``Sequence`` or ``Set`` which sent no value but blanks is absent as well, unless the form
    names it under the key ``pv-lists``, which ``ui.value_list`` and ``ui.checkbox_group`` send
    with the key of their list beside their rows or boxes: then its rows were removed or its boxes
    unchecked, and it is empty - even where its default is not, an optional one empty and not
    ``None`` - while one without a default still fails as missing. A list named by a nested key
    (``address.phones``) is named so there too. A text of ``pv-lists`` which names no list of
    ``kind`` is ignored, as a key which is no field is, and so is ``pv-lists`` for whether an
    optional nested ``State`` was left blank, as the controls of its lists send it always.

    An ``int`` is read from ASCII digits with an optional sign, surrounded by whitespace at most:
    ``1_000``, ``٣`` or ``1e3`` are refused. A ``float`` is read from ASCII decimal or exponent
    notation and must be finite: ``nan``, ``inf``, ``1e400`` or ``1_0`` are refused.

    Supported are ``str``, ``int``, ``float``, ``bool``, ``date``, ``datetime``, ``time``,
    ``UUID``, enumerations and ``Literal`` of ``str`` or ``int`` - or a union of these two alone
    (``Status | Literal["all"]``), which has the choices of each in their order -, each of them
    optional too (but ``bool``: a checkbox has two states), and ``Sequence`` or ``Set`` of them
    (but ``bool``). Any other field, and an optional ``bool``, makes the call raise ``TypeError``,
    as does a key of ``messages`` which is no field, a ``Length`` on anything but a single ``str``,
    ``Bounds`` on anything but a single ``int``, ``float``, ``date``, ``time`` or ``datetime`` or
    of another kind than the field, a marker given twice to a field, and a field sent under
    ``pv-lists``. ``bind_form`` does not read a ``Control``: it reads a value the same with or
    without one, and whether the control of the field takes it is checked by ``ui.fields_of``,
    which writes the control.

    A field which is itself a ``State`` - ``address: Address``, or optional, ``Address | None``,
    with a default or without - is read from the fields of it, each under the dotted key of its
    path: ``address.street`` (the alias of each, else its name: ``Annotated[Address,
    Alias("addr")]`` is read from ``addr.street``), and so on down, each of them read as any other
    field. A nested field whose default is ``None`` (``billing: Address | None = None``) is
    ``None`` when the form leaves every field of it blank - an unchecked checkbox counts as blank;
    otherwise it is built from its fields, which fail as any other: ``billing.street`` missing when
    only ``billing.city`` is filled in. Below a nested field whose default is an instance
    (``prefs: Prefs = Prefs()``, or a default factory) every field left blank is its value in that
    instance - a required one too -, but a ``bool``, which is ``False`` when unchecked as
    everywhere, so unchecking every box of ``prefs`` makes them all ``False``. A nested field
    without a default is built from its fields, so its required fields fail as missing when left
    blank. Below a default instance, a nested field is read by its value in that instance: ``None``
    there is ``None`` when blank, an instance gives the values of its fields. What a form
    holds is read from the types alone, never from the keys sent: no input makes a form deeper or
    wider. A nested ``State`` raises ``TypeError`` when it holds itself (``child: Node | None`` of a
    ``Node``, however far down), is nested more than 8 deep below ``kind``, is in a ``Sequence``,
    a ``Set`` or a union with anything but ``None``, or is marked ``Sensitive``, ``Length``,
    ``Bounds`` or ``Control`` - mark the fields of it instead -, and so does a form in which two
    fields have the same key (an alias ``"address.street"`` next to an ``address`` with a
    ``street``, an alias ``"at-date"`` next to a ``datetime`` ``at``) or the name of one is the key
    of another (an alias ``"address.street"`` next to an ``address`` aliased ``"home"``), which
    ``messages`` could mean either of. The default of a nested field is made once, when its type is
    first read, to tell ``None`` from an instance.

    A field with a ``Length`` or ``Bounds`` (``Annotated[str, Length(max=80)]``) is refused when
    its value is outside them. A text is checked first, counted in UTF-16 code units with a
    ``"\\r\\n"`` as one, as the browser counts ``minlength`` and ``maxlength``; a value is checked
    against its ``Bounds`` once the verifiers accepted it - so a text outside its ``Length`` is
    refused before the verifiers run. With ``strip`` every text of a ``str`` field (a
    ``Sequence[str]`` too) which is not ``Sensitive`` is stripped of surrounding whitespace first,
    before the ``Length`` and the verifiers; a secret never is. The server then counts the stripped
    text, while the ``minlength`` of the browser counts what was typed.

    Every failing field is collected, those of nested ``State``s too, in one ``FormErrors`` by
    the form key of each (``address.street``), in the order of the fields. The message of one is,
    first that applies: the message of a ``FieldError`` raised by a verifier of the field,
    ``messages`` of its name (the form key or the name of the field, dotted for a nested one), or
    the ``BindingText`` of ``Texts`` by the kind of the field or the limit (``too_short``,
    ``too_long``; ``too_small``, ``too_large`` for a number and ``too_early``, ``too_late`` for a
    date, a time or a datetime). A ``FieldError`` raised by the ``__init__`` of ``kind`` is
    answered the same way - for its ``field``, else for the form as a whole; the ``field`` of a
    nested one is dotted (``"address.street"``). One raised by the ``__init__`` of a nested
    ``State`` names a field of that one (``"street"``, by its name or its key), answered under its
    dotted key; one which names no field, or names a nested field itself, and one raised by a
    verifier of a nested field itself, are failures of the form as a whole. A ``ValueError`` or
    ``TypeError`` of a verifier of a nested field itself is a failure of the form as a whole too,
    worded by ``invalid`` of ``Texts.binding``. ``FormErrors.form`` is one text: of several
    failures of the form, the first in the order of the fields. A ``State`` with a
    failed field is not built, nor is any which holds it; the other fields are still read, so
    every failure is answered at once. A verifier of a field is caught for ``ValueError``,
    ``TypeError`` and haiway's ``ValidationError`` only - ``bool`` fields included, and the group
    of them which an optional field fails with - and the ``__init__`` of ``kind`` and of a nested
    ``State`` for ``FieldError`` and haiway's ``ValidationError`` caused by a ``ValueError`` or a
    ``TypeError`` (a verifier of a nested field); any other exception (an ``AttributeError`` of a
    buggy verifier, say) propagates, as a programming error.

    Parameters
    ----------
    kind : type[S]
        The ``State`` to build.
    values : Mapping[str, str | Sequence[str]]
        What ``read_form``, ``read_form_values`` or ``MultipartForm.fields`` return. A ``str``
        is one value.
    messages : Mapping[str, str] | None
        Messages to show instead of the defaults, by field: its name or form key, dotted for a
        field of a nested ``State``.
    strip : bool
        Whether the texts of the ``str`` fields which are not ``Sensitive`` lose their surrounding
        whitespace.

    Returns
    -------
    S | FormErrors
        The state, or the errors to show.
    """
    form: _Form = _form(kind)
    given: Mapping[str, str] = given_by_field(kind, form.shapes, messages or {}, what="messages")
    # the keys of the lists whose controls are in the form; one which names no list is ignored, as
    # a key which names no field is
    listed: AbstractSet[str] = frozenset(submitted_texts(values.get(LISTS)))
    return _bound(kind, form.members, values, at=None, given=given, listed=listed, strip=strip)
