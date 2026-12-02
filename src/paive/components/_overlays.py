from collections.abc import Mapping, Sequence
from typing import Final, Literal

from paive._context import state_of
from paive.components._base import (
    ANCHOR_AREAS,
    ANCHORED_PANEL,
    HEADINGS,
    Action,
    Anchor,
    Heading,
    Size,
    Target,
    Variant,
    element_id,
    picked,
)
from paive.components._buttons import action_attributes, button_styles
from paive.markup import (
    Child,
    HxAttributes,
    MarkupError,
    Node,
    Style,
    Styles,
    htmx,
)
from paive.texts import Texts

# the ``data-`` attribute (without its prefix) which marks the wrapper of a ``tooltip``; its value
# is the side of the wrapper the tip is placed on. The tip is a manual popover which the client
# script shows, places (``client/anchor.js``) and hides - on Escape as well
TOOLTIP: Final = "tooltip"
# the ``data-`` attribute (without its prefix) which marks the panel of a ``popover``; its value is
# where the panel is placed, for the browsers without CSS anchor positioning, as for ``MENU``
POPOVER: Final = "popover"
# the ``data-`` attribute (without its prefix) which marks the button of an ``open_dialog`` that
# loads: the client script puts the first content back in the body of the dialog when the request
# starts
DIALOG_LOAD: Final = "dialog-load"

type SheetSide = Literal["end", "start", "bottom"]
type TooltipPlacement = Literal["top", "bottom"]

# what a dialog and a sheet look like, apart from where they sit
_SURFACE: Final[Mapping[str, str]] = {
    "padding": "1rem 1.25rem",
    "color": "var(--pv-text)",
    "background": "var(--pv-surface)",
    "border": "1px solid var(--pv-border)",
    "box-shadow": "var(--pv-shadow)",
}
_BACKDROP: Final[Mapping[str, Mapping[str, str]]] = {
    "::backdrop": {"background": "rgba(0, 0, 0, 0.45)"}
}
_DIALOG: Final = htmx.style(
    _SURFACE,
    width="min(36rem, calc(100vw - 2rem))",
    max_height="calc(100vh - 2rem)",
    border_radius="var(--pv-radius)",
    when=_BACKDROP,
)
# a sheet is a modal dialog docked to an edge: the browser centres it by auto margins and caps its
# size, so both are taken back. The edges are logical, so they follow the direction of the text
_SHEETS: Final[Mapping[SheetSide, Style]] = {
    "end": htmx.style(
        _SURFACE,
        width="min(28rem, 100vw)",
        height="100%",
        max_width="none",
        max_height="none",
        box_sizing="border-box",
        margin_block=0,
        margin_inline="auto 0",
        border_start_start_radius="var(--pv-radius)",
        border_end_start_radius="var(--pv-radius)",
        when=_BACKDROP,
    ),
    "start": htmx.style(
        _SURFACE,
        width="min(28rem, 100vw)",
        height="100%",
        max_width="none",
        max_height="none",
        box_sizing="border-box",
        margin_block=0,
        margin_inline="0 auto",
        border_start_end_radius="var(--pv-radius)",
        border_end_end_radius="var(--pv-radius)",
        when=_BACKDROP,
    ),
    "bottom": htmx.style(
        _SURFACE,
        width="100%",
        max_width="none",
        max_height="85vh",
        box_sizing="border-box",
        margin_inline=0,
        margin_block="auto 0",
        border_start_start_radius="var(--pv-radius)",
        border_start_end_radius="var(--pv-radius)",
        when=_BACKDROP,
    ),
}
_DIALOG_HEAD: Final = htmx.style(
    display="flex",
    align_items="center",
    justify_content="space-between",
    gap="var(--pv-gap)",
    margin="0 0 0.75rem",
    when={" > :is(h2, h3, h4, h5, h6)": {"margin": 0, "font-size": "1.1rem"}},
)
_CONFIRM_MESSAGE: Final = htmx.style(margin="0 0 1rem")
_CONFIRM_ACTIONS: Final = htmx.style(
    display="flex", flex_wrap="wrap", justify_content="flex-end", gap="0.5rem"
)

_POPOVER: Final = htmx.style(display="inline-block")
# the panel is the shared anchored panel of ``_base``, as the list of a menu is
_POPOVER_PANEL: Final = htmx.style(min_width="12rem", padding="0.75rem 1rem")
_POPOVER_TITLE: Final = htmx.style(margin="0 0 0.5rem", font_weight=600)
# the tip is a manual popover, so it is in the top layer: shown, placed and hidden by the client
# script (nothing here shows it - without the script it stays closed), which keeps it open while the
# pointer is over the wrapper or the tip (WCAG 1.4.13). The UA style of a popover is ``inset: 0``
# with ``margin: auto``, which the script gives up when it places the tip. The border keeps the box
# visible in the forced colors mode
_TOOLTIP: Final = htmx.style(display="inline-block")
_TOOLTIP_TIP: Final = htmx.style(
    margin=0,
    overflow="visible",
    width="max-content",
    max_width="min(20rem, calc(100vw - 1rem))",
    padding="0.35rem 0.6rem",
    font_size="0.8rem",
    font_weight=400,
    line_height=1.35,
    color="var(--pv-text)",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border-strong)",
    border_radius="var(--pv-radius)",
    box_shadow="var(--pv-shadow)",
)
_TOOLTIP_PLACEMENTS: Final = ("top", "bottom")

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _DIALOG,
    _SHEETS.values(),
    _DIALOG_HEAD,
    _CONFIRM_MESSAGE,
    _CONFIRM_ACTIONS,
    _POPOVER,
    ANCHORED_PANEL,
    ANCHOR_AREAS.values(),
    _POPOVER_PANEL,
    _POPOVER_TITLE,
    _TOOLTIP,
    _TOOLTIP_TIP,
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


def _modal(
    element: str,
    *content: Child,
    title: str,
    close_label: str,
    heading_level: Heading,
    css: Sequence[Style],
) -> Node:
    # the one dialog: its header with the title and the close button, the body a request loads into
    title_id: str = _title_id(element)
    return htmx.dialog(
        htmx.header(
            HEADINGS[heading_level](title, id=title_id),
            htmx.button(
                close_label,
                type="button",
                command="close",
                commandfor=element,
                css=button_styles("ghost", "small", False),
            ),
            css=_DIALOG_HEAD,
        ),
        htmx.div(*content, id=dialog_body(element).id),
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
    ``dialog_body(id)``, which a request can load into.

    Parameters
    ----------
    *content : Child
        What the dialog shows.
    id : str | Target
        The identifier of the dialog - what ``open_dialog(target=...)`` points at.
    title : str
        The heading of the dialog, which it is labelled by.
    close_label : str | None
        The text of the button which closes the dialog.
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
    ``end`` and ``start`` are a panel of the full height, no wider than 28rem - it fills a narrow
    screen - ``bottom`` a sheet of the full width, at most 85% of the height of the window. The
    edges follow the direction of the text. It appears without a transition: the style library has
    no ``@starting-style``.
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
    )


def confirm_dialog(
    *,
    id: str | Target,  # noqa: A002
    title: str,
    message: Child,
    action: Action,
    confirm_label: str | None = None,
    cancel_label: str | None = None,
    danger: bool = True,
    heading_level: Heading = 2,
) -> Node:
    """A modal dialog which asks to confirm an action - an alert dialog, opened by ``open_dialog``.

    The ``message`` describes the dialog for assistive technology, which reads it when the dialog
    opens. The button ``confirm_label`` sends ``action`` and closes the dialog, ``cancel_label``
    only closes it. The focus starts on cancel when the action is ``danger``ous - the safer
    choice, as the pattern asks - and on confirm otherwise. The answer of ``action`` has to go to
    a ``target`` of the page: the dialog is closed when it comes. ``action`` takes no ``confirm``
    (it would ask twice) and disables nothing, as a disabled button does not close the dialog -
    either is a ``MarkupError``.

    To remove the element the action deletes, send it with ``target`` the element and
    ``swap="delete"`` and answer with a ``toast`` alone: the swap removes the target whatever the
    response holds. The default swap would leave it, as nothing of the response is for it - the
    toast is placed out of band.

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
    danger : bool
        The action is destructive: the confirm button is the danger variant and the focus starts
        on cancel.
    heading_level : Heading
        The level of the heading of the ``title``, from 2 to 6.
    """
    texts: Texts = state_of(Texts)
    confirm_label = texts.confirm_dialog_confirm_label if confirm_label is None else confirm_label
    cancel_label = texts.confirm_dialog_cancel_label if cancel_label is None else cancel_label
    if action.confirm is not None:
        raise MarkupError("The action of a confirm dialog asks for confirmation by the dialog")

    if action.disable is not None:
        raise MarkupError("The action of a confirm dialog disables nothing - the dialog closes")

    if action.target is None:
        raise MarkupError("The action of a confirm dialog needs a target - the dialog is closed")

    element: str = element_id(id, what="Dialog id")
    title_id: str = _title_id(element)
    message_id: str = f"{element}-message"
    sent: HxAttributes = action_attributes(action)
    return htmx.dialog(
        htmx.header(HEADINGS[heading_level](title, id=title_id), css=_DIALOG_HEAD),
        htmx.div(message, id=message_id, css=_CONFIRM_MESSAGE),
        htmx.div(
            htmx.button(
                cancel_label,
                type="button",
                command="close",
                commandfor=element,
                autofocus=danger,
                css=button_styles("ghost", "normal", False),
            ),
            # the one button asks and closes: the click runs the command of the invoker, which
            # htmx leaves alone for a button outside of a form, and sends the request
            htmx.button(
                confirm_label,
                type="button",
                command="close",
                commandfor=element,
                autofocus=not danger,
                css=button_styles("danger" if danger else "primary", "normal", False),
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
    size: Size = "normal",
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
    button_id: str = f"{panel_id}-button"
    title_id: str = f"{panel_id}-title"
    return htmx.div(
        htmx.button(
            label,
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
    size: Size = "small",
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

    sent: HxAttributes = action_attributes(action)
    return htmx.span(
        htmx.button(
            label,
            type="button",
            aria_describedby=tip_id,
            css=button_styles(variant, size, False),
            **sent,
        ),
        htmx.span(
            text,
            id=tip_id,
            role="tooltip",
            popover="manual",
            css=_TOOLTIP_TIP,
        ),
        data={TOOLTIP: placement},
        css=_TOOLTIP,
    )


def open_dialog(
    label: Child,
    *,
    target: Target,
    load: Action | None = None,
    variant: Variant = "primary",
) -> Node:
    """A button which opens the dialog ``target``, loading its content when asked.

    Parameters
    ----------
    label : Child
        What the button says.
    target : Target
        The ``Target`` of the ``dialog``, ``sheet`` or ``confirm_dialog`` to open.
    load : Action | None
        A request which fills the dialog; its ``target`` has to be ``dialog_body(target)``, else a
        ``MarkupError``. The dialog opens at once, not when the answer arrives: from the start of
        the request its body shows again the content the dialog was written with - a
        ``ui.loading()``, say, never an earlier answer - and it is ``aria-busy`` until the answer
        is swapped in, or the request fails. It never disables the button, which would stop the
        dialog from opening, and a second click while it loads is dropped.
    variant : Variant
        Look of the button.
    """
    element: str = target.id
    body: Target = dialog_body(element)
    sent: HxAttributes = {}
    if load is not None:
        if load.target not in (body, body.selector):
            raise MarkupError(f"The request of a dialog has to load {body.selector}")

        # never disabled while it runs: a disabled invoker does not run its command, so the dialog
        # would never open (found in a browser, the button is disabled before the click acts)
        # a second click while the content loads is dropped, as it is for any button of a request
        sent = action_attributes(load.updating(disable=None))

    return htmx.button(
        label,
        type="button",
        command="show-modal",
        commandfor=element,
        data={DIALOG_LOAD: ""} if load is not None else None,
        css=button_styles(variant, "normal", False),
        **sent,
    )
