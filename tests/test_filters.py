import re
from collections.abc import Callable, Sequence

import pytest
from haiway import State, ValidationError, ctx

from paive import Texts, bind_form, ui
from paive.components import STYLES, Option, OptionGroup
from paive.components import _forms as forms
from paive.markup import MarkupError, Node, render

CLEAR_ALL = "data-filters-clear"
HOSTILE = '"><script>alert(1)</script>'


def filters_of(*children: Node, clear_label: str | None = None) -> str:
    return render(
        ui.filters(
            *children, endpoint="runs", target="#runs", label="Runs", clear_label=clear_label
        )
    )


def shown_value(html: str, /) -> str | None:
    found = re.search(r"data-filter-button-value=\"\">([^<]*)</span>", html)
    return None if found is None else found[1]


def test_a_filter_button_is_a_select_which_owns_the_value() -> None:
    html = render(ui.filter_button("Status", name="status", options=["open", "done"]))
    assert '<label for="pv-status">Status<span aria-hidden="true">:</span></label>' in html
    assert re.search(r'<select id="pv-status" name="status" class="[^"]+">', html)
    assert '<option value="" selected>Any</option><option value="open">open</option>' in html
    assert shown_value(html) == ""
    # the button which clears it is there from the start: the styles show it with a value
    assert '<button type="button" aria-label="Clear Status filter"' in html


def test_the_server_writes_the_value_applied_with_its_label() -> None:
    options = [
        Option(value="open", label="Open"),
        OptionGroup(label="Closed", options=[Option(value="done", label="Done")]),
    ]
    html = render(ui.filter_button("S", name="s", options=options, value="done", id="mine"))
    assert '<option value="">Any</option>' in html
    assert '<option value="done" selected>Done</option>' in html
    assert shown_value(html) == "Done"
    assert '<label for="mine">' in html
    assert '<select id="mine" name="s"' in html


def test_a_blank_value_is_none_and_one_which_is_no_enabled_option_is_refused() -> None:
    options = ["a", Option(value="b", disabled=True)]
    assert render(ui.filter_button("S", name="s", options=options, value="")) == render(
        ui.filter_button("S", name="s", options=options)
    )
    for value in ("b", "c"):
        with pytest.raises(MarkupError, match="not one of its enabled options"):
            ui.filter_button("S", name="s", options=options, value=value)

    with pytest.raises(MarkupError, match="given twice"):
        ui.filter_button("S", name="s", options=["a", "a"])


def test_a_disabled_filter_button_disables_its_select_and_its_clear() -> None:
    html = render(ui.filter_button("S", name="s", options=["a"], value="a", disabled=True))
    assert re.search(r"<select[^>]* disabled", html)
    assert re.search(r"<button[^>]* disabled", html)


def test_the_texts_of_a_filter_are_escaped() -> None:
    html = render(ui.filter_button(HOSTILE, name="s", options=[HOSTILE], value=HOSTILE))
    assert "<script" not in html


def test_filters_have_a_clear_all_only_with_a_filter_button() -> None:
    plain = filters_of(ui.select("S", name="s", options=["a"]))
    assert CLEAR_ALL not in plain
    assert "autocomplete" not in plain
    button = ui.filter_button("S", name="s", options=["a"])
    one = filters_of(button)
    # what the browser would put back on the way back is not what the list was filtered by
    assert '<form role="search" data-filters="" autocomplete="off"' in one
    assert one.count(CLEAR_ALL) == 1
    assert re.search(rf'<button type="button" {CLEAR_ALL}=""[^>]*>Clear all</button></form>', one)
    # wherever it is among them
    assert CLEAR_ALL in filters_of(ui.field("Q", name="q"), ui.hstack([button]))


@pytest.mark.asyncio
async def test_the_words_come_from_texts_and_a_text_given_wins() -> None:
    def written(**given: str) -> str:
        return render(ui.filter_button("Status", name="s", options=["a"], **given))  # pyright: ignore[reportArgumentType]

    button = ui.filter_button("S", name="s", options=["a"])
    texts = Texts(
        filter_button_any_text="Dowolny",
        filter_button_clear_label="Wyczyść filtr",
        filters_clear_label="Wyczyść",
    )
    async with ctx.scope("test", texts):
        assert '<option value="" selected>Dowolny</option>' in written()
        # a name without a place for the label is followed by it
        assert 'aria-label="Wyczyść filtr Status"' in written()
        assert ">Wyczyść</button>" in filters_of(button)
        assert ">Reset</button>" in filters_of(button, clear_label="Reset")
        assert ">Anyone</option>" in written(any_text="Anyone")
        assert 'aria-label="Drop Status"' in written(clear_label="Drop {label}")


def test_a_text_which_cannot_be_filled_is_refused() -> None:
    refused: Sequence[Callable[[], object]] = (
        lambda: Texts(filter_button_clear_label="{name}"),
        lambda: Texts(filter_button_any_text=" "),
        lambda: Texts(filters_clear_label=" "),
    )
    for call in refused:
        with pytest.raises(ValidationError):
            call()

    with pytest.raises(MarkupError):
        ui.filter_button("S", name="s", options=["a"], clear_label="{name}")


class Query(State):
    status: str | None = None
    order: str = "newest"


def test_a_cleared_filter_is_sent_blank_and_reads_as_nothing_chosen() -> None:
    assert bind_form(Query, {"status": "open", "order": "oldest"}) == Query(
        status="open", order="oldest"
    )
    assert bind_form(Query, {"status": ""}) == Query()


def test_the_styles_are_declared_and_the_edges_are_those_of_the_filters() -> None:
    declared = {style.name for style in STYLES.styles}
    assert {forms._FILTER_BUTTON.name, forms._FILTER_SELECT.name} <= declared
    used = set(re.findall(r"var\((--filter-(?:on|edge)[a-z-]*)\)", forms._FILTER_BUTTON.css))
    assert len(used) == 6
    assert all(f"{name}:" in forms._FILTERS.css for name in used)
