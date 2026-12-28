from collections.abc import Callable, Mapping, Sequence
from typing import Annotated, Final, Literal

from haiway import State, Verifier

from paive.components._base import (
    CHEVRON_DOWN,
    CHEVRON_END,
    HEADINGS,
    MEDIUM,
    TEXT_STYLES,
    Heading,
    Size,
    Target,
    accessible_name,
    adopts_id,
    focus_ring,
    named_child,
    own_id,
    picked,
    plain_name,
)
from paive.components._layout import MUTED, PANEL, Collapse
from paive.markup import Child, MarkupError, Node, Style, Styles, check_identifier, htmx

# the width of the content of a page: ``normal`` is the 72rem the base styles give it
type PageWidth = Literal["normal", "wide", "full"]
type SplitPosition = Literal["start", "end"]
# the title of a screen is its ``h1``, the headings of the parts below it start at ``h2``
type TitleHeading = Literal[1, 2, 3, 4, 5, 6]

# a class on ``main`` outweighs ``body > main`` of base.css whatever the order of the stylesheet
PAGE_WIDTHS: Final[Mapping[PageWidth, Style | None]] = {
    "normal": None,
    "wide": htmx.style(max_width="96rem"),
    "full": htmx.style(max_width="none"),
}

# a heading which is a title of its own block: no margin, the block spaces itself
_TITLE: Final = {"margin": 0}
_SECTION: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(0, 1fr)",
    gap="var(--pv-gap)",
    align_content="start",
)
_SECTION_HEADER: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    justify_content="space-between",
    gap="0.5rem var(--pv-gap)",
    when={" > :first-child": {"flex": "1 1 16rem", "min-width": 0}},
)
_SECTION_TITLES: Final = htmx.style(
    display="grid",
    gap="0.25rem",
    when={" > *": _TITLE},
)
_DISCLOSURE: Final = htmx.style(
    when={
        # a native marker differs by browser - the chevron is drawn, and turns when the details open
        " > summary": {
            **TEXT_STYLES["paragraph-medium"],
            "display": "flex",
            "align-items": "center",
            "gap": "0.75rem",
            "min-height": "2.75rem",
            "padding": "0.4rem 0.25rem",
            "font-weight": 500,
            "cursor": "pointer",
            "list-style": "none",
        },
        " > summary::before": {
            "content": '""',
            "flex": "none",
            "width": "0.5rem",
            "height": "0.5rem",
            "border-inline-end": "2px solid currentcolor",
            "border-bottom": "2px solid currentcolor",
            "transform": CHEVRON_END,
        },
        "[open] > summary::before": {"transform": CHEVRON_DOWN},
        " > summary:hover": {"background": "var(--pv-fill-ghost-hover)"},
        " > summary:active": {"background": "var(--pv-fill-ghost-pressed)"},
        " > summary:focus-visible": {
            **focus_ring(-2),
        },
        # the title of an accordion item is a heading, which reads as the text of the summary
        " > summary > *": {"margin": 0, "font-size": "inherit", "font-weight": "inherit"},
        " > :not(summary)": {"padding": "0.25rem 0.25rem 0.75rem 1.5rem"},
    }
)
_ACCORDION: Final = htmx.style(
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
    overflow="hidden",
    when={" > details + details": {"border-top": "1px solid var(--pv-border)"}},
)
_TOOLBAR: Final = htmx.style(display="flex", flex_wrap="wrap", align_items="center", gap="0.5rem")
_TOOLBAR_END: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.5rem",
    margin_inline_start="auto",
)
_HEADER_BAR: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.5rem var(--pv-gap)",
)
_HEADER_BAR_STICKY: Final = htmx.style(
    position="sticky",
    top=0,
    z_index=10,
    padding="0.75rem 0",
    background="var(--pv-surface)",
    border_bottom="1px solid var(--pv-border)",
)
_HEADER_BAR_TITLES: Final = htmx.style(
    flex="1 1 12rem",
    min_width=0,
    display="grid",
    when={" > *": _TITLE},
)
_HEADER_BAR_ACTIONS: Final = htmx.style(
    display="flex", flex_wrap="wrap", align_items="center", gap="0.5rem"
)
_SIDE_WIDTHS: Final[Mapping[Size, str]] = {
    "small": "14rem",
    "medium": "18rem",
    "large": "24rem",
}
_SPLIT: Final = htmx.style(display="grid", gap="var(--pv-gap)", align_items="start")
# the width of the side pane and the side it sits on
_SPLITS: Final[Mapping[Size, Mapping[SplitPosition, Style]]] = {
    width: {
        "start": htmx.style(grid_template_columns=f"{size} minmax(0, 1fr)"),
        "end": htmx.style(grid_template_columns=f"minmax(0, 1fr) {size}"),
    }
    for width, size in _SIDE_WIDTHS.items()
}
# declared after ``_SPLITS``, so the one column of a narrow screen wins over its columns
_SPLIT_COLLAPSES: Final[Mapping[Collapse, Style | None]] = {
    "never": None,
    "narrow": htmx.style(media={MEDIUM: {"grid-template-columns": "minmax(0, 1fr)"}}),
}

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    (style for style in PAGE_WIDTHS.values() if style is not None),
    MUTED,
    _SECTION,
    _SECTION_HEADER,
    _SECTION_TITLES,
    _DISCLOSURE,
    _ACCORDION,
    _TOOLBAR,
    _TOOLBAR_END,
    _HEADER_BAR,
    _HEADER_BAR_STICKY,
    _HEADER_BAR_TITLES,
    _HEADER_BAR_ACTIONS,
    _SPLIT,
    (style for positions in _SPLITS.values() for style in positions.values()),
    (style for style in _SPLIT_COLLAPSES.values() if style is not None),
)


def _title_element(level: TitleHeading) -> Callable[..., Node]:
    return htmx.h1 if level == 1 else HEADINGS[level]


@adopts_id
def section(
    *children: Child,
    title: str,
    heading_level: Heading = 2,
    description: Child = None,
    actions: Child = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A part of a screen under a ``title``, a heading of the level ``heading_level``.

    The header holds the title with the ``description`` under it and the ``actions`` at the end,
    wrapping on narrow screens. With an ``id`` the section is named by its title (the title has the
    id ``<id>-title``) and is a landmark for assistive technology; without one it is a plain
    ``section``, which is no landmark - a section needs a name to be one.

    Parameters
    ----------
    *children : Child
        The content of the section, below its header.
    title : str
        The heading of the section.
    heading_level : Heading
        The level of the heading, from 2 to 6.
    description : Child
        A line under the title, muted.
    actions : Child
        Controls at the end of the header.
    id : str | Target | None
        The identifier of the section, checked by the one rule of ids (``element_id``).
    """
    section_id: str | None = own_id(id, what="Section id")
    title = accessible_name(title, what="A section title")
    return htmx.section(
        htmx.div(
            htmx.div(
                HEADINGS[heading_level](
                    title, id=f"{section_id}-title" if section_id is not None else None
                ),
                htmx.p(description, css=MUTED) if description is not None else None,
                css=_SECTION_TITLES,
            ),
            actions,
            css=_SECTION_HEADER,
        ),
        *children,
        id=section_id,
        aria_labelledby=f"{section_id}-title" if section_id is not None else None,
        css=_SECTION,
    )


def _disclosure(
    summary: Child,
    children: Sequence[Child],
    *,
    open: bool,  # noqa: A002
    name: str | None,
    heading_level: Heading | None,
    id: str | None,  # noqa: A002
) -> Node:
    if name is not None:
        check_identifier(name, what="Disclosure group name")

    return htmx.details(
        htmx.summary(summary if heading_level is None else HEADINGS[heading_level](summary)),
        *children,
        open=open or None,
        name=name,
        id=id,
        css=_DISCLOSURE,
    )


@adopts_id
def disclosure(
    summary: Child,
    *children: Child,
    open: bool = False,  # noqa: A002
    name: str | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Content which a ``summary`` shows and hides - the native ``details``, no script.

    The summary has a chevron which turns when it is open, a target of at least 40px and a focus
    ring. Disclosures with the same ``name`` are a group of which only one is open: opening one
    closes the others. The ``id`` is the identifier of the element (``str | Target | None``).
    """
    return _disclosure(
        plain_name(summary, what="A disclosure summary"),
        children,
        open=open,
        name=name,
        heading_level=None,
        id=own_id(id, what="Disclosure id"),
    )


class AccordionItem(State):
    """One disclosure of an ``accordion``.

    Parameters
    ----------
    title : Child
        What the summary says.
    content : Child
        What it shows when open.
    open : bool
        Whether it is open when rendered.
    """

    title: Annotated[Child, Verifier(named_child("An accordion item title"))]
    content: Child
    open: bool = False


@adopts_id
def accordion(
    *items: AccordionItem,
    name: str | None = None,
    heading_level: Heading | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Disclosures one above another, divided, in a bordered surface.

    With a ``name`` they are a group of which only one is open - then at most one item can be
    given open. With a ``heading_level`` each title is a heading of that level inside its summary,
    which
    gives the page an outline and navigation by headings. It is not the pattern of WAI-ARIA, which
    puts the button inside the heading, and some screen readers flatten what a summary holds, so
    the level may not be announced there. The ``id`` is the identifier of the element
    (``str | Target | None``).
    """
    if name is not None and sum(item.open for item in items) > 1:
        raise MarkupError("Only one item of an exclusive accordion can be open")

    return htmx.div(
        [
            _disclosure(
                item.title,
                [item.content],
                open=item.open,
                name=name,
                heading_level=heading_level,
                id=None,
            )
            for item in items
        ],
        id=own_id(id, what="Accordion id"),
        css=_ACCORDION,
    )


@adopts_id
def toolbar(
    *children: Child,
    label: str,
    actions: Child = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Controls in a row which wraps, named ``label`` for assistive technology.

    It is a ``role="group"``, not a ``role="toolbar"``: the toolbar pattern promises arrow keys
    between its controls, which this does not do - each control keeps its place in the tab order.
    The ``actions`` are pushed to the end of the row. The ``id`` is the identifier of the element
    (``str | Target | None``).
    """
    return htmx.div(
        *children,
        htmx.div(actions, css=_TOOLBAR_END) if actions is not None else None,
        id=own_id(id, what="Toolbar id"),
        role="group",
        aria_label=accessible_name(label, what="A toolbar label"),
        css=_TOOLBAR,
    )


@adopts_id
def header_bar(
    title: Child,
    *,
    heading_level: TitleHeading = 1,
    leading: Child = None,
    actions: Child = None,
    description: Child = None,
    sticky: bool = False,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """The top bar of a screen: ``leading`` (a back link), the ``title`` with its ``description``,
    and the ``actions`` at the end.

    The title is a heading of the level ``heading_level``, the ``h1`` of the page by default. Inside
    the ``main`` of a page it is no banner landmark. A ``sticky`` bar stays at the top while the
    page scrolls, on the surface with a border below - give the content ``scroll-margin-top`` of its
    height where it is reached by the keyboard, for the bar not to cover what has the focus. It
    sticks only within its parent, so it has to be a direct child of the ``main`` of the page (or
    of another container as tall as the content), not of a short section. The ``id`` is the
    identifier of the bar (``str | Target | None``).
    """
    return htmx.header(
        leading,
        htmx.div(
            _title_element(heading_level)(plain_name(title, what="A header bar title")),
            htmx.p(description, css=MUTED) if description is not None else None,
            css=_HEADER_BAR_TITLES,
        ),
        htmx.div(actions, css=_HEADER_BAR_ACTIONS) if actions is not None else None,
        id=own_id(id, what="Header bar id"),
        css=[_HEADER_BAR, *([_HEADER_BAR_STICKY] if sticky else [])],
    )


@adopts_id
def split_view(
    side_content: Child,
    *content: Child,
    label: str,
    width: Size = "medium",
    position: SplitPosition = "start",
    collapse: Collapse = "narrow",
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Two panes: a side pane of a fixed ``width`` (14, 18 or 24rem), named ``label`` as the
    complementary landmark it is, and the main pane which takes the rest.

    The side pane is on the ``position`` side. The DOM order is the visual one, so the keyboard
    follows what is seen: the side pane comes first only when it is at the start. With
    ``collapse="narrow"`` the panes are one above another under 900px - the order stays. A page
    with a split view wants ``page(..., width="full")``. ``columns`` stays the simple way to lay
    out a narrow column next to the rest. The ``id`` is the identifier of the element
    (``str | Target | None``).
    """
    if width not in _SPLITS:
        raise MarkupError(f"Unknown split view width: {width!r}")

    side: Node = htmx.aside(
        side_content,
        aria_label=accessible_name(label, what="A split view label"),
        css=PANEL,
    )
    main: Node = htmx.div(*content, css=PANEL)
    return htmx.div(
        *((side, main) if position == "start" else (main, side)),
        id=own_id(id, what="Split view id"),
        css=[
            _SPLIT,
            *picked(_SPLITS[width], position, "split view position"),
            *picked(_SPLIT_COLLAPSES, collapse, "split view collapse"),
        ],
    )
