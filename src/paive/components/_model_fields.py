from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from datetime import date, datetime, time
from typing import Annotated, Literal

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import ERROR_SUFFIX, HINT_SUFFIX
from paive._moments import shown_moment, wants_seconds
from paive._routing import Address
from paive.binding import (
    CHECKED,
    DATE_PART,
    FieldMessage,
    FieldShape,
    FormErrors,
    Preset,
    field_shapes,
    field_texts,
    form_values,
    given_by_field,
    limits_hint,
    limits_refuse,
    shape_named,
    shown_moment_parts,
    shown_text,
    submitted_texts,
)
from paive.components._base import (
    Target,
    adopts_id,
    named,
    named_or_none,
    own_id,
    selectable_id,
    selectable_part,
)
from paive.components._buttons import button
from paive.components._calendar import calendar_ids
from paive.components._feedback import message
from paive.components._fields import (
    InputType,
    Option,
    OptionGroup,
    calendar_of,
    checkbox,
    checkbox_group,
    counter_id,
    datetime_field,
    field_id,
    label_id,
    labelled_input,
    password_field,
    resolved_options,
    select,
    text_area,
    value_list,
)
from paive.components._forms import (
    ERROR_SUMMARY_ID,
    FormMethod,
    error_summary,
    form,
    form_actions,
)
from paive.markup import Child, MarkupError, Node
from paive.texts import Texts

type FieldValue = State | Mapping[str, str | Sequence[str]] | None


class FieldText(State):
    """The words of one field of ``ui.fields_of`` and ``ui.model_form``.

    Never taken from the names of the attributes, from a ``Description`` or from a verifier: the
    words are the application's, in the language of the page.

    Parameters
    ----------
    label : str
        The accessible name of the control: the label of an input, the legend of a group of
        choices. Not empty.
    hint : str | None
        The muted line under the control, which describes it. Without one, a field with a
        ``Length`` or ``Bounds`` which is not a select is given a hint of its limits from
        ``Texts.binding``; a hint given
        here replaces that one, whole.
    placeholder : str | None
        The text of an empty input or text area, or of the empty option of a select. Only a
        field which is an input, a text area or a select takes one.
    options : Sequence[str | Option | OptionGroup] | None
        The choices of the field, which makes a ``str``, ``int`` or ``UUID`` a ``select`` and a
        ``Sequence[str]`` a group of checkboxes (no ``OptionGroup`` there). For a ``Literal`` or an
        enumeration they only word the choices - they have to be the choices of the field, no more
        and no fewer, each with the text of its value as ``value`` - and without them each choice
        is worded by its text.
    """

    label: Annotated[str, Verifier(named("A field label"))]
    hint: Annotated[str | None, Verifier(named_or_none("A field hint"))] = None
    placeholder: Annotated[str | None, Verifier(named_or_none("A field placeholder"))] = None
    options: Sequence[str | Option | OptionGroup] | None = None


def _refused(kind: type[State], shape: FieldShape, why: str, /) -> TypeError:
    # the type of the field has no control, or declares what its control cannot take
    return TypeError(f"{kind.__qualname__}.{shape.name} {why}")


def _misused(kind: type[State], shape: FieldShape, why: str, /) -> MarkupError:
    # the words of the field ask a control for what it has no place for
    return MarkupError(f"{kind.__qualname__}.{shape.name} {why}")


def _words_by_field(
    kind: type[State],
    shapes: Sequence[FieldShape],
    labels: Mapping[str, str | FieldText],
    /,
) -> Mapping[str, FieldText]:
    # the words of every field, by its name: given by the name or the form key, as the ``messages``
    # of ``bind_form``
    given: Mapping[str, str | FieldText] = given_by_field(kind, shapes, labels, what="labels")
    if missing := [shape.name for shape in shapes if shape.name not in given]:
        raise TypeError(f"labels of {kind.__qualname__} lack the fields: {', '.join(missing)}")

    return {
        name: FieldText(label=words) if isinstance(words, str) else words
        for name, words in given.items()
    }


def _messages_by_key(
    kind: type[State],
    shapes: Sequence[FieldShape],
    errors: Mapping[str, str] | None,
    /,
) -> Mapping[str, str]:
    # the errors by the form key of the field, whether they name it by its key or its name
    given: Mapping[str, str] = given_by_field(kind, shapes, errors or {}, what="errors")
    return {shape.key: given[shape.name] for shape in shapes if shape.name in given}


def control_id(prefix: str | None, key: str, /) -> str:
    """The id of the control of the field ``key``: ``pv-<key>`` or ``<prefix>-<key>`` (internal)."""
    if prefix is None:
        return field_id(None, key)

    return selectable_id(f"{prefix}-{selectable_part(key)}", what="Field id")


def _shown(
    kind: type[State],
    shapes: Sequence[FieldShape],
    value: FieldValue,
    /,
) -> Mapping[str, Sequence[str]]:
    # what the controls show, by form key: the defaults, a state, or the submission as it was typed.
    # A secret is shown by none of them
    if value is None:
        return {
            shape.key: texts
            for shape in shapes
            if not shape.sensitive
            and isinstance(shape.blank, Preset)
            and (texts := field_texts(shape, shape.blank.value()))
        }

    if isinstance(value, kind):
        return form_values(value)

    if isinstance(value, State):
        raise TypeError(f"{kind.__qualname__} is shown from a {type(value).__qualname__}")

    typed: MutableMapping[str, Sequence[str]] = {}
    for shape in shapes:
        if shape.sensitive:
            continue

        for key in (shape.key + part for part in shape.parts):
            if key in value:
                texts: Sequence[str] = submitted_texts(value[key])
                typed[key] = texts if shape.many else texts[-1:]

    return typed


def _choices(
    kind: type[State], shape: FieldShape, words: FieldText, /
) -> Sequence[str | Option | OptionGroup]:
    if words.options is None:
        return [Option(value=text) for text in shape.choices]

    if shape.kind == "choice":
        given: Sequence[str] = [option.value for option in resolved_options(words.options)]
        if set(given) != set(shape.choices) or len(given) != len(shape.choices):
            raise _refused(kind, shape, "has options which are not exactly its choices")

    return words.options


_INPUT_TYPES: Mapping[str, InputType] = {
    "date": "date",
    "time": "time",
    "datetime": "datetime-local",
}


type _Shown = int | float | date | time | None


def _typed_input(
    shape: FieldShape, *given: time | datetime | None
) -> tuple[InputType, int | Literal["any"] | None]:
    # the type and the step of the input of a value of the field - of a single field and of a list
    # of values alike. A time with seconds (a value or a bound of ``given``) needs the step of a
    # second, or the browser calls it invalid
    if shape.kind in _INPUT_TYPES:
        seconds: bool = shape.kind != "date" and wants_seconds(None, *given)
        return _INPUT_TYPES[shape.kind], 1 if seconds else None

    if shape.kind == "int":
        return "number", 1

    if shape.kind == "float":
        return "number", "any"

    if shape.kind in ("text", "uuid"):
        return "text", None

    # a checkbox and a choice have controls of their own, chosen before an input
    raise AssertionError(f"{shape.kind} has no input type")


def _shown_bounds(shape: FieldShape, /) -> tuple[_Shown, _Shown]:
    # the ``min`` and ``max`` of the control
    return (None, None) if shape.bounds is None else (shape.bounds.min, shape.bounds.max)


def _single_line(
    kind: type[State],
    shape: FieldShape,
    control: str,
    /,
    *,
    dated: bool = False,
    counted: bool = False,
) -> str | None:
    # the ``autocomplete`` the ``Control`` of a field gives a ``control`` which has no rows - an
    # input, a password, a select. Whether a ``Control`` fits is decided only here and in
    # ``_unmarked`` (which also refuses the ``autofocus`` of the call), where the control is chosen:
    # the words of the field choose it too. Every control but those of ``_unmarked`` takes the
    # focus. ``dated`` is the input of a date, the one control which takes a ``picker``, and
    # ``counted`` the input of a text, which with a text area takes a ``counter``
    if shape.control is None:
        return None

    if shape.control.lines is not None:
        raise _refused(kind, shape, f"has a Control with lines, which {control} does not take")

    if not dated:
        _unpicked(kind, shape, control)

    if not counted and shape.control.counter:
        raise _refused(kind, shape, f"has a Control with counter, which {control} does not take")

    return shape.control.autocomplete


def _unpicked(kind: type[State], shape: FieldShape, control: str, /) -> None:
    if shape.control is not None and shape.control.picker is not None:
        raise _refused(kind, shape, f"has a Control with picker, which {control} does not take")


def _counter(kind: type[State], shape: FieldShape, /) -> int | None:
    # what the counter of the characters counts to: the ``max`` ``bind_form`` holds the text to
    if shape.control is None or not shape.control.counter:
        return None

    if shape.length is None or shape.length.max is None:
        raise _refused(kind, shape, "has a Control with counter, and no Length with a max")

    return shape.length.max


def _unmarked(kind: type[State], shape: FieldShape, control: str, /, *, focus: bool) -> None:
    # a ``control`` which takes nothing a ``Control`` sets, nor the focus - a checkbox, a group of
    # them, which ``ui.checkbox`` and ``ui.checkbox_group`` write without either
    if _single_line(kind, shape, control) is not None:
        raise _refused(
            kind, shape, f"has a Control with autocomplete, which {control} does not take"
        )

    if focus:
        raise _refused(kind, shape, f"is given autofocus, which {control} does not take")


def _min_length(shape: FieldShape, /) -> int | None:
    # the ``minlength`` the ``Length`` of a field gives its control. No ``maxlength``: the browser
    # would cut a longer text as it is typed or pasted, where ``bind_form`` says it is too long
    return None if shape.length is None else shape.length.min


def _clock_of(shape: FieldShape, written: str | None, /) -> time | datetime | None:
    # the text a time or datetime control holds read back, for whether it has seconds: ``None``
    # for none, and for a submitted text which is no time
    if written is None:
        return None

    try:
        return (
            time.fromisoformat(written) if shape.kind == "time" else datetime.fromisoformat(written)
        )

    except ValueError:
        return None


def _password(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    *,
    cid: str,
    error: str | None,
    focus: bool,
) -> Node:
    if shape.kind != "text" or shape.many:
        raise _refused(kind, shape, "is Sensitive and not a single text: nothing can show it")

    if words.options is not None:
        raise _misused(kind, shape, "is a password, which takes no options")

    return password_field(
        words.label,
        name=shape.key,
        id=cid,
        required=shape.required,
        autocomplete=_single_line(kind, shape, "a password"),
        autofocus=focus,
        placeholder=words.placeholder,
        min_length=_min_length(shape),
        hint=words.hint,
        error=error,
    )


def _choice(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    texts: Sequence[str],
    *,
    cid: str,
    error: str | None,
    dropping: bool,
    focus: bool,
) -> Node:
    # a select, or a group of checkboxes for a sequence. ``dropping``: the texts come from a
    # submission, so what is no choice is dropped, not refused
    if shape.kind not in ("choice", "text", "int", "uuid"):
        raise _misused(kind, shape, "takes no options")

    choices: Sequence[str | Option | OptionGroup] = _choices(kind, shape, words)
    resolved: Sequence[Option] = resolved_options(choices)
    for option in resolved:
        if not option.disabled and limits_refuse(shape, option.value):
            raise _misused(
                kind,
                shape,
                f"offers the option {option.value!r}, which its Length or Bounds always refuse",
            )

    if shape.many:
        _unmarked(kind, shape, "a group of checkboxes", focus=focus)
        if words.placeholder is not None:
            raise _misused(kind, shape, "is a group of choices, which has no placeholder")

        flat: Sequence[str | Option] = [
            entry for entry in choices if not isinstance(entry, OptionGroup)
        ]
        if len(flat) != len(choices):
            raise _misused(kind, shape, "is a group of choices, which has no option groups")

        known: Sequence[str] = [option.value for option in resolved]
        return checkbox_group(
            words.label,
            name=shape.key,
            id=cid,
            options=flat,
            values=[text for text in texts if not dropping or text in known],
            required=shape.required,
            hint=words.hint,
            error=error,
        )

    autocomplete: str | None = _single_line(kind, shape, "a select")
    enabled: Sequence[str] = [option.value for option in resolved if not option.disabled]
    text: str | None = texts[-1] if texts else None
    return select(
        words.label,
        name=shape.key,
        id=cid,
        options=choices,
        value=None if dropping and text not in enabled else text,
        required=shape.required,
        autocomplete=autocomplete,
        autofocus=focus,
        placeholder=words.placeholder,
        hint=words.hint,
        error=error,
    )


def _moment(
    shape: FieldShape,
    words: FieldText,
    shown: Mapping[str, Sequence[str]],
    *,
    cid: str,
    error: str | None,
    autocomplete: str | None,
    focus: bool,
) -> Node:
    low, high = (
        bound if isinstance(bound, datetime) else None
        for bound in (() if shape.bounds is None else (shape.bounds.min, shape.bounds.max))
        or (None, None)
    )
    _, clock = shown_moment_parts(shown, shape.key)
    _, step = _typed_input(
        shape, clock, *(shown_moment(bound) for bound in (low, high) if bound is not None)
    )
    return datetime_field(
        words.label,
        name=shape.key,
        id=cid,
        required=shape.required,
        autocomplete=autocomplete,
        autofocus=focus,
        value=shown,
        step=None if step == "any" else step,
        min=low,
        max=high,
        picker="calendar" if _has_calendar(shape) else "native",
        hint=words.hint,
        error=error,
    )


def _input(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    shown: Mapping[str, Sequence[str]],
    *,
    cid: str,
    error: str | None,
    focus: bool,
) -> Node:
    texts: Sequence[str] = shown.get(shape.key, ())
    text: str | None = texts[-1] if texts else None
    if shape.kind == "bool":
        _unmarked(kind, shape, "a checkbox", focus=focus)
        if words.placeholder is not None:
            raise _misused(kind, shape, "is a checkbox, which has no placeholder")

        return checkbox(
            words.label,
            name=shape.key,
            id=cid,
            checked=bool(texts),
            value=CHECKED,
            hint=words.hint,
            error=error,
        )

    min_length: int | None = _min_length(shape)
    if shape.kind == "text" and shape.control is not None and shape.control.lines is not None:
        _unpicked(kind, shape, "a text area")
        return text_area(
            words.label,
            name=shape.key,
            id=cid,
            value=text,
            rows=shape.control.lines,
            required=shape.required,
            autocomplete=shape.control.autocomplete,
            autofocus=focus,
            hint=words.hint,
            error=error,
            min_length=min_length,
            counter=_counter(kind, shape),
            placeholder=words.placeholder,
        )

    text_input: bool = shape.kind == "text"
    autocomplete: str | None = _single_line(
        kind,
        shape,
        "an input",
        dated=shape.kind in ("date", "datetime"),
        counted=text_input,
    )
    if shape.kind in _INPUT_TYPES:
        if words.placeholder is not None:
            raise _misused(kind, shape, "is a date or a time, which has no placeholder")

        if shape.kind == "datetime":
            return _moment(
                shape,
                words,
                shown,
                cid=cid,
                error=error,
                autocomplete=autocomplete,
                focus=focus,
            )

        low, high = _shown_bounds(shape)
        clock, clock_step = _typed_input(
            shape,
            _clock_of(shape, text),
            *(at for at in (low, high) if isinstance(at, time)),
        )
        return labelled_input(
            words.label,
            name=shape.key,
            id=cid,
            type=clock,
            required=shape.required,
            autocomplete=autocomplete,
            autofocus=focus,
            value=text,
            step=clock_step,
            min=None if low is None else shown_text(shape, low),
            max=None if high is None else shown_text(shape, high),
            hint=words.hint,
            error=error,
            end=calendar_of(cid, words.label) if _has_calendar(shape) else None,
        )

    typed, step = _typed_input(shape)
    low, high = _shown_bounds(shape)
    return labelled_input(
        words.label,
        name=shape.key,
        id=cid,
        type=typed,
        required=shape.required,
        autocomplete=autocomplete,
        autofocus=focus,
        placeholder=words.placeholder,
        value=text,
        step=step,
        min=None if low is None else shown_text(shape, low),
        max=None if high is None else shown_text(shape, high),
        min_length=min_length,
        counter=_counter(kind, shape) if text_input else None,
        hint=words.hint,
        error=error,
    )


def _values(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    texts: Sequence[str],
    *,
    cid: str,
    error: str | None,
    focus: bool,
) -> Node:
    # a sequence or a set of anything but choices, given no options: a list of values, each in the
    # input a single field of its kind has
    if focus:
        raise _refused(kind, shape, "is given autofocus, which a list of values does not take")

    typed, step = _typed_input(shape, *(_clock_of(shape, text) for text in texts))
    return value_list(
        words.label,
        name=shape.key,
        id=cid,
        values=texts,
        type=typed,
        step=step,
        required=shape.required,
        placeholder=words.placeholder,
        autocomplete=_single_line(kind, shape, "a list of values"),
        hint=words.hint,
        error=error,
    )


def _widget(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    shown: Mapping[str, Sequence[str]],
    *,
    cid: str,
    error: str | None,
    dropping: bool,
    focus: bool,
) -> Node:
    texts: Sequence[str] = shown.get(shape.key, ())
    if shape.sensitive:
        return _password(kind, shape, words, cid=cid, error=error, focus=focus)

    if shape.many and shape.kind != "choice" and words.options is None:
        return _values(kind, shape, words, texts, cid=cid, error=error, focus=focus)

    if shape.many and shape.kind not in ("choice", "text"):
        raise _refused(kind, shape, f"is a sequence of {shape.kind} values, which takes no options")

    if shape.kind == "choice" or words.options is not None:
        return _choice(
            kind, shape, words, texts, cid=cid, error=error, dropping=dropping, focus=focus
        )

    return _input(kind, shape, words, shown, cid=cid, error=error, focus=focus)


def _hinted(shape: FieldShape, words: FieldText, /) -> FieldText:
    # the hint of the application wins, whole; without one a field with limits is hinted at them,
    # in the ``Texts`` and ``Formats`` of the context - so here, at render time, and not on the
    # cached ``FieldShape``. A select (a field given ``options``) has none: it offers only values
    # its limits take
    if words.hint is not None or words.options is not None:
        return words

    hint: str | None = limits_hint(shape, state_of(Texts).binding)
    return words if hint is None else words.updating(hint=hint)


def _has_calendar(shape: FieldShape, /) -> bool:
    return shape.control is not None and shape.control.picker == "calendar"


def _derived_ids(
    kind: type[State], shape: FieldShape, words: FieldText, cid: str, /
) -> Sequence[str]:
    # every id the control of a field writes, whether it has a hint or an error now or not
    ids: Sequence[str] = [cid, f"{cid}{HINT_SUFFIX}", f"{cid}{ERROR_SUFFIX}"]
    if shape.many and not shape.sensitive and (shape.kind == "choice" or words.options is not None):
        count: int = len(resolved_options(_choices(kind, shape, words)))
        ids = [*ids, *(f"{cid}-{index}" for index in range(count))]

    if shape.control is not None and shape.control.counter:
        ids = [*ids, counter_id(cid)]

    dated: str = cid
    if shape.kind == "datetime" and not shape.many:
        dated = f"{cid}{DATE_PART}"
        ids = [*ids, label_id(cid), *(cid + part for part in shape.parts if part)]

    if _has_calendar(shape):
        ids = [*ids, *calendar_ids(dated)]

    return ids


def summary_ids(prefix: str | None, /) -> Sequence[str]:
    """The ids of the error summary of a model form, and of its title (internal)."""
    summary: str = ERROR_SUMMARY_ID if prefix is None else f"{prefix}-error-summary"
    return [summary, f"{summary}-title"]


def _fields_of(
    kind: type[State],
    *,
    labels: Mapping[str, str | FieldText],
    value: FieldValue,
    errors: Mapping[str, str] | None,
    autofocus: str | None,
    prefix: str | None,
    reserved: Sequence[str] = (),
) -> Mapping[str, Node]:
    shapes: Sequence[FieldShape] = field_shapes(kind)
    words: Mapping[str, FieldText] = _words_by_field(kind, shapes, labels)
    # the field which takes the focus, by its name or its form key as ``labels``; whether its
    # control can take it is decided where the control is chosen
    focused: FieldShape | None = None if autofocus is None else shape_named(shapes, autofocus)
    if autofocus is not None and focused is None:
        raise TypeError(f"autofocus of {kind.__qualname__} names no field: {autofocus}")

    ids: Sequence[str] = [
        *reserved,
        *(
            written
            for shape in shapes
            for written in _derived_ids(
                kind, shape, words[shape.name], control_id(prefix, shape.key)
            )
        ),
    ]
    if twice := sorted({written for written in ids if ids.count(written) > 1}):
        raise MarkupError(
            f"{kind.__qualname__} writes the id {', '.join(twice)} twice: give a field "
            "another alias, or the form another id"
        )

    messages: Mapping[str, str] = _messages_by_key(kind, shapes, errors)
    shown: Mapping[str, Sequence[str]] = _shown(kind, shapes, value)
    dropping: bool = value is not None and not isinstance(value, State)
    return {
        shape.name: _widget(
            kind,
            shape,
            _hinted(shape, words[shape.name]),
            shown,
            cid=control_id(prefix, shape.key),
            error=messages.get(shape.key),
            dropping=dropping,
            focus=shape is focused,
        )
        for shape in shapes
    }


def fields_of[S: State](
    kind: type[S],
    *,
    labels: Mapping[str, str | FieldText],
    value: S | Mapping[str, str | Sequence[str]] | None = None,
    errors: Mapping[str, str] | None = None,
    autofocus: str | None = None,
    prefix: str | None = None,
) -> Mapping[str, Node]:
    """The controls of a form which ``bind_form`` reads into ``kind``, one for each field.

    The ``Mapping`` is by the name of the field, in the order of ``kind``: a layout takes the
    controls it wants where it wants them, ``ui.model_form`` puts them one under another. The
    control sends its value under the form key of the field (its alias, else its name) and has the
    id ``pv-<key>``, which is what ``ui.error_summary`` links to. With a ``prefix`` it is
    ``<prefix>-<key>``, as the controls of ``ui.model_form(id=...)``: give each ``fields_of`` form
    of one page its own prefix, and its ``ui.error_summary`` the matching ``ids=`` and an ``id=`` of
    its own.

    A field which is itself a ``State`` has no control of its own, and no label or group: each of
    its fields has one, in the order of the fields, by the dotted name in the ``Mapping``
    (``address.street``), sending under the dotted key ``bind_form`` reads, with the id
    ``pv-address-street``. A field is ``required`` where ``bind_form`` refuses it blank: never
    inside a nested field whose default is ``None``, which the whole form may leave blank, nor
    below a nested field whose default is an instance, which gives a field left blank its value;
    inside a nested ``State`` without a default, by its own rule. Which nested ``State`` a form
    can hold is said by ``bind_form``.

    What a field is decides its control: a ``str`` or a ``UUID`` a text input (``required`` unless
    it has a default), a ``str`` marked ``Sensitive`` a password input which never holds a value
    (with the button which reveals what was typed, as ``ui.password_field``),
    an ``int`` a number input of step 1, a ``float`` one of any step, a ``bool`` a checkbox (never
    required), a ``date`` and a ``time`` the input of each, a ``datetime`` a ``ui.datetime_field``
    (the two inputs of the wall clock of the ``time_zone`` of the ``Formats``), a ``Literal`` of
    ``str`` or ``int`` and every enumeration a ``select`` (a group of checkboxes for a ``Sequence``
    or a ``Set`` of them), a ``str``, ``int`` or ``UUID`` given ``options`` by its ``FieldText`` a
    ``select`` and a ``Sequence[str]`` given some a group of checkboxes. A ``Sequence`` or a ``Set``
    of ``str``, ``UUID``, ``int``, ``float``, ``date``, ``time`` or ``datetime`` given no
    ``options`` is a ``ui.value_list``: one input of the kind of a single such field for each value,
    in order and repeats kept (a ``Set`` in the order of its texts), with rows the browser adds and
    removes. A field which is optional (``X | None``) is its base. The option value of a choice is
    the text of its value, as ``form_values`` writes it. A ``str`` is a single line - the browser
    drops the line breaks of what is typed in a text input - unless it is marked
    ``Control(lines=...)``, which makes it a ``ui.text_area`` of that many rows.

    What is not a word is declared on ``kind``, with ``Annotated`` as the outermost annotation of
    the field (haiway's rule): ``Length`` and ``Bounds`` limit it and ``Control`` gives the control
    its ``lines``, ``autocomplete`` and ``picker``. The limits reach the controls: a ``str`` marked
    ``Length`` (a password too) has its ``minlength`` - and no ``maxlength``, which would let the
    browser cut a longer text as it is typed or pasted: ``bind_form`` refuses it with ``too_long``
    instead -, a
    number, date, time or datetime marked ``Bounds`` has ``min`` and ``max`` (a ``datetime`` as the
    wall clock of the
    ``time_zone`` of the ``Formats`` - none where that wall clock is past an end of the calendar,
    which the input cannot hold - a time with seconds in a step of one second). A field with
    ``options`` is a select, which takes none - ``bind_form`` still refuses a value outside the
    limits, so an option which they would always refuse is an error. A field with limits whose
    ``FieldText`` gives no ``hint`` - a password included, a select made by ``options`` not, as it
    offers only what the limits take - has a hint which says them, written from the ``hint_*``
    words of ``Texts.binding`` with each limit as a refusal of ``bind_form`` writes it, in the
    ``Formats`` of the context; a hint of the application replaces it, whole. ``autocomplete``
    reaches an input, a password, a text area, a select and the inputs of a list of values;
    ``lines`` is taken only by a single ``str`` which is not ``Sensitive`` and has no ``options``,
    ``picker`` only by a single ``date`` or ``datetime``, whose date input ``"calendar"`` gives the
    calendar of ``ui.date_field``. A
    ``Control`` which the control of its field cannot take is refused here, where the control is
    chosen - ``bind_form`` does not read it.

    ``autofocus`` names the one field, by its name or its form key as ``labels``, whose control
    takes the focus when it is shown, on a page or swapped in - an input, a password, a text area or
    a select, not a checkbox, a group of them or a list of values. Which field that is depends on
    the page, so it is given here and not declared on ``kind``. A ``ui.error_summary`` with errors
    of fields, placed before the controls (``ui.model_form`` places it there), takes the focus
    instead; a refusal of the form alone has no summary and leaves the focus on the field.

    ``value`` fills the controls: ``None`` shows the defaults of ``kind`` - below a nested field
    whose default is an instance, the values of that instance, and nothing inside one whose default
    is ``None``; an instance, what ``form_values`` gives for it; a mapping - what
    ``read_form_values`` returned for a refused form - what was typed, as it was typed (a text which
    is no choice of a select or a group is dropped, a scalar sent twice shows the last one, a list
    sent empty is empty). A secret is shown from none of them.
    ``errors`` are the messages ``bind_form`` answered (``FormErrors.fields``), by form key or by
    field name - dotted for a field of a nested ``State`` -, each shown under its control.

    The words are ``labels``, by field name or form key as the ``messages`` of ``bind_form``, dotted
    for a field of a nested ``State`` (``address.street``): a text is the label, a ``FieldText``
    adds the hint, the placeholder and the options. Every field has them, and a nested field itself
    has none. Nothing is worded from the attributes of ``kind``.

    A form is the ``State``: ``X | None`` without a default is required, so the form cannot send it
    empty; one with a default other than ``None`` cannot be cleared back to ``None``, as a blank is
    the default; a ``Sequence`` or ``Set`` can be cleared, whatever its default, as its value list
    or group of checkboxes sends the key of the list under ``pv-lists`` - no row, only blank rows or
    no box checked binds an empty one (an optional one too, not ``None``); a ``Sensitive`` field
    left blank on editing becomes its default. Give a field which
    keeps what it was when blank the type ``Annotated[str | None, Sensitive] = None`` and read
    ``None`` as "keep". What a form shows and sends is what ``form_values`` writes, so a form sent
    back binds to the state it showed but for the exceptions listed there (the fractions of a
    second, a ``datetime`` without a time zone or in an hour the clocks of the zone repeat or skip,
    an aware ``time``, a blank text, a secret, the order and repeats of a ``Sequence[str]``
    given ``options``, an optional list holding ``None``, and what a nested ``State`` which sends
    nothing reads back as).

    Parameters
    ----------
    kind : type[S]
        The ``State`` the form is bound to.
    labels : Mapping[str, str | FieldText]
        The words of each field.
    value : S | Mapping[str, str | Sequence[str]] | None
        What the controls show.
    errors : Mapping[str, str] | None
        The messages of the failed fields.
    autofocus : str | None
        The field whose control takes the focus, by its name or its form key; none when ``None``.
    prefix : str | None
        The start of the ids of the controls, ``<prefix>-<key>``; ``pv-<key>`` when ``None``.

    Returns
    -------
    Mapping[str, Node]
        The control of each field by its name, dotted for a field of a nested ``State``.

    Raises
    ------
    TypeError
        When a field has a type ``bind_form`` cannot read (or a choice a form would send as a blank
        or as the text of another, or is a nested ``State`` which a form cannot hold), or none
        which a control fits (a sequence of anything but texts and choices given options; a
        ``Sensitive`` which is not a single text); when the options are not the choices of a
        ``Literal`` or an enumeration; or when ``labels`` or ``errors`` name no field, name one
        twice (by its name and its key), or ``labels`` lack one; when ``autofocus`` names no field,
        or one whose control cannot take the focus (a checkbox, a group of them or a list of
        values); or when a ``Length`` is on anything but a single ``str``, a ``Bounds`` on anything
        but a single ``int``, ``float``, ``date``, ``time`` or ``datetime`` or of another kind than
        the field, or a ``Control`` which the control of its field cannot take (``lines`` on
        anything but a text area - a password, a select, a field given ``options``, any field but a
        single ``str`` -, ``autocomplete`` on a checkbox or a group of them, ``picker`` on
        anything but a single ``date`` or ``datetime``), or one marker is
        given twice to a field.
    MarkupError
        When the words ask a control for what it has no place for (a placeholder on a checkbox, a
        date, a list of dates or a group of checkboxes, options on a field which takes none or on a
        password, an ``OptionGroup`` in a group of checkboxes), when a value is not one of the
        options of its select or group, when an option of a select or group is one which the
        ``Length`` or ``Bounds`` of its field always refuse, when two controls would write the same
        id (a key such as ``name`` and another such as ``name-hint``), for a label which is not a
        name, or for a ``prefix`` which is not an id.
    """
    return _fields_of(
        kind,
        labels=labels,
        value=value,
        errors=errors,
        autofocus=autofocus,
        prefix=own_id(prefix, what="Field prefix"),
    )


@adopts_id
def model_form[S: State](
    kind: type[S],
    *children: Child,
    endpoint: Address,
    labels: Mapping[str, str | FieldText],
    submit_label: str | None = None,
    value: S | Mapping[str, str | Sequence[str]] | None = None,
    errors: FormErrors | None = None,
    autofocus: str | None = None,
    method: FormMethod = "post",
    label: str | None = None,
    actions: Child = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A form for ``kind``: the controls of ``fields_of``, the errors above them, a submit button.

    The server reads it with ``bind_form(kind, values)`` and answers a refused one with the same
    form again, ``value`` the submission and ``errors`` the ``FormErrors`` of it: ``errors.form`` is
    a ``message`` above, ``errors.fields`` an ``error_summary`` linking to each control, and each
    control shows its message. ``labels``, ``value``, ``autofocus`` and the types a field may have
    are those of ``fields_of`` - a nested ``State`` included, whose fields are controls of the
    form one under another, as the rest -, and so is the hint a field with a ``Length`` or
    ``Bounds`` and no ``hint`` of its own is given from ``Texts.binding``.

    ``children`` are placed after the generated controls and before the buttons - a ``ui.hidden``
    input, a note.

    The form has no ``target`` and no ``swap``: the handler decides where the answer goes, by id,
    with ``update``. A list with a form which adds to it answers ``update(notes_view(...),
    note_form())`` - the list and a fresh form - when the form is valid, and
    ``update(note_form(sent, errors), status_code=422)`` when it is refused.

    The submit button says ``submit_label`` - ``model_form_submit_label`` of ``Texts`` when not
    given - and ``actions`` follow it in the same row. Native validation is off, so the server is
    the one check and says what is wrong in the words of the application; ``method`` and ``label``
    are those of ``form``.

    Controls have the ids ``pv-<key>`` (``pv-address-street`` for the dotted key of a field of a
    nested ``State``). With an ``id`` - the id of the form - they are
    ``<id>-<key>``, and the summary is ``<id>-error-summary``, so two forms in one page never share
    an id (a key which is itself ``error-summary`` collides with it, as a key of ``name-hint`` would
    with a hint: give such a field another alias). The form is the root of a view, which gives it
    its id.

    Parameters
    ----------
    kind : type[S]
        The ``State`` the form is bound to.
    *children : Child
        What follows the controls, before the buttons.
    endpoint : Address
        Where the form is sent: a path, or a handler or ``Endpoint`` resolved through ``routing()``.
    labels : Mapping[str, str | FieldText]
        The words of each field.
    submit_label : str | None
        The text of the submit button.
    value : S | Mapping[str, str | Sequence[str]] | None
        What the controls show.
    errors : FormErrors | None
        What ``bind_form`` answered for a refused form.
    autofocus : str | None
        The field whose control takes the focus, by its name or its form key; none when ``None``.
    method : FormMethod
        How it is sent.
    label : str | None
        The accessible name of the form.
    actions : Child
        More buttons after the submit button.
    id : str | Target | None
        The id of the form.

    Raises
    ------
    TypeError
        As ``fields_of``.
    MarkupError
        As ``fields_of``, or for an ``id`` which is not one.
    """
    own: str | None = own_id(id, what="Form id")
    shapes: Sequence[FieldShape] = field_shapes(kind)
    messages: Mapping[str, str] = _messages_by_key(
        kind, shapes, None if errors is None else errors.fields
    )
    controls: Mapping[str, Node] = _fields_of(
        kind,
        labels=labels,
        value=value,
        errors=messages,
        autofocus=autofocus,
        prefix=own,
        reserved=summary_ids(own),
    )
    content: MutableSequence[Child] = []
    if errors is not None:
        content.append(message(errors.form, tone="error") if errors.form else None)
        content.append(
            error_summary(
                *(FieldMessage(field=key, message=text) for key, text in messages.items()),
                ids={key: control_id(own, key) for key in messages},
                id=None if own is None else f"{own}-error-summary",
            )
        )

    content.extend(controls.values())
    content.extend(children)
    content.append(
        form_actions(
            button(
                state_of(Texts).model_form_submit_label if submit_label is None else submit_label,
                "submit",
            ),
            actions,
        )
    )
    return form(
        *content,
        endpoint=endpoint,
        method=method,
        label=label,
        id=own,
        native_validation=False,
    )
