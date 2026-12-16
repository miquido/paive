import re
from collections.abc import Sequence

import pytest
from haiway import State, ValidationError, ctx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from paive import FormErrors, Texts, bind_form, read_form_values, ui
from paive.components import (
    SELECTION,
    SELECTION_SCOPE,
    Action,
    BulkAction,
    Column,
    Row,
    Selection,
    Target,
)
from paive.components._fields import CHECKBOX
from paive.markup import MarkupError, render
from tests._asgi import call

FORM = Target(id="bar")
HEAD = ("Task", Column(name="Hours", numeric=True))


def rows(*keys: str) -> Sequence[Row]:
    return [Row(key=key, cells=[f"Task {key}", 1]) for key in keys]


def inputs_of(html: str) -> Sequence[str]:
    return re.findall(r"<input [^>]*>", html)


def test_a_table_with_a_selection_has_a_checkbox_for_every_row_and_one_for_all() -> None:
    html = render(
        ui.table(
            HEAD,
            rows("a", "b"),
            label="T",
            row_headers=True,
            selection=Selection(form=FORM, selected={"b"}),
        )
    )
    found = inputs_of(html)
    assert len(found) == 3
    # the head holds the one which selects every row shown, without a name: it sends nothing
    assert 'aria-label="Select all shown rows"' in found[0]
    assert 'data-selection="all"' in found[0]
    assert "name=" not in found[0]
    assert "checked" not in found[0]
    # the row sends its key to the form of the bar, by the form attribute
    assert 'id="bar-row-a" name="selected" value="a" form="bar" aria-label="Select"' in found[1]
    assert "checked" not in found[1]
    assert 'value="b"' in found[2]
    assert "checked" in found[2]
    # "Select" and the name of the row: the checkbox itself, then the first cell
    assert 'aria-labelledby="bar-row-a bar-cell-a"' in found[1]
    assert '<th id="bar-cell-a" scope="row">Task a</th>' in html
    # the box of the head is first, ahead of the columns
    assert html.index('data-selection="all"') < html.index("Task</th>")


def test_every_row_selected_checks_the_box_of_the_head() -> None:
    selection = Selection(form=FORM, selected={"a", "b"})
    html = render(ui.table(HEAD, rows("a", "b"), label="T", selection=selection))
    assert "checked" in inputs_of(html)[0]
    assert '<td id="bar-cell-a">Task a</td>' in html


def test_the_ids_of_the_checkbox_and_of_the_cell_of_a_key_never_meet_those_of_another() -> None:
    # "x-cell" would be the cell of "x" and the checkbox of "x-cell" under one infix
    html = render(
        ui.table(HEAD, rows("x", "x-cell", "row-x"), label="T", selection=Selection(form=FORM))
    )
    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids)) == 6
    assert {"bar-row-x", "bar-cell-x", "bar-row-x-cell", "bar-cell-x-cell"} <= set(ids)


def test_the_selected_keys_are_checked_as_the_key_of_a_row_is() -> None:
    assert Selection(form=FORM, selected={"a-1", "b_2"}).selected == {"a-1", "b_2"}
    for key in ("a b", "", 'a"b', "a/b"):
        with pytest.raises(ValidationError, match="selected key"):
            Selection(form=FORM, selected={key})


def test_the_keys_with_no_row_shown_are_hidden_inputs_of_the_same_form() -> None:
    selection = Selection(form=FORM, name="chosen", selected={"z", "a", "y"})
    html = render(ui.table(HEAD, rows("a"), label="T", selection=selection))
    hidden = [item for item in inputs_of(html) if 'type="hidden"' in item]
    assert hidden == [
        '<input type="hidden" name="chosen" value="y" form="bar" data-selection="kept">',
        '<input type="hidden" name="chosen" value="z" form="bar" data-selection="kept">',
    ]
    # in a container which is not shown, inside the region of the table
    assert "<div hidden><input" in html
    assert html.index("<div hidden>") < html.rindex("</div>")
    # none to keep, no container
    assert "hidden" not in render(
        ui.table(HEAD, rows("a"), label="T", selection=Selection(form=FORM, selected={"a"}))
    )


def test_a_table_without_rows_still_keeps_the_selected_keys() -> None:
    html = render(ui.table(HEAD, [], label="T", selection=Selection(form=FORM, selected={"z"})))
    assert "Nothing to show." in html
    assert 'type="hidden" name="selected" value="z" form="bar"' in html
    assert "<input" not in render(ui.table(HEAD, [], label="T", selection=Selection(form=FORM)))


def test_a_row_without_a_key_a_bare_row_and_a_repeated_key_are_refused() -> None:
    selection = Selection(form=FORM)
    with pytest.raises(MarkupError, match=r"Row 2 .* has no key"):
        ui.table(HEAD, [*rows("a"), Row(cells=["x", 1])], label="T", selection=selection)

    with pytest.raises(MarkupError, match="bare sequence"):
        ui.table(HEAD, [["x", 1]], label="T", selection=selection)

    with pytest.raises(MarkupError, match="'a'"):
        ui.table(HEAD, rows("a", "b", "a"), label="T", selection=selection)

    with pytest.raises(MarkupError, match="head"):
        ui.table((), [Row(cells=[], key="a")], label="T", selection=selection)

    with pytest.raises(ValidationError):
        Row(cells=["x"], key="a b")

    with pytest.raises(ValidationError):
        Selection(form=FORM, name=" ")


def test_a_table_without_a_selection_has_no_checkbox_and_needs_no_key() -> None:
    html = render(ui.table(HEAD, [Row(cells=["a", 1]), ["b", 2]], label="T"))
    assert "<input" not in html
    assert "selection" not in html


def test_the_rows_alone_are_the_rows_of_a_table_with_the_same_cells() -> None:
    selection = Selection(form=FORM, selected={"a"})
    alone = render(ui.table_rows(HEAD, rows("a", "b"), selection=selection))
    whole = render(ui.table(HEAD, rows("a", "b"), label="T", selection=selection))
    assert alone.startswith("<tr>")
    assert "<table" not in alone
    assert alone in whole
    assert render(ui.table_rows(HEAD, [], selection=selection)) == ""
    with pytest.raises(MarkupError, match="'a'"):
        ui.table_rows(HEAD, rows("a", "a"), selection=selection)

    named = render(ui.table_rows(HEAD, rows("a"), selection=selection, select_label="Wybierz"))
    assert 'aria-label="Wybierz"' in named


def test_the_bar_is_the_form_of_the_selection_with_a_polite_count_and_the_buttons() -> None:
    action = Action(endpoint="/done", method="post", target=Target(id="list"))
    html = render(
        ui.bulk_actions(
            BulkAction(label="Done", action=action), selection=Selection(form=FORM, scope="all")
        )
    )
    assert html.startswith('<form id="bar" aria-label="Bulk actions"')
    assert f'data-{SELECTION}="Selected: {{count}}"' in html
    assert f'data-{SELECTION_SCOPE}="all"' in html
    assert '<p role="status"' in html
    assert ">Selected: 0</p>" in html
    # a button with nothing to act on is dimmed, never disabled: it keeps the focus
    assert html.count('aria-disabled="true"') == 2
    assert "disabled>" not in html
    assert 'hx-post="/done"' in html
    assert "hx-include" not in html
    assert f'data-{SELECTION}="clear"' in html
    assert ">Clear selection</button>" in html


def test_the_count_and_the_buttons_follow_the_keys_selected_as_rendered() -> None:
    html = render(
        ui.bulk_actions(
            BulkAction(label="Done", action=Action(endpoint="/d", method="post")),
            selection=Selection(form=FORM, selected={"a", "b", "c"}),
            status="Wybrano: {count}",
            label="Zbiorczo",
            clear_label="Wyczyść",
        )
    )
    assert ">Wybrano: 3</p>" in html
    assert "aria-disabled" not in html
    assert 'aria-label="Zbiorczo"' in html
    assert ">Wyczyść</button>" in html


def test_a_get_and_a_delete_include_the_checkboxes_of_the_form_a_post_sends_the_form() -> None:
    selection = Selection(form=FORM)

    def sent(method: str, include: str | None = None) -> str:
        action = Action(endpoint="/x", method=method, include=include)  # pyright: ignore[reportArgumentType]
        return render(ui.bulk_actions(BulkAction(label="Go", action=action), selection=selection))

    for method in ("get", "delete"):
        assert 'hx-include="[form=&quot;bar&quot;]"' in sent(method)

    assert 'hx-include="[form=&quot;bar&quot;], #more"' in sent("get", "#more")
    for method in ("post", "put", "patch"):
        assert "hx-include" not in sent(method)

    assert 'hx-include="#more"' in sent("post", "#more")


def test_a_bulk_action_writes_its_icon_before_the_label_and_none_by_default() -> None:
    action = Action(endpoint="/x", method="post")
    selection = Selection(form=FORM)
    plain = render(ui.bulk_actions(BulkAction(label="Go", action=action), selection=selection))
    marked = render(
        ui.bulk_actions(BulkAction(label="Go", action=action, icon="trash"), selection=selection)
    )

    assert "<svg" not in plain
    assert "<svg" in marked
    assert marked.index("<svg") < marked.index("Go</button>")


def test_the_bar_refuses_no_action_and_a_status_which_cannot_be_formatted() -> None:
    selection = Selection(form=FORM)
    with pytest.raises(MarkupError, match="at least one"):
        ui.bulk_actions(selection=selection)

    action = BulkAction(label="Go", action=Action(endpoint="/x", method="post"))
    # the client fills the count by its plain name only: a specification or a conversion would be
    # formatted by the server and left as it is by the script. A text is refused exactly as the
    # field of ``Texts`` is
    for status in ("{number}", "{count[0]}", "{count:d}", "{count!r}", "{}", "{"):
        with pytest.raises(MarkupError, match=r"count|formatted"):
            ui.bulk_actions(action, selection=selection, status=status)

        with pytest.raises(ValidationError):
            Texts(bulk_actions_status=status)


@pytest.mark.asyncio
async def test_the_texts_of_the_selection_come_from_the_context_unless_given() -> None:
    texts = Texts(
        table_select_label="Wybierz",
        table_select_all_label="Wybierz wszystkie",
        bulk_actions_label="Akcje",
        bulk_actions_status="Wybrano: {count}",
        bulk_actions_clear_label="Wyczyść",
    )
    selection = Selection(form=FORM)
    action = BulkAction(label="Go", action=Action(endpoint="/x", method="post"))
    async with ctx.scope("test", texts):
        table = render(ui.table(HEAD, rows("a"), label="T", selection=selection))
        assert 'aria-label="Wybierz"' in table
        assert 'aria-label="Wybierz wszystkie"' in table
        assert 'aria-label="Select' not in table
        later = render(ui.table_rows(HEAD, rows("a"), selection=selection))
        assert 'aria-label="Wybierz"' in later
        bar = render(ui.bulk_actions(action, selection=selection))
        assert ">Wybrano: 0<" in bar
        assert 'aria-label="Akcje"' in bar
        assert ">Wyczyść<" in bar
        given = render(ui.table(HEAD, rows("a"), label="T", selection=selection, select_label="X"))
        assert 'aria-label="X"' in given

    with pytest.raises(ValidationError, match="bulk_actions_status"):
        Texts(bulk_actions_status="{number}")


class Chosen(State):
    selected: Sequence[str] = ()


@pytest.mark.asyncio
async def test_the_keys_of_the_checkboxes_arrive_as_a_repeated_field_of_a_bound_form() -> None:
    async def receive(request: Request) -> Response:
        values = await read_form_values(request, limit=1_000)
        assert values is not None
        match bind_form(Chosen, values):
            case FormErrors():
                return JSONResponse({"refused": True})

            case Chosen(selected=keys):
                return JSONResponse({"selected": list(keys)})

    app = Starlette(routes=[Route("/", receive, methods=["POST"])])
    form = {"content-type": "application/x-www-form-urlencoded"}
    sent = b"selected=3&selected=1&selected=2"
    _, _, body = await call(app, "POST", "/", headers=form, body=sent)
    assert body == b'{"selected":["3","1","2"]}'
    # one key is still a sequence, none is the default
    _, _, one = await call(app, "POST", "/", headers=form, body=b"selected=7")
    assert one == b'{"selected":["7"]}'
    _, _, none = await call(app, "POST", "/", headers=form, body=b"")
    assert none == b'{"selected":[]}'


def test_a_row_is_current_not_selected() -> None:
    html = render(ui.table(("a",), [Row(cells=["x"], current=True), Row(cells=["y"])], label="T"))
    assert html.count('aria-current="true"') == 1
    with pytest.raises(TypeError, match="selected"):
        Row(cells=["x"], selected=True)  # pyright: ignore[reportCallIssue]


def test_the_selection_checkboxes_are_the_checkbox_of_the_fields_on_a_target_of_24_pixels() -> None:
    html = render(
        ui.table(HEAD, rows("a"), label="T", selection=Selection(form=FORM, selected=set()))
    )
    found = inputs_of(html)
    assert len(found) == 2
    assert all(CHECKBOX.name in one for one in found)
    css = CHECKBOX.css.replace(": ", ":")
    assert "width:max(1.5rem, 24px);height:max(1.5rem, 24px)" in css
    # the half-selected head box, which the client script sets, is drawn
    assert any(rule.suffix == ":indeterminate::before" for rule in CHECKBOX.rules)
