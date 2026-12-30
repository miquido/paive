from collections.abc import Mapping, Sequence
from typing import Annotated, Final, Literal

from haiway import State, Verifier

from paive._context import state_of
from paive._current_screen import Link, served_item
from paive._hooks import SIDE_ITEM, SIDE_LABEL, SIDE_TITLE
from paive._routing import Address, address, address_for
from paive.components._base import (
    MARK_ACCENT,
    NARROW,
    STATE_MOTION,
    TEXT_STYLES,
    Target,
    accessible_name,
    adopts_id,
    focus_ring,
    named,
    optional_name,
    own_id,
    picked,
    relative_hint,
)
from paive.components._layout import MUTED, VISUALLY_HIDDEN
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts

type Orientation = Literal["vertical", "horizontal"]
type StepState = Literal["done", "current", "upcoming"]

_LIST_VIEW: Final = htmx.style(list_style="none", margin=0, padding=0)
_LIST_DIVIDED: Final = htmx.style(when={" > li + li": {"border-top": "1px solid var(--pv-border)"}})
_LIST_INSET: Final = htmx.style(
    overflow="hidden",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
)
# a row is at least 3rem (48px) high for a finger, and the positioning context of the stretched link
_ROW: Final = htmx.style(
    position="relative",
    display="flex",
    align_items="center",
    gap="0.75rem",
    min_height="3rem",
    padding="0.5rem 0.75rem",
)
_ROW_LINK: Final = htmx.style(
    transition=STATE_MOTION,
    when={
        ":hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":active": {"background": "var(--pv-fill-ghost-pressed)"},
    },
)
# the current row marks itself by a border, not by a colour alone, and keeps its tint under the
# pointer; the padding makes up for the border, so the content does not move
_ROW_CURRENT: Final = htmx.style(
    padding_inline_start="calc(0.75rem - 3px)",
    border_inline_start=f"3px solid {MARK_ACCENT}",
    background="var(--pv-accent-soft)",
    when={":is(:hover, :active)": {"background": "var(--pv-accent-soft)"}},
)
_ROW_SLOT: Final = htmx.style(display="flex", flex="none", align_items="center")
# above the stretched link, so what is in it stays clickable
_ROW_TRAILING: Final = htmx.style(
    position="relative",
    z_index=1,
    display="flex",
    flex="none",
    align_items="center",
    gap="0.5rem",
)
_ROW_BODY: Final = htmx.style(display="grid", flex="1 1 0", min_width=0)
_ROW_TITLE: Final = htmx.style(TEXT_STYLES["label-medium"], overflow_wrap="anywhere")
_ROW_DESCRIPTION: Final = htmx.style(
    TEXT_STYLES["paragraph-small"], overflow_wrap="anywhere", color="var(--pv-muted)"
)
# the ``::after`` of the link covers the whole row, so a click anywhere on it follows the link; the
# focus ring is drawn on it too, round the row
_ROW_ANCHOR: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    font_weight=500,
    color="inherit",
    text_decoration="none",
    when={
        "::after": {"content": '""', "position": "absolute", "inset": 0},
        ":focus-visible": {"outline": "none"},
        ":focus-visible::after": focus_ring(-2),
    },
)

_NAV_VERTICAL: Final = htmx.style(when={" ul": {"display": "grid", "gap": "0.125rem"}})
_NAV_HORIZONTAL: Final = htmx.style(
    when={
        " ul": {"display": "flex", "flex-wrap": "wrap", "align-items": "center", "gap": "0.25rem"},
    }
)
_NAV: Final = htmx.style(
    when={
        " ul": {"list-style": "none", "margin": 0, "padding": 0},
        " a": {
            **TEXT_STYLES["label-medium"],
            "display": "flex",
            "align-items": "center",
            "gap": "0.5rem",
            "padding": "0.5rem",
            "color": "var(--pv-text)",
            "text-decoration": "none",
            "border-radius": "var(--pv-radius)",
            "transition": STATE_MOTION,
        },
        " a svg": {"color": "var(--pv-icon)"},
        " a:hover": {"background": "var(--pv-fill-ghost-hover)"},
        " a:active": {"background": "var(--pv-fill-ghost-pressed)"},
        " a:hover svg": {"color": "inherit"},
        " a:focus-visible": focus_ring(-2),
        # the current item is told by its fill, a colour and a bold weight; the weight is the cue
        # which does not rest on colour (a collapsed side column of a page adds a bar, base.css)
        ' a[aria-current="page"]': {
            "font-weight": 600,
            "color": "var(--pv-accent-fg)",
            "background": "var(--pv-accent-soft)",
        },
        ' a[aria-current="page"] svg': {"color": "inherit"},
    }
)
_NAV_ICON: Final = htmx.style(display="inline-flex", flex="none", align_items="center")
# the badge of a link stands at its end. A text or a number is given the look of a quiet tag; an
# element (a ``badge``, a ``tag``) brings its own box, so it is only placed - one label, one box
_NAV_BADGE: Final = htmx.style(flex="none", margin_inline_start="auto")
_NAV_BADGE_TEXT: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    padding="0 0.25rem",
    color="var(--pv-muted)",
    background="var(--pv-fill)",
    border_radius="var(--pv-radius-sm)",
)
# the title of a group is plain text, not a heading: a heading would fill the outline of the page
# with the entries of its navigation; the side is the surface, where the tertiary text is allowed
_NAV_GROUP_TITLE: Final = htmx.style(
    {**TEXT_STYLES["paragraph-small"], "font-weight": 500},
    display="block",
    padding="1rem 0.5rem 0.25rem",
    color="var(--pv-text-tertiary)",
)
_NAV_ORIENTATIONS: Final[Mapping[Orientation, Style]] = {
    "vertical": _NAV_VERTICAL,
    "horizontal": _NAV_HORIZONTAL,
}

_STEPS: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    gap="0.5rem 1.5rem",
    list_style="none",
    margin=0,
    padding=0,
    counter_reset="step",
    media={NARROW: {"flex-direction": "column"}},
)
# the marker is the number of the step, written as generated content with an empty alternative text
# - the list already counts its items, and a step which is done says so in text
_STEP: Final = htmx.style(
    display="flex",
    align_items="center",
    gap="0.5rem",
    min_height="2rem",
    color="var(--pv-muted)",
    counter_increment="step",
    when={
        "::before": {
            "content": 'counter(step) / ""',
            "display": "inline-flex",
            "flex": "none",
            "align-items": "center",
            "justify-content": "center",
            "width": "1.75rem",
            "height": "1.75rem",
            **TEXT_STYLES["paragraph-small"],
            "font-variant-numeric": "tabular-nums",
            "border": "2px solid var(--pv-border-strong)",
            "border-radius": "50%",
        }
    },
)
# declared after ``_STEP``, so what they set wins
_STEP_STATES: Final[Mapping[StepState, Style | None]] = {
    "upcoming": None,
    "current": htmx.style(
        color="var(--pv-text)",
        font_weight=600,
        when={"::before": {"border-color": "var(--pv-accent-fg)", "border-width": "3px"}},
    ),
    # a check mark in place of the number - the shape differs, not only the colour
    "done": htmx.style(
        color="var(--pv-text)",
        when={
            "::before": {
                "content": '"✓" / ""',
                "color": "var(--pv-accent-text)",
                "background": "var(--pv-accent)",
                "border-color": "var(--pv-accent)",
            }
        },
    ),
}

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    MUTED,
    VISUALLY_HIDDEN,
    _LIST_VIEW,
    _LIST_DIVIDED,
    _LIST_INSET,
    _ROW,
    _ROW_LINK,
    _ROW_CURRENT,
    _ROW_SLOT,
    _ROW_TRAILING,
    _ROW_BODY,
    _ROW_TITLE,
    _ROW_DESCRIPTION,
    _ROW_ANCHOR,
    _NAV,
    _NAV_ORIENTATIONS.values(),
    _NAV_ICON,
    _NAV_BADGE,
    _NAV_BADGE_TEXT,
    _NAV_GROUP_TITLE,
    _STEPS,
    _STEP,
    (style for style in _STEP_STATES.values() if style is not None),
)


@adopts_id
def list_view(
    *rows: Child,
    label: str | None = None,
    divided: bool = True,
    inset: bool = False,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A list of rows - give it ``list_row``s, or any ``li``.

    It is an ``ul`` with ``role="list"``, as Safari drops the list semantics of a list without
    bullets. A ``label`` names it. The rows are ``divided`` by borders; an ``inset`` list is a
    surface of its own, with a border and rounded corners, like a grouped list of a phone.
    The ``id`` is the identifier of the
    list (``str | Target | None``).
    """
    return htmx.ul(
        *rows,
        id=own_id(id, what="List id"),
        role="list",
        aria_label=optional_name(label, what="A list label"),
        css=[
            _LIST_VIEW,
            *([_LIST_DIVIDED] if divided else []),
            *([_LIST_INSET] if inset else []),
        ],
    )


def list_row(
    title: Child,
    *,
    description: Child = None,
    leading: Child = None,
    trailing: Child = None,
    href: Address | None = None,
    current: bool = False,
) -> Node:
    """A row of a ``list_view``: ``leading`` (an avatar or an icon), the ``title`` with its
    ``description`` under it, and ``trailing`` content (a badge, controls).

    The ``href`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware. With an ``href`` the title is a link which covers the whole row, so
    the row is one big target - the ``trailing`` content stays above it and clickable, and so
    does nothing else: put no controls into ``leading``. The ``current`` row (one which needs an
    ``href``) is marked ``aria-current="page"``, and by a border and an accent tint as well. A row
    is at least 3rem high.
    """
    if current and href is None:
        raise MarkupError("A current row needs an href - it is the link which is current")

    link: str | None = None if href is None else address_for(href, "get")

    # in a collapsed side column of a page the row shows its leading content alone (base.css)
    return htmx.li(
        htmx.div(leading, css=_ROW_SLOT) if leading is not None else None,
        htmx.div(
            htmx.a(
                title,
                href=link,
                aria_current="page" if current else None,
                data={SIDE_LABEL: ""},
                css=_ROW_ANCHOR,
            )
            if link is not None
            else htmx.span(title, data={SIDE_LABEL: ""}, css=_ROW_TITLE),
            htmx.span(description, css=_ROW_DESCRIPTION) if description is not None else None,
            css=_ROW_BODY,
        ),
        htmx.div(trailing, css=_ROW_TRAILING) if trailing is not None else None,
        data={SIDE_ITEM: ""},
        css=[
            _ROW,
            *([_ROW_LINK] if link is not None else []),
            *([_ROW_CURRENT] if current else []),
        ],
    )


class NavItem(State):
    """One link of a ``nav_list``.

    Parameters
    ----------
    label : str
        What the link says.
    href : Address
        Where it leads: an address - a path, or a handler or ``Endpoint`` resolved through the
        ``routing()`` middleware.
    icon : Child
        A decorative mark before the label - hidden from assistive technology, so the label is
        the name of the link.
    badge : Child
        A count or a state after the label, at the end of the link. A text or a number is shown
        in a quiet box; an element - a ``ui.badge`` or a ``ui.tag`` - is placed as it is, in its
        own box only.
    """

    label: Annotated[str, Verifier(named("A navigation item label"))]
    href: Address
    icon: Child = None
    badge: Child = None


class NavSection(State):
    """A titled group of links in a ``nav_list``.

    Parameters
    ----------
    title : str
        The label of the group.
    items : Sequence[NavItem]
        Its links.
    """

    title: Annotated[str, Verifier(named("A navigation section title"))]
    items: Sequence[NavItem]


def _nav_item(item: NavItem, link: Link, current: Link | None) -> Node:
    # in a collapsed side column of a page the link shows its icon alone (base.css)
    return htmx.li(
        htmx.a(
            htmx.span(item.icon, aria_hidden=True, css=_NAV_ICON)
            if item.icon is not None
            else None,
            htmx.span(item.label, data={SIDE_LABEL: ""}),
            htmx.span(
                item.badge,
                css=[_NAV_BADGE, *([_NAV_BADGE_TEXT] if isinstance(item.badge, str | int) else [])],
            )
            if item.badge is not None
            else None,
            href=link.address,
            aria_current="page" if link is current else None,
            data={SIDE_ITEM: ""},
        )
    )


@adopts_id
def nav_list(
    *entries: NavItem | NavSection,
    label: str,
    current: Address | None = None,
    orientation: Orientation = "vertical",
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Links in a ``nav`` landmark named ``label`` - a side menu or, ``horizontal``, a top bar.

    The item which leads to the page shown is marked ``aria-current="page"``, by a tint and a bold
    label (600) as well. While a declared ``screen`` serves the request it is found by itself: the
    one with the path of the address of the screen, else with the path of its nearest ancestor
    (``screen(parent=...)``) which an item has; of more with one path, the one with the query of
    the screen too, or none. Nothing else is marked by itself: a fragment, an action and a handler
    of a ``Route`` say which item it is.

    ``current`` says so, and wins: the ``href`` of the item. It is an address, compared as text
    with the ``href`` of each item as resolved - a handler matches the same handler, or the
    root-absolute address it resolves to (with mount and root path), and never a relative text
    address such as ``"tasks"``. The parameter of the language, which the address of a handler
    carries in a request of a ``Localization`` (see ``address``), is left out of the comparison, so
    a text address matches there as well - unless it is a parameter of its own of a declared
    handler, a part of its address. A ``current`` which no item has,
    or more than one does, is an error. A ``NavSection`` is a group named by its title, which is
    plain text - a heading would put the entries of a menu into the outline of the page. The group
    is named through the id of its title, ``<id>-section-<index>``, so ``id`` is needed when there
    is a section; it has to be unique in the page.
    """
    nav_id: str | None = own_id(id, what="Navigation id")

    sections: bool = any(isinstance(entry, NavSection) for entry in entries)
    if sections and nav_id is None:
        raise MarkupError("A navigation with sections needs an id, which names them")

    # each item is resolved once: the address is compared and then written
    links: Sequence[Sequence[Link]] = [
        [
            Link.to(item.href, address_for(item.href, "get"))
            for item in (entry.items if isinstance(entry, NavSection) else (entry,))
        ]
        for entry in entries
    ]
    every: Sequence[Link] = [link for group in links for link in group]
    marked: Link | None
    if current is None:
        found: int | None = served_item([[link] for link in every])
        marked = None if found is None else every[found]

    else:
        shown = Link.to(current, address(current))
        matching: Sequence[Link] = [link for link in every if link.same_as(shown)]
        if len(matching) != 1:
            hint: str = (
                relative_hint(
                    current,
                    [
                        item.href
                        for entry in entries
                        for item in (entry.items if isinstance(entry, NavSection) else (entry,))
                    ],
                )
                if not matching
                else ""
            )
            raise MarkupError(
                f"{len(matching)} navigation items lead to the current {str(shown)!r}, not 1{hint}"
            )

        (marked,) = matching

    def render(index: int, entry: NavItem | NavSection) -> Node:
        if isinstance(entry, NavItem):
            return _nav_item(entry, links[index][0], marked)

        title_id: str = f"{nav_id}-section-{index}"
        return htmx.li(
            htmx.span(
                entry.title,
                id=title_id,
                data={SIDE_TITLE: ""},
                css=_NAV_GROUP_TITLE,
            ),
            htmx.ul(
                [
                    _nav_item(item, link, marked)
                    for item, link in zip(entry.items, links[index], strict=True)
                ],
                role="list",
                aria_labelledby=title_id,
            ),
        )

    return htmx.nav(
        htmx.ul(
            [render(index, entry) for index, entry in enumerate(entries)],
            role="list",
        ),
        id=nav_id,
        aria_label=accessible_name(label, what="A navigation label"),
        css=[_NAV, *picked(_NAV_ORIENTATIONS, orientation, "navigation orientation")],
    )


def steps(
    *labels: str,
    current: int | Literal["finished"],
    label: str | None = None,
    done_text: str | None = None,
) -> Node:
    """The progress of a process of several steps, one after another - a wizard, a checkout.

    ``current`` is the index, from 0, of the step in progress: those before are done, those after
    are upcoming. ``"finished"`` is a process which is finished: every step is done and none is
    current. Any other value - a ``bool``, a number outside of the steps - is a ``MarkupError``. The
    current step is ``aria-current="step"`` and bold; a done step shows a check
    mark in place of its number and says ``done_text`` in text for assistive technology, so no
    state is told by colour alone. The steps are in a row which wraps, in a column on narrow
    screens. ``label`` names the list.
    """
    texts: Texts = state_of(Texts)
    label = accessible_name(texts.steps_label if label is None else label, what="A steps label")
    done_text = texts.steps_done_text if done_text is None else done_text
    if not labels:
        raise MarkupError("Steps need at least one step")

    position: int
    if current == "finished":
        position = len(labels)

    # a bool is an int and any other text is no step: both are refused, not compared
    elif type(current) is not int or not 0 <= current < len(labels):
        raise MarkupError(
            f"The current step {current!r} is not one of the {len(labels)} steps, nor 'finished'"
        )

    else:
        position = current

    def state_at(index: int) -> StepState:
        if index < position:
            return "done"

        return "current" if index == position else "upcoming"

    return htmx.ol(
        [
            htmx.li(
                text,
                htmx.span(f" ({done_text})", css=VISUALLY_HIDDEN) if state == "done" else None,
                aria_current="step" if state == "current" else None,
                css=[_STEP, *picked(_STEP_STATES, state, "step state")],
            )
            for index, text in enumerate(labels)
            for state in (state_at(index),)
        ],
        role="list",
        aria_label=label,
        css=_STEPS,
    )
