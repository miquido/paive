import re
import time

import pytest

from paive.components import STYLES, ui
from paive.components._diff import (
    _ADDED_FILL,  # pyright: ignore[reportPrivateUsage]
    _ADDED_MARK,  # pyright: ignore[reportPrivateUsage]
    _DIFF,  # pyright: ignore[reportPrivateUsage]
    _FOLDED_ROWS,  # pyright: ignore[reportPrivateUsage]
    _FRAME,  # pyright: ignore[reportPrivateUsage]
    _REMOVED_FILL,  # pyright: ignore[reportPrivateUsage]
    _REMOVED_MARK,  # pyright: ignore[reportPrivateUsage]
    _Changed,  # pyright: ignore[reportPrivateUsage]
    _columns,  # pyright: ignore[reportPrivateUsage]
    _Fold,  # pyright: ignore[reportPrivateUsage]
    _Kept,  # pyright: ignore[reportPrivateUsage]
    _Marked,  # pyright: ignore[reportPrivateUsage]
    _Same,  # pyright: ignore[reportPrivateUsage]
    text_diff,
)
from paive.components._diff import STYLES as DIFF_STYLES
from paive.markup import MarkupError, Style, render
from paive.texts import DiffGutter
from tests._helpers import contrast, scheme_values
from tests._mixes import resolved

_HEAD = (
    '<thead><tr><th colspan="3" scope="colgroup">Before</th>'
    '<th colspan="3" scope="colgroup">After</th></tr>'
    '<tr><th scope="col"><span>Line before</span></th><th scope="col"><span>Change</span></th>'
    '<td></td><th scope="col"><span>Line after</span></th>'
    '<th scope="col"><span>Change</span></th><td></td></tr></thead>'
)
_REMOVED = '<span aria-hidden="true">\N{MINUS SIGN}</span><span>removed</span>'
_ADDED = '<span aria-hidden="true">+</span><span>added</span>'
_CHANGED = '<span aria-hidden="true">~</span><span>changed</span>'


# a group for each side, which its heading names
_COLUMNS = ("<colgroup>" + "<col>" * 3 + "</colgroup>") * 2


def _plain(markup: str) -> str:
    return re.sub(r' class="pv-[0-9a-f]+(?: pv-[0-9a-f]+)*"', "", markup)


def _row(old: str, old_no: int | None, marker: str, new_no: int | None, new: str) -> str:
    # each side is its number, the marker and its text, or one empty cell for a line it has not
    sides = "".join(
        '<td colspan="3"></td>'
        if number is None
        else f"<td>{number}</td><td>{marker}</td><td>{text}</td>"
        for number, text in ((old_no, old), (new_no, new))
    )
    return f"<tr>{sides}</tr>"


def _same(text: str, old_no: int, new_no: int) -> str:
    return _row(text, old_no, "", new_no, text)


def _table(*bodies: str) -> str:
    written = "".join(f"<tbody>{body}</tbody>" for body in bodies)
    return f'<div data-scroll-cue=""><table>{_COLUMNS}{_HEAD}{written}</table></div>'


def _fold(count: int) -> str:
    summary = f"<summary>{count} unchanged lines</summary>"
    return f'<tr><td colspan="6"><details>{summary}</details></td></tr>'


def _diff(
    old: str, new: str, *, context: int | None = 3, folded: str = "{count} unchanged lines"
) -> str:
    # a fold text is refused without a context, which folds nothing
    return _plain(
        render(text_diff(old, new, context=context, folded=folded if context is not None else None))
    )


def test_a_removed_line_stands_on_the_left_with_its_old_number() -> None:
    assert _diff("a\nb\nc", "a\nc") == _table(
        _same("a", 1, 1) + _row("b", 2, _REMOVED, None, "") + _same("c", 3, 2)
    )


def test_an_added_line_stands_on_the_right_with_its_new_number() -> None:
    assert _diff("a\nc", "a\nb\nc") == _table(
        _same("a", 1, 1) + _row("", None, _ADDED, 2, "b") + _same("c", 2, 3)
    )


def test_a_replaced_line_is_a_changed_row_with_both_numbers() -> None:
    assert _diff("a\nb\nc", "a\nx\nc") == _table(
        _same("a", 1, 1) + _row("<del>b</del>", 2, _CHANGED, 2, "<ins>x</ins>") + _same("c", 3, 3)
    )


def test_an_uneven_replace_is_a_changed_row_then_the_rest_removed_or_added() -> None:
    assert _diff("a\nb\nc\nd", "a\nx\nd") == _table(
        _same("a", 1, 1)
        + _row("<del>b</del>", 2, _CHANGED, 2, "<ins>x</ins>")
        + _row("c", 3, _REMOVED, None, "")
        + _same("d", 4, 3)
    )
    assert _diff("a\nb\nd", "a\nx\ny\nd") == _table(
        _same("a", 1, 1)
        + _row("<del>b</del>", 2, _CHANGED, 2, "<ins>x</ins>")
        + _row("", None, _ADDED, 3, "y")
        + _same("d", 3, 4)
    )


def test_changed_words_are_marked_and_neighbouring_tokens_are_one_span() -> None:
    assert _diff("the foo-bar fox", "the baz+qux fox") == _table(
        _row("the <del>foo-bar</del> fox", 1, _CHANGED, 1, "the <ins>baz+qux</ins> fox")
    )
    assert _diff("a, b", "a; b") == _table(
        _row("a<del>,</del> b", 1, _CHANGED, 1, "a<ins>;</ins> b")
    )
    # whitespace alone between two changed spans joins them, any other unchanged token does not
    assert _diff("quick brown", "slow green") == _table(
        _row("<del>quick brown</del>", 1, _CHANGED, 1, "<ins>slow green</ins>")
    )
    assert _diff("quick and brown", "slow and green") == _table(
        _row(
            "<del>quick</del> and <del>brown</del>",
            1,
            _CHANGED,
            1,
            "<ins>slow</ins> and <ins>green</ins>",
        )
    )


def test_folds_keep_the_context_at_the_start_the_middle_and_the_end() -> None:
    old = "\n".join(str(number) for number in range(1, 21))
    new = old.replace("\n10\n", "\nten\n")
    assert _diff(old, new, context=2) == _table(
        _fold(7),
        "".join(_same(str(number), number, number) for number in range(1, 8)),
        "".join(_same(str(number), number, number) for number in range(8, 10))
        + _row("<del>10</del>", 10, _CHANGED, 10, "<ins>ten</ins>")
        + "".join(_same(str(number), number, number) for number in range(11, 13)),
        _fold(8),
        "".join(_same(str(number), number, number) for number in range(13, 21)),
    )


def test_a_change_in_the_middle_folds_the_runs_between_changes() -> None:
    old = "a\n" + "\n".join("x" for _ in range(8)) + "\nb"
    new = "A\n" + "\n".join("x" for _ in range(8)) + "\nB"
    folded = _diff(old, new, context=1)
    assert folded.count("<details>") == 1
    assert _fold(6) in folded
    assert folded.index("<del>a</del>") < folded.index("<details>") < folded.index("<del>b</del>")


def test_a_single_hidden_line_is_not_folded() -> None:
    assert "<details>" not in _diff("a\nb\nc", "a\nb\nC", context=1)
    assert _fold(2) in _diff("a\nb\nc\nd", "a\nb\nc\nD", context=1)


def test_context_zero_folds_everything_unchanged() -> None:
    assert _diff("a\nb\nc\nd", "a\nb\nX\nd", context=0) == _table(
        _fold(2),
        _same("a", 1, 1) + _same("b", 2, 2),
        _row("<del>c</del>", 3, _CHANGED, 3, "<ins>X</ins>") + _same("d", 4, 4),
    )


def test_context_none_shows_every_line() -> None:
    lines = "\n".join(str(number) for number in range(30))
    shown = _diff(lines, lines + "\nend", context=None)
    assert "<details>" not in shown
    assert shown.count("<tr><td") == 31


def test_a_fold_text_without_a_context_is_refused() -> None:
    with pytest.raises(MarkupError, match="folded is given, but it is shown only with a context"):
        text_diff("a", "b", context=None, folded="{count} lines")


def test_a_negative_context_is_refused() -> None:
    with pytest.raises(MarkupError, match="context"):
        text_diff("a", "b", context=-1)


def test_equal_texts_render_the_same_text_instead_of_a_table() -> None:
    assert _plain(render(text_diff("a\nb", "a\nb"))) == "<p>No differences.</p>"
    assert _plain(render(text_diff("", ""))) == "<p>No differences.</p>"
    assert _plain(render(text_diff("a", "a", same="Same"))) == "<p>Same</p>"
    # a trailing newline is not a line
    assert _plain(render(text_diff("a\n", "a"))) == "<p>No differences.</p>"


def test_an_empty_old_text_is_all_added_and_an_empty_new_text_all_removed() -> None:
    assert _diff("", "a\nb") == _table(
        _row("", None, _ADDED, 1, "a") + _row("", None, _ADDED, 2, "b")
    )
    assert _diff("a\nb", "") == _table(
        _row("a", 1, _REMOVED, None, "") + _row("b", 2, _REMOVED, None, "")
    )


def test_text_is_escaped() -> None:
    assert _diff("<b>", "a & c") == _table(
        _row("<del>&lt;b&gt;</del>", 1, _CHANGED, 1, "<ins>a &amp; c</ins>")
    )
    assert "<script>" not in render(text_diff("x", "<script>alert(1)</script>"))


def test_carriage_returns_do_not_make_a_difference() -> None:
    assert _diff("a\r\nb\r\nc", "a\nb\nc") == _plain(render(text_diff("a", "a")))
    assert _diff("a\r\nb", "a\r\nX") == _table(
        _same("a", 1, 1) + _row("<del>b</del>", 2, _CHANGED, 2, "<ins>X</ins>")
    )


def test_the_texts_are_the_parameters_of_the_labels() -> None:
    written = _diff("a\nb\nc\nd", "a\nb\nX\nd", context=0, folded="{count} hidden")
    assert "<summary>2 hidden</summary>" in written
    renamed = _plain(
        render(
            text_diff(
                "a",
                "b",
                old_label="Old",
                new_label="New",
                changed_text="modified",
            )
        )
    )
    assert '<th colspan="3" scope="colgroup">Old</th>' in renamed
    assert '<th colspan="3" scope="colgroup">New</th>' in renamed
    assert "<span>Line before</span>" in renamed
    assert "<span>modified</span>" in renamed
    assert "<span>added</span>" in _diff("", "a")
    given = _plain(render(text_diff("a", "", removed_text="gone")))
    assert "<span>gone</span>" in given
    assert "<span>new</span>" in _plain(render(text_diff("", "a", added_text="new")))
    assert "<span>removed</span>" in _diff("a", "")


def test_a_label_names_the_diff_as_a_region() -> None:
    labelled = render(text_diff("a", "b", label="Changes"))
    assert 'role="region"' in labelled
    assert 'aria-label="Changes"' in labelled
    assert 'tabindex="0"' in labelled
    # the name is on the region only: on the table too it would be announced twice
    assert labelled.count('aria-label="Changes"') == 1
    assert "<table aria-label" not in labelled
    plain = render(text_diff("a", "b"))
    assert "role=" not in plain
    assert "tabindex" not in plain


def test_the_diff_is_part_of_ui_and_of_the_styles_of_the_components() -> None:
    assert ui.text_diff is text_diff
    assert {style.name for style in DIFF_STYLES.styles} <= {style.name for style in STYLES.styles}


def _color(style: Style, property_: str, /) -> str:
    found = re.search(rf"[{{;] ?{property_}: ?(var\(--[\w-]+\)|color-mix\([^;}}]*\))", style.css)
    assert found is not None, property_
    return found.group(1)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
@pytest.mark.parametrize(
    ("mark", "fill"),
    [(_REMOVED_MARK, _REMOVED_FILL), (_ADDED_MARK, _ADDED_FILL)],
    ids=["before", "after"],
)
def test_the_marks_are_readable_on_the_fill_of_their_line(
    scheme: int, mark: Style, fill: Style
) -> None:
    colors = scheme_values(scheme)
    ground = colors[_color(fill, "background").removeprefix("var(").removesuffix(")")]
    assert contrast(resolved(_color(mark, "color"), colors, ground), ground) >= 4.5


def test_the_styles_fill_the_lines_hide_closed_folds_and_keep_the_text_in_place() -> None:
    sheet = DIFF_STYLES.stylesheet()
    # a fold shows its rows once its details open, which hides them before
    assert " tbody:has(details[open]) + tbody{display:table-row-group}" in sheet
    assert "{display:none}" in sheet
    assert "background:var(--pv-bad-soft)" in sheet
    assert "background:var(--pv-ok-soft)" in sheet
    # a changed word is not told by its tint alone
    assert (
        "background:color-mix(in srgb, var(--pv-bad) 20%, transparent);border-radius:2px;"
        "text-decoration:line-through;text-decoration-color:var(--pv-bad)"
    ) in sheet
    assert (
        "background:color-mix(in srgb, var(--pv-ok) 20%, transparent);border-radius:2px;"
        "text-decoration:underline;text-decoration-color:"
    ) in sheet
    assert "white-space:pre-wrap" in sheet
    assert "overflow-wrap:anywhere" in sheet
    assert "table-layout:fixed" in sheet
    assert "width:2.5rem" in sheet
    assert "width:1rem" in sheet
    assert "font-variant-numeric:tabular-nums" in sheet
    assert "background:var(--pv-surface);border:1px solid var(--pv-border)" in sheet


def test_a_fold_hides_its_rows_in_a_body_of_their_own_after_its_toggle() -> None:
    written = render(text_diff("a\nb\nc\nd", "a\nb\nX\nd", context=0))
    toggle = written.index("<details>")
    rows = written.index("<tbody", toggle)
    assert written.index("</tbody>", toggle) < rows
    assert written[rows:].index(">a<") < written[rows:].index("</tbody>")


def test_the_gutter_headings_are_the_parameter() -> None:
    written = _plain(
        render(text_diff("a", "b", gutter=DiffGutter(old="Stare", change="Zmiana", new="Nowe")))
    )
    assert "<span>Stare</span>" in written
    # the marks of both sides have the one name
    assert written.count("<span>Zmiana</span>") == 2
    assert "<span>Nowe</span>" in written


def test_a_fold_text_with_another_placeholder_is_refused_at_call_time() -> None:
    for bad in ("{lines}", "{count[0]}", "{count.nope}", "{"):
        with pytest.raises(MarkupError):
            text_diff("a", "b", folded=bad)


def test_a_line_which_shares_little_with_its_pair_is_marked_whole() -> None:
    assert _diff("line 30 of the document", "merged replacement of three lines") == _table(
        _row(
            "<del>line 30 of the document</del>",
            1,
            _CHANGED,
            1,
            "<ins>merged replacement of three lines</ins>",
        )
    )


def test_a_whitespace_only_change_inside_a_line_is_marked() -> None:
    assert _diff("a  b c d", "a b c d") == _table(
        _row("a<del>  </del>b c d", 1, _CHANGED, 1, "a<ins> </ins>b c d")
    )


def test_the_numbers_have_room_for_every_line_of_the_longer_text() -> None:
    def numbers(lines: int) -> str:
        return "".join(render(group) for group in _columns(lines))

    assert numbers(1) == numbers(9_999)
    assert numbers(10_000) == numbers(99_999) != numbers(1)
    # the columns are given, not found from the texts: both sides are as wide
    assert "table-layout:fixed" in _DIFF.css.replace(": ", ":")


def test_only_line_endings_split_a_text() -> None:
    assert _diff("a\x0cb", "a\nb") != _plain(render(text_diff("a", "a")))
    assert _diff("a\u2028b", "a\u2028b") == _plain(render(text_diff("a", "a")))
    assert _diff("a\x0cb", "a\nb").count("<tr>") == 4  # two of the head, two changed
    for text in ("a\x0bb", "a\x1cb", "a\x85b", "a\u2029b"):
        assert _diff(text, text.replace(text[1], "\n")).count("<tr>") == 4


def test_line_endings_and_a_final_newline_do_not_make_a_difference() -> None:
    same = _plain(render(text_diff("a", "a")))
    assert _diff("a\rb\r\nc\n", "a\nb\nc") == same
    assert _diff("a\n", "a") == same


def test_a_context_larger_than_the_run_folds_nothing() -> None:
    assert "<details>" not in _diff("a\nb\nc\nd\ne", "a\nb\nX\nd\ne", context=10)


def test_a_fold_hides_its_rows_in_a_body_with_the_style_which_hides_them() -> None:
    written = render(text_diff("a\nb\nc\nd", "a\nb\nX\nd", context=0))
    assert written.count(f'<tbody class="{_FOLDED_ROWS.name}">') == 1
    assert written.index(f'<tbody class="{_FOLDED_ROWS.name}">') > written.index("<details>")


def test_a_fold_cannot_hide_fewer_than_two_lines() -> None:
    one = _Same(old_no=1, new_no=1, text="a")
    with pytest.raises(Exception, match="at least 2"):
        _Fold(rows=(one,))

    assert len(_Fold(rows=(one, one)).rows) == 2


def test_identical_lines_inside_a_replaced_block_are_unchanged() -> None:
    assert _diff("a\n\nb", "A\n\nB") == _table(
        _row("<del>a</del>", 1, _CHANGED, 1, "<ins>A</ins>")
        + _same("", 2, 2)
        + _row("<del>b</del>", 3, _CHANGED, 3, "<ins>B</ins>")
    )
    assert _diff("a\n  \nb", "A\n  \nB") == _table(
        _row("<del>a</del>", 1, _CHANGED, 1, "<ins>A</ins>")
        + _same("  ", 2, 2)
        + _row("<del>b</del>", 3, _CHANGED, 3, "<ins>B</ins>")
    )


def test_popular_lines_inside_a_changed_region_are_unchanged() -> None:
    old = "\n".join(f"a{number}\n}}" for number in range(300))
    new = old.replace("a", "b")
    written = _diff(old, new)
    assert written.count("<span>changed</span>") == 2 * 300  # at each side
    assert written.count("<td>}</td>") == 600


def test_a_changed_line_cannot_be_the_same_on_both_sides() -> None:
    with pytest.raises(Exception, match="differs"):
        _Changed(old_no=1, new_no=1, sides=((_Kept(text="a"),), (_Marked(text="a"),)))

    assert _Changed(old_no=1, new_no=1, sides=((_Kept(text="a"),), (_Kept(text="b"),)))


def test_large_inputs_are_compared_in_a_short_time() -> None:
    paragraphs = [f"paragraph {number} of the text" for number in range(800)]
    old = "\n\n".join(paragraphs)
    new = "\n\n".join(f"{paragraph} edited" for paragraph in paragraphs)
    words = [f"w{number % 50}" for number in range(5000)]
    started = time.process_time()
    written = _plain(render(text_diff(old, new, context=None)))
    edited = (f"z{word}" if number % 50 == 0 else word for number, word in enumerate(words))
    render(text_diff(" ".join(words), " ".join(edited)))
    assert time.process_time() - started < 2
    # the blank lines between the edited paragraphs are not changes
    assert written.count("<span>changed</span>") == 2 * 800
    assert written.count(_row("", 2, "", 2, "")) == 1


def test_the_frame_leaves_the_focus_ring_to_the_scroll_cue_of_the_base_styles() -> None:
    # the mask of the scroll cue clips a ring outside the region: base.css draws it inside
    assert all(rule.suffix != ":focus-visible" for rule in _FRAME.rules)
