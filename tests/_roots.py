"""One call of every ``ui`` component which takes an optional ``id``, for the tests of views."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from haiway import State

from paive import Action, FieldMessage, Target, ui
from paive.components import (
    AccordionItem,
    Crumb,
    Datum,
    GraphLink,
    GraphNode,
    NavItem,
    Paging,
    Series,
    TimelineEntry,
    WaterfallSpan,
)
from paive.markup import Node


class _Form(State):
    name: str


GO = Action(endpoint="/go", method="post")
DATA = [Datum(label="a", value=1), Datum(label="b", value=2)]
SERIES = [Series(name="s", values=(1, 2))]
OPTIONS = ["a", "b"]

ROOTS: Mapping[str, Callable[[], Node]] = {
    "accordion": lambda: ui.accordion(AccordionItem(title="T", content="C")),
    "avatar_group": lambda: ui.avatar_group(ui.avatar("A"), label="L"),
    "bar_chart": lambda: ui.bar_chart("T", data=DATA),
    "breadcrumbs": lambda: ui.breadcrumbs(Crumb(label="Home", href="/"), Crumb(label="Here")),
    "button": lambda: ui.button("Go", GO),
    "button_group": lambda: ui.button_group(ui.button("A"), label="L"),
    "card": lambda: ui.card("x"),
    "chat_closed": lambda: ui.chat_closed("This conversation is closed."),
    "chat_composer": lambda: ui.chat_composer(endpoint="/c", target="log"),
    "chat_message": lambda: ui.chat_message("hi", author="A"),
    "chat_notice": lambda: ui.chat_notice("Earlier messages were archived."),
    "chat_step": lambda: ui.chat_step("Looked up"),
    "checkbox": lambda: ui.checkbox("L", name="n"),
    "checkbox_group": lambda: ui.checkbox_group("L", name="n", options=OPTIONS),
    "checkbox_set": lambda: ui.checkbox_set("L", name="n", options=OPTIONS),
    "columns": lambda: ui.columns("x"),
    "combobox": lambda: ui.combobox("L", name="n", options=OPTIONS),
    "copy_button": lambda: ui.copy_button(value="x"),
    "copy_value": lambda: ui.copy_value("x"),
    "date_field": lambda: ui.date_field("L", name="n"),
    "datetime_field": lambda: ui.datetime_field("L", name="n"),
    "disclosure": lambda: ui.disclosure("S", "x"),
    "donut_chart": lambda: ui.donut_chart("T", data=DATA),
    "drop_zone": lambda: ui.drop_zone("L", name="n"),
    "empty_state": lambda: ui.empty_state("x", title="T"),
    "error_summary": lambda: ui.error_summary(FieldMessage(field="a", message="m")),
    "field": lambda: ui.field("L", name="n"),
    "fieldset": lambda: ui.fieldset("L", "x"),
    "file_field": lambda: ui.file_field("L", name="n"),
    "filter_button": lambda: ui.filter_button("L", name="n", options=OPTIONS),
    "flow": lambda: ui.flow("x"),
    "form": lambda: ui.form("x", endpoint="/f", method="post"),
    "graph": lambda: ui.graph(
        GraphNode(key="a", label="A"),
        GraphNode(key="b", label="B"),
        links=[GraphLink(start="a", end="b")],
        label="L",
    ),
    "download_button": lambda: ui.download_button("L", endpoint="/x"),
    "grid": lambda: ui.grid("x"),
    "grouped_bar_chart": lambda: ui.grouped_bar_chart("T", labels=["p", "q"], series=SERIES),
    "header_bar": lambda: ui.header_bar("T"),
    "heading": lambda: ui.heading("T"),
    "hstack": lambda: ui.hstack("x"),
    "icon_button": lambda: ui.icon_button("refresh", "L", GO),
    "json_editor": lambda: ui.json_editor("L", name="n"),
    "lazy": lambda: ui.lazy(endpoint="/x"),
    "line_chart": lambda: ui.line_chart("T", labels=["p", "q"], series=SERIES),
    "link_button": lambda: ui.link_button("L", href="/x"),
    "list_view": lambda: ui.list_view(ui.list_row("a")),
    "logo": ui.logo,
    "markdown_editor": lambda: ui.markdown_editor("L", name="n", preview_endpoint="/p"),
    "message": lambda: ui.message("x"),
    "model_form": lambda: ui.model_form(_Form, endpoint="/f", labels={"name": "Name"}),
    "month_field": lambda: ui.month_field("L", name="n"),
    "multi_select": lambda: ui.multi_select("L", name="n", options=OPTIONS),
    "nav_list": lambda: ui.nav_list(NavItem(label="a", href="/a"), label="L"),
    "number_field": lambda: ui.number_field("L", name="n"),
    "password_field": lambda: ui.password_field("L", name="n"),
    "open_dialog": lambda: ui.open_dialog("L", target=Target(id="dlg")),
    "pagination": lambda: ui.pagination(
        Paging(total=30, per_page=10, number=2), endpoint="/p", target=Target(id="t")
    ),
    "radio_group": lambda: ui.radio_group("L", name="n", options=OPTIONS),
    "scroll_area": lambda: ui.scroll_area("x", label="L"),
    "section": lambda: ui.section("x", title="T"),
    "select": lambda: ui.select("L", name="n", options=OPTIONS),
    "slider": lambda: ui.slider("L", name="n", min=0, max=5),
    "split_view": lambda: ui.split_view("side", "x", label="L"),
    "stats": lambda: ui.stats(ui.stat("a", value="1")),
    "switch": lambda: ui.switch("L", name="n"),
    "text_area": lambda: ui.text_area("L", name="n"),
    "time_field": lambda: ui.time_field("L", name="n"),
    "timeline": lambda: ui.timeline(
        TimelineEntry(title="t", at=datetime(2026, 1, 1, tzinfo=UTC)), label="L"
    ),
    "toolbar": lambda: ui.toolbar("x", label="L"),
    "value_list": lambda: ui.value_list("L", name="n"),
    "vstack": lambda: ui.vstack("x"),
    "waterfall": lambda: ui.waterfall(WaterfallSpan(label="s", start=0, duration=1), label="L"),
    "week_field": lambda: ui.week_field("L", name="n"),
}
