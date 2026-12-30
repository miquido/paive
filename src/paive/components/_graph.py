import re
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence, Set
from typing import Annotated, Final, Literal, cast

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import (
    GRAPH,
    GRAPH_CANVAS,
    GRAPH_DOWN,
    GRAPH_FAR,
    GRAPH_FIT,
    GRAPH_FOCUS,
    GRAPH_FULL,
    GRAPH_HEAD,
    GRAPH_LAYER,
    GRAPH_LEVEL,
    GRAPH_LINE,
    GRAPH_LINK,
    GRAPH_LINK_LABEL,
    GRAPH_NEAR,
    GRAPH_NODE,
    GRAPH_PATH,
    GRAPH_RIGHT,
    GRAPH_SELECT,
    GRAPH_STEPS,
    GRAPH_TEXT,
    GRAPH_TONE,
    GRAPH_TOOLS,
    GRAPH_VIA,
    GRAPH_VIEW,
    GRAPH_WAYPOINT,
    GRAPH_ZOOM,
    GRAPH_ZOOM_IN,
    GRAPH_ZOOM_OUT,
)
from paive._routing import Address, address_for
from paive.components._base import (
    KEY_TEXT,
    MARK_ACCENT,
    NEUTRAL_EDGE,
    PANEL_FILL,
    TEXT_STYLES,
    TONES,
    Action,
    BadgeTone,
    Size,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    focus_ring,
    morphed_stream,
    named,
    named_or_none,
    own_id,
    picked,
    refuse_live_without_id,
)
from paive.components._buttons import action_attributes, icon_button, split_data
from paive.components._feedback import badge
from paive.components._graph_layout import (
    GraphLayout,
    Slot,
    Waypoint,
    layout,
    waypoint_id,
    waypoints_of,
)
from paive.components._layout import VISUALLY_HIDDEN
from paive.markup import (
    Child,
    Element,
    HxAttributes,
    MarkupError,
    Node,
    Style,
    Styles,
    htmx,
    svg,
)
from paive.texts import Texts, checked_text

type GraphDirection = Literal["down", "right"]  # the values of ``GRAPH_DOWN`` and ``GRAPH_RIGHT``
type GraphLine = Literal["solid", "dashed"]

_WAYPOINT_SIZE: Final = "0.75rem"
_NODE_GAP: Final = "2.5rem"
# the board has 11rem; below 13rem the links between the nodes leave too little room for a label
_NODE_WIDTH: Final = "13rem"
# room between the ranks for the arrows and the labels on them
_RANK_GAP: Final = "4rem"
_RANK_GAP_RIGHT: Final = "6rem"
# how far a waypoint spreads across its rank: a link which skips the rank passes clear of the nodes
_WAYPOINT_SPAN: Final = "2.5rem"

# the markers of what the script draws, as selectors: the root styles them, the script knows no
# class name
_LAYER: Final = f"svg[data-{GRAPH_LAYER}]"
_NODE_PART: Final = f"[data-{GRAPH_NODE}]"
_PATH: Final = f"[data-{GRAPH_PATH}]"
_HEAD: Final = f"[data-{GRAPH_HEAD}]"
_TEXT: Final = f"[data-{GRAPH_TEXT}]"
_STROKES: Final = f":is({_PATH}, {_HEAD})"
_FOCUS: Final = f"[data-{GRAPH_FOCUS}]"
_CANVAS: Final = f"[data-{GRAPH_CANVAS}]"
_NEAR: Final = f"[data-{GRAPH_NEAR}]"
_FAR: Final = f"[data-{GRAPH_FAR}]"
# the button of the title of a node, in the wrapper of the title (a child of the node)
_SELECT: Final = f"> * > [data-{GRAPH_SELECT}]"
# the title buttons of one graph: the last node picked wins over one still on its way
_SYNC_NODES: Final = f"closest [data-{GRAPH}]:replace"
# the ids of the title button of a node, of its status and of its meta line: ``<prefix><node id>``.
# No other id starts with ``-`` - the one rule of ids wants a letter or ``_`` first, and every id a
# component derives starts with the id it was given - so these meet no node id, of this graph or of
# another, and no id of the application; ``#`` selects them as written
_SELECT_ID: Final = "-select-"
_STATUS_ID: Final = "-status-"
_META_ID: Final = "-meta-"
# what is far from the node which is hovered or focused steps back: the nodes and the labels of the
# links to the least opacity at which their texts keep 4.5:1 on the page in both schemes (the tests
# prove it for the texts the library writes), the strokes of the links further
_FAR_TEXT: Final = 0.85
_FAR_STROKE: Final = 0.2

# the root is a positioning context and holds the view, the element which scrolls
# and takes the focus. The layer is drawn by script over the whole scroll area of the view and sits
# behind the canvas, which is positioned too and comes after it. A rank is a row (a column for
# ``right``); the canvas is one column (row) as wide (high) as its longest rank, so that the ranks
# are centred on one axis and a rank wider than the view scrolls from its start
_GRAPH: Final = htmx.style(
    position="relative",
    box_sizing="border-box",
    when={
        f" {_PATH}": {
            "fill": "none",
            "stroke": "var(--pv-border-strong)",
            "stroke-width": "1.5",
            # the line keeps its width at any zoom, or it is gone at 10%
            "vector-effect": "non-scaling-stroke",
        },
        f" {_PATH}[data-{GRAPH_LINE}=dashed]": {"stroke-dasharray": "4 4"},
        f" {_HEAD}": {"fill": "var(--pv-border-strong)", "stroke": "none"},
        f" {_TEXT}": {
            **TEXT_STYLES["paragraph-small"],
            "fill": "var(--pv-muted)",
            "stroke": "var(--pv-bg)",
            "stroke-width": "6",
            "stroke-linejoin": "round",
            "paint-order": "stroke",
            "text-anchor": "middle",
            "dominant-baseline": "central",
        },
        # while a node is hovered or focused, what does not touch it steps back: the script marks
        # the nodes and the parts of its own graph as far, so a graph inside a node is left alone.
        # A far label is muted, not in the colour of its tone, which would not keep 4.5:1 faded;
        # the root marked focused makes the rule win over the one of the tone
        f" {_NODE_PART}{_FAR}": {"opacity": _FAR_TEXT},
        f" {_STROKES}{_FAR}": {"opacity": _FAR_STROKE},
        f"{_FOCUS} {_TEXT}{_FAR}": {"opacity": _FAR_TEXT, "fill": "var(--pv-muted)"},
        f"{_FOCUS} {_PATH}{_NEAR}": {"stroke-width": "2.5"},
    },
)
# the view scrolls, so it takes the focus for the keyboard to scroll it
_GRAPH_VIEW: Final = htmx.style(
    position="relative",
    box_sizing="border-box",
    overflow="auto",
    when={
        f" > {_LAYER}": {
            "position": "absolute",
            "inset-block-start": 0,
            "inset-inline-start": 0,
            "max-width": "none",
            "pointer-events": "none",
        },
        ":focus-visible": focus_ring(2),
    },
)
_GRAPH_CANVAS: Final = htmx.style(
    position="relative",
    box_sizing="border-box",
    display="grid",
    padding="1rem",
)
# the heights of a viewport are fixed, not a limit: fitting the graph needs to know the view
_VIEWPORTS: Final[Mapping[Size, Style]] = {
    "small": htmx.style(height="20rem"),
    "medium": htmx.style(height="32rem"),
    "large": htmx.style(height="max(32rem, 80dvh)"),
}
# the root of a viewport is the frame and the legend under it; the frame, over the first two rows,
# is drawn by ``::before``, and the view fills the second. The canvas is as large as its content,
# which centres it where it is smaller than the view and lets the view scroll where it is larger.
# The toolbar comes first, in its own row in the corner over the view, so it never covers a node and
# Tab reaches it before the nodes
_VIEWPORT: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(0, 1fr)",
    # the third row is the legend, which has none of the height when there is no legend
    grid_template_rows="auto minmax(0, 1fr) auto",
    border_radius="var(--pv-radius-lg)",
    when={
        "::before": {
            "content": '""',
            "grid-area": "1 / 1 / 3",
            "background": PANEL_FILL,
            # an edge for forced-colors mode; an outline, so the view keeps its size
            "outline": "1px solid transparent",
            "outline-offset": "-1px",
            "border-radius": "inherit",
        },
        " > ul": {"grid-area": "3 / 1", "padding": "0.75rem 0 0"},
        # the halo which parts a label from its line is the ground it stands on
        f" {_TEXT}": {"stroke": PANEL_FILL},
    },
)
_VIEWPORT_VIEW: Final = htmx.style(
    grid_area="2 / 1",
    display="flex",
    overscroll_behavior="contain",
    border_radius="inherit",
)
_VIEWPORT_CANVAS: Final = htmx.style(flex="none", margin="auto")
_TOOLS: Final = htmx.style(
    grid_area="1 / 1",
    justify_self="end",
    margin_block_start="0.75rem",
    margin_inline_end="1.25rem",
    display="flex",
    align_items="center",
    gap="0.125rem",
    padding="0.125rem",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius-md)",
    box_shadow="var(--pv-shadow)",
    when={
        # the buttons are 28px, a little above the 24px of a small one
        " button": {"width": "1.75rem", "height": "1.75rem"},
        f" [data-{GRAPH_LEVEL}]": {
            **TEXT_STYLES["paragraph-small"],
            "min-width": "3.25rem",
            "text-align": "center",
            "font-variant-numeric": "tabular-nums",
            "color": "var(--pv-muted)",
        },
    },
)
# the steps of the zoom, in percent: the one source of the rules below and of ``GRAPH_STEPS``,
# which the script reads. The script writes the step as ``GRAPH_ZOOM`` on the root; the child
# combinators keep a graph inside a node from taking the zoom of the one around it
_FULL_ZOOM: Final = int(GRAPH_FULL)
_ZOOM_STEPS: Final[Sequence[int]] = (
    10,
    15,
    20,
    25,
    30,
    40,
    50,
    60,
    70,
    80,
    90,
    100,
    110,
    125,
    150,
    175,
    200,
)
_ZOOM: Final = htmx.style(
    when={
        f'[data-{GRAPH_ZOOM}="{step}"] > [data-{GRAPH_VIEW}] > {_CANVAS}': {
            "zoom": f"{step / 100:g}"
        }
        for step in _ZOOM_STEPS
        if step != _FULL_ZOOM
    },
)
_GRAPH_TONES: Final = htmx.style(
    when={
        selector: {property_: paint.color}
        for tone, (_, paint) in TONES.items()
        if paint is not None
        for selector, property_ in (
            (f" {_PATH}[data-{GRAPH_TONE}={tone}]", "stroke"),
            (f" {_HEAD}[data-{GRAPH_TONE}={tone}]", "fill"),
            (f" {_TEXT}[data-{GRAPH_TONE}={tone}]", "fill"),
        )
    },
)
# for each direction the style of the canvas and the one of a rank: a rank is a row for ``down``
_DIRECTIONS: Final[Mapping[GraphDirection, tuple[Style, Style]]] = {
    GRAPH_DOWN: (
        htmx.style(grid_template_columns="minmax(max-content, 1fr)", row_gap=_RANK_GAP),
        htmx.style(
            display="flex",
            flex_direction="row",
            justify_content="center",
            align_items="center",
            gap=_NODE_GAP,
            when={f" > [data-{GRAPH_WAYPOINT}]": {"width": _WAYPOINT_SPAN}},
        ),
    ),
    GRAPH_RIGHT: (
        htmx.style(
            grid_auto_flow="column",
            grid_auto_columns="max-content",
            grid_template_rows="minmax(max-content, 1fr)",
            column_gap=_RANK_GAP_RIGHT,
        ),
        htmx.style(
            display="flex",
            flex_direction="column",
            justify_content="center",
            align_items="center",
            gap=_NODE_GAP,
            when={f" > [data-{GRAPH_WAYPOINT}]": {"height": _WAYPOINT_SPAN}},
        ),
    ),
}
# a node is a fixed width and the graph scrolls instead of squeezing it; its content stays in normal
# flow (any content), block children are spaced by a margin, and the edge of a hovered one is darker
_NODE: Final = htmx.style(
    position="relative",
    box_sizing="border-box",
    flex="none",
    width=_NODE_WIDTH,
    padding="0.75rem",
    # the script scrolls a node whose title takes the focus into the view with its focus ring
    scroll_margin="0.5rem",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius-md)",
    when={
        ":hover": {"border-color": "var(--pv-border-strong)"},
        " > * + *": {"margin-block-start": "0.5rem"},
        # a click anywhere in a node with an action picks it (the client script)
        f":has({_SELECT})": {"cursor": "pointer"},
        # the node which is current: ``aria-current`` on the button of its title, or on the node
        # itself when it has no action; both rules are more specific than the hover and the line. It
        # keeps its fill and gets a 2px edge: its 1px border and a 1px ring outside it, so nothing
        # moves
        **{
            selector: {
                "border-color": MARK_ACCENT,
                "box-shadow": f"0 0 0 1px {MARK_ACCENT}",
                # forced colours drop the shadow and draw a transparent outline: the second pixel
                "outline": "1px solid transparent",
            }
            for selector in (
                f":has({_SELECT}[aria-current=true])",
                f"{_NODE_PART}[aria-current=true]",
            )
        },
        # the button of the title takes the focus, the ring is drawn round the whole node
        f":has({_SELECT}:focus-visible)": focus_ring(2),
    },
)
# the title of a node with an action is a button which sends it, as the title looks; it is 24px
# high for the size of a target, and its margins take the 4px back, so the node keeps its height
_TITLE_BUTTON: Final = htmx.style(
    display="block",
    box_sizing="border-box",
    width="100%",
    min_height="1.5rem",
    margin_block="-0.125rem",
    padding=0,
    font="inherit",
    color="inherit",
    text_align="start",
    background="transparent",
    border=0,
    cursor="pointer",
    when={":focus-visible": {"outline": "none"}},
)
# a node with a status or a description: the title, the badge and the meta line are the three lines
# of the board, 8px apart by the margin of ``_NODE``
_NODE_TITLE: Final = htmx.style({**TEXT_STYLES["paragraph-medium"], "font-weight": 500})
_NODE_STATUS: Final = htmx.style(display="flex")
_NODE_META: Final = htmx.style(TEXT_STYLES["paragraph-small"], color="var(--pv-muted)")
# a node which is skipped: its text stays as it is, only the edge is dashed
_LINES: Final[Mapping[GraphLine, Style | None]] = {
    "solid": None,
    "dashed": htmx.style(border_style="dashed", border_color=NEUTRAL_EDGE),
}
_LEGEND: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    flex_wrap="wrap",
    gap="0.25rem 1rem",
    margin=0,
    padding="0.5rem 1rem",
    list_style="none",
    color="var(--pv-muted)",
)
_LEGEND_ITEM: Final = htmx.style(display="flex", align_items="center", gap="0.375rem")
# the sample of a link: a path of the root, which the rules of the drawn paths give their colour,
# width and dash
_SAMPLE: Final = htmx.style(flex="none")
_WAYPOINT: Final = htmx.style(
    flex="none",
    width=_WAYPOINT_SIZE,
    height=_WAYPOINT_SIZE,
)

STYLES: Final = Styles.of(
    VISUALLY_HIDDEN,
    _GRAPH,
    _GRAPH_VIEW,
    _GRAPH_CANVAS,
    _VIEWPORTS.values(),
    _VIEWPORT,
    _VIEWPORT_VIEW,
    _VIEWPORT_CANVAS,
    _TOOLS,
    _ZOOM,
    _GRAPH_TONES,
    (style for styles in _DIRECTIONS.values() for style in styles),
    _NODE,
    _TITLE_BUTTON,
    (style for style in _LINES.values() if style is not None),
    _NODE_TITLE,
    _NODE_STATUS,
    _NODE_META,
    _LEGEND,
    _LEGEND_ITEM,
    _SAMPLE,
    _WAYPOINT,
)

_END: Final = "\x00e"
_LABEL: Final = "\x00l"
_PROBES: Final = re.compile(r"(\x00[el])")


def _key(value: str) -> str:
    if KEY_TEXT.fullmatch(value) is None:
        raise ValueError(
            f"A graph node key is 1 to 32 letters, digits, underscores or hyphens, not {value!r}"
        )

    return value


class GraphStatus(State):
    """The status badge of a ``GraphNode``.

    Parameters
    ----------
    text : str
        What the badge says, not blank.
    tone : BadgeTone
        The look of the badge (``info``, the default, ``success``, ``warning``, ``error`` or
        ``accent``).
    """

    text: Annotated[str, Verifier(named("A graph node status"))]
    tone: BadgeTone = "info"


class GraphNode(State):
    """One node of a ``graph``: a container for whatever the application shows.

    Parameters
    ----------
    key : str
        What identifies the node within the graph, and what the links name: 1 to 32 letters,
        digits, underscores or hyphens. It is part of the id of the node (``<graph id>-<key>``),
        which a morphing swap matches the nodes by, so a node keeps its place there. Where a whole
        graph is replaced (``update(view(...))``) only a control with an id of its own gets the
        focus back: derive that id from the key.
    label : str
        The accessible name of the node, not empty - also how a link which leads to it is spoken.
    content : Child
        What the node shows - any node. When ``None`` the node shows its ``label`` as plain text:
        that is the only way the label becomes text of the node, otherwise it is the accessible
        name alone, so say it in the content.
    status : GraphStatus | None
        A badge under the title. With a ``status`` or a ``description`` the node shows its
        ``label`` as the title, then the badge, then the description (a muted line), and the
        ``content`` after them when there is one: the three lines have the same rhythm in every
        node. The status is said in words, never by the colour alone.
    description : str | None
        A short muted line under the badge (or the title), such as what happens next or how long it
        took; not blank when given.
    line : GraphLine
        ``"dashed"`` draws the edge of the node dashed, for a node which is skipped or optional. Its
        text stays as readable as any - it is not a disabled look, the node can still be used - so
        say it in a ``status``.
    action : Action | None
        What picking the node sends: its title (the ``label``) is then a button which sends it,
        shown as the title above the ``content`` - also in a node with neither a ``status`` nor a
        ``description`` - or as the plain text of a node without content. A click anywhere else in
        the node goes to that button, except on a control of its own or while text is selected. The
        handler answers with the graph again, with ``current`` set to the key of the node. When
        ``None``, the default, the node has no button.
    """

    key: Annotated[str, Verifier(_key)]
    label: Annotated[str, Verifier(named("A graph node label"))]
    content: Child = None
    status: GraphStatus | None = None
    description: Annotated[str | None, Verifier(named_or_none("A graph node description"))] = None
    line: GraphLine = "solid"
    action: Action | None = None


class GraphLink(State):
    """One link of a ``graph``: an arrow from the node ``start`` to the node ``end``.

    The arrow is drawn from ``start`` to ``end`` whichever way the layout runs - a link back to an
    earlier node points back. The same pair may be linked more than once.

    Parameters
    ----------
    start : str
        The key of the node the arrow leaves.
    end : str
        The key of the node the arrow points to.
    label : str | None
        A short text drawn on the link, and said with it; not empty when given.
    tone : Tone
        Colours the link (``success``, ``warning``, ``error``); ``info``, the default, is the plain
        look. The colour is no more than a hint - say the meaning in the ``label``.
    line : GraphLine
        ``"dashed"`` for a path which is optional or still pending, ``"solid"`` by default. The
        line is no more than a hint, as the colour of the ``tone`` is - say the meaning in the
        ``label``.
    """

    start: str
    end: str
    label: Annotated[str | None, Verifier(named_or_none("A graph link label"))] = None
    tone: Tone = "info"
    line: GraphLine = "solid"


class GraphLegendItem(State):
    """One entry of the legend of a ``graph``: a sample of a style of link and what it means.

    Parameters
    ----------
    label : str
        What the style means, not blank.
    tone : Tone
        The ``tone`` of the links it describes.
    line : GraphLine
        The ``line`` of the links it describes.
    """

    label: Annotated[str, Verifier(named("A graph legend label"))]
    tone: Tone = "info"
    line: GraphLine = "solid"


class GraphViewport(State):
    """A frame of a fixed height for a ``graph`` too large for its place, with a zoom.

    Parameters
    ----------
    height : Size
        ``"small"`` (20rem), ``"medium"`` (32rem, the default) or ``"large"`` (the greater of 32rem
        and 80% of the height of the window).
    zoom_in_label, zoom_out_label, fit_label : str | None
        The names of the three buttons of the toolbar; the ``Texts`` fields ``graph_zoom_in_label``,
        ``graph_zoom_out_label`` and ``graph_fit_label`` when ``None``. Not blank when given.
    """

    height: Size = "medium"
    zoom_in_label: Annotated[
        str | None, Verifier(named_or_none("The zoom in label of a graph"))
    ] = None
    zoom_out_label: Annotated[
        str | None, Verifier(named_or_none("The zoom out label of a graph"))
    ] = None
    fit_label: Annotated[str | None, Verifier(named_or_none("The fit label of a graph"))] = None


def _spoken(template: str, end: str, label: Node, /) -> Sequence[Node]:
    # the template filled around the label of the link, which is a part of its own: the texts
    # which are the application's are never split, only the ones the template is made of
    pieces: Sequence[str] = _PROBES.split(template.format(end=_END, label=_LABEL))
    parts: MutableSequence[Node] = [
        end if piece == _END else label if piece == _LABEL else piece for piece in pieces if piece
    ]
    if label is not None and _LABEL not in pieces:
        parts.extend((" ", label))

    return parts


def _link(
    link: GraphLink,
    labels: Mapping[str, str],
    waypoints: Sequence[Waypoint],
    text: str,
    labelled_text: str,
    /,
) -> Node:
    marked: Node = (
        None if link.label is None else htmx.span(link.label, data={GRAPH_LINK_LABEL: ""})
    )
    template: str = text if link.label is None else labelled_text
    return htmx.li(
        *_spoken(template, labels[link.end], marked),
        data={
            GRAPH_LINK: link.end,
            GRAPH_VIA: " ".join(waypoint_id(waypoint) for waypoint in waypoints),
            GRAPH_TONE: link.tone,
            GRAPH_LINE: link.line,
        },
    )


def _part_id(prefix: str, node: GraphNode, node_id: str | None, /) -> str | None:
    # the id of the button of the title of a node, or of a part which describes it (the status, the
    # meta line): only a node with an action has the button, and only a node with an id gives one
    return None if node_id is None or node.action is None else f"{prefix}{node_id}"


def _title(node: GraphNode, node_id: str | None, current: bool, /) -> Child:
    # the label, or the button of the title which sends the action of the node; the button has an
    # id of its own, so the focus returns to it after the answer replaced the graph, and it is
    # described by the status and the meta line, which are said with it when it takes the focus
    if node.action is None:
        return node.label

    sent, written = split_data(action_attributes(node.action))
    # the last node picked wins over one still on its way
    sent = cast(HxAttributes, {**sent, "hx_sync": _SYNC_NODES})
    parts: Sequence[str] = [
        part_id
        for prefix, part in ((_STATUS_ID, node.status), (_META_ID, node.description))
        if part is not None and (part_id := _part_id(prefix, node, node_id)) is not None
    ]
    return htmx.button(
        node.label,
        id=_part_id(_SELECT_ID, node, node_id),
        type="button",
        aria_current="true" if current else None,
        aria_describedby=" ".join(parts) or None,
        data={**(written or {}), GRAPH_SELECT: ""},
        css=_TITLE_BUTTON,
        **sent,
    )


def _node(
    node: GraphNode,
    graph_id: str | None,
    current: bool,
    links: Sequence[Node],
    links_label: str,
    /,
) -> Node:
    node_id: str | None = None if graph_id is None else f"{graph_id}-{node.key}"
    title: Child = _title(node, node_id, current)
    body: Sequence[Child]
    if node.status is None and node.description is None and node.action is None:
        body = [node.label if node.content is None else node.content]
    elif node.status is None and node.description is None and node.content is None:
        body = [htmx.div(title)]
    else:
        body = [
            htmx.div(title, css=_NODE_TITLE),
            None
            if node.status is None
            else htmx.div(
                badge(node.status.text, tone=node.status.tone),
                id=_part_id(_STATUS_ID, node, node_id),
                css=_NODE_STATUS,
            ),
            None
            if node.description is None
            else htmx.div(node.description, id=_part_id(_META_ID, node, node_id), css=_NODE_META),
            None if node.content is None else htmx.div(node.content),
        ]
    return htmx.div(
        *body,
        htmx.ul(*links, aria_label=links_label, css=VISUALLY_HIDDEN) if links else None,
        id=node_id,
        role="group",
        # the button of the title says the label of a node with an action: a name of the group
        # too would have it said twice as the button takes the focus
        aria_label=node.label if node.action is None else None,
        # a node without an action is current itself, the button of the title otherwise
        aria_current="true" if current and node.action is None else None,
        data={GRAPH_NODE: node.key},
        css=[_NODE, *picked(_LINES, node.line, "graph node line")],
    )


def _legend(legend: Sequence[GraphLegendItem], links: Sequence[GraphLink], name: str, /) -> Node:
    # the legend is only the styles in use
    used: Set[tuple[Tone, GraphLine]] = {(link.tone, link.line) for link in links}
    items: Sequence[Node] = [
        htmx.li(
            svg.svg(
                svg.line(
                    x1=0,
                    y1=4,
                    x2=28,
                    y2=4,
                    data={GRAPH_PATH: "", GRAPH_TONE: item.tone, GRAPH_LINE: item.line},
                ),
                width=28,
                height=8,
                aria_hidden=True,
                focusable="false",
                css=_SAMPLE,
            ),
            item.label,
            css=_LEGEND_ITEM,
        )
        for item in legend
        if (item.tone, item.line) in used
    ]
    return htmx.ul(*items, aria_label=name, css=_LEGEND) if items else None


def _slot(
    slot: Slot,
    nodes: Mapping[str, Node],
    /,
) -> Node:
    if isinstance(slot, str):
        return nodes[slot]

    return htmx.span(aria_hidden=True, data={GRAPH_WAYPOINT: waypoint_id(slot)}, css=_WAYPOINT)


def _laid_out(
    nodes: Sequence[GraphNode],
    links: Sequence[GraphLink],
    /,
) -> GraphLayout:
    return layout([node.key for node in nodes], [(link.start, link.end) for link in links])


@adopts_id
def graph(
    *nodes: GraphNode,
    links: Sequence[GraphLink] = (),
    label: str,
    id: str | Target | None = None,  # noqa: A002
    direction: GraphDirection = "down",
    live_endpoint: Address | None = None,
    links_label: str | None = None,
    link_text: str | None = None,
    link_labelled_text: str | None = None,
    viewport: GraphViewport | None = None,
    legend: Sequence[GraphLegendItem] = (),
    current: str | None = None,
) -> Node:
    """An interactive display of a directed graph: nodes, which are containers for any content,
    and the arrows between them.

    The application gives the nodes and the links; the layout is the library's. The server puts the
    nodes in ranks - a node comes after the nodes which lead to it, a link which closes a cycle
    does not move anything - and orders each rank to reduce crossings, the same way
    every time for the same graph. ``direction`` is the way the ranks run: ``"down"`` (the default)
    or ``"right"``. A link which spans more than one rank passes through a waypoint in each rank in
    between, a small empty space the arrow runs through. The client script (by ``GRAPH``) then
    draws the arrows over the nodes, with an arrowhead, and the label of a link on it: after every
    swap, when the graph or a node changes size, and once the fonts have loaded. An arrow runs out
    of the far edge of its node (the bottom for ``"down"``, the edge towards the next rank for
    ``"right"``) and into the near edge of the next, along the ranks, with one step across in each
    gap between two ranks and 8px rounded corners; its 8 by 8 arrowhead has its tip on the edge of
    the node. A link back to an earlier node leaves and enters its nodes by a side and runs round
    the nodes between. Links which leave or enter one edge of a node are spread along the middle
    of it, 40px apart where it has room, in the order of the nodes at their other ends, so links
    between the same two nodes run side by side. Hovering or focusing a node steps everything back
    but the node, its neighbours and the links which touch it: the strokes of the other links fade
    far, the other nodes and the labels of their links only as far as their text stays readable
    (4.5:1), the labels muted. A graph is meant for tens of nodes, not thousands: the layout and the
    drawing are made again after every change. The label of a link sits on a straight part of its
    arrow along the ranks, placed clear of the nodes, of each other and, where there is room, of
    other arrows (on its arrow, where it has no straight part, clear of what it can); a halo in the
    colour of the page
    (``--pv-bg``) hides what still passes under one, so a graph on another surface, such as a
    ``card``, shows that halo in the page colour.

    The graph is a ``region`` named ``label``: the view (``GRAPH_VIEW``) which holds its content,
    scrolls where the graph is wider or higher than its place and is reachable by the keyboard, so
    it takes the focus, as ``scroll_area`` does. The root, which keeps the ``id`` and the
    connection of a live graph, has no role. Each node is a ``group`` named by its ``label`` - but
    for a node with an ``action``, whose group has no name, as the button of its title says it.
    What the arrows show is also written as text, which is how it is read to assistive technology: a
    visually hidden list in each node says which nodes its links lead to (and the label of each
    link), words of ``Texts``. It is also the one source the script draws from.

    A graph is replaced whole by ``update(view(...))``, and the script draws it again; the focus
    goes back only to a control of a node which has an id of its own. With ``live_endpoint`` the
    graph itself connects to a server-sent event stream at that address once the page is ready
    (its element carries the connection, so there is no wrapper); each message is the graph again
    - the very same ``ui.graph(...)`` call, with the same ``id`` and the same ``live_endpoint``
    - which is morphed onto it in place, so the element stays, and the nodes (matched by their
    ids) keep what a morph keeps of them. A message must carry ``live_endpoint`` too: one without
    it would take the connection attributes off the root, and htmx closes the connection of an
    element which loses them. A finite stream ends with ``STREAM_END`` and the graph closes it.

    With a ``viewport`` (a ``GraphViewport``) the graph is a frame of a fixed height, on the
    colour of the page and with rounded corners, in which the view scrolls both ways, for a graph
    too large for its place. It opens fitted: zoomed out as far as the whole graph needs to be
    seen (never beyond 100%) - but no further than the step at which every node with an ``action``,
    which a click anywhere in picks, is still 24 by 24 pixels or more; such a graph may scroll at
    its fit - and refitted whenever it is drawn again, as long as the user has not zoomed. A
    toolbar in the corner of the frame, above the view and before it in the order of Tab - never
    over a node - has the buttons to zoom out and in, the zoom as a percentage between them (a
    polite live region), and a button to fit the graph to the view again; a button which can go
    no further is ``aria-disabled`` and does nothing. The zoom goes in steps (10, 15, 20,
    25, 30, 40, 50, 60, 70, 80, 90, 100, 110, 125, 150, 175 and 200 percent) and keeps the place
    under the pointer (the centre of the view for the buttons and the keys) where it is. Ctrl or
    Cmd with the mouse wheel - over the view or the toolbar - and the pinch of a trackpad (as
    WebKit reports it) zoom too, and a plain wheel scrolls; with the focus on the view itself - not
    on a control in a node - ``+`` (or ``=``) zooms in, ``-`` out and ``0`` fits. The strokes of
    the links keep their width at any zoom. The zoom is kept by the script for the graph by its
    ``id``: a graph replaced whole by ``update(view(...))`` or morphed by its stream keeps it (a
    graph with no ``id`` keeps it while its element stays). The buttons are the script's alone,
    without an action. Without a viewport the graph is as high as its content, has no frame, no
    buttons and no zoom.

    A node with an ``action`` (see ``GraphNode``) is picked by the button of its title, reached by
    Tab in the order of the ranks, and by a click anywhere else in it - not on a control of its own
    (a button, a link, a field, a ``summary`` or a ``label``), and not while text is selected. The
    focus ring is drawn round the whole node. The handler answers with the graph again
    (``update(view(...))``) with ``current`` set to the key of the node: its button is
    ``aria-current="true"`` and the node keeps its fill and gets a 2px edge in the accent, its
    size unchanged, so nothing moves; a node without an action which is ``current`` is
    ``aria-current`` itself, drawn the same. The buttons of one graph are synced with ``replace``:
    of several clicks the last one wins. Give the graph an ``id`` (a view gives it one): the button
    of a node then has the id ``-select-<node id>`` (``-select-<id>-<key>``; no id the library
    accepts or derives elsewhere starts with ``-``), and the focus returns to it after the answer
    replaced the graph; and it is described (``aria-describedby``) by the status and the meta line
    of its node, ``-status-<node id>`` and ``-meta-<node id>``, so the three are said together. A
    live graph shows the ``current`` each message sends. A node whose title
    takes the focus is scrolled into the view whole, with its ring.

    A ``legend`` is a list under the frame of the view, outside the zoom: a sample (a short line
    in the colour and the dash of the link) with the label of each item whose ``tone`` and ``line``
    some link of the graph has - the styles no link uses are left out, and so is the whole list
    when none is used. It is named by the ``Texts`` field ``graph_legend_label``.

    Parameters
    ----------
    *nodes : GraphNode
        The nodes, each with a key of its own.
    links : Sequence[GraphLink]
        The links; each names the keys of its two nodes, which must be two different nodes.
    label : str
        The accessible name of the graph, not empty.
    id : str | Target | None
        The identifier of the graph (``str | Target | None``), checked by the one rule of ids.
        Each node gets the id ``<id>-<key>``. Required with ``live_endpoint``, except as the root
        of a view, which gives it its own.
    direction : GraphDirection
        The way the ranks run: ``"down"`` or ``"right"``.
    live_endpoint : Address | None
        Where the stream of the graph is, an address - a path, or a handler or ``Endpoint``
        resolved through the ``routing()`` middleware.
    links_label : str | None
        The name of the hidden list of the links of a node; the ``Texts`` field when ``None``.
    link_text, link_labelled_text : str | None
        What the list says of a link without and with a label - ``{end}``, which both have to use,
        is the label of the node it leads to, ``{label}`` (in the second only) the label of the
        link; the ``Texts`` fields when ``None``. A ``link_labelled_text`` without ``{label}`` is
        followed by the label.
    viewport : GraphViewport | None
        The frame, its height and the names of its buttons; ``None``, the default, is a graph with
        no frame, no zoom and no buttons.
    legend : Sequence[GraphLegendItem]
        What each style of link means; only the ones some link uses are drawn.
    current : str | None
        The key of the node which is picked: it is drawn with an edge in the accent and is
        ``aria-current="true"`` - on the button of its title when it has an ``action``, on the
        node otherwise. A key which no node has is refused.

    Raises
    ------
    MarkupError
        When a key is used by two nodes, a link names a key which is no node or joins a node to
        itself, ``current`` names no node, ``live_endpoint`` is given without ``id``, the label or
        a text is blank, a text uses another placeholder or leaves out ``{end}``, or the direction
        or the height of the viewport is not one of the values, or the tone or the line of a node
        status, a node or a legend item is not one of the values.
    """
    name: str = accessible_name(label, what="A graph label")
    graph_id: str | None = own_id(id, what="Graph id")
    if direction not in _DIRECTIONS:
        raise MarkupError(f"Unknown graph direction: {direction!r}")

    framed: bool = viewport is not None
    heights: Sequence[Style] = (
        [] if viewport is None else picked(_VIEWPORTS, viewport.height, "graph viewport height")
    )
    canvas_style, rank_style = _DIRECTIONS[direction]
    ranked: GraphLayout = _laid_out(nodes, links)
    texts: Texts = state_of(Texts)
    links_label = accessible_name(
        texts.graph_links_label if links_label is None else links_label,
        what="The name of the links of a graph node",
    )
    link_text = checked_text(
        accessible_name(
            texts.graph_link_text if link_text is None else link_text,
            what="The text of a link of a graph",
        ),
        frozenset({"end"}),
        required=frozenset({"end"}),
    )
    link_labelled_text = checked_text(
        accessible_name(
            texts.graph_link_labelled_text if link_labelled_text is None else link_labelled_text,
            what="The text of a labelled link of a graph",
        ),
        frozenset({"end", "label"}),
        required=frozenset({"end"}),
    )

    labels: Mapping[str, str] = {node.key: node.label for node in nodes}
    waypoints: Sequence[Sequence[Waypoint]] = waypoints_of(ranked, len(links))
    leaving: MutableMapping[str, MutableSequence[Node]] = {node.key: [] for node in nodes}
    for position, link in enumerate(links):
        leaving[link.start].append(
            _link(link, labels, waypoints[position], link_text, link_labelled_text)
        )

    if current is not None and current not in labels:
        raise MarkupError(f"The current node {current!r} is not the key of a node of the graph")

    built: Mapping[str, Node] = {
        node.key: _node(node, graph_id, node.key == current, leaving[node.key], links_label)
        for node in nodes
    }
    live_address: str | None = None if live_endpoint is None else address_for(live_endpoint, "get")
    tools: Node = None
    if viewport is not None:
        tools = htmx.div(
            icon_button(
                "minus",
                accessible_name(
                    texts.graph_zoom_out_label
                    if viewport.zoom_out_label is None
                    else viewport.zoom_out_label,
                    what="The zoom out label of a graph",
                ),
                size="small",
                data={GRAPH_ZOOM_OUT: ""},
            ),
            htmx.span(f"{_FULL_ZOOM}%", aria_live="polite", data={GRAPH_LEVEL: ""}),
            icon_button(
                "plus",
                accessible_name(
                    texts.graph_zoom_in_label
                    if viewport.zoom_in_label is None
                    else viewport.zoom_in_label,
                    what="The zoom in label of a graph",
                ),
                size="small",
                data={GRAPH_ZOOM_IN: ""},
            ),
            icon_button(
                "fit",
                accessible_name(
                    texts.graph_fit_label if viewport.fit_label is None else viewport.fit_label,
                    what="The fit label of a graph",
                ),
                size="small",
                data={GRAPH_FIT: ""},
            ),
            data={GRAPH_TOOLS: ""},
            css=_TOOLS,
        )
    root: Element = htmx.div(
        tools,
        htmx.div(
            svg.svg(aria_hidden=True, focusable="false", data={GRAPH_LAYER: ""}),
            htmx.div(
                *(
                    htmx.div(*(_slot(slot, built) for slot in members), css=rank_style)
                    for members in ranked.ranks
                ),
                data={GRAPH_CANVAS: ""},
                css=[_GRAPH_CANVAS, canvas_style, *([_VIEWPORT_CANVAS] if framed else [])],
            ),
            role="region",
            aria_label=name,
            tabindex=0,
            data={GRAPH_VIEW: ""},
            css=[_GRAPH_VIEW, *([_VIEWPORT_VIEW] if framed else [])],
        ),
        _legend(legend, links, texts.graph_legend_label),
        id=graph_id,
        data={GRAPH: direction}
        | ({GRAPH_STEPS: " ".join(str(step) for step in _ZOOM_STEPS)} if framed else {}),
        css=[_GRAPH, _GRAPH_TONES, *([_VIEWPORT, *heights, _ZOOM] if framed else [])],
        **morphed_stream(live_address),
    )
    # inside a view the id comes with the second call, which the view makes with its own when the
    # graph is its root; the view refuses a graph which is not
    if live_address is not None and graph_id is None:
        refuse_live_without_id(root, what="graph")

    return root
