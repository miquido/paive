import json
from collections.abc import Iterable, Mapping, MutableSequence, MutableSet, Sequence, Set
from itertools import islice
from typing import Annotated, Final, Literal, cast

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import (
    COPY_CODE,
    SCROLL_CUE,
    SELECTION,
    SELECTION_ALL,
    SELECTION_CLEAR,
    SELECTION_KEPT,
    SELECTION_ROW,
    SELECTION_SCOPE,
)
from paive.components._base import (
    CHEVRON_DOWN,
    CHEVRON_END,
    MARK_ACCENT,
    NARROW,
    PANEL_BACKGROUND,
    STATE_MOTION,
    SUCCESS_PAINT,
    TEXT_STYLES,
    Action,
    ActionAttributes,
    Requested,
    Target,
    Variant,
    accessible_name,
    focus_ring,
    named,
    optional_name,
    own_id,
    refuse_unused,
    requested,
    selectable_key,
)
from paive.components._buttons import action_attributes, button_styles, copy_row
from paive.components._fields import CHECKBOX
from paive.components._icons import IconName, icon
from paive.components._layout import MUTED
from paive.markup import Child, JsonValue, MarkupError, Node, Style, Styles, htmx
from paive.markup._values import is_json_sequence, readable_json
from paive.texts import Texts, checked_text, is_blank

type SortOrder = Literal["ascending", "descending", "none"]
type SelectionScope = Literal["shown", "all"]

# the deepest tree json_view draws: every level is two elements, and a page holds a few around
_MAX_JSON_DEPTH: Final = 40

# a region which scrolls is also the containing block of what is positioned inside it (the visually
# hidden texts of the cells): an absolutely positioned child of a scrolled-out cell would otherwise
# reach beyond the region and widen the scroll of the whole page
TABLE_WRAP: Final = htmx.style(position="relative", overflow_x="auto", max_width="100%")
TABLE: Final = htmx.style(
    # the label of a button in a cell does not wrap on a phone: the table scrolls
    {**TEXT_STYLES["paragraph-medium"], "--pvi-button-wrap": "nowrap"},
    width="100%",
    border_collapse="collapse",
    when={
        " th": {
            **TEXT_STYLES["paragraph-small"],
            "padding": "0.4375rem 0.625rem",
            "border-bottom": "1px solid var(--pv-border)",
            "text-align": "start",
            "vertical-align": "middle",
            "font-weight": 600,
            "color": "var(--pv-muted)",
            "white-space": "nowrap",
        },
        " td": {
            "padding": "0.4375rem 0.625rem",
            "border-bottom": "1px solid var(--pv-border)",
            "vertical-align": "middle",
        },
        # the head of a row, the first cell of each when asked for: the look of a cell, not of a
        # column head
        " tbody th": {
            **TEXT_STYLES["paragraph-medium"],
            "font-weight": 500,
            "color": "var(--pv-text)",
            "vertical-align": "middle",
            "white-space": "normal",
        },
        # a rule of the table beats the class of a numeric head, so the head is marked as well
        " th[data-numeric]": {"text-align": "end"},
        # the hover is grey and the selection and the current row are tinted, so the two never
        # look alike: a current row keeps its tint under the pointer
        " tbody tr": {"transition": STATE_MOTION},
        ' tbody tr:not([aria-current="true"]):hover': {"background": "var(--pv-fill-ghost-hover)"},
        ' tr[aria-current="true"]': {"background": "var(--pv-accent-soft)"},
        # not by colour alone: a bar at the start of the row, whichever way the line runs - a
        # shadow has no logical side, so the bar is a pseudo-element on the start edge of the cell
        ' tr[aria-current="true"] > :first-child': {"position": "relative"},
        ' tr[aria-current="true"] > :first-child::before': {
            "content": '""',
            "position": "absolute",
            "inset-block": 0,
            "inset-inline-start": 0,
            "width": "3px",
            "background": MARK_ACCENT,
        },
    },
)
# a table with a selection: a row selected for the bulk actions - the checked box tells it, the
# color only helps
_SELECTABLE: Final = htmx.style(
    when={
        ' tbody tr:has(input[data-selection="row"]:checked)': {
            "background": "var(--pv-accent-soft)"
        },
    },
)
# the cell of the checkboxes of a selection: as narrow as the box
_SELECT_CELL: Final = htmx.style(width="1%")
# a checkbox of a selection is the ``CHECKBOX`` of the fields - its 16px box stands on a target of
# at least 24px whatever the root size (WCAG 2.5.8) - as a block, so it adds no line to its cell
_SELECT_INPUT: Final = htmx.style(display="block")
# the bar of the bulk actions: the count, the buttons, the clear button. A button without a
# selection is ``aria-disabled`` - the flat disabled look of a button, it keeps the focus, and the
# client script drops its request
_BULK: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.5rem",
    padding_block="0.5rem",
)
_BULK_COUNT: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"], margin=0, margin_inline_end="0.5rem", color="var(--pv-muted)"
)
_NUMERIC: Final = htmx.style(text_align="end", font_variant_numeric="tabular-nums")
# the button of a sortable column head: it looks like the head, with the focus ring and a target of
# at least 24px (WCAG 2.5.8)
_SORT: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    gap="0.25rem",
    min_height="24px",
    padding=0,
    font="inherit",
    color="inherit",
    cursor="pointer",
    background="transparent",
    border=0,
    transition=STATE_MOTION,
    when={
        ":hover": {"color": "var(--pv-text)"},
        ":focus-visible": focus_ring(2),
        '[class~="htmx-request"]': {"cursor": "progress", "opacity": 0.7},
    },
)
_CODE: Final = htmx.style(
    TEXT_STYLES["code-medium"],
    margin=0,
    padding="0.75rem 1rem",
    white_space="pre-wrap",
    overflow_wrap="anywhere",
    max_height="24rem",
    overflow="auto",
    background=PANEL_BACKGROUND,
    border_radius="var(--pv-radius-md)",
    when={":focus-visible": focus_ring(2)},
)

# the block and the row of its copy button and the message which follows it: the block keeps the
# full width of a plain one, the row sits under it at the start. The row stays after the block in
# the document - the client script takes the text from the element before it, and the focus reaches
# the button after the text
_CODE_COPYABLE: Final = htmx.style(display="grid", gap="0.25rem", min_width=0)

# the chevron of what opens in place - a branch of a json_view, its fold, the data of a chart:
# drawn, as a native marker differs by browser, pointing to the end, and down where it is open
# (``_OPEN``, the selector of an element whose parent is open)
CHEVRON: Final[Mapping[str, str]] = {
    "content": '""',
    "flex": "none",
    "width": "0.4rem",
    "height": "0.4rem",
    "color": "var(--pv-muted)",
    "border-inline-end": "2px solid currentcolor",
    "border-bottom": "2px solid currentcolor",
    "transform": CHEVRON_END,
}
CHEVRON_OPEN: Final[Mapping[str, str]] = {"transform": CHEVRON_DOWN}
_OPEN: Final = ":where([open] > *)"

# the rows are 24px tall and indent by 16px a level; a row which opens has a chevron of 14px, a leaf
# the room of one, so keys and values line up
# a value too long for the rest of the line goes under its key, which keeps its width, so neither is
# squeezed to a few characters a line in a narrow view. A row is as wide as the view at any depth,
# as are its hover and its focus ring: its own padding moves it, by the ``_JSON_INDENT`` which the
# members around it set for their depth (``_JSON_INDENTS``)
_JSON_INDENT: Final = "--pvi-json-indent"


def _json_indented(room: str, /) -> str:
    return f"calc(var({_JSON_INDENT}, 0rem) + {room})"


_JSON_ROW_LOOK: Final = {
    "display": "flex",
    "flex-wrap": "wrap",
    "align-items": "baseline",
    "gap": "0.375rem",
    # a target of at least 24px whatever the root size (WCAG 2.5.8)
    "min-height": "24px",
    "padding-block": "0.125rem",
    "border-radius": "var(--pv-radius-sm)",
}
_JSON_VIEW: Final = htmx.style(
    TEXT_STYLES["code-medium"],
    padding="0.5rem",
    max_height="24rem",
    overflow="auto",
    background=PANEL_BACKGROUND,
    border_radius="var(--pv-radius-md)",
    when={":focus-visible": focus_ring(2)},
)
# the summary of an object or an array: the chevron, then its key and size
_JSON_BRANCH: Final = htmx.style(
    _JSON_ROW_LOOK,
    cursor="pointer",
    list_style="none",
    padding_inline_start=_json_indented("0rem"),
    when={
        "::before": {
            **CHEVRON,
            "margin-inline": "calc((14px - 0.4rem) / 2)",
            "align-self": "center",
        },
        f"{_OPEN}::before": CHEVRON_OPEN,
        ":hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":focus-visible": focus_ring(-2),
    },
)
_JSON_INDENTS: Final[Sequence[Style]] = tuple(
    htmx.style({_JSON_INDENT: f"{depth}rem"}) for depth in range(1, _MAX_JSON_DEPTH + 1)
)
# the members beyond ``max_items`` open in place from a link, whose chevron after it tells whether
# they are open; the rows keep the indent of their siblings
_JSON_FOLD: Final = htmx.style(
    _JSON_ROW_LOOK,
    cursor="pointer",
    list_style="none",
    padding_inline_start=_json_indented("1.25rem"),
    color="var(--pv-accent-fg)",
    text_decoration="underline",
    when={
        "::after": {**CHEVRON, "align-self": "center"},
        f"{_OPEN}::after": CHEVRON_OPEN,
        ":hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":focus-visible": focus_ring(-2),
    },
)
# a leaf is a key and its value, which wraps where it must - it stands where the key of a row which
# opens does, after the room of a chevron
_JSON_ROW: Final = htmx.style(
    _JSON_ROW_LOOK,
    overflow_wrap="anywhere",
    padding_inline_start=_json_indented("1.25rem"),
    when={":hover": {"background": "var(--pv-fill-ghost-hover)"}},
)
# the key and its colon keep their width, only the value shrinks and wraps; the colon, and an index
# of an array, are muted, a key has its own colour
_JSON_PAIR: Final = htmx.style(flex="none", color="var(--pv-muted)")
# a key shows no quotes, but they are in the text, so what is selected and copied stays JSON: each
# is one character of the monospace font wide, which the margin takes back and the clip hides
_JSON_KEY: Final = htmx.style(
    display="inline-block",
    margin_inline="-1ch",
    clip_path="inset(0 1ch)",
    color="var(--pv-accent-fg)",
)
# the size of an object or an array, and what stands in for the members beyond the ceiling
_JSON_SIZE: Final = htmx.style(TEXT_STYLES["code-small"], color="var(--pv-muted)")
_JSON_MORE: Final = htmx.style(
    TEXT_STYLES["code-small"],
    padding_inline_start=_json_indented("1.25rem"),
    color="var(--pv-muted)",
)
# the type is told by the form as well as by the color: quotes, a word, digits. The green is the
# darker one of a text on a tint, which is readable on the page as well; the number is the warning
# color, the nearest the tokens have to the yellow of the design
_JSON_STRING: Final = htmx.style(
    color=SUCCESS_PAINT.text, white_space="pre-wrap", overflow_wrap="anywhere"
)
_JSON_NUMBER: Final = htmx.style(color="var(--pv-warn)", font_variant_numeric="tabular-nums")
_JSON_LITERAL: Final = htmx.style(color="var(--pv-muted)", font_style="italic")
# the name is the small muted label of the design, the value the text of the page
_KEY_NAME: Final = {
    **TEXT_STYLES["paragraph-small"],
    "font-weight": 500,
    "color": "var(--pv-muted)",
    "overflow-wrap": "anywhere",
}
_KEY_VALUES: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="grid",
    grid_template_columns="minmax(8rem, 12rem) minmax(0, 1fr)",
    gap="0.4rem 1rem",
    margin=0,
    # the name is smaller than the value: both sit on the baseline of the first line of the row,
    # not the top of their cells
    align_items="baseline",
    when={
        " > dt": _KEY_NAME,
        " > dd": {"margin": 0, "min-width": 0, "overflow-wrap": "anywhere"},
    },
    media={
        NARROW: {"grid-template-columns": "minmax(0, 1fr)", "gap": "0.1rem"},
    },
)
# side by side, a pair under its name - as many columns as fit
_KEY_VALUES_COLUMNS: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="grid",
    grid_template_columns="repeat(auto-fit, minmax(12rem, 1fr))",
    gap="0.75rem 1.5rem",
    margin=0,
    when={
        " > div": {"display": "grid", "gap": "0.1rem", "align-content": "start", "min-width": 0},
        " dt": _KEY_NAME,
        " dd": {"margin": 0, "min-width": 0, "overflow-wrap": "anywhere"},
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    TABLE_WRAP,
    TABLE,
    _NUMERIC,
    _SELECTABLE,
    _SELECT_CELL,
    _SELECT_INPUT,
    _BULK,
    _BULK_COUNT,
    _SORT,
    _CODE,
    _CODE_COPYABLE,
    _JSON_VIEW,
    _JSON_BRANCH,
    _JSON_INDENTS,
    _JSON_FOLD,
    _JSON_ROW,
    _JSON_PAIR,
    _JSON_KEY,
    _JSON_SIZE,
    _JSON_MORE,
    _JSON_STRING,
    _JSON_NUMBER,
    _JSON_LITERAL,
    _KEY_VALUES,
    _KEY_VALUES_COLUMNS,
)
# how many rows json_view draws inside its folds, at every depth together: a page holds the thousand
# a reader may still scroll through, and a fold per level would multiply them with the depth. The
# members past them stay the plain text of their count
_MAX_JSON_FOLDED: Final = 1000


def _verified_cells(value: Sequence[Child]) -> Sequence[Child]:
    # a str is a sequence of strs - it would become a cell for every character
    if isinstance(value, str):
        raise ValueError("Cells have to be a sequence of children, not a text")

    return tuple(value)


class ColumnSort(State):
    """The sorting of a column of ``table``: the request which sorts it, and how it is sorted now.

    Parameters
    ----------
    action : Action
        What the head of the column sends when it is activated - the server answers with the table
        sorted the other way (usually into an element around it).
    order : SortOrder
        How the rows are sorted by this column at the moment: ``ascending`` or ``descending``
        (the head carries ``aria-sort`` and a chevron) or ``none`` - not sorted by this column,
        which writes neither.
    """

    action: Action
    order: SortOrder = "none"


class Column(State):
    """A column of ``table`` - its name, whether it holds numbers, and whether it can be sorted.

    Parameters
    ----------
    name : str
        Heading of the column.
    numeric : bool
        Aligned to the right, for numbers.
    sort : ColumnSort | None
        Makes the head a button which sends ``sort.action``, and says in ``aria-sort`` and a
        decorative chevron how the table is sorted by the column. ``None`` for a column which
        cannot be sorted.
    """

    name: str
    numeric: bool = False
    sort: ColumnSort | None = None


def _verified_row_key(value: str | None) -> str | None:
    if value is None:
        return None

    try:
        return selectable_key(value, what="Row key")

    except MarkupError as exc:
        raise ValueError(f"Invalid row key: {exc}") from exc


def _verified_row_id(value: str | Target | None) -> str | Target | None:
    try:
        own_id(value, what="Row id")

    except MarkupError as exc:
        raise ValueError(f"Invalid row id: {exc}") from exc

    return value


class Row(State):
    """A row of ``table`` - its cells, and whether it is the current one.

    Parameters
    ----------
    cells : Sequence[Child]
        One child per column.
    current : bool
        Marked as the current one - ``aria-current``, and a bar at its start besides the color.
    data : Mapping[str, str] | None
        ``data-*`` attributes of the row.
    key : str | None
        Identifies the row for the selection of the table - what its checkbox sends, and a part of
        the ids of the checkbox and of the first cell. Required where the table has a
        ``Selection``; unique in the table; only letters, digits, ``-`` and ``_``.
    id : str | Target | None
        The ``id`` of the row element, by the one rule of ids - so an answer can name the row
        (``Remove(target=...)``). Unique in the page.
    """

    cells: Annotated[Sequence[Child], Verifier(_verified_cells)]
    current: bool = False
    data: Mapping[str, str] | None = None
    key: Annotated[str | None, Verifier(_verified_row_key)] = None
    id: Annotated[str | Target | None, Verifier(_verified_row_id)] = None


def _verified_selection_name(value: str) -> str:
    if is_blank(value):
        raise ValueError("The name of a selection must not be empty")

    return value


def _verified_selected_keys(value: Set[str]) -> Set[str]:
    # the same rule as ``Row.key``: a key which no row could have is a mistake of the caller
    for key in value:
        try:
            selectable_key(key, what="Selected key")

        except MarkupError as exc:
            raise ValueError(f"Invalid selected key: {exc}") from exc

    return value


class Selection(State):
    """The selection of the rows of a ``table``, for the bulk actions of a ``bulk_actions`` bar.

    Every selected row is sent as ``name=<key>``: a repeated key, which ``read_form_values`` reads
    as a sequence and ``bind_form`` as a ``Sequence[str]`` field. A form of the server reads at
    most 1000 fields, so a bulk action refuses more keys than that.

    Parameters
    ----------
    form : Target
        The ``id`` of the ``bulk_actions`` form: the checkboxes belong to it by their ``form``
        attribute, wherever they are in the page.
    name : str
        The name under which each selected key is sent.
    selected : Set[str]
        The keys selected as the page is rendered, each a valid ``Row.key`` (letters, digits, ``-``
        and ``_``). A key with no row shown is written as a hidden
        input of the same form, so a selection which reaches beyond the rows shown (another page,
        a filter) is kept by the server alone, without a script.
    scope : SelectionScope
        What the client script does with the selected keys whose rows are gone when the table is
        replaced (sorted, filtered, paged): ``shown`` drops them, ``all`` keeps them as hidden
        inputs.
    """

    form: Target
    name: Annotated[str, Verifier(_verified_selection_name)] = "selected"
    selected: Annotated[Set[str], Verifier(_verified_selected_keys)] = frozenset()
    scope: SelectionScope = "shown"


class BulkAction(State):
    """A button of ``bulk_actions``: what it says, and the request it sends with the selection.

    Parameters
    ----------
    label : str
        What the button says.
    action : Action
        The request. ``POST``, ``PUT`` and ``PATCH`` send the whole form of the bar, which holds
        every selected key; ``GET`` and ``DELETE`` do not send a form, so the ``include`` of the
        action gets the selected keys added.
    variant : Variant
        Look of the button.
    icon : IconName | None
        An icon before the label, decoration - the label says what the button does.
    """

    label: Annotated[str, Verifier(named("A bulk action label"))]
    action: Action
    variant: Variant = "secondary"
    icon: IconName | None = None


_SORT_ICONS: Final[Mapping[SortOrder, Literal["chevron-up", "chevron-down"] | None]] = {
    "ascending": "chevron-up",
    "descending": "chevron-down",
    "none": None,
}


def _sort_button(column: Column, sort: ColumnSort, /) -> Node:
    # the order is told by ``aria-sort`` of the head, so the chevron is decoration. In a column of
    # numbers, aligned to the right, the chevron comes first: the label ends on the edge of the
    # numbers
    chevron = _SORT_ICONS[sort.order]
    shown: Node = None if chevron is None else icon(chevron, size="small")
    # a blank head is fine for a column of actions, not for the button which sorts by it
    label: str = accessible_name(column.name, what="The name of a sortable column")
    return htmx.button(
        *((shown, label) if column.numeric else (label, shown)),
        type="button",
        css=_SORT,
        **action_attributes(sort.action),
    )


def _numeric_styles(columns: Sequence[Column], /) -> Sequence[Style | None]:
    return tuple(_NUMERIC if column.numeric else None for column in columns)


def _row_header(
    cell: Child,
    numeric: Sequence[Style | None],
    index: int,
    id: str | None,  # noqa: A002
    /,
) -> Node:
    style: Style | None = numeric[index] if index < len(numeric) else None
    return htmx.th(
        cell, id=id, scope="row", css=style, data={"numeric": ""} if style is not None else None
    )


def _shown_rows(
    rows: Iterable[Row | Sequence[Child]], columns: Sequence[Column], selection: Selection | None, /
) -> Sequence[Row]:
    shown: Sequence[Row] = tuple(row if isinstance(row, Row) else Row(cells=row) for row in rows)
    if columns and any(len(row.cells) != len(columns) for row in shown):
        raise MarkupError(f"Every row of the table needs {len(columns)} cells")

    if selection is None:
        return shown

    keys: MutableSet[str] = set()
    for position, row in enumerate(shown, start=1):
        if row.key is None:
            raise MarkupError(
                f"Row {position} of a table with a selection has no key - every row needs a "
                "Row(key=...), a bare sequence of cells has none"
            )

        if row.key in keys:
            raise MarkupError(f"Two rows of the table have the key {row.key!r}")

        keys.add(row.key)

    return shown


def _selection_cell_id(selection: Selection, key: str, /) -> str:
    return f"{selection.form.id}-cell-{key}"


def _row_node(
    row: Row,
    numeric: Sequence[Style | None],
    *,
    row_headers: bool,
    selection: Selection | None,
    select_label: str,
) -> Node:
    first_id: str | None = (
        None if selection is None or row.key is None else _selection_cell_id(selection, row.key)
    )
    cells: Sequence[Node] = tuple(
        _row_header(cell, numeric, index, first_id if index == 0 else None)
        if row_headers and index == 0
        else htmx.td(
            cell,
            id=first_id if index == 0 else None,
            css=numeric[index] if index < len(numeric) else None,
        )
        for index, cell in enumerate(row.cells)
    )
    box: Node = None
    if selection is not None and row.key is not None:
        own: str = f"{selection.form.id}-row-{row.key}"
        box = htmx.td(
            htmx.input(
                type="checkbox",
                id=own,
                name=selection.name,
                value=row.key,
                form=selection.form.id,
                checked=row.key in selection.selected,
                # "Select" and then the name of the row: the first cell, which the checkbox is
                # not in
                aria_label=select_label,
                aria_labelledby=f"{own} {first_id}" if row.cells else None,
                data={SELECTION: SELECTION_ROW},
                css=[CHECKBOX, _SELECT_INPUT],
            ),
            css=_SELECT_CELL,
        )

    return htmx.tr(
        box,
        cells,
        id=own_id(row.id, what="Row id"),
        aria_current="true" if row.current else None,
        data=row.data,
    )


def _body_rows(
    numeric: Sequence[Style | None],
    shown: Sequence[Row],
    *,
    row_headers: bool,
    selection: Selection | None,
    select_label: str | None,
) -> Sequence[Node]:
    label: str = accessible_name(
        state_of(Texts).table_select_label if select_label is None else select_label,
        what="The select box of a row",
    )
    return tuple(
        _row_node(
            row,
            numeric,
            row_headers=row_headers,
            selection=selection,
            select_label=label,
        )
        for row in shown
    )


def _kept_inputs(selection: Selection, shown: Sequence[Row], /) -> Node:
    # the keys selected whose rows are not here: the same form gets them from hidden inputs
    here: Set[str] = {row.key for row in shown if row.key is not None}
    kept: Sequence[str] = sorted(selection.selected - here)
    if not kept:
        return None

    return htmx.div(
        [
            htmx.input(
                type="hidden",
                name=selection.name,
                value=key,
                form=selection.form.id,
                data={SELECTION: SELECTION_KEPT},
            )
            for key in kept
        ],
        hidden=True,
    )


def _columns_of(head: Sequence[str | Column], /) -> Sequence[Column]:
    return tuple(column if isinstance(column, Column) else Column(name=column) for column in head)


def table(
    head: Sequence[str | Column],
    rows: Iterable[Row | Sequence[Child]],
    *,
    label: str,
    empty: str | None = None,
    row_headers: bool = False,
    selection: Selection | None = None,
    select_label: str | None = None,
    select_all_label: str | None = None,
) -> Node:
    """A table of ``rows`` under the columns ``head`` - scrolling sideways when too wide.

    A column is its name, or a ``Column`` to align numbers to the right and to make it sortable:
    the head of a sortable column is a button sending its ``ColumnSort.action``, with the chevron
    of the direction and ``aria-sort`` on the ``th`` (left out while the order is ``none``). Every
    row has a cell for every column. Without rows it is the ``empty`` text instead (``None``: the
    text of ``Texts``).

    With ``row_headers`` the first cell of every row is a ``th scope="row"``, which names the row
    for a screen reader reading the other cells - for a table whose first column identifies what
    the row is about.

    With a ``selection`` the table has a first column of checkboxes: the head holds one which
    selects every row shown (``select_all_label``, ``None``: the text of ``Texts``; checked when
    all are, partly checked while some are), each row one which is named by ``select_label``
    (``None``: the text of ``Texts``) and the first cell of the row - "Select Fix login bug" - and
    which sends the ``key`` of the row under the name of the selection to the form of the
    ``bulk_actions`` bar. The rows have to be ``Row`` items with a ``key``, unique in the table;
    otherwise it is a ``MarkupError``. ``select_label`` and ``select_all_label`` without a
    ``selection`` are a ``MarkupError`` too, as no checkbox shows them. The keys of
    ``Selection.selected`` with no row here are written as hidden inputs of the same form, within
    the region of the table. Without rows the
    ``empty`` text is all that is shown, and those inputs. The table stays a table - a grid it
    is not, the keyboard is the one of the checkboxes: Tab and Space, Shift with Space or a click
    selecting the range since the last one.

    The table is always within a region which scrolls sideways where it is wider than its place,
    so the page never does (in a browser with scroll-driven animations the region fades at an edge
    with more columns beyond it), and which takes the focus for the keyboard to scroll it. The
    ``label`` names that region (``role="region"``), so it is announced once - the table inside has
    no name of its own. It is required: a focusable region without a name is announced as nothing.
    """
    label = accessible_name(label, what="A table label")
    refuse_unused("select_label", select_label, selection is not None, needs="a selection")
    refuse_unused("select_all_label", select_all_label, selection is not None, needs="a selection")
    columns_: Sequence[Column] = _columns_of(head)
    shown: Sequence[Row] = _shown_rows(rows, columns_, selection)
    if selection is not None and not columns_:
        raise MarkupError("A table with a selection needs a head, which holds its select-all box")

    if not shown:
        message: Node = htmx.p(state_of(Texts).table_empty if empty is None else empty, css=MUTED)
        kept: Node = None if selection is None else _kept_inputs(selection, shown)
        return message if kept is None else htmx.fragment(message, kept)

    numeric: Sequence[Style | None] = _numeric_styles(columns_)
    select_all: str = accessible_name(
        state_of(Texts).table_select_all_label if select_all_label is None else select_all_label,
        what="The select-all box of a table",
    )
    return htmx.div(
        htmx.table(
            htmx.thead(
                htmx.tr(
                    None
                    if selection is None
                    else htmx.th(
                        htmx.input(
                            type="checkbox",
                            form=selection.form.id,
                            checked=all(row.key in selection.selected for row in shown),
                            aria_label=select_all,
                            data={SELECTION: SELECTION_ALL},
                            css=[CHECKBOX, _SELECT_INPUT],
                        ),
                        scope="col",
                        css=_SELECT_CELL,
                    ),
                    [
                        htmx.th(
                            column.name
                            if column.sort is None
                            else _sort_button(column, column.sort),
                            scope="col",
                            aria_sort=None
                            if column.sort is None or column.sort.order == "none"
                            else column.sort.order,
                            css=numeric[index],
                            data={"numeric": ""} if numeric[index] is not None else None,
                        )
                        for index, column in enumerate(columns_)
                    ],
                )
            )
            if columns_
            else None,
            htmx.tbody(
                _body_rows(
                    numeric,
                    shown,
                    row_headers=row_headers,
                    selection=selection,
                    select_label=select_label,
                )
            ),
            css=TABLE if selection is None else [TABLE, _SELECTABLE],
        ),
        None if selection is None else _kept_inputs(selection, shown),
        css=TABLE_WRAP,
        data={SCROLL_CUE: ""},
        # a region which scrolls is reached by keyboard only when it takes the focus (so always,
        # the table may be wider than the screen), and one without a name is announced as nothing -
        # so it is always a named region. The name is on the region only: on the table too it
        # would be announced twice
        role="region",
        aria_label=label,
        tabindex=0,
    )


def table_rows(
    head: Sequence[str | Column],
    rows: Iterable[Row | Sequence[Child]],
    *,
    row_headers: bool = False,
    selection: Selection | None = None,
    select_label: str | None = None,
) -> Node:
    """The rows of a ``table`` alone (``tr`` elements), for an answer which adds rows to it.

    For a fragment which ``load_more`` (``container="tr"``) or another request places at the end
    of the ``tbody`` of a table: the same ``head`` and options as ``table`` give the same cells
    and the same checkboxes. The checkbox of a row is checked where its key is in
    ``Selection.selected``, so rows which arrive for a selection which is meant to take them are
    given it; the select-all box of the table turns partly checked by itself. Every row has a
    cell for every column, and with a ``selection`` a ``Row`` with a unique ``key``, as for
    ``table``; the keys of the rows already in the table are not known here. ``select_label``
    ``None`` is the text of ``Texts`` of ``table`` (``table_select_label``).

    Raises
    ------
    MarkupError
        When ``select_label`` is given without a ``selection`` - there is no checkbox to name.
    """
    refuse_unused("select_label", select_label, selection is not None, needs="a selection")
    columns_: Sequence[Column] = _columns_of(head)
    shown: Sequence[Row] = _shown_rows(rows, columns_, selection)
    return htmx.fragment(
        _body_rows(
            _numeric_styles(columns_),
            shown,
            row_headers=row_headers,
            selection=selection,
            select_label=select_label,
        )
    )


def _bulk_action_attributes(action: BulkAction, form: str, /) -> ActionAttributes:
    sent: Action = action.action
    # found once, for the method and for the attributes
    request: Requested = requested(sent)
    # a form is sent by every method but these: the selected keys are then asked for by name
    if request.method in ("get", "delete"):
        selector: str = f'[form="{form}"]'
        sent = sent.updating(
            include=selector if sent.include is None else f"{selector}, {sent.include}"
        )

    return action_attributes(sent, sent=request)


def bulk_actions(
    *actions: BulkAction,
    selection: Selection,
    label: str | None = None,
    status: str | None = None,
    clear_label: str | None = None,
) -> Node:
    """The bar of the bulk actions of a ``table`` with a ``selection``: a count and the buttons.

    It is the form whose ``id`` is ``selection.form.id``, to which the checkboxes of the table
    belong. The ``status`` (``None``: the text of ``Texts``) is formatted with the ``count`` of
    the keys selected, and written in a polite status which is there from the start - word it so
    that it reads right for one and for many ("Selected: 3"). Every ``BulkAction`` sends its
    request with the keys as a repeated ``selection.name``: a ``POST``, ``PUT`` or ``PATCH`` sends
    the form, a ``GET`` or ``DELETE`` has the checkboxes added to its ``include``. A form of the
    server holds at most 1000 fields - ``read_form_values`` refuses more, so one action takes at
    most that many rows.

    While nothing is selected the buttons are ``aria-disabled`` - not ``disabled``, so they keep
    the focus and the bar its size - and the client script drops their requests. A clear button
    (``clear_label``, ``None``: the text of ``Texts``) unselects every row, the ones not shown
    included. The count and the buttons follow the checkboxes as they change, and start from the
    keys of ``selection.selected``. After a request of the bar which succeeded the selection is not
    put back on what the server answered: that page is what stands, so answer a bulk action with
    the table again, without the keys which were acted on. A bar which the answer did not replace
    (it is outside the swapped table) has its kept inputs removed and its rows unchecked, so the
    keys which were acted on are not sent again.
    """
    texts: Texts = state_of(Texts)
    label = accessible_name(
        texts.bulk_actions_label if label is None else label, what="A bulk actions label"
    )
    status = texts.bulk_actions_status if status is None else status
    clear_label = accessible_name(
        texts.bulk_actions_clear_label if clear_label is None else clear_label,
        what="The clear button of bulk actions",
    )
    checked_text(status, frozenset({"count"}))

    if not actions:
        raise MarkupError("The bulk actions need at least one action")

    count: int = len(selection.selected)
    idle: bool | None = True if count == 0 else None
    form: str = selection.form.id
    buttons: Sequence[Node] = tuple(
        htmx.button(
            None if item.icon is None else icon(item.icon, size="small"),
            item.label,
            type="button",
            aria_disabled=idle,
            css=button_styles(item.variant, "small", False),
            **_bulk_action_attributes(item, form),
        )
        for item in actions
    )
    return htmx.form(
        htmx.p(status.format(count=count), role="status", css=_BULK_COUNT),
        buttons,
        htmx.button(
            clear_label,
            type="button",
            aria_disabled=idle,
            css=button_styles("ghost", "small", False),
            data={SELECTION: SELECTION_CLEAR},
        ),
        id=form,
        aria_label=label,
        data={SELECTION: status, SELECTION_SCOPE: selection.scope},
        css=_BULK,
    )


def code_block(
    text: str,
    *,
    label: str | None = None,
    language: str | None = None,
    copy: bool = False,
    copy_label: str | None = None,
    copied_label: str | None = None,
) -> Node:
    """Preformatted text - payloads, attributes, code - wrapping long lines.

    A long one scrolls; a ``label`` names it as a region reachable by keyboard. The text is a
    ``code`` element within the ``pre``; a ``language`` is its ``data-language``, which no script
    of paive reads - nothing is highlighted by it, an application may use it for its highlighter.

    With ``copy`` a button under the block copies its text to the clipboard - ``copy_label`` is
    its text and ``copied_label`` what is announced politely once it did (the client script, by
    ``COPY_CODE``); ``None`` is the text of ``Texts`` for either. Where the clipboard is not
    available the text is selected instead, for the user to copy it. Without ``copy`` (the
    default) there is no button, and the block is the ``pre`` alone.

    Raises
    ------
    MarkupError
        When a ``label``, the copy button's text, or the text announced, is blank; when
        ``copy_label`` or ``copied_label`` is given without ``copy=True``.
    """
    refuse_unused("copy_label", copy_label, copy, needs="copy=True")
    refuse_unused("copied_label", copied_label, copy, needs="copy=True")
    # focusable and named only with a label: a region which scrolls without a name is announced as
    # nothing, and a block which fits needs no stop (a ``table`` is always both, its label required)
    block: Node = htmx.pre(
        htmx.code(text, data={"language": language} if language else None),
        css=_CODE,
        role="region" if label is not None else None,
        aria_label=optional_name(label, what="A code block label"),
        tabindex=0 if label is not None else None,
    )
    if not copy:
        return block

    texts: Texts = state_of(Texts)
    if copy_label is None:
        copy_label = texts.code_block_copy_label

    if copied_label is None:
        copied_label = texts.code_block_copied_label

    copy_label = accessible_name(copy_label, what="The copy button of a code block")
    copied_label = accessible_name(copied_label, what="The text announced after a copy")

    # the message is there from the start and empty - a live region is announced when its text
    # changes, not when it appears
    return htmx.div(
        block,
        copy_row(
            htmx.button(
                icon("copy", size="small"),
                copy_label,
                type="button",
                data={COPY_CODE: copied_label},
                css=button_styles("ghost", "small", False),
            )
        ),
        css=_CODE_COPYABLE,
    )


def json_block(value: JsonValue, *, label: str | None = None) -> Node:
    """A value as JSON, indented, in a ``code_block`` - non-ASCII text stays readable.

    Raises
    ------
    MarkupError
        When the value is not JSON - an object of another type, one which holds itself, or a
        number which JSON has no form for (``NaN``, an infinity).
    """
    # no limit of depth: a value which ``parse_json_field`` read is shown again
    text: str = readable_json(value, what="The value")
    return code_block(text, label=label, language="json")


def _json_text(value: str | int | float | bool | None) -> Node:
    # by the form as well as the color: strings quoted, words for the literals, digits
    try:
        text: str = json.dumps(value, ensure_ascii=False, allow_nan=False)

    except ValueError as exc:  # an integer of thousands of digits, NaN or an infinity
        raise MarkupError(f"A number of the JSON value cannot be shown: {exc}") from None

    if value is None or isinstance(value, bool):
        return htmx.span(text, css=_JSON_LITERAL)

    if isinstance(value, str):
        return htmx.span(text, css=_JSON_STRING)

    return htmx.span(text, css=_JSON_NUMBER)


def _json_key(key: str, *, index: bool) -> Node:
    # the colon stays in the text, so a selection copies it, muted by the pair - as few elements as
    # can be, as a large value has tens of thousands of rows
    if index:
        return htmx.span(f"{key}:", css=_JSON_PAIR)

    name: str = json.dumps(key, ensure_ascii=False)
    return htmx.span(htmx.span(name, css=_JSON_KEY), ":", css=_JSON_PAIR)


def _json_children(
    value: JsonValue,
) -> Sequence[tuple[str, JsonValue]] | Iterable[tuple[str, JsonValue]]:
    if isinstance(value, Mapping):
        return ((str(key), item) for key, item in value.items())

    if isinstance(value, Sequence):
        return ((str(index), item) for index, item in enumerate(value))

    raise MarkupError(f"{type(value).__name__} is not a JSON value")


def _json_rows(
    items: Iterable[tuple[str, JsonValue]],
    depth: int,
    *,
    index: bool,
    folded: bool,
    budget: int,
    expanded: int,
    max_items: int,
    max_depth: int,
    more: str,
    truncated: str,
) -> tuple[Sequence[Node], int]:
    # the rows of the members and what is left of the budget of the folds: inside a fold every row
    # takes one of it, before the folds of the value none, and none is drawn once it is spent
    rows: MutableSequence[Node] = []
    for name, item in items:
        if folded:
            if budget == 0:
                break

            budget -= 1

        row, budget = _json_node(
            item,
            _json_key(name, index=index),
            depth,
            folded=folded,
            budget=budget,
            expanded=expanded,
            max_items=max_items,
            max_depth=max_depth,
            more=more,
            truncated=truncated,
        )
        rows.append(row)

    return rows, budget


def _json_node(
    value: JsonValue,
    key: Node,
    depth: int,
    *,
    folded: bool,
    budget: int,
    expanded: int,
    max_items: int,
    max_depth: int,
    more: str,
    truncated: str,
) -> tuple[Node, int]:
    # the row of a value and what is left of the budget of the folds after it; ``folded`` tells a
    # row inside a fold, which the budget is spent on, from one before every fold of the value.
    # The root has no key
    lead: Sequence[Node] = (key, " ") if key else ()
    if value is None or isinstance(value, str | int | float):
        return htmx.div(*lead, _json_text(value), css=_JSON_ROW), budget

    # what json writes as an object or an array: never text or bytes as a list of their parts
    if not (isinstance(value, Mapping) or is_json_sequence(value)):
        raise MarkupError(f"{type(value).__name__} is not a JSON value")

    size = len(value)
    texts: Texts = state_of(Texts)
    if isinstance(value, Mapping):
        words = texts.json_view_one_key if size == 1 else texts.json_view_keys.format(count=size)
        hint = htmx.span(f"{{ {words} }}", css=_JSON_SIZE)
    else:
        words = texts.json_view_one_item if size == 1 else texts.json_view_items.format(count=size)
        hint = htmx.span(f"[ {words} ]", css=_JSON_SIZE)

    if size == 0:
        return htmx.div(*lead, hint, css=_JSON_ROW), budget

    if depth >= max_depth:
        return htmx.div(
            *lead, hint, " ", htmx.span(truncated, css=_JSON_SIZE), css=_JSON_ROW
        ), budget

    # one iterator: the fold takes the members after those listed before it
    children = iter(_json_children(value))
    index = not isinstance(value, Mapping)
    shown, budget = _json_rows(
        islice(children, max_items),
        depth + 1,
        index=index,
        folded=folded,
        budget=budget,
        expanded=expanded,
        max_items=max_items,
        max_depth=max_depth,
        more=more,
        truncated=truncated,
    )
    hidden, budget = _json_rows(
        children,
        depth + 1,
        index=index,
        folded=True,
        budget=budget,
        expanded=expanded,
        max_items=max_items,
        max_depth=max_depth,
        more=more,
        truncated=truncated,
    )
    # the members the budget had no room for are only counted
    left_out: int = size - len(shown) - len(hidden)
    count = htmx.div(more.format(count=left_out), css=_JSON_MORE) if left_out else None
    return htmx.details(
        htmx.summary(*lead, hint, css=_JSON_BRANCH),
        htmx.div(
            shown,
            htmx.details(
                htmx.summary(more.format(count=len(hidden)), css=_JSON_FOLD),
                htmx.div(hidden, count),
            )
            if hidden
            else count,
            css=_JSON_INDENTS[depth],
        ),
        open=depth < expanded,
    ), budget


def json_view(
    value: JsonValue,
    *,
    label: str | None = None,
    expanded: int = 1,
    max_items: int = 200,
    max_depth: int = 32,
    more: str | None = None,
    truncated: str = "\u2026",
) -> Node:
    """A read-only tree of a JSON value: objects and arrays open and close, with their size.

    Every type has its form besides its color: strings are quoted, ``null``, ``true`` and
    ``false`` are written as words, numbers use tabular digits. Keys are monospace and shown without
    their quotes, which a selection still copies; the indexes of an array are muted.

    Parameters
    ----------
    value : JsonValue
        What to show.
    label : str | None
        Names the tree and makes it a region reachable by keyboard, which scrolls.
    expanded : int
        How many levels are open at first - ``1`` opens the value itself, and keeps its members
        closed.
    max_items : int
        How many members of an object or array are listed before the fold: the others are in a
        closed fold which the ``more`` link opens in place. The folds of the whole value hold a
        thousand rows together, at every depth, the first in the order of the value; the members
        beyond them are only counted by the ``more`` text.
    max_depth : int
        How deep the tree reaches, at most 40. A container below it is not drawn, only its size
        and the ``truncated`` text - nothing is refused, so a value of any depth is shown.
    more : str | None
        The link which opens the members beyond ``max_items``; ``{count}`` is their number and the
        only placeholder allowed - a text which cannot be formatted with it is refused. ``None`` is
        the text of ``Texts``.
    truncated : str
        The text which stands in for what lies below ``max_depth``.

    Raises
    ------
    MarkupError
        When a limit is out of range, ``more`` uses a placeholder other than ``{count}``, or the
        value is not JSON.
    """
    if not 1 <= max_depth <= _MAX_JSON_DEPTH or expanded < 0 or max_items < 0:
        raise MarkupError(
            f"The depth of a JSON view is from 1 to {_MAX_JSON_DEPTH}, the limits are not negative"
        )

    if more is None:
        more = state_of(Texts).json_view_more

    checked_text(more, frozenset({"count"}))

    tree, _ = _json_node(
        value,
        "",
        0,
        folded=False,
        budget=_MAX_JSON_FOLDED,
        expanded=expanded,
        max_items=max_items,
        max_depth=max_depth,
        more=more,
        truncated=truncated,
    )
    return htmx.div(
        tree,
        css=_JSON_VIEW,
        role="region" if label is not None else None,
        aria_label=optional_name(label, what="A JSON view label"),
        tabindex=0 if label is not None else None,
    )


class Term(State):
    """A name and its value, the one item of ``key_values``; a name may repeat.

    Parameters
    ----------
    name : str
        The name, written as the ``dt``.
    value : Child
        What it stands for, written as the ``dd``.
    """

    name: str
    value: Child


def key_values(
    *terms: Term,
    layout: Literal["rows", "columns"] = "rows",
) -> Node:
    """Names and their values as a description list.

    With ``rows`` (the default) every name is on the left of its value, in two columns which
    become one on a narrow screen; with ``columns`` the pairs stand side by side, each name over
    its value, as many to a line as fit. The ``terms`` are separate arguments, a ``Term`` each; a
    list in hand is passed with ``*``.

    Raises
    ------
    MarkupError
        When the layout is not one of the two, or a term is not a ``Term``.
    """
    if layout not in ("rows", "columns"):
        raise MarkupError(f"The layout {layout!r} is not rows or columns")

    # the type says so, the caller may not
    if not all(isinstance(term, Term) for term in cast("Sequence[object]", terms)):
        raise MarkupError("Every item is a Term, a name with its value")

    if layout == "columns":
        return htmx.dl(
            [htmx.div(htmx.dt(term.name), htmx.dd(term.value)) for term in terms],
            css=_KEY_VALUES_COLUMNS,
        )

    return htmx.dl(
        [(htmx.dt(term.name), htmx.dd(term.value)) for term in terms],
        css=_KEY_VALUES,
    )
