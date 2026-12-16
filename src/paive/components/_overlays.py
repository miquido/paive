from collections.abc import Mapping, Sequence
from typing import Final, Literal, get_args

from paive._context import state_of
from paive._hooks import DIALOG_LOAD, POPOVER, TOOLTIP
from paive._routing import Address
from paive.components import _icons
from paive.components._base import (
    ANCHOR_AREAS,
    ANCHORED_PANEL,
    HEADINGS,
    TEXT_STYLES,
    Action,
    ActionAttributes,
    Anchor,
    ButtonSize,
    Heading,
    Target,
    Variant,
    accessible_name,
    adopts_id,
    element_id,
    optional_name,
    own_id,
    picked,
    plain_name,
)
from paive.components._buttons import (
    DESTRUCTIVE_VARIANTS,
    action_attributes,
    button_styles,
    icon_button_styles,
    split_data,
)
from paive.components._icons import IconName
from paive.markup import (
    Child,
    MarkupError,
    Node,
    Style,
    Styles,
    htmx,
)
from paive.texts import Texts

type SheetSide = Literal["end", "start", "bottom"]
type TooltipPlacement = Literal["top", "bottom"]

# the fade of everything shown over the page: opacity only - the panels are placed by the browser or
# the client script, never moved by a transform. What is shown is at opacity 1 and fades in from
# ``@starting-style``; what is closed is at 0 and the ``display`` and ``overlay`` of the closing
# element wait for the fade (``allow-discrete``), so where the browser supports it (Chromium) it
# fades out, and where it does not it closes at once. The tokens hold the durations at 0s under
# reduced motion
_DISCRETE: Final = (
    "display var(--pv-duration) allow-discrete, overlay var(--pv-duration) allow-discrete"
)
_FADE_IN: Final = f"opacity var(--pv-duration) var(--pv-ease-enter), {_DISCRETE}"
_FADE_OUT: Final = f"opacity var(--pv-duration) var(--pv-ease-exit), {_DISCRETE}"
_SHOWN: Final[Mapping[str, str | int]] = {"opacity": 1, "transition": _FADE_IN}
_HIDDEN: Final[Mapping[str, str | int]] = {"opacity": 0}
_OPEN_POPOVER: Final[Mapping[str, Mapping[str, str | int]]] = {":popover-open": _SHOWN}
_FROM_HIDDEN_POPOVER: Final[Mapping[str, Mapping[str, str | int]]] = {":popover-open": _HIDDEN}
# the panel of a popover, a menu and the list of a combobox, which are popovers
PANEL_FADE: Final = htmx.style(
    opacity=0, transition=_FADE_OUT, when=_OPEN_POPOVER, starting=_FROM_HIDDEN_POPOVER
)

# what a dialog and a sheet look like, apart from where they sit: an edge of 1px, which the
# surface needs where the scrim is dark, and a shadow. The browser draws a border on a dialog and a
# popover, which is replaced
_SURFACE: Final[Mapping[str, str | int]] = {
    "color": "var(--pv-text)",
    "background": "var(--pv-surface)",
    "border": "1px solid var(--pv-border)",
    "box-shadow": "var(--pv-shadow)",
    "opacity": 0,
    "transition": _FADE_OUT,
}
_FORCED_EDGE: Final[Mapping[str, Mapping[str, str]]] = {
    "(forced-colors: active)": {"border": "1px solid CanvasText"}
}
_BACKDROP: Final[Mapping[str, Mapping[str, str | int]]] = {
    "::backdrop": {"background": "var(--pv-backdrop)", "opacity": 0, "transition": _FADE_OUT},
    "[open]::backdrop": _SHOWN,
}
_FROM_HIDDEN_MODAL: Final[Mapping[str, Mapping[str, str | int]]] = {
    "[open]": _HIDDEN,
    "[open]::backdrop": _HIDDEN,
}
# a modal dialog scrolls (``overflow: auto`` of the user agent), which clips its corners: what is in
# it is told its end padding, which a sticky ``form_actions`` is pinned past, and the form which
# ends its body the padding the row reaches across (``_forms._ACTIONS_STICKY``), as in a
# ``scroll_area``
_DIALOG_PADDING: Final = "1.5rem"
_DIALOG: Final = htmx.style(
    {**_SURFACE, "--pvi-scroll-inset": _DIALOG_PADDING},
    padding=_DIALOG_PADDING,
    min_width="min(25rem, calc(100vw - 2rem))",
    max_width="min(35rem, calc(100vw - 2rem))",
    max_height="calc(100dvh - 2rem)",
    border_radius="var(--pv-radius-lg)",
    when={**_BACKDROP, "[open]": _SHOWN},
    media=_FORCED_EDGE,
    starting=_FROM_HIDDEN_MODAL,
)
# a sheet is a modal dialog docked to an edge: the browser centres it by auto margins and caps its
# size, so both are taken back. The edges are logical, so they follow the direction of the text.
# Its header is divided from the body, which scrolls: the dialog is a column while it is open
_SHEET: Final[Mapping[str, str | int]] = {
    **_SURFACE,
    "padding": "0",
    "box-sizing": "border-box",
}
_SHEET_OPEN: Final[Mapping[str, Mapping[str, str | int]]] = {
    **_BACKDROP,
    "[open]": {"display": "flex", "flex-direction": "column", **_SHOWN},
}
_SHEETS: Final[Mapping[SheetSide, Style]] = {
    "end": htmx.style(
        _SHEET,
        min_width="min(23.75rem, 100vw)",
        max_width="min(30rem, 100vw)",
        height="100%",
        max_height="none",
        margin_block=0,
        margin_inline="auto 0",
        border_start_start_radius="var(--pv-radius-lg)",
        border_end_start_radius="var(--pv-radius-lg)",
        when=_SHEET_OPEN,
        media=_FORCED_EDGE,
        starting=_FROM_HIDDEN_MODAL,
    ),
    "start": htmx.style(
        _SHEET,
        min_width="min(23.75rem, 100vw)",
        max_width="min(30rem, 100vw)",
        height="100%",
        max_height="none",
        margin_block=0,
        margin_inline="0 auto",
        border_start_end_radius="var(--pv-radius-lg)",
        border_end_end_radius="var(--pv-radius-lg)",
        when=_SHEET_OPEN,
        media=_FORCED_EDGE,
        starting=_FROM_HIDDEN_MODAL,
    ),
    "bottom": htmx.style(
        _SHEET,
        width="100%",
        max_width="none",
        max_height="85dvh",
        margin_inline=0,
        margin_block="auto 0",
        border_start_start_radius="var(--pv-radius-lg)",
        border_start_end_radius="var(--pv-radius-lg)",
        when=_SHEET_OPEN,
        media=_FORCED_EDGE,
        starting=_FROM_HIDDEN_MODAL,
    ),
}
_DIALOG_HEAD: Final = htmx.style(
    display="flex",
    align_items="flex-start",
    justify_content="space-between",
    gap="var(--pv-gap)",
    margin="0 0 1rem",
    when={" > :is(h2, h3, h4, h5, h6)": {**TEXT_STYLES["heading-medium"], "margin": 0}},
)
_SHEET_HEAD: Final = htmx.style(
    display="flex",
    align_items="center",
    justify_content="space-between",
    gap="var(--pv-gap)",
    flex="none",
    padding="1rem 1.25rem",
    border_bottom="1px solid var(--pv-border)",
    when={" > :is(h2, h3, h4, h5, h6)": {**TEXT_STYLES["heading-small"], "margin": 0}},
)
_DIALOG_BODY: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    color="var(--pv-muted)",
    when={
        " > form:last-child": {
            "--pvi-bleed-inline": _DIALOG_PADDING,
            "--pvi-bleed-end": _DIALOG_PADDING,
        }
    },
)
# the body of a sheet is what scrolls, as a ``scroll_area`` does
_SHEET_PADDING: Final = "1.25rem"
_SHEET_BODY: Final = htmx.style(
    {**TEXT_STYLES["paragraph-medium"], "--pvi-scroll-inset": _SHEET_PADDING},
    color="var(--pv-muted)",
    flex="1",
    min_height=0,
    overflow_y="auto",
    padding=_SHEET_PADDING,
    when={
        " > form:last-child": {
            "--pvi-bleed-inline": _SHEET_PADDING,
            "--pvi-bleed-end": _SHEET_PADDING,
        }
    },
)
_CONFIRM_MESSAGE: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"], color="var(--pv-muted)", margin="0 0 1rem"
)
_CONFIRM_ACTIONS: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    justify_content="flex-end",
    gap="0.5rem",
    padding_top="0.5rem",
)

_POPOVER: Final = htmx.style(display="inline-block")
# the panel is the shared anchored panel of ``_base``, as the list of a menu is
_POPOVER_PANEL: Final = htmx.style(min_width="12rem", padding="0.75rem")
_POPOVER_TITLE: Final = htmx.style(margin="0 0 0.5rem", font_weight=600)
# the tip is a manual popover, so it is in the top layer: shown, placed and hidden by the client
# script (nothing here shows it - without the script it stays closed), which keeps it open while the
# pointer is over the wrapper or the tip (WCAG 1.4.13). The UA style of a popover is ``inset: 0``
# with ``margin: auto``, which the script gives up when it places the tip
_TOOLTIP: Final = htmx.style(display="inline-block")
# the tip is inverted: the colour of the text as its ground, the surface as its text. A popover has
# an edge by default, taken back - the forced colors mode draws one again so the box shows. The tip
# of a collapsed side column (``pages``) is this one too
TOOLTIP_TIP: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    margin=0,
    overflow="visible",
    width="max-content",
    max_width="min(15rem, calc(100vw - 1rem))",
    padding="0.25rem 0.5rem",
    color="var(--pv-surface)",
    background="var(--pv-text)",
    border="none",
    border_radius="var(--pv-radius-sm)",
    box_shadow="var(--pv-shadow)",
    opacity=0,
    transition=_FADE_OUT,
    when=_OPEN_POPOVER,
    media=_FORCED_EDGE,
    starting=_FROM_HIDDEN_POPOVER,
)
_TOOLTIP_PLACEMENTS: Final[Sequence[str]] = get_args(TooltipPlacement.__value__)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _DIALOG,
    _SHEETS.values(),
    _DIALOG_HEAD,
    _SHEET_HEAD,
    _DIALOG_BODY,
    _SHEET_BODY,
    _CONFIRM_MESSAGE,
    _CONFIRM_ACTIONS,
    _POPOVER,
    ANCHORED_PANEL,
    PANEL_FADE,
    ANCHOR_AREAS.values(),
    _POPOVER_PANEL,
    _POPOVER_TITLE,
    _TOOLTIP,
    TOOLTIP_TIP,
)


def _title_id(element: str) -> str:
    return f"{element}-title"


def dialog_body(id: str | Target, /) -> Target:  # noqa: A002
    """The element of the dialog ``id`` which holds its content - what a request loads into.

    Parameters
    ----------
    id : str | Target
        The identifier of the dialog, as given to ``dialog``, ``sheet`` or ``confirm_dialog``.

    Returns
    -------
    Target
        The ``Target`` of the body, to use as the ``target`` of the request which loads into it.
    """
    return Target(id=f"{element_id(id, what='Dialog id')}-body")


def _close_button(element: str, label: str, /) -> Node:
    return htmx.button(
        _icons.icon("x"),
        type="button",
        command="close",
        commandfor=element,
        aria_label=label,
        title=label,
        css=icon_button_styles("ghost", "small"),
    )


def _modal(
    element: str,
    *content: Child,
    title: str,
    close_label: str,
    heading_level: Heading,
    css: Sequence[Style],
    head: Style,
    body: Style,
) -> Node:
    # the one dialog: its header with the title and the close button, the body a request loads into
    title_id: str = _title_id(element)
    close_label = accessible_name(close_label, what="The close button of a dialog")
    return htmx.dialog(
        htmx.header(
            HEADINGS[heading_level](accessible_name(title, what="A dialog title"), id=title_id),
            _close_button(element, close_label),
            css=head,
        ),
        htmx.div(*content, id=dialog_body(element).id, css=body),
        id=element,
        aria_labelledby=title_id,
        css=css,
    )


def dialog(
    *content: Child,
    id: str | Target,  # noqa: A002
    title: str,
    close_label: str | None = None,
    heading_level: Heading = 2,
) -> Node:
    """A modal dialog, opened by ``open_dialog`` and closed by its button or Escape.

    The browser does the rest - focus, the backdrop, inertness of the page. ``content`` is shown in
    ``dialog_body(id)``, which a request can load into. The dialog and its backdrop fade in and out
    (``--pv-duration``, none under reduced motion); a browser which cannot animate the closing of a
    dialog (Safari) closes it at once.

    Parameters
    ----------
    *content : Child
        What the dialog shows.
    id : str | Target
        The identifier of the dialog - what ``open_dialog(target=...)`` points at.
    title : str
        The heading of the dialog, which it is labelled by.
    close_label : str | None
        The name of the button which closes the dialog - an icon, so the name is for assistive
        technology and its tooltip.
    heading_level : Heading
        The level of the heading of the ``title``, from 2 to 6.
    """
    texts: Texts = state_of(Texts)
    close_label = texts.dialog_close_label if close_label is None else close_label
    return _modal(
        element_id(id, what="Dialog id"),
        *content,
        title=title,
        close_label=close_label,
        heading_level=heading_level,
        css=[_DIALOG],
        head=_DIALOG_HEAD,
        body=_DIALOG_BODY,
    )


def sheet(
    *content: Child,
    id: str | Target,  # noqa: A002
    title: str,
    side: SheetSide = "end",
    close_label: str | None = None,
    heading_level: Heading = 2,
) -> Node:
    """A modal dialog docked to an edge of the page: a side panel or a sheet from the bottom.

    Everything else is as for ``dialog``, which it is built from - opened by ``open_dialog``,
    closed by its button or Escape, ``content`` in ``dialog_body(id)``. ``side`` is the edge:
    ``end`` and ``start`` are a panel of the full height, from 23.75rem to 30rem wide - it fills a
    narrow screen - ``bottom`` a sheet of the full width, at most 85% of the height of the window.
    The edges follow the direction of the text. The sheet and its backdrop fade in and out
    (``--pv-duration``, none under reduced motion); a browser which cannot animate the closing of a
    dialog (Safari) closes it at once.
    """
    texts: Texts = state_of(Texts)
    close_label = texts.sheet_close_label if close_label is None else close_label
    return _modal(
        element_id(id, what="Sheet id"),
        *content,
        title=title,
        close_label=close_label,
        heading_level=heading_level,
        css=picked(_SHEETS, side, "sheet side"),
        head=_SHEET_HEAD,
        body=_SHEET_BODY,
    )


def confirm_dialog(
    *,
    id: str | Target,  # noqa: A002
    title: str,
    message: Child,
    action: Action,
    confirm_label: str | None = None,
    cancel_label: str | None = None,
    confirm_icon: IconName | None = None,
    variant: Variant = "danger",
    heading_level: Heading = 2,
) -> Node:
    """A modal dialog which asks to confirm an action - an alert dialog, opened by ``open_dialog``.

    The ``message`` describes the dialog for assistive technology, which reads it when the dialog
    opens. The button ``confirm_label`` sends ``action`` and closes the dialog, ``cancel_label``
    only closes it, as does the close button at the top corner, named as the one of a ``dialog``
    is. The dialog fades as a ``dialog`` does. The focus starts on cancel when the ``variant`` is
    ``danger`` or ``subtle-danger`` - the safer choice, as the pattern asks - and on confirm
    otherwise. The click closes the dialog before the answer comes, so the answer is not for the
    dialog: answer ``action`` with ``update(...)``, which places each view where it belongs and
    leaves the button alone (the action has no ``target``, and the button asks for no swap), or
    send it to a ``target`` of the page.
    ``action`` takes no ``confirm``
    (it would ask twice) and disables nothing, as a disabled button does not close the dialog -
    either is a ``MarkupError``.

    To remove the element the action deletes, answer with ``update(Remove(target=...), toast)``.
    At a lower level, send it with ``target`` the element and ``swap="delete"`` and answer with a
    ``toast`` alone: the swap removes the target whatever the response holds.

    Parameters
    ----------
    id : str | Target
        The identifier of the dialog - what ``open_dialog(target=...)`` points at.
    title : str
        The heading of the dialog, which it is labelled by.
    message : Child
        What is asked, which describes the dialog.
    action : Action
        What the confirm button sends.
    confirm_label : str | None
        The text of the confirm button.
    cancel_label : str | None
        The text of the cancel button.
    confirm_icon : IconName | None
        An icon before the text of the confirm button, decoration - the text says what it does.
    variant : Variant
        The look of the confirm button. ``danger`` and ``subtle-danger`` mark the action as
        destructive: the focus starts on cancel, and on confirm for any other variant.
    heading_level : Heading
        The level of the heading of the ``title``, from 2 to 6.
    """
    texts: Texts = state_of(Texts)
    title = accessible_name(title, what="A dialog title")
    confirm_label = accessible_name(
        texts.confirm_dialog_confirm_label if confirm_label is None else confirm_label,
        what="The confirm button of a dialog",
    )
    cancel_label = accessible_name(
        texts.confirm_dialog_cancel_label if cancel_label is None else cancel_label,
        what="The cancel button of a dialog",
    )
    if action.confirm is not None:
        raise MarkupError("The action of a confirm dialog asks for confirmation by the dialog")

    if action.disable is not None:
        raise MarkupError("The action of a confirm dialog disables nothing - the dialog closes")

    if action.target is None and action.swap not in (None, "none"):
        raise MarkupError(
            "The action of a confirm dialog has no target, so it places nothing by itself: "
            "answer it with update(...) and give it no swap, or give it a target"
        )

    element: str = element_id(id, what="Dialog id")
    title_id: str = _title_id(element)
    message_id: str = f"{element}-message"
    sent: ActionAttributes = action_attributes(action)
    destructive: bool = variant in DESTRUCTIVE_VARIANTS
    if action.target is None:
        # the button is in the dialog which the click closes: nothing of the answer goes into it
        sent["hx_swap"] = "none"

    return htmx.dialog(
        htmx.header(
            HEADINGS[heading_level](title, id=title_id),
            _close_button(element, texts.dialog_close_label),
            css=_DIALOG_HEAD,
        ),
        htmx.div(message, id=message_id, css=_CONFIRM_MESSAGE),
        htmx.div(
            htmx.button(
                cancel_label,
                type="button",
                command="close",
                commandfor=element,
                autofocus=destructive,
                css=button_styles("secondary", "medium", False),
            ),
            # the one button asks and closes: the click runs the command of the invoker, which
            # htmx leaves alone for a button outside of a form, and sends the request
            htmx.button(
                None if confirm_icon is None else _icons.icon(confirm_icon, size="small"),
                confirm_label,
                type="button",
                command="close",
                commandfor=element,
                autofocus=not destructive,
                css=button_styles(variant, "medium", False),
                **sent,
            ),
            css=_CONFIRM_ACTIONS,
        ),
        id=element,
        role="alertdialog",
        aria_labelledby=title_id,
        aria_describedby=message_id,
        css=_DIALOG,
    )


def popover(
    label: Child,
    *content: Child,
    id: str | Target,  # noqa: A002
    variant: Variant = "secondary",
    size: ButtonSize = "medium",
    align: Anchor = "start",
    title: str | None = None,
) -> Node:
    """A button which opens a panel of ``content`` next to it - a non-modal dialog.

    The browser opens the panel as a popover, closes it on Escape or a click outside, and puts it
    next to the button, on the other side where it does not fit; the button tells whether it is
    open (``aria-expanded``, which the client script keeps in step as the panel toggles).
    ``content`` can be anything, including controls: unlike a menu, the page stays usable around
    it. The panel is a ``dialog`` by role, named by the ``title`` when given - shown above
    ``content`` - and by the button otherwise. ``align`` is the edge of the button the panel lines
    up with: ``start`` extends it towards the end of the line, ``end`` towards the start. ``id`` is
    the identifier of the panel, the prefix of the ids of its button (``<id>-button``) and title.
    """
    panel_id: str = element_id(id, what="Popover id")
    title = optional_name(title, what="A popover title")
    button_id: str = f"{panel_id}-button"
    title_id: str = f"{panel_id}-title"
    return htmx.div(
        htmx.button(
            plain_name(label, what="A popover button label"),
            type="button",
            id=button_id,
            aria_haspopup="dialog",
            aria_expanded=False,
            popovertarget=panel_id,
            popovertargetaction="toggle",
            css=button_styles(variant, size, False),
        ),
        htmx.div(
            htmx.p(title, id=title_id, css=_POPOVER_TITLE) if title is not None else None,
            content,
            id=panel_id,
            role="dialog",
            aria_labelledby=title_id if title is not None else button_id,
            popover="auto",
            data={POPOVER: align},
            css=[
                ANCHORED_PANEL,
                PANEL_FADE,
                _POPOVER_PANEL,
                *picked(ANCHOR_AREAS, align, "popover alignment"),
            ],
        ),
        css=_POPOVER,
    )


def tooltip(
    label: Child,
    text: str,
    *,
    id: str | Target,  # noqa: A002
    placement: TooltipPlacement = "top",
    action: Action | None = None,
    variant: Variant = "ghost",
    size: ButtonSize = "small",
) -> Node:
    """A button with a short ``text`` shown on hover and on focus, which describes it.

    The button is made here - ``label`` is what it says, which is its name - because the tooltip
    must be connected to it by ``aria-describedby`` and a button made elsewhere cannot be changed.
    ``action`` is what pressing it does, nothing when not given. The tooltip is a manual popover in
    the top layer, so no ancestor clips it. The client script shows it while the pointer is over the
    button or the tooltip, or the focus is on the button - the tooltip can be reached by the
    pointer (WCAG 1.4.13) - places it on the ``placement`` side, on the other where it does not
    fit, and hides it on Escape (the wrapper is marked by ``TOOLTIP``, which holds the
    ``placement``). Without the script it is never shown, and the button still has its text for
    assistive technology by ``aria-describedby``. It is a description - plain text, never
    something to act on. ``id`` is the identifier of the tooltip.
    """
    tip_id: str = element_id(id, what="Tooltip id")
    if placement not in _TOOLTIP_PLACEMENTS:
        raise MarkupError(f"Unknown tooltip placement: {placement!r}")

    sent: ActionAttributes = action_attributes(action)
    return htmx.span(
        htmx.button(
            plain_name(label, what="A tooltip button label"),
            type="button",
            aria_describedby=tip_id,
            css=button_styles(variant, size, False),
            **sent,
        ),
        htmx.span(
            accessible_name(text, what="The text of a tooltip"),
            id=tip_id,
            role="tooltip",
            popover="manual",
            css=TOOLTIP_TIP,
        ),
        data={TOOLTIP: placement},
        css=_TOOLTIP,
    )


@adopts_id
def open_dialog(
    label: Child,
    *,
    target: Target,
    load_endpoint: Address | None = None,
    variant: Variant = "primary",
    size: ButtonSize = "medium",
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
) -> Node:
    """A button which opens the dialog ``target``, loading its content when asked.

    Parameters
    ----------
    label : Child
        What the button says.
    target : Target
        The ``Target`` of the ``dialog``, ``sheet`` or ``confirm_dialog`` to open.
    load_endpoint : Address | None
        The endpoint which fills the dialog: a ``GET`` request whose answer replaces the content of
        ``dialog_body(target)``. The dialog opens at once, not when the answer arrives: from the
        start of the request its body shows again the content the dialog was written with - a
        ``ui.loading()``, say, never an earlier answer - and it is ``aria-busy`` until the answer
        is swapped in, or the request fails. It never disables the button, which would stop the
        dialog from opening, and a second click while it loads is dropped.
    variant : Variant
        Look of the button.
    size : ButtonSize
        ``medium`` or ``small``.
    id : str | Target | None
        Identifier of the button, as for ``button``.
    data : Mapping[str, str] | None
        ``data-*`` attributes. The attribute which marks a loading dialog is the button's own and
        stays, whatever is given.

    The button has no ``disabled``: a disabled invoker does not run its command, so the dialog
    would never open.
    """
    element: str = target.id
    marked: Mapping[str, str] = {
        **(data or {}),
        **({DIALOG_LOAD: ""} if load_endpoint is not None else {}),
    }
    # never disabled while it runs: a disabled invoker does not run its command, so the dialog
    # would never open (found in a browser, the button is disabled before the click acts)
    # a second click while the content loads is dropped, as it is for any button of a request
    sent: ActionAttributes = action_attributes(
        None
        if load_endpoint is None
        else Action(endpoint=load_endpoint, method="get", target=dialog_body(element)),
        data=marked,
    )

    rest, written = split_data(sent)
    return htmx.button(
        plain_name(label, what="A button label"),
        id=own_id(id, what="Button id"),
        type="button",
        command="show-modal",
        commandfor=element,
        data=written,
        css=button_styles(variant, size, False),
        **rest,
    )
