from collections.abc import Callable, Mapping

import pytest
from haiway import ValidationError

from paive import FieldMessage
from paive.components import (
    AccordionItem,
    Action,
    BulkAction,
    Crumb,
    Datum,
    LazyTab,
    MenuAction,
    MenuLink,
    NavItem,
    NavSection,
    NavTab,
    Option,
    OptionGroup,
    Paging,
    Row,
    Selection,
    Series,
    Tab,
    Target,
    ui,
)
from paive.components._base import accessible_name, optional_name
from paive.markup import MarkupError, Node, htmx, render
from paive.texts import is_blank

_ACTION = Action(endpoint="/x", method="post", target="#out")
_TARGET = Target(id="out")
_SELECTION = Selection(form=Target(id="bar"))
_OPTIONS = ("a", "b")
_SERIES = (Series(name="S", values=(1.0, 2.0)),)

# every component which writes a text as the accessible name of an element, with the call which
# puts the given text in that place
_NAMED: Mapping[str, Callable[[str], Node]] = {
    "button_group": lambda name: ui.button_group(label=name),
    "toolbar": lambda name: ui.toolbar(label=name),
    "scroll_area": lambda name: ui.scroll_area(label=name),
    "split_view": lambda name: ui.split_view("side", label=name),
    "nav_list": lambda name: ui.nav_list(NavItem(label="x", href="/x"), label=name),
    "nav_list item": lambda name: ui.nav_list(NavItem(label=name, href="/x"), label="n"),
    "nav_list section": lambda name: ui.nav_list(
        NavSection(title=name, items=[NavItem(label="x", href="/x")]), label="n", id="nav"
    ),
    "table": lambda name: ui.table(["a"], [["x"]], label=name),
    "table empty": lambda name: ui.table(["a"], [], label=name),
    "region": lambda name: ui.region(id="r", label=name),
    "card": lambda name: ui.card(title=name),
    "section": lambda name: ui.section(title=name),
    "vstack": lambda name: ui.vstack(label=name),
    "hstack": lambda name: ui.hstack(label=name),
    "grid": lambda name: ui.grid(label=name),
    "graph": lambda name: ui.graph(label=name),
    "waterfall": lambda name: ui.waterfall(label=name),
    "list_view": lambda name: ui.list_view(label=name),
    "form": lambda name: ui.form(endpoint="/x", label=name),
    "filters": lambda name: ui.filters(endpoint="/x", target="#out", label=name),
    "filters clear": lambda name: ui.filters(
        ui.filter_button("F", name="f", options=["a"]),
        endpoint="/x",
        target="#out",
        label="L",
        clear_label=name,
    ),
    "filter_button": lambda name: ui.filter_button(name, name="f", options=["a"]),
    "filter_button any": lambda name: ui.filter_button("F", name="f", options=["a"], any_text=name),
    "filter_button clear": lambda name: ui.filter_button(
        "F", name="f", options=["a"], clear_label=name
    ),
    "fieldset": ui.fieldset,
    "icon_button": lambda name: ui.icon_button("x", name),
    "icon": lambda name: ui.icon("x", label=name),
    "divider": ui.divider,
    "tag remove": lambda name: ui.tag("t", remove=_ACTION, remove_label=name),
    "avatar": ui.avatar,
    "back_link": lambda name: ui.back_link(name, href="/x"),
    "avatar_group": lambda name: ui.avatar_group(ui.avatar("A"), label=name),
    "link new tab": lambda name: ui.link("l", href="/x", external=True, new_tab_text=name),
    "code_block": lambda name: ui.code_block("x", label=name),
    "code_block copy": lambda name: ui.code_block("x", copy=True, copy_label=name),
    "code_block copied": lambda name: ui.code_block("x", copy=True, copied_label=name),
    "copy_button": lambda name: ui.copy_button(value="x", label=name),
    "copy_button copied": lambda name: ui.copy_button(value="x", copied_label=name),
    "copy_value": lambda name: ui.copy_value("x", label=name),
    "copy_value copied": lambda name: ui.copy_value("x", copied_label=name),
    "json_view": lambda name: ui.json_view({}, label=name),
    "json_block": lambda name: ui.json_block({}, label=name),
    "bulk_actions": lambda name: ui.bulk_actions(
        BulkAction(label="x", action=_ACTION), selection=_SELECTION, label=name
    ),
    "bulk_actions clear": lambda name: ui.bulk_actions(
        BulkAction(label="x", action=_ACTION), selection=_SELECTION, clear_label=name
    ),
    "bulk_actions action": lambda name: ui.bulk_actions(
        BulkAction(label=name, action=_ACTION), selection=_SELECTION
    ),
    "table select": lambda name: ui.table(
        ["a"],
        [Row(cells=["x"], key="k")],
        label="t",
        selection=_SELECTION,
        select_label=name,
    ),
    "table select all": lambda name: ui.table(
        ["a"],
        [Row(cells=["x"], key="k")],
        label="t",
        selection=_SELECTION,
        select_all_label=name,
    ),
    "markdown table": lambda name: ui.markdown("|a|\n|-|\n|b|", table_label=name),
    "error_summary": lambda name: ui.error_summary(
        FieldMessage(field="a", message="m"), title=name
    ),
    "bar_chart label": lambda name: ui.grouped_bar_chart(
        title="t", labels=[name, "b"], series=_SERIES
    ),
    "radio_group option": lambda name: ui.radio_group(
        "l", name="n", options=[Option(value="a", label=name)]
    ),
    "segmented option": lambda name: ui.segmented(
        "l", name="n", options=[Option(value="a", label=name)]
    ),
    "text_diff": lambda name: ui.text_diff("a", "b", label=name),
    "text_diff old": lambda name: ui.text_diff("a", "b", old_label=name),
    "text_diff new": lambda name: ui.text_diff("a", "b", new_label=name),
    "field": lambda name: ui.field(name, name="n"),
    "checkbox": lambda name: ui.checkbox(name, name="n"),
    "switch": lambda name: ui.switch(name, name="n"),
    "select": lambda name: ui.select(name, name="n", options=_OPTIONS),
    "select group": lambda name: ui.select(
        "l", name="n", options=[OptionGroup(label=name, options=_OPTIONS)]
    ),
    "text_area": lambda name: ui.text_area(name, name="n"),
    "slider": lambda name: ui.slider(name, name="n", min=0, max=10),
    "file_field": lambda name: ui.file_field(name, name="n"),
    "drop_zone": lambda name: ui.drop_zone(name, name="n"),
    "checkbox_group": lambda name: ui.checkbox_group(name, name="n", options=_OPTIONS),
    "radio_group": lambda name: ui.radio_group(name, name="n", options=_OPTIONS),
    "value_list": lambda name: ui.value_list(name, name="n"),
    "value_list add": lambda name: ui.value_list("l", name="n", add_label=name),
    "segmented": lambda name: ui.segmented(name, name="n", options=_OPTIONS),
    "search": lambda name: ui.search(name, name="n", endpoint="/x", target="#out"),
    "combobox": lambda name: ui.combobox(name, name="n", options=_OPTIONS),
    "multi_select": lambda name: ui.multi_select(name, name="n", options=_OPTIONS),
    "multi_select remove": lambda name: ui.multi_select(
        "l", name="n", options=_OPTIONS, remove_label=name
    ),
    "json_editor": lambda name: ui.json_editor(name, name="n"),
    "json_editor format": lambda name: ui.json_editor("l", name="n", format_label=name),
    "markdown_editor": lambda name: ui.markdown_editor(name, name="n", preview_endpoint="/x"),
    "markdown_editor write": lambda name: ui.markdown_editor(
        "l", name="n", preview_endpoint="/x", write_label=name
    ),
    "markdown_editor preview": lambda name: ui.markdown_editor(
        "l", name="n", preview_endpoint="/x", preview_label=name
    ),
    "markdown_editor bold": lambda name: ui.markdown_editor(
        "l", name="n", preview_endpoint="/x", bold_label=name
    ),
    "markdown_editor italic": lambda name: ui.markdown_editor(
        "l", name="n", preview_endpoint="/x", italic_label=name
    ),
    "markdown_editor link": lambda name: ui.markdown_editor(
        "l", name="n", preview_endpoint="/x", link_label=name
    ),
    "markdown_editor list": lambda name: ui.markdown_editor(
        "l", name="n", preview_endpoint="/x", list_label=name
    ),
    "markdown_editor code": lambda name: ui.markdown_editor(
        "l", name="n", preview_endpoint="/x", code_label=name
    ),
    "editable": lambda name: ui.editable("v", id="e", endpoint="/x", edit_label=name),
    "edit_form save": lambda name: ui.edit_form(
        "x", id="e", endpoint="/x", cancel_endpoint="/y", save_label=name
    ),
    "edit_form cancel": lambda name: ui.edit_form(
        "x", id="e", endpoint="/x", cancel_endpoint="/y", cancel_label=name
    ),
    "progress": ui.progress,
    "meter": lambda name: ui.meter(name, value=0.5),
    "empty_state": lambda name: ui.empty_state(title=name),
    "chat_log": lambda name: ui.chat_log(label=name, id="log"),
    "chat_composer": lambda name: ui.chat_composer(endpoint="/x", target="#out", label=name),
    "chat_composer send": lambda name: ui.chat_composer(
        endpoint="/x", target="#out", send_label=name
    ),
    "nav_tabs": lambda name: ui.nav_tabs(
        NavTab(label="x", endpoint="/x"), current="/x", target=_TARGET, label=name
    ),
    "nav_tabs tab": lambda name: ui.nav_tabs(
        NavTab(label=name, endpoint="/x"), current="/x", target=_TARGET, label="n"
    ),
    "tabs": lambda name: ui.tabs(Tab(key="a", label="x", content="c"), label=name, id="t"),
    "tabs tab": lambda name: ui.tabs(
        LazyTab(key="a", label=name, endpoint="/x"), label="n", id="t"
    ),
    "breadcrumbs": lambda name: ui.breadcrumbs(Crumb(label="x"), label=name),
    "breadcrumbs item": lambda name: ui.breadcrumbs(Crumb(label=name)),
    "pagination": lambda name: ui.pagination(
        Paging(total=30, per_page=10), endpoint="/x", target="#out", label=name
    ),
    "pagination previous": lambda name: ui.pagination(
        Paging(total=30, per_page=10), endpoint="/x", target="#out", previous_label=name
    ),
    "pagination next": lambda name: ui.pagination(
        Paging(total=30, per_page=10), endpoint="/x", target="#out", next_label=name
    ),
    "load_more": lambda name: ui.load_more(endpoint="/x", label=name),
    "steps": lambda name: ui.steps("a", "b", current=0, label=name),
    "dialog": lambda name: ui.dialog(id="d", title=name),
    "dialog close": lambda name: ui.dialog(id="d", title="t", close_label=name),
    "sheet": lambda name: ui.sheet(id="d", title=name),
    "sheet close": lambda name: ui.sheet(id="d", title="t", close_label=name),
    "confirm_dialog": lambda name: ui.confirm_dialog(
        id="d", title=name, message="m", action=_ACTION
    ),
    "confirm_dialog confirm": lambda name: ui.confirm_dialog(
        id="d", title="t", message="m", action=_ACTION, confirm_label=name
    ),
    "confirm_dialog cancel": lambda name: ui.confirm_dialog(
        id="d", title="t", message="m", action=_ACTION, cancel_label=name
    ),
    "popover": lambda name: ui.popover("open", id="p", title=name),
    "toast": lambda name: ui.toast("text", tone="error", dismiss_label=name),
    "bar_chart": lambda name: ui.bar_chart(title=name, data=[Datum(label="a", value=1)]),
    "bar_chart data": lambda name: ui.bar_chart(
        title="t", data=[Datum(label="a", value=1)], data_label=name
    ),
    "grouped_bar_chart": lambda name: ui.grouped_bar_chart(
        title=name, labels=["a", "b"], series=_SERIES
    ),
    "line_chart": lambda name: ui.line_chart(title=name, labels=["a", "b"], series=_SERIES),
    "donut_chart": lambda name: ui.donut_chart(title=name, data=[Datum(label="a", value=1)]),
    "sparkline": lambda name: ui.sparkline(1.0, 2.0, label=name),
    "button": ui.button,
    "link_button": lambda name: ui.link_button(name, href="/x"),
    "download_button": lambda name: ui.download_button(name, endpoint="/x"),
    "menu": lambda name: ui.menu(name, MenuLink(label="x", href="/x"), id="m"),
    "menu action": lambda name: ui.menu("m", MenuAction(label=name, action=_ACTION), id="m"),
    "menu link": lambda name: ui.menu("m", MenuLink(label=name, href="/x"), id="m"),
    "popover button": lambda name: ui.popover(name, id="p"),
    "open_dialog": lambda name: ui.open_dialog(name, target=_TARGET),
    "tooltip label": lambda name: ui.tooltip(name, "tip", id="t"),
    "tooltip text": lambda name: ui.tooltip("l", name, id="t"),
    "header_bar": ui.header_bar,
    "disclosure": lambda name: ui.disclosure(name, "content"),
    "accordion item": lambda name: ui.accordion(AccordionItem(title=name, content="c")),
    "spinner": ui.spinner,
    "skeleton": lambda name: ui.skeleton(3, name),
    "loading": ui.loading,
}


@pytest.mark.parametrize("blank", ["", "  ", "\t\n"])
@pytest.mark.parametrize("component", sorted(_NAMED))
def test_every_accessible_name_is_refused_when_empty(component: str, blank: str) -> None:
    # a name owned by a ``State`` is refused as it is built, by its field: a ``ValidationError``
    with pytest.raises((MarkupError, ValidationError), match="needs a name"):
        _NAMED[component](blank)


@pytest.mark.parametrize("component", sorted(_NAMED))
def test_every_accessible_name_is_taken_when_filled(component: str) -> None:
    _NAMED[component]("Name")


def test_a_node_is_never_looked_into_as_a_name() -> None:
    assert "<b>" in render(ui.button(htmx.b("x")))
    assert "<b>" in render(ui.disclosure(htmx.b("x"), "c"))
    assert "<b>" in render(ui.header_bar(htmx.b("x")))
    assert "<b>" in render(ui.accordion(AccordionItem(title=htmx.b("x"), content="c")))


def test_the_blank_name_cannot_be_built_as_an_item() -> None:
    for build in (
        lambda: Option(value="a", label=" "),
        lambda: OptionGroup(label="", options=["a"]),
        lambda: NavItem(label="", href="/x"),
        lambda: NavSection(title="", items=[]),
        lambda: Crumb(label=" "),
        lambda: Tab(key="a", label="", content="c"),
        lambda: LazyTab(key="a", label="", endpoint="/x"),
        lambda: NavTab(label="", endpoint="/x"),
        lambda: BulkAction(label="", action=_ACTION),
        lambda: AccordionItem(title="", content="c"),
        lambda: MenuAction(label=" ", action=_ACTION),
        lambda: MenuLink(label=" ", href="/x"),
    ):
        with pytest.raises(ValidationError, match="needs a name"):
            build()

    # an option without a label is named by its value
    assert Option(value="a").label is None


def test_the_blank_rule_has_one_owner() -> None:
    assert is_blank("") and is_blank(" \t\n") and not is_blank("x")


def test_the_helper_returns_the_name_and_adds_a_hint() -> None:
    assert accessible_name("x", what="A thing") == "x"
    assert optional_name(None, what="A thing") is None
    with pytest.raises(MarkupError, match="A thing needs a name, not an empty text - leave it"):
        accessible_name(" ", what="A thing", hint="leave it out")

    with pytest.raises(MarkupError, match="A thing needs a name"):
        optional_name("", what="A thing")


def test_an_absent_optional_name_is_no_name() -> None:
    assert "aria-label" not in render(ui.vstack())
    assert "<h3" not in render(ui.card("x"))
