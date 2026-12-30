from collections.abc import Mapping, Sequence, Set
from typing import Final, Literal, cast

from paive._context import state_of
from paive._download_sources import CheckedDownload
from paive._hooks import COPY, COPY_FROM, COPY_TEXT, DOWNLOAD_FRAME, SPIN
from paive._routing import Address, address_for, download_address
from paive.components import _icons
from paive.components._base import (
    NARROW,
    PANEL_BACKGROUND,
    SPINNER,
    STATE_MOTION,
    SYNC_DROP,
    SYNC_REPLACE,
    TEXT_STYLES,
    Action,
    ActionAttributes,
    ButtonSize,
    Requested,
    Target,
    Variant,
    accessible_name,
    adopts_id,
    attributes_of,
    element_id,
    focus_ring,
    own_id,
    picked,
    plain_name,
    requested,
    styled,
)
from paive.components._icons import IconName
from paive.markup import Child, HxAttributes, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts


def pending_rules(within: str = "", /) -> Mapping[str, Mapping[str, str]]:
    """The rules of a button whose request is in flight, for the styles which carry them (internal).

    htmx puts its class on the element which sends the request, matched as an attribute because the
    grammar of selectors has no classes. The button is not disabled, which would take the focus from
    it, so this is how it shows: a ring turns where the icon was, the label stays, and a button
    without an icon gets the ring before its label. ``within`` is the selector of the button below
    the element in flight, none for the button which sends it; the ring turns by ``--button-spin``,
    which the button declares.
    """
    flight: str = f'[class~="htmx-request"]{within}'
    return {
        # the ring stands before the label, also of a button of a label alone (``_BUTTON``)
        flight: {"cursor": "progress", "--button-flow": "row", "--button-across": "center"},
        f"{flight} > svg": {"display": "none"},
        f"{flight}::before": {
            "content": '""',
            "box-sizing": "border-box",
            "flex": "none",
            # 14px in the place of an icon, for a button with one to keep its width
            "width": "0.875rem",
            "height": "0.875rem",
            "margin": "0.0625rem",
            "border": "2px solid currentcolor",
            "border-right-color": "transparent",
            "border-radius": "50%",
            "animation": "var(--button-spin)",
        },
    }


# a disabled button is flat: the fill of a disabled one and the text colour of one, no dimming. It
# is a ``disabled`` button or one which says it by ``aria-disabled`` (a button which keeps the
# focus, as the bulk actions without a selection). The rules of the pointer name ``_ENABLED``, so a
# disabled button does not answer to them
_ENABLED: Final = ':not([disabled]):not([aria-disabled="true"])'
_DISABLED_FILL: Final[Mapping[str, str]] = {
    "color": "var(--pv-text-disabled)",
    "background": "var(--pv-fill-disabled)",
}


def _when_disabled(look: Mapping[str, str], /) -> Mapping[str, Mapping[str, str]]:
    return {"[disabled]": look, '[aria-disabled="true"]': look}


# styles are plain values - the application declares them as `Styles` state, see `STYLES`
# the edge is transparent, never a colour: a translucent fill under a coloured edge shows twice
# there, and the transparent edge is what forced colours draw. It takes 1px of the side padding, so
# the width is the label and the padding of the board
_BUTTON: Final = htmx.style(
    {
        **TEXT_STYLES["label-medium"],
        "font-weight": 500,
        # the spinner of a request in flight
        "--button-spin": f"{SPIN} {SPINNER}",
        # what it may shrink to in an ``hstack``: the automatic minimum, its content
        "--pvi-item-min": "auto",
        # a label alone, on a phone, lies across a column: as an item of a row it would be as wide
        # as its longest word also where the button is narrower
        "--button-flow": "column",
        "--button-across": "stretch",
    },
    display="inline-flex",
    align_items="center",
    justify_content="center",
    box_sizing="border-box",
    height="2rem",
    gap="0.5rem",
    padding="0 calc(0.75rem - 1px)",
    font_family="inherit",
    color="var(--pv-accent-text)",
    text_decoration="none",
    white_space="nowrap",
    cursor="pointer",
    background="var(--pv-accent)",
    border="1px solid transparent",
    border_radius="var(--pv-radius)",
    transition=STATE_MOTION,
    when={
        ":hover": {"text-decoration": "none"},
        ":focus-visible": focus_ring(2),
        **_when_disabled({"cursor": "not-allowed"}),
        **pending_rules(),
        # beside an icon the label is an item of a row
        ":has(> *)": {"--button-flow": "row", "--button-across": "center"},
    },
    # on a phone a label longer than its container wraps, within a word too, and the button grows:
    # it would widen the page. In a row of others it keeps the width of its label, up to that of the
    # container
    media={
        NARROW: {
            "flex-direction": "var(--button-flow, row)",
            "align-items": "var(--button-across, center)",
            "flex-shrink": "var(--pvi-button-shrink, 0)",
            "max-width": "100%",
            "height": "auto",
            "min-height": "2rem",
            "padding-block": "0.25rem",
            "text-align": "center",
            # not in a table, whose columns would take the width from the buttons first
            "white-space": "var(--pvi-button-wrap, normal)",
            "overflow-wrap": "var(--pvi-button-break, anywhere)",
        }
    },
)
# a state "a step or two darker" than the fill it starts from is that fill mixed with black, so the
# dark scheme follows by itself
_BUTTON_VARIANTS: Final[Mapping[Variant, Style]] = {
    # the fill under the pointer is its own token, the pressed one a darker mix of it
    "primary": htmx.style(
        when={
            f"{_ENABLED}:hover": {"background": "var(--pv-accent-hover)"},
            f"{_ENABLED}:active": {
                "background": "color-mix(in srgb, var(--pv-accent-hover), black 23%)"
            },
            **_when_disabled(_DISABLED_FILL),
        }
    ),
    # the translucent fill is the shape
    "secondary": htmx.style(
        color="var(--pv-text)",
        background="var(--pv-fill)",
        when={
            f"{_ENABLED}:hover": {"background": "var(--pv-fill-hover)"},
            f"{_ENABLED}:active": {"background": "var(--pv-fill-pressed)"},
            **_when_disabled(_DISABLED_FILL),
        },
    ),
    # no fill at rest, one under the pointer and pressed
    "ghost": htmx.style(
        color="var(--pv-text)",
        background="transparent",
        when={
            f"{_ENABLED}:hover": {"background": "var(--pv-fill-ghost-hover)"},
            f"{_ENABLED}:active": {"background": "var(--pv-fill-ghost-pressed)"},
            **_when_disabled({"color": "var(--pv-text-disabled)"}),
        },
    ),
    # --pv-bad is a text colour, too light a fill for white in the dark scheme: the fill is its
    # own token, with the white of the button on it, darker under the pointer and pressed
    "danger": htmx.style(
        background="var(--pv-bad-fill)",
        when={
            f"{_ENABLED}:hover": {
                "background": "color-mix(in srgb, var(--pv-bad-fill), black 17%)"
            },
            f"{_ENABLED}:active": {
                "background": "color-mix(in srgb, var(--pv-bad-fill), black 31%)"
            },
            ":focus-visible": focus_ring(2, color="var(--pv-focus-danger)"),
            **_when_disabled(_DISABLED_FILL),
        },
    ),
    # a quiet destructive button: the tint of an error, a fill and a text of its own tokens at rest,
    # under the pointer and pressed
    "subtle-danger": htmx.style(
        color="var(--pv-bad-soft-text)",
        background="var(--pv-bad-soft)",
        when={
            f"{_ENABLED}:hover": {"background": "var(--pv-bad-soft-hover)"},
            f"{_ENABLED}:active": {
                "color": "var(--pv-bad-soft-text-pressed)",
                "background": "var(--pv-bad-soft-pressed)",
            },
            ":focus-visible": focus_ring(2, color="var(--pv-focus-danger)"),
            **_when_disabled(_DISABLED_FILL),
        },
    ),
}
# the variants which mark an action as destructive
DESTRUCTIVE_VARIANTS: Final[Set[Variant]] = frozenset({"danger", "subtle-danger"})
_BUTTON_SIZES: Final[Mapping[ButtonSize, Style | None]] = {
    "medium": None,
    # the minimum height keeps the target at 24px whatever the root size is
    "small": htmx.style(
        {**TEXT_STYLES["paragraph-small"], "font-weight": 500},
        height="1.5rem",
        min_height="24px",
        gap="0.25rem",
        padding="0 calc(0.5rem - 1px)",
        media={
            NARROW: {
                "height": "auto",
                "min-height": "max(1.5rem, 24px)",
                "padding-block": "0.125rem",
            }
        },
    ),
}
_BUTTON_BLOCK: Final = htmx.style(display="flex", width="100%")
# a button of an icon alone: a square as high as the button is
_ICON_BUTTON: Final = htmx.style(padding="0", width="2rem", flex="none")
_ICON_BUTTON_SIZES: Final[Mapping[ButtonSize, Style | None]] = {
    "medium": None,
    # the minimum width keeps the target at 24px whatever the root size is
    "small": htmx.style(width="1.5rem", min_width="24px"),
}
# the row of a copy button and its status (the muted text which says it copied)
_COPY_ROW: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="inline-flex",
    justify_self="start",
    align_items="center",
    gap="0.5rem",
    color="var(--pv-muted)",
    when={
        # the status says "Copied" with a check, drawn as the chevrons are, once it has a text
        " > [role=status]": {"display": "inline-flex", "align-items": "center", "gap": "0.25rem"},
        " > [role=status]:not(:empty)::before": {
            "content": '""',
            "flex": "none",
            "width": "0.3rem",
            "height": "0.6rem",
            "border-inline-end": "2px solid currentcolor",
            "border-bottom": "2px solid currentcolor",
            "transform": "rotate(45deg) translate(-0.1rem, -0.1rem)",
        },
    },
)

# the value of a copied value: monospace on the subtle surface, as high as the button beside it
_COPY_VALUE_TEXT: Final = htmx.style(
    TEXT_STYLES["code-medium"],
    display="inline-flex",
    align_items="center",
    min_height="2rem",
    padding_inline="0.75rem",
    border_radius="var(--pv-radius-sm)",
    background=PANEL_BACKGROUND,
    color="var(--pv-text)",
    overflow_wrap="anywhere",
)
_COPY_VALUE: Final = htmx.style(display="inline-flex", align_items="center", gap="0.25rem")

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _BUTTON,
    _BUTTON_VARIANTS.values(),
    (style for style in _BUTTON_SIZES.values() if style is not None),
    _BUTTON_BLOCK,
    _ICON_BUTTON,
    (style for style in _ICON_BUTTON_SIZES.values() if style is not None),
    _COPY_ROW,
    _COPY_VALUE_TEXT,
    _COPY_VALUE,
)


def button_styles(variant: Variant, size: ButtonSize, block: bool) -> Sequence[Style]:
    """The styles of a button, for elements which are not made by ``button``.

    ``block`` is the full width modifier of ``button(block=...)``, a layout of the same button.
    """
    return [
        *styled(_BUTTON, _BUTTON_VARIANTS, variant, "button variant"),
        *picked(_BUTTON_SIZES, size, "button size"),
        *([_BUTTON_BLOCK] if block else []),
    ]


def icon_button_styles(variant: Variant, size: ButtonSize) -> Sequence[Style]:
    """The styles of ``icon_button``, for elements which are not made by it (internal)."""
    return [
        *button_styles(variant, size, False),
        _ICON_BUTTON,
        *picked(_ICON_BUTTON_SIZES, size, "button size"),
    ]


def download_link(
    *content: Child,
    endpoint: Address,
    id: str | None = None,  # noqa: A002
    name: str | None = None,
    data: Mapping[str, str] | None = None,
    css: Sequence[Style],
) -> Node:
    """A link which saves the file at ``endpoint``, for ``download_button`` and a file of a chat
    message (internal). ``name`` is its accessible name and tooltip, for one which shows no text."""
    checked: CheckedDownload = download_address(endpoint)
    return htmx.a(
        *content,
        href=checked.address,
        download=True,
        id=id,
        aria_label=name,
        title=name,
        # a file of another origin is saved by the script through a frame, which it does for this
        # mark only: the server checked the address, the script does not decide it again
        data={**(data or {}), DOWNLOAD_FRAME: ""} if checked.foreign else data,
        css=css,
    )


def action_attributes(
    action: Action | Literal["submit", "reset"] | None,
    /,
    *,
    sent: Requested | None = None,
    data: Mapping[str, str] | None = None,
) -> ActionAttributes:
    """The ``hx_*`` attributes of a control which does what ``action`` says, ``hx-sync`` included.

    The one place which decides what a request does to the control which sends it, for ``button``
    and every other control built the same way. The request of an ``action`` which was found already
    (``requested``) is given as ``sent``, so it is not resolved again. The ``data`` of the control
    comes back merged with the one of the action (its ``busy``), as a control writes only one.
    """
    attributes: ActionAttributes = {}
    if isinstance(action, Action):
        attributes = attributes_of(action, requested(action) if sent is None else sent)
        attributes["hx_sync"] = SYNC_DROP

    return _with_data(attributes, data)


def split_data(attributes: ActionAttributes, /) -> tuple[HxAttributes, Mapping[str, str] | None]:
    """The ``hx_*`` attributes and the ``data`` of ``attributes`` apart, for a control which writes
    its ``data`` before them (internal)."""
    rest: HxAttributes = cast(HxAttributes, {k: v for k, v in attributes.items() if k != "data"})
    return rest, attributes.get("data")


def _with_data(attributes: ActionAttributes, data: Mapping[str, str] | None, /) -> ActionAttributes:
    merged: Mapping[str, str] = {**(data or {}), **attributes.get("data", {})}
    if merged:
        attributes["data"] = merged

    return attributes


def live_attributes(
    action: Action, /, *, data: Mapping[str, str] | None = None
) -> ActionAttributes:
    """The ``hx_*`` attributes of a control which asks the server as its value changes.

    The counterpart of ``action_attributes`` for a live request: a newer request replaces the one
    running, whose answer would be stale, so ``hx-sync`` is ``replace`` where a button drops. The
    ``data`` of the control is merged as in ``action_attributes``.
    """
    sent: ActionAttributes = action.attributes()
    sent["hx_sync"] = SYNC_REPLACE
    return _with_data(sent, data)


@adopts_id
def button(
    label: Child,
    action: Action | Literal["submit", "reset"] | None = None,
    *,
    variant: Variant = "primary",
    size: ButtonSize = "medium",
    block: bool = False,
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
    disabled: bool = False,
    icon: IconName | None = None,
) -> Node:
    """A button which asks the server for a fragment, submits its form, or does nothing itself.

    Parameters
    ----------
    label : Child
        What the button says.
    action : Action | Literal["submit", "reset"] | None
        A ``Action`` to send on click, ``"submit"`` for the form the button is in, ``"reset"`` for
        the button which puts the fields of its form back to what they were loaded with, or ``None``
        for a plain button, which scripts react to through ``data``.
    variant : Variant
        Look of the button: ``primary``, ``secondary``, ``ghost``, ``danger`` or ``subtle-danger``
        (the quiet destructive one, for a delete next to a save).
    size : ButtonSize
        ``medium`` or ``small``.
    block : bool
        Fill the width of the container.
    id : str | Target | None
        Identifier of the button - htmx returns the focus to the element with the same id after a
        swap which replaced it.
    data : Mapping[str, str] | None
        ``data-*`` attributes.
    disabled : bool
        The button cannot be used - it is shown with the cursor ``not-allowed``. Not what a request
        does meanwhile: that never disables it, it shows a turning ring in place of its icon (before
        its label when it has none).
    icon : IconName | None
        An icon before the label, decoration - the label says what the button does.

    A request is dropped while the previous one of the button runs; the button is not disabled.
    """
    sent, written = split_data(action_attributes(action, data=data))
    return htmx.button(
        None if icon is None else _icons.icon(icon, size="small"),
        plain_name(label, what="A button label"),
        id=own_id(id, what="Button id"),
        type=action if isinstance(action, str) else "button",
        css=button_styles(variant, size, block),
        data=written,
        disabled=disabled,
        **sent,
    )


@adopts_id
def icon_button(
    icon: IconName,
    label: str,
    action: Action | Literal["submit"] | None = None,
    *,
    variant: Variant = "ghost",
    size: ButtonSize = "medium",
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
    disabled: bool = False,
) -> Node:
    """A square button which shows an icon alone, named by ``label`` for assistive technology.

    Parameters
    ----------
    icon : IconName
        What the button shows.
    label : str
        What the button does - its accessible name and its tooltip (``title``), required because
        the icon is no name.
    action : Action | Literal["submit"] | None
        As for ``button``, except that it does not take ``"reset"``.
    variant : Variant
        Look of the button, ``ghost`` when not given.
    size : ButtonSize
        ``medium`` (2rem) or ``small`` (1.5rem) - the 24px of a target at least.
    id : str | Target | None
        Identifier of the button.
    data : Mapping[str, str] | None
        ``data-*`` attributes.
    disabled : bool
        As for ``button``.

    A request is sent and dropped as ``button`` does.
    """
    label = accessible_name(label, what="An icon button")

    sent, written = split_data(action_attributes(action, data=data))
    return htmx.button(
        _icons.icon(icon, size="small"),
        id=own_id(id, what="Button id"),
        type="submit" if action == "submit" else "button",
        aria_label=label,
        title=label,
        css=icon_button_styles(variant, size),
        data=written,
        disabled=disabled,
        **sent,
    )


@adopts_id
def link_button(
    label: Child,
    *,
    href: Address,
    variant: Variant = "secondary",
    size: ButtonSize = "medium",
    block: bool = False,
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
    icon: IconName | None = None,
) -> Node:
    """A link which looks like a button, for leaving the page - an htmx request is a ``button``.

    The ``href`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware.

    ``icon``, ``id`` and ``data`` are as for ``button``. A link has no ``disabled``.
    """
    return htmx.a(
        None if icon is None else _icons.icon(icon, size="small"),
        plain_name(label, what="A button label"),
        href=address_for(href, "get"),
        id=own_id(id, what="Button id"),
        data=data,
        css=button_styles(variant, size, block),
    )


def copy_row(button: Node, /, *, id: str | None = None) -> Node:  # noqa: A002
    """A copy button and the status which follows it, in one row (internal).

    The one owner of the shape the client script depends on: the status is a sibling of the button,
    inside its parent, and is there from the start and empty - a live region is announced when its
    text changes, not when it appears.
    """
    return htmx.span(button, htmx.span(role="status"), id=id, css=_COPY_ROW)


@adopts_id
def copy_button(
    *,
    value: str | Target,
    label: str | None = None,
    copied_label: str | None = None,
    variant: Variant = "secondary",
    size: ButtonSize = "medium",
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A button which copies a text to the clipboard and says so.

    The text is ``value``: a ``str`` is copied as it is, a ``Target`` names the element - by its
    id, not by a CSS selector - whose text content is copied when the button is pressed, so what
    the page shows at that moment is what is copied. The client script (``COPY``) does it and
    announces ``copied_label`` politely in a status region beside the button, shown as muted
    text. A ``Target`` which names no element in the page, an element without text and an empty
    field copy nothing: nothing is written to the clipboard and nothing is announced. A form
    control (a field, a text area, a select) is copied by its current value, any other element by
    its text content. Without the script the button does nothing.

    Where the clipboard is not available (an insecure page, a refusal) a text is copied again
    through a temporary text field next to the button and the browser's own copy command, and an
    element is selected for the user to copy; where that fails as well, nothing is announced.

    Parameters
    ----------
    value : str | Target
        What is copied: the text itself, or the element whose text content it is. A text is not
        empty; the id of an element is checked as any ``id``.
    label : str | None
        What the button says; ``Texts.copy_button_label`` when not given.
    copied_label : str | None
        What is announced once the text was copied; ``Texts.copy_button_copied_label`` when not
        given.
    variant : Variant
        Look of the button, ``secondary`` when not given.
    size : ButtonSize
        ``medium`` or ``small``.
    id : str | Target | None
        Identifier of the component, which is a ``span`` holding the button and its status.

    Raises
    ------
    MarkupError
        When ``value`` is an empty text, an id which is not allowed, or ``label`` or
        ``copied_label`` is blank.
    """
    source: Mapping[str, str]
    if isinstance(value, Target):
        source = {COPY_FROM: element_id(value, what="The id of the copied element")}
    elif value == "":
        raise MarkupError("A copy button needs a text to copy, not an empty one")
    else:
        source = {COPY_TEXT: value}

    texts: Texts = state_of(Texts)
    label = accessible_name(
        texts.copy_button_label if label is None else label, what="A copy button label"
    )
    copied_label = accessible_name(
        texts.copy_button_copied_label if copied_label is None else copied_label,
        what="The text announced after a copy",
    )
    return copy_row(
        htmx.button(
            _icons.icon("copy", size="small"),
            label,
            type="button",
            data={COPY: copied_label, **source},
            css=button_styles(variant, size, False),
        ),
        id=own_id(id, what="Copy button id"),
    )


@adopts_id
def copy_value(
    value: str,
    *,
    label: str | None = None,
    copied_label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A value - an ID, a key - in monospace, with an icon button beside it which copies it.

    The button is the one of ``copy_button`` (the client script, ``COPY``): the text is written to
    the clipboard and ``copied_label`` is announced politely in a muted status beside the button.
    Without the script the button does nothing.

    Parameters
    ----------
    value : str
        The text shown and copied; not empty.
    label : str | None
        The accessible name and the tooltip of the button - what is copied;
        ``Texts.copy_value_label`` (with the ``{value}``) when not given.
    copied_label : str | None
        What is announced once the value was copied; ``Texts.copy_button_copied_label`` when not
        given.
    id : str | Target | None
        Identifier of the component, which is a ``span`` holding the value and the button.

    Raises
    ------
    MarkupError
        When ``value`` is empty, an id which is not allowed, or ``label`` or ``copied_label`` is
        blank.
    """
    if value == "":
        raise MarkupError("A copied value needs a text to copy, not an empty one")

    texts: Texts = state_of(Texts)
    label = accessible_name(
        texts.copy_value_label.format(value=value) if label is None else label,
        what="A copy value label",
    )
    copied_label = accessible_name(
        texts.copy_button_copied_label if copied_label is None else copied_label,
        what="The text announced after a copy",
    )
    return htmx.span(
        htmx.span(value, css=_COPY_VALUE_TEXT),
        copy_row(
            icon_button(
                "copy",
                label,
                data={COPY: copied_label, COPY_TEXT: value},
            )
        ),
        id=own_id(id, what="Copy value id"),
        css=_COPY_VALUE,
    )


@adopts_id
def download_button(
    label: Child,
    *,
    endpoint: Address,
    variant: Variant = "secondary",
    size: ButtonSize = "medium",
    block: bool = False,
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
    icon: IconName | None = "download",
    disabled: bool = False,
) -> Node:
    """A link which looks like a button and saves a file, without leaving the page.

    The ``endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware - of a route which answers ``GET`` with ``download_response``. The
    server names the file, so the link carries no name of its own. The page stays as it is, and its
    event streams stay open.

    A browser follows a link and takes the status as the whole answer: a refusal behind it is not
    shown to the user, and some browsers save the error page as the file. Write a download link
    only for what the page has just listed. A download which has to be validated or authorized first
    is the ``Download`` answer of ``update`` to an ``Action``, which answers a toast instead.

    ``icon`` (the download icon by default), ``id`` and ``data`` are as for
    ``link_button``. ``disabled`` is for while there is nothing to save yet: a link cannot be
    disabled, so a disabled ``button`` is written, without the address, which is checked all the
    same.
    """
    if disabled:
        download_address(endpoint)
        return button(
            label,
            None,
            variant=variant,
            size=size,
            block=block,
            disabled=True,
            id=id,
            data=data,
            icon=icon,
        )

    return download_link(
        None if icon is None else _icons.icon(icon, size="small"),
        plain_name(label, what="A button label"),
        endpoint=endpoint,
        id=own_id(id, what="Button id"),
        data=data,
        css=button_styles(variant, size, block),
    )
