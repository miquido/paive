from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from typing import Annotated

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import ERROR_SUFFIX
from paive._routing import Address
from paive.binding import (
    CHECKED,
    FieldShape,
    FormErrors,
    field_shapes,
    field_texts,
    form_values,
    given_by_field,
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
from paive.components._feedback import message
from paive.components._fields import (
    Option,
    OptionGroup,
    RangedType,
    checkbox,
    checkbox_group,
    field,
    field_id,
    resolved_options,
    select,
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
        The muted line under the control, which describes it.
    placeholder : str | None
        The text of an empty input, or of the empty option of a select. Only a field which is an
        input or a select takes one.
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
    # the type of the field has no control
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
            and shape.default is not None
            and (texts := field_texts(shape, shape.default()))
        }

    if isinstance(value, kind):
        return form_values(value)

    if isinstance(value, State):
        raise TypeError(f"{kind.__qualname__} is shown from a {type(value).__qualname__}")

    typed: MutableMapping[str, Sequence[str]] = {}
    for shape in shapes:
        if shape.sensitive:
            continue

        texts: Sequence[str] = submitted_texts(value.get(shape.key))
        if texts:
            typed[shape.key] = texts if shape.many else texts[-1:]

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


_SECONDS_COLONS = 2
_INPUT_TYPES: Mapping[str, RangedType] = {
    "date": "date",
    "time": "time",
    "datetime": "datetime-local",
}


def _password(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    *,
    cid: str,
    error: str | None,
) -> Node:
    if shape.kind != "text" or shape.many:
        raise _refused(kind, shape, "is Sensitive and not a single text: nothing can show it")

    if words.options is not None:
        raise _misused(kind, shape, "is a password, which takes no options")

    return field(
        words.label,
        name=shape.key,
        id=cid,
        type="password",
        required=shape.required,
        placeholder=words.placeholder,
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
) -> Node:
    # a select, or a group of checkboxes for a sequence. ``dropping``: the texts come from a
    # submission, so what is no choice is dropped, not refused
    if shape.kind not in ("choice", "text", "int", "uuid"):
        raise _misused(kind, shape, "takes no options")

    choices: Sequence[str | Option | OptionGroup] = _choices(kind, shape, words)
    resolved: Sequence[Option] = resolved_options(choices)
    if shape.many:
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

    enabled: Sequence[str] = [option.value for option in resolved if not option.disabled]
    text: str | None = texts[-1] if texts else None
    return select(
        words.label,
        name=shape.key,
        id=cid,
        options=choices,
        value=None if dropping and text not in enabled else text,
        required=shape.required,
        placeholder=words.placeholder,
        hint=words.hint,
        error=error,
    )


def _input(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    texts: Sequence[str],
    *,
    cid: str,
    error: str | None,
) -> Node:
    text: str | None = texts[-1] if texts else None
    if shape.kind == "bool":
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

    if shape.kind in _INPUT_TYPES:
        if words.placeholder is not None:
            raise _misused(kind, shape, "is a date or a time, which has no placeholder")

        # a time with seconds needs the step of a second, or the browser calls it invalid
        seconds: bool = (
            shape.kind != "date" and text is not None and text.count(":") == _SECONDS_COLONS
        )
        return field(
            words.label,
            name=shape.key,
            id=cid,
            type=_INPUT_TYPES[shape.kind],
            required=shape.required,
            value=text,
            step=1 if seconds else None,
            hint=words.hint,
            error=error,
        )

    number: bool = shape.kind in ("int", "float")
    return field(
        words.label,
        name=shape.key,
        id=cid,
        type="number" if number else "text",
        required=shape.required,
        placeholder=words.placeholder,
        value=text,
        step=("any" if shape.kind == "float" else 1) if number else None,
        hint=words.hint,
        error=error,
    )


def _widget(
    kind: type[State],
    shape: FieldShape,
    words: FieldText,
    texts: Sequence[str],
    *,
    cid: str,
    error: str | None,
    dropping: bool,
) -> Node:
    if shape.sensitive:
        return _password(kind, shape, words, cid=cid, error=error)

    if shape.many and shape.kind not in ("choice", "text"):
        raise _refused(kind, shape, f"is a sequence of {shape.kind} values, which no control fits")

    if shape.many and shape.kind == "text" and words.options is None:
        raise _refused(kind, shape, "is a sequence of texts, which has a control only with options")

    if shape.kind == "choice" or words.options is not None:
        return _choice(kind, shape, words, texts, cid=cid, error=error, dropping=dropping)

    return _input(kind, shape, words, texts, cid=cid, error=error)


def _derived_ids(
    kind: type[State], shape: FieldShape, words: FieldText, cid: str, /
) -> Sequence[str]:
    # every id the control of a field writes, whether it has a hint or an error now or not
    ids: Sequence[str] = [cid, f"{cid}-hint", f"{cid}{ERROR_SUFFIX}"]
    if shape.many and not shape.sensitive and (shape.kind == "choice" or words.options is not None):
        count: int = len(resolved_options(_choices(kind, shape, words)))
        ids = [*ids, *(f"{cid}-{index}" for index in range(count))]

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
    prefix: str | None,
    reserved: Sequence[str] = (),
) -> Mapping[str, Node]:
    shapes: Sequence[FieldShape] = field_shapes(kind)
    words: Mapping[str, FieldText] = _words_by_field(kind, shapes, labels)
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
            words[shape.name],
            shown.get(shape.key, ()),
            cid=control_id(prefix, shape.key),
            error=messages.get(shape.key),
            dropping=dropping,
        )
        for shape in shapes
    }


def fields_of[S: State](
    kind: type[S],
    *,
    labels: Mapping[str, str | FieldText],
    value: S | Mapping[str, str | Sequence[str]] | None = None,
    errors: Mapping[str, str] | None = None,
) -> Mapping[str, Node]:
    """The controls of a form which ``bind_form`` reads into ``kind``, one for each field.

    The ``Mapping`` is by the name of the field, in the order of ``kind``: a layout takes the
    controls it wants where it wants them, ``ui.model_form`` puts them one under another. The
    control sends its value under the form key of the field (its alias, else its name) and has the
    id ``pv-<key>``, which is what ``ui.error_summary`` links to.

    What a field is decides its control: a ``str`` or a ``UUID`` a text input (``required`` unless
    it has a default), a ``str`` marked ``Sensitive`` a password input which never holds a value,
    an ``int`` a number input of step 1, a ``float`` one of any step, a ``bool`` a checkbox (never
    required), ``date``, ``time`` and ``datetime`` the input of each (a ``datetime`` is the wall
    clock of the ``time_zone`` of the ``Formats``, as ``ui.datetime_field``), a ``Literal`` of
    ``str`` or ``int`` and every enumeration a ``select`` (a group of checkboxes for a ``Sequence``
    or a ``Set`` of them), a ``str``, ``int`` or ``UUID`` given ``options`` by its ``FieldText`` a
    ``select`` and a ``Sequence[str]`` given some a group of checkboxes. A field which is optional
    (``X | None``) is its base. The option value of a choice is the text of its value, as
    ``form_values`` writes it. A ``str`` is a single line: the browser drops the line breaks of
    what is typed in a text input, so put a ``ui.text_area`` of your own beside the generated
    controls for a text of several lines.

    ``value`` fills the controls: ``None`` shows the defaults of ``kind``; an instance, what
    ``form_values`` gives for it; a mapping - what ``read_form_values`` returned for a refused
    form - what was typed, as it was typed (a text which is no choice of a select or a group is
    dropped, a scalar sent twice shows the last one). A secret is shown from none of them.
    ``errors`` are the messages ``bind_form`` answered (``FormErrors.fields``), by form key or by
    field name, each shown under its control.

    The words are ``labels``, by field name or form key as the ``messages`` of ``bind_form``: a text
    is the label, a ``FieldText`` adds the hint, the placeholder and the options. Every field has
    them. Nothing is worded from the attributes of ``kind``.

    A form is the ``State``: ``X | None`` without a default is required, so the form cannot send it
    empty; one with a default other than ``None`` cannot be cleared back to ``None``, as a blank is
    the default; a ``Sensitive`` field left blank on editing becomes its default. Give a field which
    keeps what it was when blank the type ``Annotated[str | None, Sensitive] = None`` and read
    ``None`` as "keep". What a form shows and sends is what ``form_values`` writes, so a form sent
    back binds to the state it showed but for the exceptions listed there (the fractions of a
    second, a ``datetime`` without a time zone or in an hour the clocks of the zone repeat or skip,
    an aware ``time``, a blank text, a secret, and the order and repeats of a ``Sequence[str]``
    given ``options``).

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

    Returns
    -------
    Mapping[str, Node]
        The control of each field by its name.

    Raises
    ------
    TypeError
        When a field has a type ``bind_form`` cannot read (or a choice a form would send as a blank
        or as the text of another), or none which a control fits (a sequence of anything but texts
        and choices; a sequence of texts given no options; a ``Sensitive`` which is not a single
        text); when the options are not the choices of a ``Literal`` or an enumeration; or when
        ``labels`` or ``errors`` name no field, name one twice (by its name and its key), or
        ``labels`` lack one.
    MarkupError
        When the words ask a control for what it has no place for (a placeholder on a checkbox, a
        date or a group of checkboxes, options on a field which takes none or on a password, an
        ``OptionGroup`` in a group of checkboxes), when a value is not one of the options of its
        select or group, when two controls would write the same id (a key such as ``name`` and
        another such as ``name-hint``), or for a label which is not a name.
    """
    return _fields_of(kind, labels=labels, value=value, errors=errors, prefix=None)


@adopts_id
def model_form[S: State](
    kind: type[S],
    *,
    endpoint: Address,
    labels: Mapping[str, str | FieldText],
    submit_label: str | None = None,
    value: S | Mapping[str, str | Sequence[str]] | None = None,
    errors: FormErrors | None = None,
    method: FormMethod = "post",
    label: str | None = None,
    actions: Child = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A form for ``kind``: the controls of ``fields_of``, the errors above them, a submit button.

    The server reads it with ``bind_form(kind, values)`` and answers a refused one with the same
    form again, ``value`` the submission and ``errors`` the ``FormErrors`` of it: ``errors.form`` is
    a ``message`` above, ``errors.fields`` an ``error_summary`` linking to each control, and each
    control shows its message. ``labels``, ``value`` and the types a field may have are those of
    ``fields_of``.

    The submit button says ``submit_label`` - ``model_form_submit_label`` of ``Texts`` when not
    given - and ``actions`` follow it in the same row. Native validation is off, so the server is
    the one check and says what is wrong in the words of the application; ``method`` and ``label``
    are those of ``form``.

    Controls have the ids ``pv-<key>``. With an ``id`` - the id of the form - they are
    ``<id>-<key>``, and the summary is ``<id>-error-summary``, so two forms in one page never share
    an id (a key which is itself ``error-summary`` collides with it, as a key of ``name-hint`` would
    with a hint: give such a field another alias). The form is the root of a view, which gives it
    its id.

    Parameters
    ----------
    kind : type[S]
        The ``State`` the form is bound to.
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
        prefix=own,
        reserved=summary_ids(own),
    )
    children: MutableSequence[Child] = []
    if errors is not None:
        children.append(message(errors.form, tone="error") if errors.form else None)
        children.append(
            error_summary(
                messages,
                ids={key: control_id(own, key) for key in messages},
                id=None if own is None else f"{own}-error-summary",
            )
        )

    children.extend(controls.values())
    children.append(
        form_actions(
            button(
                state_of(Texts).model_form_submit_label if submit_label is None else submit_label,
                "submit",
            ),
            actions,
        )
    )
    return form(
        *children,
        endpoint=endpoint,
        method=method,
        label=label,
        id=own,
        native_validation=False,
    )
