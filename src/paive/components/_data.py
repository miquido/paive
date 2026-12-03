import json
from collections.abc import Iterable, Mapping, MutableSet, Sequence, Set
from itertools import islice
from typing import Annotated, Final, Literal, cast

from haiway import State, Verifier

from paive._context import state_of
from paive.components._base import (
    Action,
    ActionAttributes,
    Requested,
    Target,
    Variant,
    accessible_name,
    named,
    optional_name,
    own_id,
    refuse_unused,
    requested,
    selectable_key,
)
from paive.components._buttons import action_attributes, button_styles
from paive.components._icons import icon
from paive.components._layout import MUTED
from paive.markup import Child, JsonValue, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts, checked_text, is_blank

type SortOrder = Literal["ascending", "descending", "none"]
type SelectionScope = Literal["shown", "all"]

# the ``data-`` attribute (without its prefix) which marks the copy button of a ``code_block``; its
# value is what is announced once the text was copied. The client script reads the same name,
# test_feedback.py keeps them equal
COPY_CODE: Final = "copy-code"

# the ``data-`` attribute (without its prefix) of the parts of a table's row selection. On the
# ``bulk_actions`` form its value is the text of the count (with ``{count}``); on an input it is
# the part it plays - ``row`` (the checkbox of a row), ``all`` (the select-all checkbox), ``kept``
# (a hidden input of a selected key whose row is not shown); on the clear button it is ``clear``.
# The form also carries the scope in ``data-selection-scope``. The client script reads the same
# names, test_selection.py keeps them equal
SELECTION: Final = "selection"
SELECTION_SCOPE: Final = "selection-scope"

# the ``data-`` attribute (without its prefix) of a region which scrolls sideways and shows a fade
# at an edge with more content beyond it; base.css holds the rules (the markup library has no
# ``@property`` or ``@keyframes``)
SCROLL_CUE: Final = "scroll-cue"

# a region which scrolls is also the containing block of what is positioned inside it (the visually
# hidden texts of the cells): an absolutely positioned child of a scrolled-out cell would otherwise
# reach beyond the region and widen the scroll of the whole page
TABLE_WRAP: Final = htmx.style(position="relative", overflow_x="auto", max_width="100%")
TABLE: Final = htmx.style(
    width="100%",
    border_collapse="collapse",
    font_size="0.875rem",
    when={
        " th": {
            "padding": "0.45rem 0.6rem",
            "border-bottom": "1px solid var(--pv-border)",
            "text-align": "left",
            "vertical-align": "bottom",
            "font-weight": 600,
            "color": "var(--pv-muted)",
            "font-size": "0.8rem",
            "white-space": "nowrap",
        },
        " td": {
            "padding": "0.45rem 0.6rem",
            "border-bottom": "1px solid var(--pv-border)",
            "vertical-align": "top",
        },
        # the head of a row, the first cell of each when asked for: the look of a cell, not of a
        # column head
        " tbody th": {
            "font-weight": 500,
            "font-size": "inherit",
            "color": "var(--pv-text)",
            "vertical-align": "top",
            "white-space": "normal",
        },
        # a rule of the table beats the class of a numeric head, so the head is marked as well
        " th[data-numeric]": {"text-align": "right"},
        " tbody tr:hover": {"background": "var(--pv-surface-2)"},
        ' tr[aria-current="true"]': {"background": "var(--pv-accent-soft)"},
        # not by colour alone: a bar at the start of the row
        ' tr[aria-current="true"] > :first-child': {"box-shadow": "inset 3px 0 0 var(--pv-accent)"},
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
# a checkbox of a selection, at least 24px whatever the root size (WCAG 2.5.8)
_SELECT_INPUT: Final = htmx.style(
    display="block",
    width="max(1.5rem, 24px)",
    height="max(1.5rem, 24px)",
    margin=0,
    accent_color="var(--pv-accent)",
    when={":focus-visible": {"outline": "2px solid var(--pv-accent)", "outline-offset": "2px"}},
)
# the bar of the bulk actions: the count, the buttons, the clear button. A button without a
# selection is dimmed by aria-disabled - it keeps the focus, and the client script drops its request
_BULK: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.5rem",
    padding_block="0.5rem",
    when={
        ' button[aria-disabled="true"]': {"cursor": "not-allowed", "opacity": 0.6},
        ' button[aria-disabled="true"]:hover': {"filter": "none"},
    },
)
_BULK_COUNT: Final = htmx.style(
    margin=0, margin_inline_end="0.5rem", font_size="0.875rem", color="var(--pv-muted)"
)
_NUMERIC: Final = htmx.style(text_align="right", font_variant_numeric="tabular-nums")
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
    when={
        ":hover": {"color": "var(--pv-text)"},
        ":focus-visible": {"outline": "2px solid var(--pv-accent)", "outline-offset": "2px"},
        '[class~="htmx-request"]': {"cursor": "progress", "opacity": 0.7},
    },
)
_CODE: Final = htmx.style(
    margin=0,
    padding="0.6rem 0.75rem",
    font_family="var(--pv-mono)",
    font_size="0.8rem",
    white_space="pre-wrap",
    overflow_wrap="anywhere",
    max_height="24rem",
    overflow="auto",
    background="var(--pv-surface-2)",
    border_radius="var(--pv-radius)",
)

# the block and the row of its copy button and the message which follows it: the block keeps the
# full width of a plain one, the row sits under it at the start. The row stays after the block in
# the document - the client script takes the text from the element before it, and the focus reaches
# the button after the text
_CODE_COPYABLE: Final = htmx.style(display="grid", gap="0.35rem", min_width=0)
_CODE_COPY_ROW: Final = htmx.style(
    display="flex",
    justify_self="start",
    align_items="center",
    gap="0.5rem",
    font_size="0.85rem",
    color="var(--pv-muted)",
)

_JSON_VIEW: Final = htmx.style(
    padding="0.6rem 0.75rem",
    font_family="var(--pv-mono)",
    font_size="0.8rem",
    line_height=1.5,
    max_height="24rem",
    overflow="auto",
    background="var(--pv-surface-2)",
    border_radius="var(--pv-radius)",
    when={
        # every row which opens is a target of at least 24px (WCAG 2.5.8) - the text is 18px tall
        " details > summary": {"cursor": "pointer", "min-block-size": "24px"},
        " details > div": {
            "margin-left": "0.4rem",
            "padding-left": "0.9rem",
            "border-left": "1px solid var(--pv-border)",
        },
    },
)
# a leaf is a key and its value, which wraps where it must
_JSON_ROW: Final = htmx.style(overflow_wrap="anywhere")
_JSON_KEY: Final = htmx.style(font_family="var(--pv-mono)", font_weight=500)
# the type is told by the form as well as by the color: quotes, a word, digits
_JSON_STRING: Final = htmx.style(
    color="var(--pv-ok)", white_space="pre-wrap", overflow_wrap="anywhere"
)
_JSON_NUMBER: Final = htmx.style(color="var(--pv-accent)", font_variant_numeric="tabular-nums")
_JSON_LITERAL: Final = htmx.style(color="var(--pv-bad)", font_style="italic", font_weight=600)
_JSON_HINT: Final = htmx.style(color="var(--pv-muted)")
_KEY_VALUES: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(8rem, 14rem) minmax(0, 1fr)",
    gap="0.4rem 1rem",
    margin=0,
    # the name is smaller than the value: both sit on the baseline of the first line of the row,
    # not the top of their cells
    align_items="baseline",
    when={
        " > dt": {"color": "var(--pv-muted)", "font-size": "0.85rem", "overflow-wrap": "anywhere"},
        " > dd": {"margin": 0, "min-width": 0, "overflow-wrap": "anywhere"},
    },
    media={
        "(max-width: 40rem)": {"grid-template-columns": "minmax(0, 1fr)", "gap": "0.1rem"},
    },
)
# side by side, a pair under its name - as many columns as fit
_KEY_VALUES_COLUMNS: Final = htmx.style(
    display="grid",
    grid_template_columns="repeat(auto-fit, minmax(12rem, 1fr))",
    gap="0.75rem 1.5rem",
    margin=0,
    when={
        " > div": {"display": "grid", "gap": "0.1rem", "align-content": "start", "min-width": 0},
        " dt": {"color": "var(--pv-muted)", "font-size": "0.85rem", "overflow-wrap": "anywhere"},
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
    _CODE_COPY_ROW,
    _JSON_VIEW,
    _JSON_ROW,
    _JSON_KEY,
    _JSON_STRING,
    _JSON_NUMBER,
    _JSON_LITERAL,
    _JSON_HINT,
    _KEY_VALUES,
    _KEY_VALUES_COLUMNS,
)
# the deepest tree json_view draws: every level is two elements, and a page holds a few around
_MAX_JSON_DEPTH: Final = 40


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
    """

    label: Annotated[str, Verifier(named("A bulk action label"))]
    action: Action
    variant: Variant = "secondary"


_SORT_ICONS: Final[Mapping[SortOrder, Literal["chevron-up", "chevron-down"] | None]] = {
    "ascending": "chevron-up",
    "descending": "chevron-down",
    "none": None,
}


def _sort_button(name: str, sort: ColumnSort, /) -> Node:
    # the order is told by ``aria-sort`` of the head, so the chevron is decoration
    chevron = _SORT_ICONS[sort.order]
    return htmx.button(
        # a blank head is fine for a column of actions, not for the button which sorts by it
        accessible_name(name, what="The name of a sortable column"),
        None if chevron is None else icon(chevron, size="small"),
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
                data={SELECTION: "row"},
                css=_SELECT_INPUT,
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
        (
            htmx.input(
                type="hidden",
                name=selection.name,
                value=key,
                form=selection.form.id,
                data={SELECTION: "kept"},
            )
            for key in kept
        ),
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
                            data={SELECTION: "all"},
                            css=_SELECT_INPUT,
                        ),
                        scope="col",
                        css=_SELECT_CELL,
                    ),
                    (
                        htmx.th(
                            column.name
                            if column.sort is None
                            else _sort_button(column.name, column.sort),
                            scope="col",
                            aria_sort=None
                            if column.sort is None or column.sort.order == "none"
                            else column.sort.order,
                            css=numeric[index],
                            data={"numeric": ""} if numeric[index] is not None else None,
                        )
                        for index, column in enumerate(columns_)
                    ),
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
    actions: Sequence[BulkAction],
    *,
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
            data={SELECTION: "clear"},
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
    ``code`` element within the ``pre``; a ``language`` is its ``data-language``, nothing is
    highlighted by it.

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
        htmx.div(
            htmx.button(
                copy_label,
                type="button",
                data={COPY_CODE: copied_label},
                css=button_styles("ghost", "small", False),
            ),
            htmx.span(role="status"),
            css=_CODE_COPY_ROW,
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
    try:
        text: str = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)

    except (TypeError, ValueError, RecursionError) as exc:
        raise MarkupError(f"The value is not JSON: {exc}") from None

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
    if index:
        return htmx.span(f"{key}:", css=_JSON_HINT)

    return htmx.span(json.dumps(key, ensure_ascii=False), ":", css=_JSON_KEY)


def _json_children(
    value: JsonValue,
) -> Sequence[tuple[str, JsonValue]] | Iterable[tuple[str, JsonValue]]:
    if isinstance(value, Mapping):
        return ((str(key), item) for key, item in value.items())

    if isinstance(value, Sequence):
        return ((str(index), item) for index, item in enumerate(value))

    raise MarkupError(f"{type(value).__name__} is not a JSON value")


def _is_container(value: object) -> bool:
    return isinstance(value, Mapping | Sequence) and not isinstance(value, bytes | bytearray)


def _json_node(
    value: JsonValue,
    key: Node,
    depth: int,
    *,
    expanded: int,
    max_items: int,
    max_depth: int,
    more: str,
    truncated: str,
) -> Node:
    # the root has no key
    lead: Sequence[Node] = (key, " ") if key else ()
    if value is None or isinstance(value, str | int | float):
        return htmx.div(*lead, _json_text(value), css=_JSON_ROW)

    if not _is_container(value):
        raise MarkupError(f"{type(value).__name__} is not a JSON value")

    size = len(value)
    hint = htmx.span(f"{{{size}}}" if isinstance(value, Mapping) else f"[{size}]", css=_JSON_HINT)
    if size == 0:
        return htmx.div(*lead, hint, css=_JSON_ROW)

    if depth >= max_depth:
        return htmx.div(*lead, hint, " ", htmx.span(truncated, css=_JSON_HINT), css=_JSON_ROW)

    rows: Sequence[Node] = tuple(
        _json_node(
            item,
            _json_key(name, index=not isinstance(value, Mapping)),
            depth + 1,
            expanded=expanded,
            max_items=max_items,
            max_depth=max_depth,
            more=more,
            truncated=truncated,
        )
        for name, item in islice(_json_children(value), max_items)
    )
    return htmx.details(
        htmx.summary(*lead, hint),
        htmx.div(
            rows,
            htmx.div(more.format(count=size - max_items), css=_JSON_HINT)
            if size > max_items
            else None,
        ),
        open=depth < expanded,
    )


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
    ``false`` are written as words, numbers use tabular digits. Keys are monospace; the indexes of
    an array are muted.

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
        How many members of an object or array are listed; the others are the ``more`` text.
    max_depth : int
        How deep the tree reaches, at most 40. A container below it is not drawn, only its size
        and the ``truncated`` text - nothing is refused, so a value of any depth is shown.
    more : str | None
        The text of the members left out; ``{count}`` is their number and the only placeholder
        allowed - a text which cannot be formatted with it is refused. ``None`` is the text of
        ``Texts``.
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

    return htmx.div(
        _json_node(
            value,
            "",
            0,
            expanded=expanded,
            max_items=max_items,
            max_depth=max_depth,
            more=more,
            truncated=truncated,
        ),
        css=_JSON_VIEW,
        role="region" if label is not None else None,
        aria_label=optional_name(label, what="A JSON view label"),
        tabindex=0 if label is not None else None,
    )


class Term(State):
    """A name and its value in ``key_values`` - for a name which repeats, where a mapping cannot.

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
    items: Mapping[str, Child] | Sequence[Term],
    *,
    layout: Literal["rows", "columns"] = "rows",
) -> Node:
    """Names and their values as a description list.

    With ``rows`` (the default) every name is on the left of its value, in two columns which
    become one on a narrow screen; with ``columns`` the pairs stand side by side, each name over
    its value, as many to a line as fit. Pass a mapping, or a sequence of ``Term`` for a name which
    repeats.

    Raises
    ------
    MarkupError
        When the layout is not one of the two, or an item of a sequence is not a ``Term``.
    """
    if layout not in ("rows", "columns"):
        raise MarkupError(f"The layout {layout!r} is not rows or columns")

    terms: Sequence[Term]
    if isinstance(items, Mapping):
        terms = tuple(Term(name=name, value=value) for name, value in items.items())

    else:
        # the type says so, the caller may not
        given = cast("Sequence[object]", tuple(items))
        if not all(isinstance(term, Term) for term in given):
            raise MarkupError("Every item is a Term, a name with its value")

        terms = cast("Sequence[Term]", given)

    if layout == "columns":
        return htmx.dl(
            (htmx.div(htmx.dt(term.name), htmx.dd(term.value)) for term in terms),
            css=_KEY_VALUES_COLUMNS,
        )

    return htmx.dl(
        ((htmx.dt(term.name), htmx.dd(term.value)) for term in terms),
        css=_KEY_VALUES,
    )
