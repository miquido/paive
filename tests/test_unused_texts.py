import pytest

from paive.components import Action, Row, Selection, Target, ui
from paive.markup import MarkupError, render

_ACTION = Action(endpoint="/x", method="post", target="#out")
_SELECTION = Selection(form=Target(id="bar"))
_ROWS = [["x"]]


def test_a_text_for_a_part_which_is_not_written_is_refused() -> None:
    refused = (
        lambda: ui.code_block("x", copy_label="Copy"),
        lambda: ui.code_block("x", copied_label="Copied"),
        lambda: ui.link("l", href="/x", new_tab_text="new tab"),
        lambda: ui.tag("t", remove_label="Remove"),
        lambda: ui.table(["a"], _ROWS, label="t", select_label="Select"),
        lambda: ui.table(["a"], _ROWS, label="t", select_all_label="All"),
        lambda: ui.table_rows(["a"], _ROWS, select_label="Select"),
        lambda: ui.checkbox_group("l", name="n", options=["a"], required_text="needed"),
        lambda: ui.value_list("l", name="n", required_text="needed"),
        lambda: ui.text_diff("a", "b", context=None, folded="{count}"),
        lambda: ui.toast("x", dismiss_label="Close"),
        lambda: ui.filters(endpoint="/x", target="#o", label="l", clear_label="Clear"),
    )
    for call in refused:
        with pytest.raises(MarkupError, match="is given, but it is shown only with"):
            call()


def test_the_same_texts_are_taken_where_the_part_is_written() -> None:
    assert "Copy it" in render(ui.code_block("x", copy=True, copy_label="Copy it"))
    assert "new tab" in render(ui.link("l", href="/x", external=True, new_tab_text="new tab"))
    assert "Drop t" in render(ui.tag("t", remove=_ACTION, remove_label="Drop {label}"))
    table = render(
        ui.table(
            ["a"],
            [Row(cells=["x"], key="k")],
            label="t",
            selection=_SELECTION,
            select_label="Pick",
            select_all_label="Pick all",
        )
    )
    assert 'aria-label="Pick"' in table
    assert 'aria-label="Pick all"' in table
    assert "Pick" in render(
        ui.table_rows(["a"], [Row(cells=["x"], key="k")], selection=_SELECTION, select_label="Pick")
    )
    assert "needed" in render(
        ui.checkbox_group("l", name="n", options=["a"], required=True, required_text="needed")
    )


def test_the_refusal_names_the_text_and_what_it_needs() -> None:
    with pytest.raises(
        MarkupError, match="copy_label is given, but it is shown only with copy=True"
    ):
        ui.code_block("x", copy_label="Copy")
