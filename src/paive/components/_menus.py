from collections.abc import Sequence
from itertools import pairwise
from typing import Annotated, Final, Literal

from haiway import State, Verifier

from paive._hooks import MENU
from paive._routing import Address, address_for
from paive.components import _icons
from paive.components._base import (
    ANCHOR_AREAS,
    ANCHORED_PANEL,
    STATE_MOTION,
    TEXT_STYLES,
    Action,
    ActionAttributes,
    Anchor,
    ButtonSize,
    Target,
    Variant,
    element_id,
    focus_ring,
    named_child,
    named_or_none,
    picked,
    plain_name,
)
from paive.components._buttons import action_attributes, button_styles
from paive.components._icons import IconName
from paive.components._text import key_elements
from paive.markup import (
    Child,
    MarkupError,
    Node,
    Style,
    Styles,
    htmx,
)

_MENU: Final = htmx.style(display="inline-flex", vertical_align="middle")
# the list is the shared anchored panel of ``_base``, as the panel of a ``popover`` is; the gap
# between entries is a margin, as a ``display`` of the list would show it while it is closed
_MENU_LIST: Final = htmx.style(
    min_width="10rem",
    padding="0.25rem",
    when={' > [role="menuitem"] + [role="menuitem"]': {"margin-top": "2px"}},
)
# an entry does not wrap: the panel grows to fit it, to the max width of the anchored panel, then
# it scrolls
_MENU_ITEM: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    display="flex",
    align_items="center",
    gap="0.5rem",
    width="100%",
    min_height="2rem",
    padding="0 0.5rem",
    font_family="inherit",
    font_weight=400,
    color="var(--pv-text)",
    text_align="start",
    text_decoration="none",
    white_space="nowrap",
    cursor="pointer",
    background="transparent",
    border="none",
    border_radius="var(--pv-radius-sm)",
    transition=STATE_MOTION,
    when={
        " svg": {"flex": "none", "color": "var(--pv-icon)"},
        ":hover": {"background": "var(--pv-fill-ghost-hover)", "text-decoration": "none"},
        ":focus": {"background": "var(--pv-fill-ghost-hover)"},
        ":active": {"background": "var(--pv-fill-ghost-pressed)"},
        ":focus-visible": focus_ring(-2),
        '[aria-disabled="true"]': {"color": "var(--pv-text-disabled)", "cursor": "default"},
        '[aria-disabled="true"] svg': {"color": "var(--pv-text-disabled)"},
        '[aria-disabled="true"]:hover': {"background": "transparent"},
        '[aria-disabled="true"]:active': {"background": "transparent"},
    },
)
# declared after ``_MENU_ITEM``, so what it sets wins: the soft red under the pointer, a step
# towards the red when pressed
_MENU_DANGER: Final = htmx.style(
    color="var(--pv-bad)",
    when={
        " svg": {"color": "var(--pv-bad)"},
        ":hover": {"background": "var(--pv-bad-soft)"},
        ":focus": {"background": "var(--pv-bad-soft)"},
        ":active": {"background": "color-mix(in srgb, var(--pv-bad-soft), var(--pv-bad) 12%)"},
    },
)
# the hint of a shortcut is pushed to the end of the entry; its text is secondary and also sits on
# the hover and focus fill of the entry, where the tertiary text is under 4.5:1
_MENU_SHORTCUT: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    margin_inline_start="auto",
    padding_inline_start="0.5rem",
    white_space="nowrap",
    color="var(--pv-muted)",
    # its keys are text in the font of the hint, not in the monospace one of ``base.css``
    when={" > span > kbd": {"font": "inherit"}},
)
_MENU_SEPARATOR: Final = htmx.style(height="1px", margin="0.25rem 0", background="var(--pv-border)")

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _MENU,
    ANCHORED_PANEL,
    ANCHOR_AREAS.values(),
    _MENU_LIST,
    _MENU_ITEM,
    _MENU_DANGER,
    _MENU_SHORTCUT,
    _MENU_SEPARATOR,
)


type MenuVariant = Literal["default", "danger"]


class MenuAction(State):
    """An entry of a ``menu`` which sends a request when it is activated.

    Parameters
    ----------
    label : Child
        What the entry says. A dangerous one should say so in words - the colour is no more than
        a hint.
    action : Action
        The request sent when the entry is activated.
    variant : MenuVariant
        ``danger`` marks the entry as destructive, ``default`` is the plain look.
    disabled : bool
        Show the entry, which stays focusable as the pattern asks, but does nothing: the request is
        kept with it and not emitted.
    icon : IconName | None
        An icon before the label, decoration - the label says what the entry does.
    shortcut : str | None
        The keys the entry can be reached by, shown at its end and written as its
        ``aria-keyshortcuts`` - so the caller writes it in that syntax (``Control+K``, ``Shift+?``)
        and is responsible for binding the keys: the library binds none. Not empty when given. The
        shown text is hidden from the accessible name, as ``aria-keyshortcuts`` announces it.
    """

    label: Annotated[Child, Verifier(named_child("A menu entry label"))]
    action: Action
    variant: MenuVariant = "default"
    disabled: bool = False
    icon: IconName | None = None
    shortcut: Annotated[str | None, Verifier(named_or_none("A menu shortcut"))] = None


class MenuLink(State):
    """An entry of a ``menu`` which leads to another address, for leaving the page.

    Parameters
    ----------
    label : Child
        What the entry says. A dangerous one should say so in words.
    href : Address
        The address the entry leads to: an address - a path, or a handler or ``Endpoint`` resolved
        through the ``routing()`` middleware.
    variant : MenuVariant
        ``danger`` marks the entry as destructive, ``default`` is the plain look.
    disabled : bool
        Show the entry, which stays focusable as the pattern asks, but does nothing: it carries no
        address.
    icon : IconName | None
        An icon before the label, decoration - the label says what the entry does.
    shortcut : str | None
        The keys the entry can be reached by, shown at its end and written as its
        ``aria-keyshortcuts`` - so the caller writes it in that syntax (``Control+K``, ``Shift+?``)
        and is responsible for binding the keys: the library binds none. Not empty when given. The
        shown text is hidden from the accessible name, as ``aria-keyshortcuts`` announces it.
    """

    label: Annotated[Child, Verifier(named_child("A menu entry label"))]
    href: Address
    variant: MenuVariant = "default"
    disabled: bool = False
    icon: IconName | None = None
    shortcut: Annotated[str | None, Verifier(named_or_none("A menu shortcut"))] = None


type Separator = Literal["separator"]


def _item(item: MenuAction | MenuLink) -> Node:
    styles: Sequence[Style] = [_MENU_ITEM, *([_MENU_DANGER] if item.variant == "danger" else [])]
    aria_disabled: bool | None = True if item.disabled else None
    # ``aria-keyshortcuts`` announces the keys, so the shown text stays out of the accessible name
    hint: Child = (
        None
        if item.shortcut is None
        else htmx.span(key_elements(item.shortcut), aria_hidden=True, css=_MENU_SHORTCUT)
    )
    mark: Child = None if item.icon is None else _icons.icon(item.icon, size="small")
    match item:
        case MenuAction():
            # a disabled entry carries no request - aria-disabled alone would not stop the click
            sent: ActionAttributes = {} if item.disabled else action_attributes(item.action)

            return htmx.button(
                mark,
                item.label,
                hint,
                type="button",
                role="menuitem",
                tabindex=-1,
                aria_disabled=aria_disabled,
                aria_keyshortcuts=item.shortcut,
                css=styles,
                **sent,
            )

        case MenuLink():
            # a link without an address is not one for the browser - a disabled entry is a
            # placeholder
            return htmx.a(
                mark,
                item.label,
                hint,
                href=None if item.disabled else address_for(item.href, "get"),
                role="menuitem",
                tabindex=-1,
                aria_disabled=aria_disabled,
                aria_keyshortcuts=item.shortcut,
                css=styles,
            )


def menu(
    label: Child,
    *items: MenuAction | MenuLink | Separator,
    id: str | Target,  # noqa: A002
    variant: Variant = "secondary",
    size: ButtonSize = "medium",
    align: Anchor = "start",
) -> Node:
    """A button which opens a list of actions - a menu button of the WAI-ARIA pattern.

    The browser opens the list as a popover next to the button (and closes it on Escape or a click
    outside), the client script adds what the pattern asks: the first entry takes the focus, the
    arrow keys, ``Home`` and ``End`` move between the entries, ``Tab`` and the activation of an
    entry close the menu and the focus returns to the button. ``ArrowDown`` on the button opens it
    on its first enabled entry and ``ArrowUp`` on its last one; on an open menu they only move the
    focus there.

    Parameters
    ----------
    label : Child
        What the button says.
    *items : MenuAction | MenuLink | Literal["separator"]
        The entries and the lines between groups of them. At least one entry is needed and a
        separator has an entry on both sides.
    id : str | Target
        The identifier of the menu, the prefix of the ids of its button (``<id>-button``) and list.
        Checked by the one rule of ids (``selectable_id``): a letter or ``_`` first, then letters,
        digits, ``-`` and ``_``.
    variant : Variant
        Look of the button.
    size : ButtonSize
        Size of the button.
    align : Literal["start", "end"]
        The edge of the button the list lines up with: ``start`` extends it towards the end of the
        line, ``end`` towards the start.
    """
    return menu_with_button(
        label,
        *items,
        id=id,
        styles=button_styles(variant, size, False),
        align=align,
    )


def menu_with_button(
    label: Child,
    *items: MenuAction | MenuLink | Separator,
    id: str | Target,  # noqa: A002
    styles: Sequence[Style],
    align: Anchor,
    name: str | None = None,
) -> Node:
    """A ``menu`` whose button is styled by ``styles``, and named by ``name`` when given (internal).

    The one place which writes a menu: ``menu`` gives the styles of a button, the folded levels of
    ``breadcrumbs`` those of a small icon button, whose ``label`` is the icon and ``name`` the
    accessible name and the tooltip of it.
    """
    menu_id: str = element_id(id, what="Menu id")
    anchor: Sequence[Style] = picked(ANCHOR_AREAS, align, "menu align")
    if not any(isinstance(item, MenuAction | MenuLink) for item in items):
        raise MarkupError("A menu needs at least one item")

    if items[0] == "separator" or items[-1] == "separator":
        raise MarkupError("A menu cannot start or end with a separator")

    if any(first == second == "separator" for first, second in pairwise(items)):
        raise MarkupError("A menu cannot have two separators in a row")

    button_id: str = f"{menu_id}-button"
    entries: Sequence[Node] = [
        htmx.div(role="separator", css=_MENU_SEPARATOR) if item == "separator" else _item(item)
        for item in items
    ]
    return htmx.div(
        htmx.button(
            plain_name(label, what="A menu button label"),
            type="button",
            id=button_id,
            aria_haspopup="menu",
            aria_expanded=False,
            command="toggle-popover",
            commandfor=menu_id,
            aria_label=name,
            title=name,
            css=styles,
        ),
        htmx.div(
            entries,
            id=menu_id,
            role="menu",
            aria_labelledby=button_id,
            popover="auto",
            tabindex=-1,
            data={MENU: align},
            css=[ANCHORED_PANEL, _MENU_LIST, *anchor],
        ),
        css=_MENU,
    )
