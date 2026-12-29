from collections.abc import Mapping, MutableSequence, Sequence
from typing import Final, Literal, cast, get_args

from paive._context import state_of
from paive._hooks import ERROR_SUMMARY, FORM_RESET, UNSAVED, UNSAVED_CHANGED, UNSAVED_FORM
from paive._routing import Address, address_for
from paive.binding import FieldMessage
from paive.components._base import (
    ERROR_PAINT,
    HEADINGS,
    MARK_ACCENT,
    NEUTRAL_EDGE,
    SYNC_REPLACE,
    TEXT_STYLES,
    Action,
    ActionAttributes,
    Heading,
    Target,
    accessible_name,
    adopts_id,
    element_id,
    focus_ring,
    optional_name,
    own_id,
    styled,
    target_selector,
)
from paive.components._buttons import action_attributes, pending_rules, split_data
from paive.components._fields import ERROR_ICON, ERROR_ICON_FORCED, field_group, field_id
from paive.components._layout import VISUALLY_HIDDEN
from paive.markup import (
    Child,
    Element,
    Fragment,
    MarkupError,
    Node,
    Poll,
    Style,
    Styles,
    Swap,
    SwapStyle,
    Trigger,
    htmx,
)
from paive.markup._nodes import flatten
from paive.texts import Texts, checked_client_text

type ActionsAlign = Literal["start", "end", "between"]
type FormMethod = Literal["post", "put", "patch", "delete"]
ERROR_SUMMARY_ID: Final = "pv-error-summary"
# a form carries the fields of its own - the methods which have a body, never ``get``
_FORM_METHODS: Final[Sequence[str]] = get_args(FormMethod.__value__)
# what sends the filters: ``submit`` (Enter in a text field) and ``change`` of the controls which
# have no Enter - a select, and the inputs which are not editable text (checkbox, radio, range; the
# trigger grammar takes no attribute selector, ``:read-only`` tells them). Enter fires ``change`` of
# a text field too, and the request of the second event would abort the one of the first
# (``this:replace``), logging an ``AbortError``
_FILTERS_TRIGGER: Final = "submit, change target:select, change target:input:read-only"
_FORM: Final = htmx.style(
    display="grid",
    gap="1rem",
    margin=0,
    # the submit buttons of a form with a request in flight show the ring of a button's own request
    when=pending_rules(' button[type="submit"]'),
)
# the selects of the filters are the buttons of a filter: on the surface with a 1px edge, which
# stays readable in every state, and a focus ring around them. One with a value chosen - its empty
# option is not the chosen one - is applied: an edge of the accent and its value in the accent. The
# rules are of a higher weight than those of the box of a field, which they replace; a disabled one
# is quiet, applied or not
_FILTERS: Final = htmx.style(
    {
        # Neutral/200 to /400 of the design, and Brand/200, /300 and the mark: steps of the edge.
        # On the dark surface Brand/200 is the edge at rest and pressed
        "--filter-edge": NEUTRAL_EDGE,
        "--filter-edge-hover": "color-mix(in srgb, var(--pv-border), var(--pv-border-strong) 55%)",
        "--filter-edge-pressed": "var(--pv-border-strong)",
        "--filter-on": (
            "light-dark(color-mix(in srgb, var(--pv-accent) 50%, var(--pv-surface)), "
            "var(--pv-accent-fg))"
        ),
        "--filter-on-hover": (
            "light-dark(color-mix(in srgb, var(--pv-accent) 70%, var(--pv-surface)), "
            "color-mix(in srgb, var(--pv-accent-fg) 70%, var(--pv-accent)))"
        ),
        "--filter-on-pressed": MARK_ACCENT,
    },
    display="flex",
    flex_wrap="wrap",
    align_items="end",
    gap="0.5rem",
    margin=0,
    when={
        " > div": {"min-width": "10rem"},
        " select": {
            "color": "var(--pv-accent-fg)",
            "font-weight": 500,
            "background": "var(--pv-surface)",
            "border-color": "var(--filter-on)",
        },
        " select:hover": {
            "background": "var(--pv-surface)",
            "border-color": "var(--filter-on-hover)",
        },
        " select:active": {"border-color": "var(--filter-on-pressed)"},
        ' select:enabled:has(> option[value=""]:checked)': {
            "color": "var(--pv-text)",
            "font-weight": "inherit",
            "border-color": "var(--filter-edge)",
        },
        ' select:enabled:has(> option[value=""]:checked):hover': {
            "border-color": "var(--filter-edge-hover)"
        },
        ' select:enabled:has(> option[value=""]:checked):active': {
            "border-color": "var(--filter-edge-pressed)"
        },
        " select:focus-visible": {**focus_ring(2), "box-shadow": "none"},
        " select:disabled": {
            "color": "var(--pv-text-disabled)",
            "background": "var(--pv-surface)",
            "border-color": "var(--pv-border)",
        },
    },
)
_ACTIONS: Final = htmx.style(display="flex", flex_wrap="wrap", align_items="center", gap="0.5rem")
_ACTIONS_ALIGN: Final[Mapping[ActionsAlign, Style | None]] = {
    "start": None,
    "end": htmx.style(justify_content="flex-end"),
    "between": htmx.style(justify_content="space-between"),
}
# a sticky row stays at the bottom of what scrolls, on the surface with a divider above, as a sticky
# ``header_bar`` stays at the top. Browsers pin it inside the end padding of the element which
# scrolls, which would leave what scrolls under it showing below: it is pinned past that padding,
# ``--pvi-scroll-inset`` (a ``scroll_area``, a dialog, the body of a sheet). It reaches across the
# padding of the container of its form, ``--pvi-bleed-inline`` and ``--pvi-bleed-end`` (a ``card``,
# a ``scroll_area``, a dialog, a sheet, the ``main`` of a page), and takes its corners,
# ``--pvi-bleed-radius``, to lie flush with its edges, its buttons in line with the content above
_ACTIONS_STICKY: Final = htmx.style(
    position="sticky",
    bottom="calc(-1 * var(--pvi-scroll-inset, 0px))",
    z_index=10,
    gap="0.75rem",
    margin_inline="calc(-1 * var(--pvi-bleed-inline, 0px))",
    margin_bottom="calc(-1 * var(--pvi-bleed-end, 0px))",
    padding="0.75rem var(--pvi-bleed-inline, 1.25rem)",
    background="var(--pv-surface)",
    border_top="1px solid var(--pv-border)",
    border_end_start_radius="var(--pvi-bleed-radius, 0)",
    border_end_end_radius="var(--pvi-bleed-radius, 0)",
)
# the status of the unsaved changes: the small label text in the warning colour after a 6px dot.
# While nothing differs its text is empty, and it draws nothing and takes no room - out of the flow,
# without its dot and padding - yet stays in the page, so its first count is read out. The dots
# are borders, which the forced-colors mode keeps where it drops a background
_UNSAVED_DOT: Final[Mapping[str, str | int]] = {
    "flex": "none",
    "width": 0,
    "height": 0,
    "border": "3px solid var(--pv-warn)",
    "border-radius": "50%",
}
_UNSAVED: Final = htmx.style(
    {**TEXT_STYLES["paragraph-small"], "font-weight": 500},
    display="inline-flex",
    align_items="center",
    gap="0.375rem",
    margin=0,
    padding="0.25rem 0.5rem",
    color="var(--pv-warn)",
    border_radius="var(--pv-radius-sm)",
    when={
        "::before": {**_UNSAVED_DOT, "content": '""'},
        ":has(> span:empty)": {"position": "absolute", "padding": 0},
        ":has(> span:empty)::before": {"display": "none"},
    },
)
# the mark of a changed choice: the dot after its label, which holds the hidden word
_UNSAVED_MARK: Final = htmx.style(
    _UNSAVED_DOT,
    position="relative",
    display="inline-block",
    align_self="center",
    margin_inline_start="0.375rem",
    vertical_align="middle",
)
# the soft ground of an error and the darker error text: the underline of the links and the bold
# title are the signal beside the color. The 1rem error icon of a field error stands before the
# title, in the first column of a grid whose second holds the title and the links
_ERROR_SUMMARY: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="grid",
    grid_template_columns="1rem 1fr",
    column_gap="0.5rem",
    padding="0.75rem 1rem",
    color=ERROR_PAINT.text,
    outline="1px solid transparent",
    background="var(--pv-bad-soft)",
    border_radius="var(--pv-radius)",
    media=ERROR_ICON_FORCED,
    when={
        "::before": {**ERROR_ICON, "content": '""', "margin-top": "0.125rem"},
        ":focus-visible": focus_ring(2),
        " > :is(h2, h3, h4, h5, h6)": {
            **TEXT_STYLES["paragraph-medium"],
            "grid-column": 2,
            "margin": 0,
            "font-weight": 600,
        },
        " > ul": {
            "grid-column": 2,
            "display": "grid",
            "gap": "0.25rem",
            "margin": "0.25rem 0 0",
            "padding": 0,
            "list-style": "none",
        },
        " a": {"color": "inherit", "text-decoration": "underline"},
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _FORM,
    _FILTERS,
    _ACTIONS,
    *(style for style in _ACTIONS_ALIGN.values() if style is not None),
    _ACTIONS_STICKY,
    _ERROR_SUMMARY,
    _UNSAVED,
    _UNSAVED_MARK,
)


def _holds_file_input(children: Sequence[Child], /) -> bool:
    # an ``input type=file`` anywhere below the children - they are walked once, depth first
    pending: MutableSequence[Node] = list(flatten(children))
    while pending:
        node: Node = pending.pop()
        if isinstance(node, Fragment):
            pending.extend(node.children)

        elif isinstance(node, Element):
            tag, attributes, nested = node.parts()
            if tag == "input" and attributes.get("type") == "file":
                return True

            pending.extend(nested)

    return False


@adopts_id
def form(
    *children: Child,
    endpoint: Address,
    method: FormMethod = "post",
    target: str | Target | None = None,
    swap: SwapStyle | Swap | None = None,
    disable: str | None = None,
    label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    reset: bool = False,
    multipart: bool = False,
    native_validation: bool = True,
    data: Mapping[str, str] | None = None,
) -> Node:
    """A form which sends its fields to ``endpoint`` and places the answer in ``target``.

    The ``endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware.

    Buttons in it are ``"submit"`` buttons. A second submit is dropped while the request runs, which
    stops a double submit; a ``disable`` selector is disabled meanwhile when given - nothing
    otherwise, as a disabled button loses the focus. A form which is itself the ``target`` of its
    answer is given that ``Target`` (or its text) as ``id``, checked by the one rule of ids. With
    ``reset`` the form is cleared once its request succeeded (2xx), a refused one keeps what was
    typed.

    ``multipart`` sends the form as ``multipart/form-data`` (``enctype`` for the browser,
    ``hx-encoding`` for htmx), which a ``file_field`` needs; a form which holds an ``input`` of
    type ``file`` and no ``multipart`` would send only the names of the files, so it is a
    ``MarkupError`` - pass ``multipart=True``. (A file field which is put in the form later, by a
    response, cannot be seen from here.)

    htmx 4 asks the browser to check the constraints of the fields (``required``, ``pattern``,
    ``min``...) before it sends a form: an invalid field is reported and focused and nothing is
    sent. ``native_validation=False`` writes ``novalidate``, and the server is the only check
    then, answering with the ``error`` of each field. A control which sends a request of its own
    (the ``validate_endpoint`` of a field) is no form, so htmx checks no constraints before it.

    ``data`` are further ``data-`` attributes of the form (without their prefix), for the hooks of
    the components made of one.
    """
    return form_answering(
        *children,
        endpoint=endpoint,
        method=method,
        target=target,
        swap=swap,
        disable=disable,
        label=label,
        id=id,
        reset=reset,
        multipart=multipart,
        native_validation=native_validation,
        data=data,
    )


def form_answering(
    *children: Child,
    endpoint: Address,
    method: FormMethod = "post",
    target: str | Target | None = None,
    swap: SwapStyle | Swap | None = None,
    disable: str | None = None,
    label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    reset: bool = False,
    multipart: bool = False,
    native_validation: bool = True,
    data: Mapping[str, str] | None = None,
    statuses: Mapping[int | str, str] | None = None,
) -> Node:
    # ``form`` with ``statuses``, the ``hx-status:*`` attributes: where the answers of some statuses
    # go instead of ``target`` (the chat composer shows an error answer as its own error)
    if method not in _FORM_METHODS:
        raise MarkupError(f"A form sends with {', '.join(_FORM_METHODS)}, not {method!r}")

    if not multipart and _holds_file_input(children):
        raise MarkupError(
            "A form with a file field sends only the names of the files: pass multipart=True"
        )

    sent: ActionAttributes = action_attributes(
        Action(endpoint=endpoint, method=method, target=target, swap=swap, disable=disable),
        data={**(data or {}), **({FORM_RESET: ""} if reset else {})},
    )
    if multipart:
        sent["hx_encoding"] = "multipart/form-data"

    if statuses is not None:
        sent["hx_status"] = statuses

    # written where it always was, before the attributes of the request
    rest, written = split_data(sent)

    return htmx.form(
        *children,
        id=own_id(id, what="Form id"),
        css=_FORM,
        aria_label=optional_name(label, what="A form label"),
        data=written,
        enctype="multipart/form-data" if multipart else None,
        novalidate=not native_validation,
        **rest,
    )


def filters(
    *children: Child,
    endpoint: Address,
    target: str | Target,
    label: str,
    trigger: str | Trigger | Poll = _FILTERS_TRIGGER,
) -> Node:
    """Filters: a ``GET`` form sending its fields to ``endpoint`` whenever one changes.

    The ``endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware.

    Its answer goes to ``target``. A choice (a select, a checkbox, a radio button, a range) sends
    as soon as it changes; a text, number or date field sends on ``submit`` - Enter - only. Enter
    in a text field fires ``change`` and ``submit`` both, and the second request would abort the
    first (an ``AbortError`` in the console), so those fields take no part in ``change``. A text
    area sends nothing by itself (Enter starts a new line in it): its value goes with the next
    request of another field. A ``trigger`` given replaces this one.
    """
    return htmx.form(
        *children,
        role="search",
        aria_label=accessible_name(label, what="A filters label"),
        hx_get=address_for(endpoint, "get"),
        hx_target=target_selector(target),
        hx_trigger=trigger,
        # a newer filter makes an older answer stale - the newest request replaces any running
        hx_sync=SYNC_REPLACE,
        css=_FILTERS,
    )


@adopts_id
def fieldset(
    legend: str,
    *children: Child,
    id: str | Target | None = None,  # noqa: A002
    hint: str | None = None,
    error: str | None = None,
) -> Node:
    """A group of fields named by its ``legend``, which a screen reader reads with each field.

    The ``hint`` and the ``error`` describe the group and are connected to it by its ``id``, which
    they therefore need - without one a ``MarkupError`` is raised. An ``error`` replaces the
    ``hint``, which is not written while there is an error.
    """
    if id is None and (hint or error):
        raise MarkupError("A fieldset with a hint or an error needs an id to connect them")

    return field_group(
        legend,
        children,
        group_id=own_id(id, what="Fieldset id"),
        required=False,
        hint=hint,
        error=error,
    )


def form_actions(*children: Child, align: ActionsAlign = "start", sticky: bool = False) -> Node:
    """The row of the buttons of a form, ``align``ed to its start, its end or spread between.

    A ``sticky`` row stays at the bottom of what scrolls while the form goes on below it, on the
    surface with a divider above and padding around the buttons, as a sticky ``header_bar`` stays
    at the top. It sticks within its parent, so it is the last child of the form, and the form is
    in the element which scrolls (a ``scroll_area``, a ``sheet``, the page) - give the fields
    ``scroll-margin-bottom`` of its height where they are reached by the keyboard, for the row not
    to cover what has the focus. A form which is the last child of a ``card``, a ``scroll_area``,
    a ``dialog``, a ``sheet`` or the ``main`` of a page has the row reach across its padding, flush
    with its bottom and side edges, so nothing which scrolls shows below or beside it.
    """
    return htmx.div(
        *children,
        css=[
            *styled(_ACTIONS, _ACTIONS_ALIGN, align, "alignment"),
            *([_ACTIONS_STICKY] if sticky else []),
        ],
    )


_UNSAVED_COUNTED: Final = frozenset({"count"})


def unsaved_status(
    text: str | None = None,
    *,
    form: Target | None = None,
    changed_text: str | None = None,
) -> Node:
    """A status which says how many changes of a form are not saved, empty while there are none.

    The client script counts the controls of the form which differ from what the form was given
    - their values as the page wrote them - at each change, and writes ``text`` with ``{count}``,
    ``unsaved_status_text`` of ``Texts`` when not given. A control counts when it has a name, is
    enabled and is not hidden, a file input does not; a group of radio buttons is one control.
    The form is the one the status is in, or the one whose id is ``form``. A checkbox or a radio
    button which differs gets a dot after its label, which says ``changed_text`` to assistive
    technology (``unsaved_status_changed_text``) as part of its name.

    A reset of the form empties the status. Once a request of the form itself succeeds (2xx), what
    it sent is what the form was given - the status counts from there - unless the form is cleared
    on success (``form(reset=True)``; one edited while it was sent is not cleared, and counts from
    what it sent), or the answer replaces it. The status is a ``role="status"`` line, always in
    the page and read out as its count changes; while it is empty it shows nothing and takes no
    room. Without the script it stays empty, so nothing is shown.

    Raises
    ------
    MarkupError
        When ``text`` or ``changed_text`` is blank, or ``text`` uses another placeholder than
        ``{count}``.
    """
    texts: Texts = state_of(Texts)
    template: str = checked_client_text(
        accessible_name(
            texts.unsaved_status_text if text is None else text,
            what="The text of an unsaved status",
        ),
        _UNSAVED_COUNTED,
    )
    word: str = accessible_name(
        texts.unsaved_status_changed_text if changed_text is None else changed_text,
        what="The changed text of an unsaved status",
    )
    return htmx.p(
        # the text, written by the script; the template is not part of it
        htmx.span(),
        htmx.template(
            htmx.span(
                htmx.span(word, css=VISUALLY_HIDDEN),
                data={UNSAVED_CHANGED: ""},
                css=_UNSAVED_MARK,
            )
        ),
        role="status",
        data={UNSAVED: template, **({} if form is None else {UNSAVED_FORM: form.id})},
        css=_UNSAVED,
    )


@adopts_id
def error_summary(
    *errors: FieldMessage,
    title: str | None = None,
    heading_level: Heading = 2,
    ids: Mapping[str, str | Target] | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """The list of the errors of a form, to put above it - a link to the control of each.

    The ``errors`` are separate arguments, a ``FieldMessage`` each (a ``FormErrors`` in hand:
    ``error_summary(*errors.messages)``); a link goes to the control with the id
    ``ids[field]``, or the one ``field_id`` gives the name (``pv-<name>``) as the fields name theirs
    (the id of a group is the one of its ``fieldset``, and the link moves the focus to its first
    option). The summary is focused once it is swapped in, so a screen reader reads it first - the
    browser does that for a page, the client script for a swap, by the ``autofocus`` of the summary
    - and a click on a link focuses the control and
    brings its label into view; the client script does that, by ``ERROR_SUMMARY``. Put one summary
    in a page - or give each its own ``id`` (``pv-error-summary`` when not given, checked by the one
    rule of ids; its title is ``<id>-title``), as for two forms in one page. Without ``errors`` it
    renders nothing, so the answer of a form can always pass what it found - which makes it a poor
    root of a view, whose element is always there: put it inside the element the view writes.

    Raises
    ------
    MarkupError
        When an error is not a ``FieldMessage``, or for an ``id`` which is not one.
    """
    texts: Texts = state_of(Texts)
    title = accessible_name(
        texts.error_summary_title if title is None else title, what="An error summary title"
    )
    summary_id: str = ERROR_SUMMARY_ID if id is None else element_id(id, what="Error summary id")
    # the type says so, the caller may not
    if not all(isinstance(error, FieldMessage) for error in cast("Sequence[object]", errors)):
        raise MarkupError("Every error is a FieldMessage, a field with its message")

    if not errors:
        return None

    given: Mapping[str, str | Target] = ids or {}
    title_id: str = f"{summary_id}-title"
    return htmx.div(
        HEADINGS[heading_level](title, id=title_id),
        htmx.ul(
            *(
                htmx.li(
                    htmx.a(
                        error.message,
                        href=f"#{field_id(given.get(error.field), error.field)}",
                    )
                )
                for error in errors
            ),
            # the list has no bullets, and Safari drops the semantics of such a list
            role="list",
        ),
        id=summary_id,
        # no ``role="alert"``: the summary takes the focus, which announces it with its title - an
        # alert would say it twice, and the errors of the fields are plain text, not alerts
        # a group, so its title names it when the focus lands on it
        role="group",
        tabindex=-1,
        autofocus=True,
        aria_labelledby=title_id,
        data={ERROR_SUMMARY: ""},
        css=_ERROR_SUMMARY,
    )
