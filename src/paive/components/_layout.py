from collections.abc import Callable, Mapping, Sequence
from typing import Annotated, Final, Literal

from haiway import State, Verifier

from paive._events import on_changed, verified_key
from paive._routing import Address, address_for
from paive.components._base import (
    HEADINGS,
    NARROW,
    SYNC_REPLACE,
    TEXT_STYLES,
    WIDE,
    Heading,
    Size,
    Target,
    accessible_name,
    adopts_id,
    element_id,
    focus_ring,
    optional_name,
    own_id,
    picked,
    styled,
)
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx

type Gap = Literal["none", "xsmall", "small", "medium", "large", "xlarge"]
type Align = Literal["start", "center", "end", "stretch", "baseline"]
type Justify = Literal["start", "center", "end", "between", "around", "evenly"]
type LayoutElement = Literal["div", "section", "ul", "ol", "nav", "header", "footer"]
# whether a row or a pane becomes a column on narrow screens
type Collapse = Literal["never", "narrow"]

# identifiers, names and keys - monospace, wrapping anywhere
MONO: Final = htmx.style(font_family="var(--pv-mono)", overflow_wrap="anywhere")
# a plain list of rows - no bullets or indentation, a gap between the items
LIST: Final = htmx.style(display="grid", gap="0.5rem", padding=0, margin=0, list_style="none")
# secondary text - hints, descriptions, empty states, placeholders
MUTED: Final = htmx.style(color="var(--pv-muted)")
# text for assistive technology alone: taken out of the layout and clipped to nothing, yet read -
# not ``display: none`` or ``hidden``, which would hide it from them too
VISUALLY_HIDDEN: Final = htmx.style(
    position="absolute",
    width="1px",
    height="1px",
    margin="-1px",
    padding=0,
    border=0,
    overflow="hidden",
    clip_path="inset(50%)",
    white_space="nowrap",
)
# the content of a page or of a panel of it - one column no wider than the container, so wide
# content (tables) scrolls within it, a gap between the blocks
PANEL: Final = htmx.style(
    display="grid", grid_template_columns="minmax(0, 1fr)", gap="var(--pv-gap)"
)
# the part right under the title of a card, whichever level the title is (functional
# pseudo-classes nest one level deep in a style selector, so the headings are listed)
_AFTER_TITLE: Final = (
    " > :where(" + ", ".join(f"h{level}:first-child + *" for level in range(2, 7)) + ")"
)
# a card has no border: it stands out of the page by its surface. The form which ends it is told
# the padding and the corners, which a sticky ``form_actions`` reaches across to lie flush with the
# edges (``_forms._ACTIONS_STICKY``)
_CARD_PADDING: Final = "1.5rem"
_CARD: Final = htmx.style(
    padding=_CARD_PADDING,
    background="var(--pv-surface)",
    border_radius="var(--pv-radius-lg)",
    box_shadow="var(--pv-shadow)",
    # a grid or flex item is as narrow as its place, not as wide as its widest content (a table, a
    # drawing), which scrolls in a region of its own
    min_width=0,
    when={
        " > :last-child": {"margin-bottom": 0},
        # the parts of a card stand apart as in a stack: a row with no margin of its own (a stack,
        # a button group) as much as a paragraph, whose own margin collapses with this one. Through
        # :where the rule is as weak as one class, so a component's own margins still win, and the
        # part under the title keeps the title's margin alone
        " > :where(* + *)": {"margin-top": "var(--pv-gap)"},
        _AFTER_TITLE: {"margin-top": 0},
        " > form:last-child": {
            "--pvi-bleed-inline": _CARD_PADDING,
            "--pvi-bleed-end": _CARD_PADDING,
            "--pvi-bleed-radius": "var(--pv-radius-lg)",
        },
    },
)
_STATS: Final = htmx.style(
    display="grid",
    grid_template_columns="repeat(auto-fit, minmax(10rem, 1fr))",
    gap="var(--pv-gap)",
)
_STAT: Final = htmx.style(
    display="grid",
    gap="0.25rem",
    padding="0.75rem 1rem",
    background="var(--pv-fill-subtle)",
    border_radius="var(--pv-radius-md)",
    when={
        " > span": {
            **TEXT_STYLES["paragraph-small"],
            "font-weight": 500,
            "color": "var(--pv-muted)",
        },
        " > strong": {**TEXT_STYLES["heading-large"], "font-variant-numeric": "tabular-nums"},
    },
)
_COLUMNS: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(16rem, 26rem) minmax(0, 1fr)",
    gap="var(--pv-gap)",
    align_items="start",
    media={WIDE: {"grid-template-columns": "minmax(0, 1fr)"}},
)
_BUTTON_GROUP: Final = htmx.style(
    display="flex", flex_wrap="wrap", align_items="center", gap="0.5rem"
)
# a region which scrolls has its own surface and border, so clipped content does not run into the
# next block, and a padding for the text to keep off the edge and the scrollbar. Browsers pin a
# sticky element inside that padding: everything in the area is told its end padding, which a
# sticky ``form_actions`` is pinned past, and the form which ends it the padding the row reaches
# across, to lie flush with the edges (``_forms._ACTIONS_STICKY``); the overflow clips its corners
_SCROLL_PADDING_BLOCK: Final = "0.75rem"
_SCROLL_PADDING_INLINE: Final = "1rem"
_SCROLL_AREA: Final = htmx.style(
    {"--pvi-scroll-inset": _SCROLL_PADDING_BLOCK},
    position="relative",
    overflow="auto",
    overscroll_behavior="contain",
    scrollbar_gutter="stable",
    padding=f"{_SCROLL_PADDING_BLOCK} {_SCROLL_PADDING_INLINE}",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
    when={
        " > :first-child": {"margin-top": 0},
        " > :last-child": {"margin-bottom": 0},
        ":focus-visible": focus_ring(2),
        " > form:last-child": {
            "--pvi-bleed-inline": _SCROLL_PADDING_INLINE,
            "--pvi-bleed-end": _SCROLL_PADDING_BLOCK,
        },
    },
)
_SCROLL_HEIGHTS: Final[Mapping[Size, Style]] = {
    "small": htmx.style(max_height="12rem"),
    "medium": htmx.style(max_height="24rem"),
    "large": htmx.style(max_height="40rem"),
}
_COLUMNS_LAYOUTS: Final[Mapping[Literal["sidebar", "even"], Style | None]] = {
    "sidebar": None,
    # one above another on a narrow screen, as the sidebar layout
    "even": htmx.style(
        grid_template_columns="repeat(2, minmax(0, 1fr))",
        media={WIDE: {"grid-template-columns": "minmax(0, 1fr)"}},
    ),
}

# the items of a stack or a grid may shrink below their content, so none pushes the row wider than
# its container
_ITEMS_SHRINK: Final = {" > *": {"min-width": 0}}
_VSTACK: Final = htmx.style(display="flex", flex_direction="column", when=_ITEMS_SHRINK)
_HSTACK: Final = htmx.style(
    # a button shrinks as any other child on a phone, where its label wraps, but not below the
    # longest word of it (``--pvi-item-min``): a word breaks only where it is wider than the row
    {"--pvi-button-shrink": 1, "--pvi-button-break": "break-word"},
    display="flex",
    flex_direction="row",
    when={" > *": {"min-width": "var(--pvi-item-min, 0)"}},
    # nor does that word widen what holds the row
    media={NARROW: {"min-width": 0}},
)
_FLOW: Final = htmx.style(display="flex", flex_wrap="wrap")
_GRID: Final = htmx.style(display="grid", when=_ITEMS_SHRINK)
_WRAP: Final = htmx.style(flex_wrap="wrap")
# an ``ul`` or ``ol`` of a stack is a plain list of its items
_LIST_RESET: Final = htmx.style(list_style="none", padding=0, margin=0)
_SPACER: Final = htmx.style(flex="1 1 0", min_width=0)
# multiples of the gap of the page, ``--pv-gap``
_GAPS: Final[Mapping[Gap, Style]] = {
    "none": htmx.style(gap=0),
    "xsmall": htmx.style(gap="calc(var(--pv-gap) * 0.25)"),
    "small": htmx.style(gap="calc(var(--pv-gap) * 0.5)"),
    "medium": htmx.style(gap="var(--pv-gap)"),
    "large": htmx.style(gap="calc(var(--pv-gap) * 1.5)"),
    "xlarge": htmx.style(gap="calc(var(--pv-gap) * 2)"),
}
_ALIGNS: Final[Mapping[Align, Style]] = {
    "start": htmx.style(align_items="start"),
    "center": htmx.style(align_items="center"),
    "end": htmx.style(align_items="end"),
    "stretch": htmx.style(align_items="stretch"),
    "baseline": htmx.style(align_items="baseline"),
}
_JUSTIFIES: Final[Mapping[Justify, Style]] = {
    "start": htmx.style(justify_content="flex-start"),
    "center": htmx.style(justify_content="center"),
    "end": htmx.style(justify_content="flex-end"),
    "between": htmx.style(justify_content="space-between"),
    "around": htmx.style(justify_content="space-around"),
    "evenly": htmx.style(justify_content="space-evenly"),
}
# declared after ``_ALIGNS``, so the alignment of a column is the stretch whatever was asked for
_COLLAPSES: Final[Mapping[Collapse, Style | None]] = {
    "never": None,
    "narrow": htmx.style(
        media={NARROW: {"flex-direction": "column", "align-items": "stretch"}},
    ),
}
_GRID_MINIMA: Final[Mapping[Size, Style]] = {
    "small": htmx.style(grid_template_columns="repeat(auto-fit, minmax(min(10rem, 100%), 1fr))"),
    "medium": htmx.style(grid_template_columns="repeat(auto-fit, minmax(min(16rem, 100%), 1fr))"),
    "large": htmx.style(grid_template_columns="repeat(auto-fit, minmax(min(24rem, 100%), 1fr))"),
}
_ELEMENTS: Final[Mapping[LayoutElement, Callable[..., Node]]] = {
    "div": htmx.div,
    "section": htmx.section,
    "ul": htmx.ul,
    "ol": htmx.ol,
    "nav": htmx.nav,
    "header": htmx.header,
    "footer": htmx.footer,
}

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    MUTED,
    VISUALLY_HIDDEN,
    PANEL,
    _CARD,
    _STATS,
    _STAT,
    MONO,
    LIST,
    _COLUMNS,
    _BUTTON_GROUP,
    _SCROLL_AREA,
    _SCROLL_HEIGHTS.values(),
    (style for style in _COLUMNS_LAYOUTS.values() if style is not None),
    _VSTACK,
    _HSTACK,
    _FLOW,
    _GRID,
    _WRAP,
    _LIST_RESET,
    _SPACER,
    _GAPS.values(),
    _ALIGNS.values(),
    _JUSTIFIES.values(),
    (style for style in _COLLAPSES.values() if style is not None),
    _GRID_MINIMA.values(),
)


def _layout(
    element: LayoutElement,
    children: Sequence[Child],
    label: str | None,
    css: Sequence[Style],
    id: str | Target | None,  # noqa: A002
) -> Node:
    # an element outside of the literal is an error of markup, like any other
    if element not in _ELEMENTS:
        raise MarkupError(f"Unknown layout element: {element!r}")

    is_list: bool = element in ("ul", "ol")
    role: Literal["list", "group"] | None = None
    if is_list:
        # the list style is reset, and Safari drops the semantics of a list without bullets
        role = "list"

    elif label is not None and element == "div":
        # a landmark is named by its label; a plain ``div`` needs the role for the name to be read.
        # A ``header`` or ``footer`` keeps its own role: at the top of the page it is the banner or
        # the content info, which a role of a group would hide
        role = "group"

    return _ELEMENTS[element](
        *children,
        id=own_id(id, what="Container id"),
        role=role,
        aria_label=optional_name(label, what="A container label"),
        css=[*css, *([_LIST_RESET] if is_list else [])],
    )


@adopts_id
def card(
    *children: Child,
    title: str | None = None,
    heading_level: Heading = 3,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A surface which groups related content.

    The ``title`` is a heading of the level ``heading_level``, for the outline of the page to have
    no gap. The default, 3, suits a card in a section under an ``h2``; pass the level which follows
    the heading above the card in your page (a card directly under the ``h1`` of the page is a
    ``heading_level=2``), or the outline skips a level. The ``id`` is the identifier of the card
    (``str | Target | None``), checked by the one rule of ids.
    """
    return htmx.article(
        None
        if title is None
        else HEADINGS[heading_level](accessible_name(title, what="A card title")),
        *children,
        id=own_id(id, what="Card id"),
        css=_CARD,
    )


@adopts_id
def columns(
    *children: Child,
    layout: Literal["sidebar", "even"] = "sidebar",
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Columns side by side - a narrow ``sidebar`` first, or ``even`` ones - one above another on
    narrow screens. The ``id`` is the identifier of the element (``str | Target | None``)."""
    return htmx.div(
        *children,
        id=own_id(id, what="Columns id"),
        css=styled(_COLUMNS, _COLUMNS_LAYOUTS, layout, "columns layout"),
    )


def stat(label: str, *, value: Child) -> Node:
    """A figure with what it counts, a tile of ``stats``: the ``label`` small above the ``value``.

    Parameters
    ----------
    label : str
        What the figure counts, shown small above it - first, as for ``meter``, so the two texts
        cannot be swapped unnoticed.
    value : Child
        The figure, as it is to be read - format a number first (``paive.formatting``). It is
        strong text, not a heading.
    """
    return htmx.div(htmx.span(label), htmx.strong(value), css=_STAT)


@adopts_id
def stats(*tiles: Child, id: str | Target | None = None) -> Node:  # noqa: A002
    """A row of ``stat`` tiles, wrapping on narrow screens.

    Parameters
    ----------
    *tiles : Child
        The tiles, each one ``stat(label, value=...)``; they take the width their text needs and the
        row goes on to the next line where it would not fit.
    id : str | Target | None
        The identifier of the row, checked by the one rule of ids.
    """
    return htmx.div(*tiles, id=own_id(id, what="Stats id"), css=_STATS)


@adopts_id
def button_group(
    *buttons: Child,
    label: str,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Buttons which belong together, in a row - a named group for assistive technology. The
    ``id`` is the identifier of the group (``str | Target | None``)."""
    return htmx.div(
        *buttons,
        id=own_id(id, what="Button group id"),
        role="group",
        aria_label=accessible_name(label, what="A button group label"),
        css=_BUTTON_GROUP,
    )


@adopts_id
def scroll_area(
    *children: Child,
    label: str,
    height: Size = "medium",
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Content which scrolls within a height of its own, named and reachable by the keyboard.

    A region which scrolls has to take the focus for the keyboard to scroll it (WCAG 2.1.1), and
    a ``label`` for it to be told apart. It is a bordered surface with padding, so what is clipped
    does not run into the next block; the scrolling does not chain to the page and the gutter
    stays, so the content does not shift when the scrollbar appears. The ``id`` is the identifier
    of the area (``str | Target | None``).
    """
    return htmx.div(
        *children,
        id=own_id(id, what="Scroll area id"),
        role="region",
        aria_label=accessible_name(label, what="A scroll area label"),
        tabindex=0,
        css=styled(_SCROLL_AREA, _SCROLL_HEIGHTS, height, "scroll area height"),
    )


@adopts_id
def vstack(
    *children: Child,
    gap: Gap = "medium",
    align: Align = "stretch",
    element: LayoutElement = "div",
    label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Children one above another, a ``gap`` between them.

    The ``gap`` is a multiple of ``--pv-gap``. With ``element="ul"`` or ``"ol"`` the children are
    given as they are - pass ``htmx.li`` for each - and written with ``role="list"``, as Safari
    drops the list semantics of a list without bullets. A ``label`` names the element for assistive
    technology: the landmark of a ``section``, ``nav``, ``header`` or ``footer``, a
    ``role="group"`` for a ``div``. A ``header`` or ``footer`` inside a section is no landmark, and
    browsers drop its name there: use a ``div`` for a named group. An empty ``label`` is a
    ``MarkupError``. The ``id`` is the identifier of the element (``str | Target | None``).
    """
    return _layout(
        element,
        children,
        label,
        [
            _VSTACK,
            *picked(_GAPS, gap, "gap"),
            *picked(_ALIGNS, align, "align"),
        ],
        id,
    )


@adopts_id
def hstack(
    *children: Child,
    gap: Gap = "medium",
    align: Align = "center",
    justify: Justify = "start",
    wrap: bool = False,
    collapse: Collapse = "never",
    element: LayoutElement = "div",
    label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Children side by side, a ``gap`` between them.

    The children shrink below their content instead of widening the row; ``wrap`` lets them go to
    the next line instead. ``collapse="narrow"`` makes a column of the row on narrow screens
    (under 640px). ``spacer`` pushes the children after it to the end. ``element`` and ``label``
    as for ``vstack``.
    """
    return _layout(
        element,
        children,
        label,
        [
            _HSTACK,
            *picked(_GAPS, gap, "gap"),
            *picked(_ALIGNS, align, "align"),
            *picked(_JUSTIFIES, justify, "justify"),
            *([_WRAP] if wrap else []),
            *picked(_COLLAPSES, collapse, "collapse"),
        ],
        id,
    )


@adopts_id
def flow(
    *children: Child,
    gap: Gap = "small",
    align: Align = "center",
    justify: Justify = "start",
    element: LayoutElement = "div",
    label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Children in a line which wraps - tags, badges, buttons. ``element`` and ``label`` as for
    ``vstack``."""
    return _layout(
        element,
        children,
        label,
        [
            _FLOW,
            *picked(_GAPS, gap, "gap"),
            *picked(_ALIGNS, align, "align"),
            *picked(_JUSTIFIES, justify, "justify"),
        ],
        id,
    )


@adopts_id
def grid(
    *children: Child,
    min: Size = "medium",  # noqa: A002
    gap: Gap = "medium",
    element: LayoutElement = "div",
    label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Children in as many equal columns as fit, each at least ``min`` wide (10, 16 or 24rem) and
    never wider than the container - one column on a narrow screen. ``element`` and ``label`` as
    for ``vstack``."""
    return _layout(
        element,
        children,
        label,
        [
            _GRID,
            *picked(_GAPS, gap, "gap"),
            *picked(_GRID_MINIMA, min, "grid minimum"),
        ],
        id,
    )


class Refresh(State):
    """What makes a ``region`` ask for itself again: a change of the data of a key.

    Parameters
    ----------
    endpoint : Address
        An endpoint (``GET``) which answers with ``update`` and the region again, with its own
        id: an address - a path, or a handler or ``Endpoint`` resolved through the ``routing()``
        middleware.
    on : str
        A key of ``changed``: the region asks when an answer announces that the data of this key
        changed (``update(..., changed=on)``). Not empty, without whitespace or a comma, as it is
        part of a trigger; anything else is a ``ValidationError`` when the ``Refresh`` is made.
    """

    endpoint: Address
    on: Annotated[str, Verifier(verified_key)]


def region(
    *children: Child,
    id: str | Target,  # noqa: A002
    label: str | None = None,
    live: Literal["polite", "assertive", "off"] = "polite",
    refresh: Refresh | None = None,
) -> Node:
    """The element a request swaps into, announced when its content changes.

    Use it where an answer lands: the ``target`` of a ``search``, the list a filter replaces, the
    place a form or an action writes its result. The ``id`` is what the request points at (a
    ``Target`` or its text). A ``live`` region of ``"polite"`` (the default) or ``"assertive"``
    has its changes read by assistive technology, so the user hears what came; ``"off"`` writes no
    ``aria-live``. A ``label`` names it as a ``role="region"`` landmark; without one it is a plain
    ``div``, as a region needs a name to be one.

    With a ``refresh`` the region keeps itself up to date: when an answer announces that the data
    of ``refresh.on`` changed, it sends a ``GET`` to ``refresh.endpoint``, which answers with
    ``update`` and the region again, with this ``id`` (a view whose function writes the region).
    A newer change replaces a request which is still running, whose answer would be stale, and
    the region is marked busy while one runs.
    """
    if live not in ("polite", "assertive", "off"):
        raise MarkupError(f"Unknown live mode: {live!r}")

    return htmx.div(
        *children,
        id=element_id(id, what="Region id"),
        role="region" if label is not None else None,
        aria_label=optional_name(label, what="A region label"),
        aria_live=None if live == "off" else live,
        hx_get=None if refresh is None else address_for(refresh.endpoint, "get"),
        hx_trigger=None if refresh is None else on_changed(refresh.on),
        hx_sync=None if refresh is None else SYNC_REPLACE,
    )


def spacer() -> Node:
    """An empty item of an ``hstack`` which takes the free space - what follows it is at the end."""
    return htmx.div(aria_hidden=True, css=_SPACER)
