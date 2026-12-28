import re
from collections.abc import Callable, Iterable, MutableSequence, Sequence
from difflib import SequenceMatcher
from typing import Annotated, Final, assert_never

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import SCROLL_CUE
from paive.components._base import (
    CHEVRON_DOWN,
    CHEVRON_END,
    SUCCESS_PAINT,
    TEXT_STYLES,
    accessible_name,
    focus_ring,
    optional_name,
    refuse_unused,
)
from paive.components._data import TABLE_WRAP
from paive.components._layout import MUTED, VISUALLY_HIDDEN
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx
from paive.texts import DiffGutter, Texts, checked_text

_COLUMNS: Final = 5
_FOLDED_MINIMUM: Final = 2
_GAP: Final = 2
# a pair of lines which share less than this is marked whole, not word by word
_SIMILAR: Final = 0.5
# a pair of lines longer than this, in tokens, is marked whole - comparing them word by word costs
# more than a page can afford
_MAX_TOKENS: Final = 500
_TOKENS: Final = re.compile(r"\s+|\w+|[^\w\s]")
_REMOVED_GLYPH: Final = "\N{MINUS SIGN}"
_ADDED_GLYPH: Final = "+"
_CHANGED_GLYPH: Final = "~"
# a changed word over the fill of its line: the colour of its kind at 20%
_WORD_TINT: Final = 20


def _tinted(token: str) -> str:
    return f"color-mix(in srgb, var(--pv-{token}) {_WORD_TINT}%, transparent)"


# the frame of the table: the surface, an edge and rounded corners, around what scrolls
_FRAME: Final = htmx.style(
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius-md)",
)
_DIFF: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    width="100%",
    border_collapse="collapse",
    table_layout="auto",
    when={
        " th": {
            "height": "2rem",
            "padding": "0 0.75rem",
            # not a border: a collapsed one would give its half pixel to the first row
            "box-shadow": "inset 0 -1px 0 var(--pv-border)",
            "text-align": "left",
            "vertical-align": "middle",
            "font-weight": 500,
            "color": "var(--pv-muted)",
            "white-space": "nowrap",
        },
        " td": {"vertical-align": "top"},
        # a fold is closed until its details open - no script, the rows follow the toggle. The
        # grammar of the selectors has no ``:not`` within ``:has``, so the rows are hidden by their
        # own style and shown by the open details before them (the rule is inverted for that)
        " tbody:has(details[open]) + tbody": {"display": "table-row-group"},
        # a changed word: a stronger tint of its line, and not by the tint alone - an underline
        # for what was added, a line through what was removed, in the color of their kind. The
        # underline is the darker green of a text on a tint, as the marker of an added line
        " ins": {
            "background": _tinted("ok"),
            "border-radius": "2px",
            "text-decoration": "underline",
            "text-decoration-color": SUCCESS_PAINT.text,
        },
        " del": {
            "background": _tinted("bad"),
            "border-radius": "2px",
            "text-decoration": "line-through",
            "text-decoration-color": "var(--pv-bad)",
        },
    },
)
# a line is 22px tall: the 20px of its text and a pixel above and below
_TEXT: Final = htmx.style(
    TEXT_STYLES["code-medium"],
    width="50%",
    vertical_align="top",
    padding="1px 0.75rem 1px 0.5rem",
    white_space="pre-wrap",
    overflow_wrap="anywhere",
)
# the old numbers, the markers and the new numbers: tight, apart from the text, on the fill of
# their line. The numbers are 40px wide and right aligned, the markers 16px
_GUTTER: Final = htmx.style(
    TEXT_STYLES["code-medium"],
    vertical_align="top",
    width="2.5rem",
    padding="1px 0.5rem 1px 0",
    white_space="nowrap",
    text_align="right",
    font_variant_numeric="tabular-nums",
    color="var(--pv-muted)",
)
_MARKER: Final = htmx.style(width="1rem", padding_inline="0", text_align="center")
# the marks, bolder: a removed line in the darker red of a text on its tint, an added one in the
# darker green. A changed line has both sides, so its mark is not the colour of either
_REMOVED_MARK: Final = htmx.style(color="var(--pv-bad-soft-text)", font_weight=600)
_ADDED_MARK: Final = htmx.style(color=SUCCESS_PAINT.text, font_weight=600)
_CHANGED_MARK: Final = htmx.style(font_weight=600)
# the rows of a fold, until its details open
_FOLDED_ROWS: Final = htmx.style(display="none")
# the side of a line which is not there
_VOID: Final = htmx.style(background="var(--pv-bg)")
_PLAIN_FILL: Final = htmx.style(background="transparent")
_REMOVED_FILL: Final = htmx.style(background="var(--pv-bad-soft)")
_ADDED_FILL: Final = htmx.style(background="var(--pv-ok-soft)")
_FOLD: Final = htmx.style(
    padding=0,
    background="var(--pv-bg)",
    color="var(--pv-accent-fg)",
    when={
        " details > summary": {
            "display": "flex",
            "align-items": "center",
            "gap": "0.5rem",
            "height": "1.5rem",
            "padding": "0 1rem",
            "font-family": "var(--pv-font)",
            "text-decoration": "underline",
            "cursor": "pointer",
            "list-style": "none",
        },
        # a native marker differs by browser - the chevron is drawn, and turns when the details open
        " details > summary::before": {
            "content": '""',
            "flex": "none",
            "width": "0.4rem",
            "height": "0.4rem",
            "border-inline-end": "2px solid currentcolor",
            "border-bottom": "2px solid currentcolor",
            "transform": CHEVRON_END,
        },
        " details[open] > summary::before": {"transform": CHEVRON_DOWN},
        " details > summary:focus-visible": {
            **focus_ring(-2),
        },
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _FRAME,
    _DIFF,
    _TEXT,
    _GUTTER,
    _MARKER,
    _REMOVED_MARK,
    _ADDED_MARK,
    _CHANGED_MARK,
    _FOLDED_ROWS,
    _VOID,
    _PLAIN_FILL,
    _REMOVED_FILL,
    _ADDED_FILL,
    _FOLD,
)


class _Same(State):
    old_no: int
    new_no: int
    text: str


class _Removed(State):
    old_no: int
    text: str


class _Added(State):
    new_no: int
    text: str


class _Kept(State):
    text: str


class _Marked(State):
    text: str


# a part of a line: what stays, or what is marked as changed
type _Part = _Kept | _Marked


def _text_of(parts: Sequence[_Part]) -> str:
    return "".join(part.text for part in parts)


def _verified_sides(
    value: tuple[Sequence[_Part], Sequence[_Part]],
) -> tuple[Sequence[_Part], Sequence[_Part]]:
    # a line which is the same on both sides is not a change
    if _text_of(value[0]) == _text_of(value[1]):
        raise ValueError("A changed line differs between its sides")

    return value


class _Changed(State):
    old_no: int
    new_no: int
    # the parts of the line before and after
    sides: Annotated[tuple[Sequence[_Part], Sequence[_Part]], Verifier(_verified_sides)]


def _verified_hidden(value: Sequence[_Same]) -> Sequence[_Same]:
    # a fold which hides a line or none is not worth its row
    if len(value) < _FOLDED_MINIMUM:
        raise ValueError(f"A fold hides at least {_FOLDED_MINIMUM} lines")

    return tuple(value)


class _Fold(State):
    rows: Annotated[Sequence[_Same], Verifier(_verified_hidden)]


type _Row = _Same | _Removed | _Added | _Changed | _Fold


def _joined(parts: Iterable[tuple[str, bool]]) -> Sequence[_Part]:
    # neighbours of one kind are one span
    joined: MutableSequence[tuple[str, bool]] = []
    for text, changed in parts:
        if not text:
            continue

        if joined and joined[-1][1] == changed:
            joined[-1] = (joined[-1][0] + text, changed)

        else:
            joined.append((text, changed))

    # changed spans with nothing but whitespace unchanged between them are one span
    merged: MutableSequence[tuple[str, bool]] = []
    for part in joined:
        if (
            len(merged) >= _GAP
            and part[1]
            and merged[-1][0].isspace()
            and not merged[-1][1]
            and merged[-2][1]
        ):
            gap, before = merged.pop(), merged.pop()
            merged.append((before[0] + gap[0] + part[0], True))

        else:
            merged.append(part)

    return tuple(_Marked(text=text) if changed else _Kept(text=text) for text, changed in merged)


def _marked(old: str, new: str) -> tuple[Sequence[_Part], Sequence[_Part]]:
    old_tokens: Sequence[str] = _TOKENS.findall(old)
    new_tokens: Sequence[str] = _TOKENS.findall(new)
    if len(old_tokens) > _MAX_TOKENS or len(new_tokens) > _MAX_TOKENS:
        return _joined(((old, True),)), _joined(((new, True),))

    # whitespace never anchors a match: it is everywhere, and would make the search slow
    matcher: SequenceMatcher[str] = SequenceMatcher(str.isspace, old_tokens, new_tokens)
    # lines which share little are marked whole - a line of marks is no more readable than none
    if matcher.quick_ratio() < _SIMILAR or matcher.ratio() < _SIMILAR:
        return _joined(((old, True),)), _joined(((new, True),))

    old_parts: MutableSequence[tuple[str, bool]] = []
    new_parts: MutableSequence[tuple[str, bool]] = []
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        changed: bool = tag != "equal"
        old_parts.append(("".join(old_tokens[old_start:old_end]), changed))
        new_parts.append(("".join(new_tokens[new_start:new_end]), changed))

    return _joined(old_parts), _joined(new_parts)


def _rows(old: Sequence[str], new: Sequence[str]) -> Sequence[_Same | _Removed | _Added | _Changed]:
    rows: MutableSequence[_Same | _Removed | _Added | _Changed] = []
    # lines of whitespace never anchor a match, whatever repeats is left to the default
    for tag, old_start, old_end, new_start, new_end in SequenceMatcher(
        lambda line: not line.strip(), old, new
    ).get_opcodes():
        if tag == "equal":
            rows.extend(
                _Same(old_no=old_start + offset + 1, new_no=new_start + offset + 1, text=text)
                for offset, text in enumerate(old[old_start:old_end])
            )
            continue

        paired: int = min(old_end - old_start, new_end - new_start)
        for offset in range(paired):
            old_no, new_no = old_start + offset + 1, new_start + offset + 1
            old_line, new_line = old[old_start + offset], new[new_start + offset]
            # junk lines and popular ones are not matched, and may be paired with their own copy
            if old_line == new_line:
                rows.append(_Same(old_no=old_no, new_no=new_no, text=old_line))

            else:
                rows.append(
                    _Changed(old_no=old_no, new_no=new_no, sides=_marked(old_line, new_line))
                )

        for number in range(old_start + paired, old_end):
            rows.append(_Removed(old_no=number + 1, text=old[number]))

        for number in range(new_start + paired, new_end):
            rows.append(_Added(new_no=number + 1, text=new[number]))

    return rows


def _folded(rows: Sequence[_Same | _Removed | _Added | _Changed], context: int) -> Sequence[_Row]:
    folded: MutableSequence[_Row] = []
    start: int = 0
    while start < len(rows):
        if not isinstance(rows[start], _Same):
            folded.append(rows[start])
            start += 1
            continue

        end: int = start
        while end < len(rows) and isinstance(rows[end], _Same):
            end += 1

        # the context is kept on the sides which touch a change
        before: int = context if start > 0 else 0
        after: int = context if end < len(rows) else 0
        run: Sequence[_Same] = tuple(row for row in rows[start:end] if isinstance(row, _Same))
        if len(run) - before - after >= _FOLDED_MINIMUM:
            folded.extend(run[:before])
            folded.append(_Fold(rows=run[before : len(run) - after]))
            folded.extend(run[len(run) - after :])

        else:
            folded.extend(run)

        start = end

    return folded


def _parts(parts: Sequence[_Part], mark: Callable[[str], Node]) -> Sequence[Child]:
    return tuple(mark(part.text) if isinstance(part, _Marked) else part.text for part in parts)


def _number(number: int | None, fill: Style) -> Node:
    return htmx.td(str(number) if number is not None else None, css=[_GUTTER, fill])


def _marker(glyph: str, word: str, look: Style, fill: Style) -> Node:
    return htmx.td(
        htmx.span(glyph, aria_hidden=True),
        htmx.span(word, css=VISUALLY_HIDDEN),
        css=[_GUTTER, _MARKER, look, fill],
    )


def _text_cell(children: Sequence[Child] | None, fill: Style) -> Node:
    if children is None:
        return htmx.td(css=_VOID)

    return htmx.td(children, css=[_TEXT, fill])


def _line(
    old_children: Sequence[Child] | None,
    old_no: int | None,
    marker: Node,
    new_no: int | None,
    new_children: Sequence[Child] | None,
    *,
    old_fill: Style,
    new_fill: Style,
) -> Node:
    # each side is filled by the kind of its own line: a changed one is red before and green after
    return htmx.tr(
        _text_cell(old_children, old_fill),
        _number(old_no, old_fill),
        marker,
        _number(new_no, new_fill),
        _text_cell(new_children, new_fill),
    )


def _row_node(
    row: _Same | _Removed | _Added | _Changed, *, added: str, removed: str, changed: str
) -> Node:
    match row:
        case _Same():
            return _line(
                (row.text,),
                row.old_no,
                htmx.td(css=[_GUTTER, _MARKER]),
                row.new_no,
                (row.text,),
                old_fill=_PLAIN_FILL,
                new_fill=_PLAIN_FILL,
            )

        case _Removed():
            return _line(
                (row.text,),
                row.old_no,
                _marker(_REMOVED_GLYPH, removed, _REMOVED_MARK, _REMOVED_FILL),
                None,
                None,
                old_fill=_REMOVED_FILL,
                new_fill=_PLAIN_FILL,
            )

        case _Added():
            return _line(
                None,
                None,
                _marker(_ADDED_GLYPH, added, _ADDED_MARK, _ADDED_FILL),
                row.new_no,
                (row.text,),
                old_fill=_PLAIN_FILL,
                new_fill=_ADDED_FILL,
            )

        case _Changed():
            return _line(
                _parts(row.sides[0], htmx.del_),
                row.old_no,
                _marker(_CHANGED_GLYPH, changed, _CHANGED_MARK, _REMOVED_FILL),
                row.new_no,
                _parts(row.sides[1], htmx.ins),
                old_fill=_REMOVED_FILL,
                new_fill=_ADDED_FILL,
            )

        case _:
            assert_never(row)


def _body(rows: Sequence[Node]) -> Node:
    return htmx.tbody(rows)


def _hidden_body(rows: Sequence[Node]) -> Node:
    return htmx.tbody(rows, css=_FOLDED_ROWS)


def _lines(text: str) -> Sequence[str]:
    # only line endings split a text - not the form feed, the separators of paragraphs and the
    # rest of what ``splitlines`` takes for one
    if not text:
        return ()

    lines: Sequence[str] = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def text_diff(
    old: str,
    new: str,
    *,
    label: str | None = None,
    old_label: str | None = None,
    new_label: str | None = None,
    context: int | None = 3,
    same: str | None = None,
    folded: str | None = None,
    added_text: str | None = None,
    removed_text: str | None = None,
    changed_text: str | None = None,
    gutter: DiffGutter | None = None,
) -> Node:
    """Two texts side by side, line by line - what was removed, added and changed between them.

    The lines of ``old`` stand on the left, those of ``new`` on the right, the numbers of both
    between them with a marker of the change (a minus sign removed, ``+`` added, ``~`` changed) and
    a word for assistive technology. In a changed line the changed words are marked, as
    ``del`` on the left and ``ins`` on the right; a line which shares little with its pair, or
    which is longer than 500 tokens (words, runs of whitespace and punctuation marks), is marked
    whole, with no word marks. Lines are compared by their text, a line which moved is a removed
    and an added one.

    Only ``\\n``, ``\\r\\n`` and ``\\r`` end a line, and one at the end of a text does not start
    another: texts which differ only in their line endings or in a final newline render
    ``same``. A form feed or a Unicode line separator stays within its line.

    Parameters
    ----------
    old : str
        The text before.
    new : str
        The text after.
    label : str | None
        Names the diff and makes it a region reachable by keyboard, which scrolls.
    old_label : str | None
        The heading of the column of ``old``.
    new_label : str | None
        The heading of the column of ``new``.
    context : int | None
        How many unchanged lines are kept around a change, the others fold into a row which opens
        them. A run is folded only when it hides at least two lines. ``None`` shows every line.
    same : str | None
        What is shown instead of the table when the texts are equal.
    folded : str | None
        The text of a fold; ``{count}`` is the number of lines it hides.
    added_text : str | None
        The word for assistive technology of an added line.
    removed_text : str | None
        The word for assistive technology of a removed line.
    changed_text : str | None
        The word for assistive technology of a changed line.
    gutter : DiffGutter | None
        The visually hidden headings of the three columns between the texts: the numbers of
        ``old``, the markers, the numbers of ``new``.

    Raises
    ------
    MarkupError
        When ``context`` is negative, ``folded`` uses a placeholder other than ``{count}``, or
        ``folded`` is given with ``context=None`` - nothing is folded then, so nothing shows it.
    """
    texts: Texts = state_of(Texts)
    old_label = accessible_name(
        texts.text_diff_old_label if old_label is None else old_label,
        what="The old column of a diff",
    )
    new_label = accessible_name(
        texts.text_diff_new_label if new_label is None else new_label,
        what="The new column of a diff",
    )
    label = optional_name(label, what="A diff label")
    same = texts.text_diff_same if same is None else same
    refuse_unused("folded", folded, context is not None, needs="a context")
    folded = texts.text_diff_folded if folded is None else folded
    added = texts.text_diff_added_text if added_text is None else added_text
    removed = texts.text_diff_removed_text if removed_text is None else removed_text
    changed = texts.text_diff_changed_text if changed_text is None else changed_text
    gutter = texts.text_diff_gutter if gutter is None else gutter
    if context is not None and context < 0:
        raise MarkupError("The context of a diff is not negative")

    checked_text(folded, frozenset({"count"}))

    rows: Sequence[_Same | _Removed | _Added | _Changed] = _rows(_lines(old), _lines(new))
    if all(isinstance(row, _Same) for row in rows):
        return htmx.p(same, css=MUTED)

    shown: Sequence[_Row] = rows if context is None else _folded(rows, context)
    bodies: MutableSequence[Node] = []
    group: MutableSequence[Node] = []
    for row in shown:
        if not isinstance(row, _Fold):
            group.append(_row_node(row, added=added, removed=removed, changed=changed))
            continue

        if group:
            bodies.append(_body(group))
            group = []

        bodies.append(
            htmx.tbody(
                htmx.tr(
                    htmx.td(
                        htmx.details(htmx.summary(folded.format(count=len(row.rows)))),
                        colspan=_COLUMNS,
                        css=_FOLD,
                    )
                )
            )
        )
        bodies.append(
            _hidden_body(
                [
                    _row_node(hidden, added=added, removed=removed, changed=changed)
                    for hidden in row.rows
                ]
            )
        )

    if group:
        bodies.append(_body(group))

    return htmx.div(
        htmx.table(
            htmx.thead(
                htmx.tr(
                    htmx.th(old_label, scope="col"),
                    htmx.th(htmx.span(gutter.old, css=VISUALLY_HIDDEN), scope="col"),
                    htmx.th(htmx.span(gutter.change, css=VISUALLY_HIDDEN), scope="col"),
                    htmx.th(htmx.span(gutter.new, css=VISUALLY_HIDDEN), scope="col"),
                    htmx.th(new_label, scope="col"),
                )
            ),
            bodies,
            css=_DIFF,
        ),
        css=[TABLE_WRAP, _FRAME],
        data={SCROLL_CUE: ""},
        role="region" if label is not None else None,
        aria_label=label,
        tabindex=0 if label is not None else None,
    )
