from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence, Set
from string import Formatter
from typing import Annotated, Final, Literal

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import (
    COMBOBOX,
    COMBOBOX_ADDED,
    COMBOBOX_CHIP,
    COMBOBOX_CHIP_TEXT,
    COMBOBOX_CHIPS,
    COMBOBOX_CUSTOM,
    COMBOBOX_EMPTY,
    COMBOBOX_INPUT,
    COMBOBOX_LABEL,
    COMBOBOX_LIST,
    COMBOBOX_NATIVE,
    COMBOBOX_PART,
    COMBOBOX_REMOVE,
    COMBOBOX_REMOVED,
    COMBOBOX_STATUS,
    COMBOBOX_WIDGET,
    OPTION_ACTIVE,
    OPTION_EMPTY,
    OPTION_VALUE,
)
from paive._routing import Address
from paive.components._base import (
    ANCHORED_PANEL,
    MARK_RADIUS,
    TEXT_STYLES,
    Action,
    Target,
    accessible_name,
    focus_ring,
    names_control,
)
from paive.components._buttons import live_attributes
from paive.components._fields import (
    FIELD,
    FIELD_FOCUS_TRANSITION,
    FIELD_INPUT,
    FIELD_LABEL,
    FIELD_LABEL_WHAT,
    MARK_CHECK,
    MARK_COLORS,
    MARK_SYSTEM_COLORS,
    SELECT_CHEVRON,
    Option,
    OptionGroup,
    chosen_value,
    described,
    field_id,
    field_notes,
    live_validation,
    option_label,
    required_mark,
    resolved_options,
    wrapper_id,
)
from paive.components._icons import icon
from paive.components._inputs import delayed, verified_delay
from paive.components._layout import VISUALLY_HIDDEN
from paive.markup import HxAttributes, MarkupError, Node, Styles, htmx
from paive.texts import Texts, checked_text, is_blank

type _Kind = Literal["select", "multiple", "input"]

# the box of a multi-select is the box of a field, which grows with its chips: the bar of the focus
# and of an error stands at its bottom as at a field, drawn for the text inside it, which has no box
# of its own. The error shows only while the focus is elsewhere - the focus bar is the later rule
_BOX: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.25rem",
    position="relative",
    padding="calc(0.25rem - 1px)",
    padding_inline_end="2.25rem",
    min_height="2rem",
    when={
        # the chevron stands beside the first line of the chips
        " > span": {"top": "0.5rem", "transform": "none"},
        ':has(> [aria-expanded="true"]) > span': {"transform": "rotate(180deg)"},
        ":has(> input:disabled) > span": {"color": "var(--pv-text-disabled)"},
        ':not(:focus-within):has(> input[aria-invalid="true"])': {"--bar-error": "100%"},
        ":focus-within": {
            "outline": "2px solid transparent",
            "outline-offset": "-2px",
            "--bar-focus": "100%",
            "transition": FIELD_FOCUS_TRANSITION,
        },
        ":has(> input:disabled)": {
            "color": "var(--pv-text-disabled)",
            "background-color": "var(--pv-bg)",
            "cursor": "not-allowed",
        },
    },
)
# the box of a combobox holds its input and the chevron over the room its padding leaves, which
# points up while the list is open. The input is a combobox only with the script: without it one
# with ``custom`` is a text input which opens no list of ours, and shows no chevron
_PICK: Final = htmx.style(
    position="relative",
    display="grid",
    when={
        " > span": {"display": "none"},
        ":has(> [role=combobox]) > input": {"padding-inline-end": "2.25rem"},
        ":has(> [role=combobox]) > span": {"display": "flex"},
        ':has(> [aria-expanded="true"]) > span': {"transform": "translateY(-50%) rotate(180deg)"},
        ":has(> input:disabled) > span": {"color": "var(--pv-text-disabled)"},
    },
)
# the text of a multi-select shares the line with its chips; the box shows the focus
_BARE_INPUT: Final = htmx.style(
    flex="1 1 6rem",
    min_width="6rem",
    min_height="max(1.5rem, 24px)",
    padding="0 0.25rem",
    font="inherit",
    color="inherit",
    background="transparent",
    border="none",
    outline="none",
    when={
        "::placeholder": {"color": "var(--pv-muted)", "opacity": 1},
        ":disabled::placeholder": {"color": "var(--pv-text-disabled)"},
        ":disabled": {"cursor": "not-allowed"},
    },
)
_CHIPS: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    gap="0.25rem",
    min_width=0,
    margin=0,
    padding=0,
    list_style="none",
)
# a chip is as wide as the box at most and 1.5rem high: a longer text wraps, and the chip grows
_CHIP: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="inline-flex",
    align_items="center",
    gap="0.25rem",
    box_sizing="border-box",
    min_height="1.5rem",
    max_width="100%",
    padding="0.25rem 0.25rem 0.25rem 0.5rem",
    color="var(--pv-text)",
    background="var(--pv-surface)",
    border_radius="var(--pv-radius-sm)",
    media={"(forced-colors: active)": {"border": "1px solid ButtonText"}},
    when={
        " > span": {"min-width": 0, "overflow-wrap": "anywhere"},
    },
)
# the 24px hit area of the board, whose 0.75rem icon reaches the end of the chip: the margins take
# the padding of the chip in, on every side
_CHIP_REMOVE: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    justify_content="center",
    flex="none",
    min_width="24px",
    min_height="24px",
    padding=0,
    margin="-0.25rem",
    color="var(--pv-icon)",
    font="inherit",
    background="transparent",
    border=0,
    border_radius="var(--pv-radius-sm)",
    cursor="pointer",
    when={
        " > svg": {"width": "0.75rem", "height": "0.75rem"},
        ":hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":active": {"background": "var(--pv-fill-ghost-pressed)"},
        ":focus-visible": focus_ring(-2),
        ":disabled": {"color": "var(--pv-text-disabled)", "cursor": "not-allowed"},
        ":disabled:hover": {"background": "transparent"},
    },
    media={"(forced-colors: active)": {"border": "1px solid ButtonText"}},
)
# the options of the list are made by the client script and by ``suggested``, which cannot know a
# class: the list styles them, by their role. The one the arrow keys reached or the pointer is over
# is the ghost hover and is told by an outline as well; the ones chosen are on the soft accent and
# of weight 500. A disabled one is quiet, and the line which says there is nothing to offer is a
# paragraph. An option is a flex row for its height, so ``hidden`` (filtered out) is restated. What
# was typed is a ``b`` in the options which hold it, of weight 600
_LISTBOX: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    min_width="12rem",
    margin=0,
    padding="0.25rem",
    list_style="none",
    when={
        " [role=option]": {
            "display": "flex",
            "align-items": "center",
            "min-height": "2rem",
            "padding": "0 0.5rem",
            "cursor": "pointer",
            "border-radius": "var(--pv-radius-sm)",
        },
        " [role=option] b": {"font-weight": 600},
        " [role=option]:not(:last-child)": {"margin-bottom": "2px"},
        " [role=option][hidden]": {"display": "none"},
        ' [role=option][aria-selected="true"]': {
            "font-weight": 500,
            "background": "var(--pv-accent-soft)",
        },
        " [role=option]:hover": {"background": "var(--pv-fill-ghost-hover)"},
        f" [role=option][data-{OPTION_ACTIVE}]": {
            "background": "var(--pv-fill-ghost-hover)",
            **focus_ring(-2),
        },
        ' [role=option][aria-disabled="true"]': {
            "color": "var(--pv-text-disabled)",
            "cursor": "default",
            "background": "transparent",
        },
        f" [role=option][data-{OPTION_EMPTY}]": {
            **TEXT_STYLES["paragraph-medium"],
            "color": "var(--pv-muted)",
        },
        " [role=presentation]": {"padding": "0.5rem 0.5rem 0.25rem", "color": "var(--pv-muted)"},
        " [role=group]": {"margin": 0, "padding": 0, "list-style": "none"},
    },
)

# the list of a multi-select: the box of a checkbox before each option tells the chosen ones, in
# place of their ground and weight. It is drawn in the option and is no control. The line which says
# there is nothing to offer has none
_OPTION_BOXED: Final = f" [role=option]:not([data-{OPTION_EMPTY}])"
_CHECKLIST: Final = htmx.style(
    MARK_COLORS,
    media={"(forced-colors: active)": MARK_SYSTEM_COLORS},
    when={
        _OPTION_BOXED: {"position": "relative", "gap": "0.5rem"},
        f"{_OPTION_BOXED}::before": {
            "content": '""',
            "flex": "none",
            "box-sizing": "border-box",
            "width": "1rem",
            "height": "1rem",
            "border": "1px solid var(--mark-edge)",
            "border-radius": MARK_RADIUS,
            "background": "var(--mark-ground)",
            "forced-color-adjust": "none",
        },
        ' [role=option][aria-selected="true"]': {"font-weight": 400, "background": "transparent"},
        ' [role=option][aria-selected="true"]:hover': {"background": "var(--pv-fill-ghost-hover)"},
        f' [role=option][aria-selected="true"][data-{OPTION_ACTIVE}]': {
            "background": "var(--pv-fill-ghost-hover)"
        },
        ' [role=option][aria-selected="true"]::before': {
            "border-color": "var(--mark-fill)",
            "background": "var(--mark-fill)",
        },
        ' [role=option][aria-selected="true"]::after': {
            "content": '""',
            "position": "absolute",
            "inset-inline-start": "0.5rem",
            "top": "calc(50% - 0.5rem)",
            "width": "1rem",
            "height": "1rem",
            "background": "var(--mark-check)",
            "clip-path": MARK_CHECK,
            "forced-color-adjust": "none",
        },
        ' [role=option][aria-disabled="true"]': {
            "--mark-edge": "var(--mark-off)",
            "--mark-fill": "var(--mark-off-fill)",
            "--mark-check": "var(--mark-off-check)",
        },
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _BOX,
    _PICK,
    _BARE_INPUT,
    _CHIPS,
    _CHIP,
    _CHIP_REMOVE,
    ANCHORED_PANEL,
    _LISTBOX,
    _CHECKLIST,
)


def _verified_delay(value: float) -> float:
    return verified_delay(value, "suggestions")


class Suggestions(State):
    """Where a ``combobox`` or a ``multi_select`` asks for what to offer as the user types.

    The endpoint is asked with ``GET``, the text typed in the parameter ``QUERY_PARAM``
    (``?query=ada``), and answers with ``suggested``. The request is sent ``delay`` seconds after
    the last key, and a newer one replaces a running one, whose answer would be stale.

    Parameters
    ----------
    endpoint : Address
        The address of the endpoint: text, relative to the page so it works under any mount point,
        or the route handler (or an ``Endpoint``), which is resolved when the control is written,
        see ``Action``. It is asked with ``GET``, whatever else its route takes.
    delay : float
        Seconds to wait for the user to stop typing, 0 to 5.
    """

    endpoint: Address
    delay: Annotated[float, Verifier(_verified_delay)] = 0.3


def _list_id(control_id: str, /) -> str:
    return f"{control_id}-list"


def _single(entry: str | Option, /) -> Option:
    return resolved_options((entry,))[0]


def _first_of_each(values: Sequence[str | Option], /) -> Sequence[Option]:
    # a value given twice is chosen once - the first one, with its label - as for a checkbox group
    first: MutableMapping[str, Option] = {}
    for entry in values:
        option: Option = _single(entry)
        first.setdefault(option.value, option)

    return tuple(first.values())


def _chosen(
    options: Sequence[str | Option | OptionGroup],
    chosen: Sequence[str | Option],
    *,
    open_set: bool,
    what: str,
) -> tuple[Sequence[Option], Sequence[Option]]:
    # the options, and the chosen values which are none of them. A value outside of the options is
    # only possible where the user may pick one - by typing it (``custom``) or from what the server
    # suggests - and then it carries its own label
    known: Sequence[Option] = resolved_options(options)
    by_value: Mapping[str, Option] = {option.value: option for option in known}
    outside: MutableSequence[Option] = []
    for entry in chosen:
        option: Option = _single(entry)
        found: Option | None = by_value.get(option.value)
        if found is not None:
            if found.disabled:
                raise MarkupError(f"{what} {option.value!r} is not one of its enabled options")

        elif open_set:
            outside.append(option)

        else:
            raise MarkupError(
                f"{what} {option.value!r} is not one of its options - "
                "a value which is none of them needs custom=True or suggestions"
            )

    return known, tuple(outside)


def _native_option(option: Option, selected: Set[str], /) -> Node:
    return htmx.option(
        option_label(option),
        value=option.value,
        selected=option.value in selected,
        disabled=option.disabled,
    )


def _native_options(
    options: Sequence[str | Option | OptionGroup], selected: Set[str], /
) -> Sequence[Node]:
    return [
        htmx.optgroup(
            [_native_option(option, selected) for option in resolved_options(entry.options)],
            label=entry.label,
        )
        if isinstance(entry, OptionGroup)
        else _native_option(_single(entry), selected)
        for entry in options
    ]


def _verified_text(value: str | None, name: str, /) -> str | None:
    if value is not None and is_blank(value):
        raise MarkupError(f"The {name} text must not be empty")

    return value


def _client_template(template: str, /) -> str:
    # a template of ``Texts`` as the client script fills it: ``{label}`` stays where it is written,
    # and a text which has no place for it is followed by the label, as the one of a ``tag`` is.
    # It is checked as the fields of ``Texts`` are: only the plain ``{label}``
    parts: MutableSequence[str] = []
    placed: bool = False
    for literal, field, _, _ in Formatter().parse(checked_text(template, frozenset({"label"}))):
        parts.append(literal)
        if field is not None:
            placed = True
            parts.append("{label}")

    text: str = "".join(parts).strip()
    return text if placed else f"{text} {{label}}"


def _suggesting(suggestions: Suggestions | None, control_id: str, /) -> HxAttributes:
    # the input asks the endpoint once the typing pauses, and only when the text changed; the
    # answer is the content of the list
    if suggestions is None:
        return {}

    return live_attributes(
        Action(
            endpoint=suggestions.endpoint,
            method="get",
            target=Target(id=_list_id(control_id)),
            trigger=delayed("input changed", suggestions.delay),
        )
    )


def _listbox(control_id: str, kind: _Kind, /) -> Node:
    # filled by the client script from the options, and by the answers of the endpoint
    return htmx.ul(
        id=_list_id(control_id),
        role="listbox",
        popover="manual",
        aria_labelledby=f"{control_id}-label",
        aria_multiselectable=True if kind == "multiple" else None,
        data={COMBOBOX_PART: COMBOBOX_LIST},
        css=[ANCHORED_PANEL, _LISTBOX, *([_CHECKLIST] if kind == "multiple" else [])],
    )


def _chevron() -> Node:
    # lets the pointer through to the box, which opens the list
    return htmx.span(icon("chevron-down", size="small"), css=SELECT_CHEVRON)


def _status() -> Node:
    # there from the start and empty: a live region added later is not announced reliably
    return htmx.div(role="status", data={COMBOBOX_PART: COMBOBOX_STATUS}, css=VISUALLY_HIDDEN)


def _widget(
    kind: Literal["select", "multiple"],
    *,
    control_id: str,
    value: str | None,
    placeholder: str | None,
    disabled: bool,
    required: bool,
    described_by: str | None,
    error: str | None,
    suggestions: Suggestions | None,
    chip: Node | None,
) -> Node:
    # what the user sees once the script is there; ``hidden`` until then, as the native control
    # works alone
    multiple: bool = kind == "multiple"
    text: Node = htmx.input(
        id=f"{control_id}-input",
        type="text",
        value=value,
        role="combobox",
        autocomplete="off",
        placeholder=placeholder,
        disabled=disabled,
        aria_expanded=False,
        aria_controls=_list_id(control_id),
        aria_autocomplete="list",
        aria_required=True if required else None,
        aria_describedby=described_by,
        aria_invalid=True if error else None,
        data={COMBOBOX_PART: COMBOBOX_INPUT},
        css=_BARE_INPUT if multiple else FIELD_INPUT,
        **_suggesting(suggestions, control_id),
    )
    return htmx.div(
        htmx.div(
            htmx.ul(
                aria_labelledby=f"{control_id}-label",
                data={COMBOBOX_PART: COMBOBOX_CHIPS},
                css=_CHIPS,
            ),
            text,
            _chevron(),
            css=[FIELD_INPUT, _BOX],
        )
        if multiple
        else htmx.div(text, _chevron(), css=_PICK),
        _listbox(control_id, kind),
        _status(),
        chip,
        hidden=True,
        data={COMBOBOX_PART: COMBOBOX_WIDGET},
    )


def _root(
    kind: _Kind,
    label: str,
    *,
    control_id: str,
    required: bool,
    custom: bool,
    empty: str,
    added: str | None,
    removed: str | None,
    hint: str | None,
    error: str | None,
    validate_endpoint: Address | None,
    children: Sequence[Node],
) -> Node:
    data: MutableMapping[str, str] = {COMBOBOX: kind, COMBOBOX_EMPTY: empty}
    if custom:
        data[COMBOBOX_CUSTOM] = ""

    if added is not None and removed is not None:
        data[COMBOBOX_ADDED] = added
        data[COMBOBOX_REMOVED] = removed

    return htmx.div(
        htmx.label(
            accessible_name(label, what=FIELD_LABEL_WHAT),
            required_mark(required),
            for_=control_id,
            id=f"{control_id}-label",
            css=FIELD_LABEL,
        ),
        *children,
        field_notes(control_id, hint=hint, error=error, live=validate_endpoint is not None),
        id=wrapper_id(validate_endpoint, control_id),
        data=data,
        css=FIELD,
    )


@names_control
def combobox(  # noqa: PLR0913 - the attributes of a control, each one optional
    label: str,
    *,
    name: str,
    options: Sequence[str | Option | OptionGroup] = (),
    suggestions: Suggestions | None = None,
    value: str | Option | None = None,
    custom: bool = False,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    placeholder: str | None = None,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
    validate_endpoint: Address | None = None,
    empty: str | None = None,
) -> Node:
    """A labelled choice of one of ``options`` which is searched by typing - an accessible combobox
    built on a native control.

    The native control owns the value and is what a form sends, under ``name``: a ``select`` and,
    with ``custom``, a text input with a ``datalist`` (any text may be the value). Without script it
    works as it is. With the script a text input with a list of the options stands in for it -
    the WAI-ARIA combobox with a listbox popup: the focus stays in the input, ``ArrowDown`` and
    ``ArrowUp`` open the list and move through it, ``Enter`` chooses, ``Escape`` closes it and then
    clears the text. The text only filters the options; the value is the option chosen. The input
    always shows the label of the option chosen, its value only when it has no label.

    ``suggestions`` asks a server for the options as the user types (see ``Suggestions`` and
    ``suggested``); ``options`` are then what is offered before anything is typed. A value chosen
    from suggestions is not among the ``options``, so it is added to the ``select`` as a selected
    option. ``value`` is the chosen one (an empty text is none): a text, or an ``Option`` which
    carries the label of a value which is none of the ``options`` (the one a server sent earlier);
    a value which is none of the options is an error unless ``custom`` or ``suggestions`` are
    given. A ``custom`` value is a text, its label is itself, unless it is the value of an option or
    comes as an ``Option``.

    With ``custom`` the text the user types is the value, and the label of an option chosen from
    the list is shown with the value of the option sent: with the script a hidden input holds what
    is sent (under ``name``) and typing replaces it with the text. Without the script the input is
    the one the browser's ``datalist`` fills, so it shows and sends the value, never the label.

    ``required`` writes the mark and ``aria-required`` only: a native ``required`` on a control
    which the script hides would stop the form without a word, so the server checks it and answers
    with an ``error``. The ``id`` is the id of the control the user sees, ``pv-<name>`` when not
    given, as for a ``field``; the label belongs to it - the native control without script, the
    input with it - so the error summary finds it either way. The id of the list is ``<id>-list``.
    ``validate_endpoint`` checks the value live, as for a ``field``. ``empty`` is what an empty list
    says, ``None`` being ``combobox_empty`` of ``Texts``. Every other text is yours to give.
    """
    texts: Texts = state_of(Texts)
    control_id: str = field_id(id, name)
    if isinstance(value, str):
        value = chosen_value(value)

    known, outside = _chosen(
        options,
        () if value is None else (value,),
        open_set=custom or suggestions is not None,
        what="Combobox value",
    )
    chosen: Option | None = None if value is None else _single(value)
    shown: str | None = None
    if chosen is not None:
        every: Sequence[Option] = (*known, *outside)
        found: Option | None = next((one for one in every if one.value == chosen.value), None)
        shown = None if found is None else option_label(found)

    selected: Set[str] = frozenset() if chosen is None else frozenset({chosen.value})
    described_by: str | None = described(control_id, hint=hint, error=error)
    empty_text: str = (
        _verified_text(texts.combobox_empty if empty is None else empty, "empty") or ""
    )
    if custom:
        if validate_endpoint is not None and suggestions is not None:
            raise MarkupError(
                "A custom combobox asks the server in one way: validate_endpoint or suggestions, "
                "not both"
            )

        asking: HxAttributes = (
            live_validation(validate_endpoint, control_id)
            if suggestions is None
            else _suggesting(suggestions, control_id)
        )
        # the input is the native control itself, ``list`` and all; the client script takes the
        # ``list`` away and adds the attributes of a combobox, as without it none is true. It
        # writes the value, as there is no script to show the label in its place: with the script,
        # the label is what is shown (written in ``<hook>-label``), and a hidden input takes over
        # the name and holds the value
        label_data: Mapping[str, str] = (
            {COMBOBOX_LABEL: shown}
            if chosen is not None and shown is not None and shown != chosen.value
            else {}
        )
        return _root(
            "input",
            label,
            control_id=control_id,
            required=required,
            custom=True,
            empty=empty_text,
            added=None,
            removed=None,
            hint=hint,
            error=error,
            validate_endpoint=validate_endpoint,
            children=(
                htmx.div(
                    htmx.input(
                        id=control_id,
                        name=name,
                        type="text",
                        value=None if chosen is None else chosen.value,
                        autocomplete="off",
                        placeholder=placeholder,
                        disabled=disabled,
                        list=f"{control_id}-options",
                        aria_required=True if required else None,
                        aria_describedby=described_by,
                        aria_invalid=True if error else None,
                        data={COMBOBOX_PART: COMBOBOX_INPUT, **label_data},
                        css=FIELD_INPUT,
                        **asking,
                    ),
                    _chevron(),
                    css=_PICK,
                ),
                htmx.datalist(
                    [htmx.option(option.label, value=option.value) for option in known],
                    id=f"{control_id}-options",
                ),
                _listbox(control_id, "input"),
                _status(),
            ),
        )

    return _root(
        "select",
        label,
        control_id=control_id,
        required=required,
        custom=False,
        empty=empty_text,
        added=None,
        removed=None,
        hint=hint,
        error=error,
        validate_endpoint=validate_endpoint,
        children=(
            htmx.select(
                htmx.option(placeholder or "", value="", selected=chosen is None),
                _native_options(options, selected),
                [_native_option(option, selected) for option in outside],
                id=control_id,
                name=name,
                disabled=disabled,
                aria_required=True if required else None,
                aria_describedby=described_by,
                aria_invalid=True if error else None,
                data={COMBOBOX_PART: COMBOBOX_NATIVE},
                css=FIELD_INPUT,
                **live_validation(validate_endpoint, control_id),
            ),
            _widget(
                "select",
                control_id=control_id,
                value=shown,
                placeholder=placeholder,
                disabled=disabled,
                required=required,
                described_by=described_by,
                error=error,
                suggestions=suggestions,
                chip=None,
            ),
        ),
    )


@names_control
def multi_select(  # noqa: PLR0913 - the attributes of a control, each one optional
    label: str,
    *,
    name: str,
    options: Sequence[str | Option | OptionGroup] = (),
    suggestions: Suggestions | None = None,
    values: Sequence[str | Option] = (),
    custom: bool = False,
    id: str | Target | None = None,  # noqa: A002
    placeholder: str | None = None,
    required: bool = False,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
    empty: str | None = None,
    remove_label: str | None = None,
    added_text: str | None = None,
    removed_text: str | None = None,
) -> Node:
    """A labelled choice of any number of ``options`` which are searched by typing - the chosen
    ones are chips, each with a button which removes it.

    The native control owns the values: a ``select multiple`` sends them as a key which repeats
    (``read_form_values``, a ``Sequence`` field of ``bind_form``), and without script it works as
    it is. With the script a text input and a list of the options stand in for it, as for a
    ``combobox``, and the chosen ones are a list of chips before the input. The list shows a
    checkbox before each option, those chosen checked, and stays open while they are picked: a
    click, or ``Enter`` on the option the arrow keys reached, chooses it or takes the choice back.
    ``Escape``, ``Tab`` and a click elsewhere close it. The text which narrowed the list stays,
    selected, so the next one typed replaces it. With ``custom``, ``Enter`` adds the text typed when
    it is none of the options. ``Backspace`` in the empty input removes the last chip. The additions
    and removals are told in a polite status.

    ``suggestions``, ``values``, ``placeholder``, ``required``, ``id`` and ``hint`` are as for a
    ``combobox`` (the placeholder is shown by the text input, once the script is there); each
    of ``values`` is a text or an ``Option`` which carries the label of a value which is none of
    the ``options`` (allowed with ``custom`` or ``suggestions``); a value given twice is chosen
    once, the first one counting, as in a ``checkbox_group``. The chosen values which are none of
    the options are added to the ``select`` as selected options.

    The texts: ``remove_label`` names the button of a chip, ``added_text`` and ``removed_text`` are
    what the status says - ``{label}`` stands for the text of the chip (``Remove python``, ``python
    added``); a text without it is followed by the label. ``empty`` is what an empty list says.
    ``None`` is ``multi_select_remove_label``, ``multi_select_added_text``,
    ``multi_select_removed_text`` and ``multi_select_empty`` of ``Texts``.
    """
    if isinstance(values, str):
        raise MarkupError("The chosen values are a sequence of texts, not one text")

    texts: Texts = state_of(Texts)
    control_id: str = field_id(id, name)
    distinct: Sequence[Option] = _first_of_each(values)
    _, outside = _chosen(
        options, distinct, open_set=custom or suggestions is not None, what="Chosen value"
    )
    selected: Set[str] = frozenset(option.value for option in distinct)
    remove: str = _client_template(
        accessible_name(
            texts.multi_select_remove_label if remove_label is None else remove_label,
            what="The remove button of a chip",
        )
    )
    announced_added: str = _client_template(
        texts.multi_select_added_text if added_text is None else added_text
    )
    announced_removed: str = _client_template(
        texts.multi_select_removed_text if removed_text is None else removed_text
    )
    chip: Node = htmx.template(
        htmx.li(
            htmx.span(data={COMBOBOX_PART: COMBOBOX_CHIP_TEXT}),
            htmx.button(
                icon("x", size="small"),
                type="button",
                aria_label=remove,
                title=remove,
                data={COMBOBOX_PART: COMBOBOX_REMOVE},
                css=_CHIP_REMOVE,
            ),
            css=_CHIP,
        ),
        data={COMBOBOX_PART: COMBOBOX_CHIP},
    )
    described_by: str | None = described(control_id, hint=hint, error=error)
    return _root(
        "multiple",
        label,
        control_id=control_id,
        required=required,
        custom=custom,
        empty=_verified_text(texts.multi_select_empty if empty is None else empty, "empty") or "",
        added=announced_added,
        removed=announced_removed,
        hint=hint,
        error=error,
        validate_endpoint=None,
        children=(
            htmx.select(
                _native_options(options, selected),
                [_native_option(option, selected) for option in outside],
                id=control_id,
                name=name,
                multiple=True,
                disabled=disabled,
                aria_required=True if required else None,
                aria_describedby=described_by,
                aria_invalid=True if error else None,
                data={COMBOBOX_PART: COMBOBOX_NATIVE},
                css=FIELD_INPUT,
            ),
            _widget(
                "multiple",
                control_id=control_id,
                value=None,
                placeholder=placeholder,
                disabled=disabled,
                required=required,
                described_by=described_by,
                error=error,
                suggestions=suggestions,
                chip=chip,
            ),
        ),
    )


def suggested(*options: str | Option, empty: str | None = None) -> Node:
    """The answer of the endpoint of ``Suggestions``: the options to offer, as the content of the
    list of a ``combobox`` or a ``multi_select``.

    Answer with it - ``fragment_response(ui.suggested(*names))`` - for the text sent in the query
    parameter ``QUERY_PARAM``. An option is a text or an ``Option``, whose ``label`` is what the
    user reads and whose ``value`` is what is sent; a disabled one is shown and cannot be chosen.
    The client script gives them their ids and marks the chosen ones. Where there is nothing to
    offer the answer says ``empty``, ``None`` being ``suggested_empty`` of ``Texts``.
    """
    known: Sequence[Option] = resolved_options(options)
    if not known:
        text: str | None = _verified_text(
            state_of(Texts).suggested_empty if empty is None else empty, "empty"
        )
        # a list holds options: this one says there are none, and cannot be chosen
        return htmx.li(text, role="option", aria_disabled=True, data={OPTION_EMPTY: ""})

    return htmx.fragment(
        *(
            htmx.li(
                option_label(option),
                role="option",
                aria_disabled=True if option.disabled else None,
                data={OPTION_VALUE: option.value},
            )
            for option in known
        )
    )
