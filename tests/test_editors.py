import math
import time
from collections import UserString
from collections.abc import MutableMapping, MutableSequence
from types import MappingProxyType

import pytest

from paive.components import (
    JSON_EDITOR,
    JSON_FORMAT,
    JSON_INVALID,
    SHOW,
    STYLES,
    Action,
    LazyTab,
    Tab,
    _editors,  # pyright: ignore[reportPrivateUsage]
    ui,
)
from paive.components import _editors as editors
from paive.components._editors import json_editor, markdown_editor, parse_json_field
from paive.components._navigation import tab_panel_id, tabs
from paive.markup import MarkupError, render
from tests._client import client_source
from tests._helpers import shallow_then_endless

HOSTILE = '"><script>alert(1)</script>'


def test_json_editor_is_a_monospace_text_area_with_a_live_message() -> None:
    html = render(json_editor("Payload", name="payload", hint="An object"))
    assert '<label for="pv-payload"' in html
    assert 'id="pv-payload" name="payload" rows="12" spellcheck="false"' in html
    assert 'aria-describedby="pv-payload-hint pv-payload-json"' in html
    assert f'data-{JSON_EDITOR}="pv-payload-json"' in html
    # a polite live region which is there from the start, empty - not an alert
    assert '<span id="pv-payload-json" aria-live="polite"' in html
    assert f'data-{JSON_INVALID}="Not valid JSON: {{reason}}"' in html
    assert "role=" not in html.split("<textarea")[1].split("</textarea>")[1]
    assert "aria-invalid" not in html
    assert f'<button type="button" data-{JSON_FORMAT}="pv-payload"' in html
    assert ">Format</button>" in html


def test_json_editor_writes_a_value_as_json_with_an_indent_of_two() -> None:
    html = render(json_editor("P", name="p", value={"a": [1, "ż"]}))
    assert "{\n  &quot;a&quot;: [\n    1,\n    &quot;ż&quot;\n  ]\n}" in html
    # any mapping and sequence a JsonValue takes, not only those json writes
    html = render(json_editor("P", name="p", value=MappingProxyType({"a": range(2)})))
    assert "{\n  &quot;a&quot;: [\n    0,\n    1\n  ]\n}" in html


def test_json_editor_keeps_a_text_as_typed_and_none_empty() -> None:
    assert ">{not json</textarea>" in render(json_editor("P", name="p", value="{not json"))
    assert "></textarea>" in render(json_editor("P", name="p"))
    assert ">null</textarea>" not in render(json_editor("P", name="p", value=None))


@pytest.mark.parametrize("value", [0, False, 1.5, [], {}])
def test_json_editor_dumps_every_value_which_is_not_a_text(value: object) -> None:
    html = render(json_editor("P", name="p", value=value))  # pyright: ignore[reportArgumentType]
    assert "<textarea" in html


def test_json_editor_refuses_a_value_which_is_not_json() -> None:
    with pytest.raises(MarkupError):
        json_editor("P", name="p", value=object())  # pyright: ignore[reportArgumentType]
    loop: MutableSequence[object] = []
    loop.append(loop)
    with pytest.raises(MarkupError):
        json_editor("P", name="p", value=loop)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        json_editor("P", name="p", value={"a": memoryview(b"x")})  # pyright: ignore[reportArgumentType]

    # numbers JSON has no form for, which parse_json_field and the browser refuse
    for number in (math.nan, math.inf, -math.inf):
        with pytest.raises(MarkupError):
            json_editor("P", name="p", value={"n": number})

    # what holds itself, what is too deep for json and text which is not a str
    holder: MutableMapping[str, object] = {}
    holder["a"] = MappingProxyType(holder)
    twice: MutableMapping[str, object] = {}
    twice["a"] = twice
    twice["b"] = twice
    endless = shallow_then_endless()
    assert not list(endless)  # read once: endlessly deep from now on
    for refused in (holder, twice, {"a": UserString("ab")}):
        started: float = time.perf_counter()
        with pytest.raises(MarkupError):
            json_editor("P", name="p", value=refused)  # pyright: ignore[reportArgumentType]

        assert time.perf_counter() - started < 1

    # recursing until the stack runs out takes a while under the load of the whole suite (the
    # collector walks every object the levels made) - it is refused, its time is not the point
    refused = endless
    with pytest.raises(MarkupError):
        json_editor("P", name="p", value=refused)  # pyright: ignore[reportArgumentType]


def test_json_editor_writes_a_value_as_deep_as_parse_json_field_reads_it() -> None:
    # no limit of its own: what the server read back from the field is given to it again
    text: str = '{"a": ' * 200 + "1" + "}" * 200
    html = render(json_editor("P", name="p", value=parse_json_field(text)))
    assert html.count("&quot;a&quot;: {") == 199


def test_json_editor_shows_the_error_of_the_server_as_a_field_does() -> None:
    html = render(json_editor("P", name="p", error="Expecting value at line 1, column 1"))
    assert 'aria-describedby="pv-p-json pv-p-error"' in html
    assert 'aria-invalid="true"' in html
    assert '<span id="pv-p-error"' in html
    assert 'role="alert"' not in html


def test_json_editor_takes_an_id_and_marks_required() -> None:
    html = render(json_editor("P", name="p", id="mine", required=True, rows=3))
    assert 'for="mine"' in html
    assert 'id="mine-json"' in html
    assert " required" in html
    assert 'rows="3"' in html
    with pytest.raises(MarkupError):
        json_editor("P", name="p", id="a b")


def test_json_editor_takes_its_texts_and_escapes_them() -> None:
    html = render(
        json_editor("P", name="p", invalid="Błąd: {reason}", format_label="Formatuj", hint=HOSTILE)
    )
    assert 'data-json-invalid="Błąd: {reason}"' in html
    assert ">Formatuj</button>" in html
    assert "<script>" not in html
    assert "<script>" not in render(json_editor(HOSTILE, name="p", value=HOSTILE, error=HOSTILE))
    assert "<script>" not in render(
        json_editor("P", name="p", invalid=HOSTILE, format_label=HOSTILE)
    )


def test_json_editor_keeps_braces_the_text_escapes_and_refuses_other_fields() -> None:
    assert 'data-json-invalid="{x} {reason}"' in render(
        json_editor("P", name="p", invalid="{{x}} {reason}")
    )
    assert 'data-json-invalid="No reason"' in render(
        json_editor("P", name="p", invalid="No reason")
    )
    for bad in ("{other}", "{0}", "{reason[0]}", "{reason.nope}", "{{reason}}", "{", "{}"):
        with pytest.raises(MarkupError):
            json_editor("P", name="p", invalid=bad)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ('{"a": [1, 2.5, null, true]}', {"a": [1, 2.5, None, True]}),
        ("  [1]  ", [1]),
        ('"text"', "text"),
        ("0", 0),
        ("null", None),
    ],
)
def test_parse_json_field_reads_json(text: str, value: object) -> None:
    assert parse_json_field(text) == value


@pytest.mark.parametrize(
    "text",
    ["", "  ", "{", "{'a': 1}", "[1,]", "NaN", "Infinity", "-Infinity", '{"a": NaN}', "[" * 100000],
)
def test_parse_json_field_raises_a_value_error_for_what_is_not_json(text: str) -> None:
    with pytest.raises(ValueError, match=r".+"):
        parse_json_field(text)


def test_parse_json_field_names_the_reason_and_the_place() -> None:
    with pytest.raises(ValueError, match=r"^Expecting ',' delimiter at line 2, column 1$"):
        parse_json_field('{"a": 1\n"b": 2}')
    with pytest.raises(ValueError, match="NaN is not valid JSON"):
        parse_json_field("NaN")


def test_markdown_editor_is_tabs_of_a_text_area_and_a_preview() -> None:
    html = render(
        markdown_editor("Body", name="body", preview_endpoint="/preview", hint="Markdown")
    )
    assert 'role="tablist" aria-label="Body"' in html
    assert ">Write</button>" in html
    assert ">Preview</button>" in html
    assert 'id="pv-body-editor-panel-write"' in html
    assert '<textarea id="pv-body" name="body" rows="10"' in html
    assert 'aria-describedby="pv-body-hint"' in html
    # only the first panel is shown
    assert html.count(" hidden") == 1


def test_markdown_editor_posts_the_text_every_time_the_preview_is_shown() -> None:
    html = render(markdown_editor("Body", name="body", preview_endpoint="/preview"))
    panel = tab_panel_id("pv-body-editor", "preview")
    assert panel == "pv-body-editor-panel-preview"
    assert (
        f'<div hx-post="/preview" hx-include="#pv-body" hx-trigger="{SHOW} from:#{panel}" '
        'hx-encoding="application/x-www-form-urlencoded" hx-sync="this:replace">'
    ) in html
    # every time - not once
    assert "once" not in html
    # it is not a request of the panel, so no panel loads on its own
    assert 'hx-trigger="load"' not in html
    assert '<p role="status"' in html
    assert "Loading preview…" in html


def test_markdown_editor_takes_its_texts_value_and_id() -> None:
    html = render(
        markdown_editor(
            "Treść",
            name="body",
            preview_endpoint="/p",
            value="# Hi",
            id="mine",
            rows=4,
            required=True,
            error="Too short",
            write_label="Pisz",
            preview_label="Podgląd",
            loading="Ładowanie…",
        )
    )
    assert ">Pisz</button>" in html
    assert ">Podgląd</button>" in html
    assert "Ładowanie…" in html
    assert ">Treść<" in html and 'for="mine"' in html
    assert 'id="mine"' in html
    assert 'hx-include="#mine"' in html
    assert 'id="mine-editor-panel-preview"' in html
    assert "># Hi</textarea>" in html
    assert 'aria-invalid="true"' in html
    assert 'rows="4"' in html


def test_markdown_editor_refuses_what_it_cannot_point_at_and_escapes() -> None:
    with pytest.raises(MarkupError):
        markdown_editor("B", name="b", preview_endpoint="javascript:alert(1)")
    with pytest.raises(MarkupError):
        markdown_editor("B", name="b", preview_endpoint="/p", id="a b")
    with pytest.raises(Exception, match=r".+"):
        # an id which is not one a selector can hold
        markdown_editor("B", name="b", preview_endpoint="/p", id="a.b")
    html = render(
        markdown_editor(
            HOSTILE,
            name="b",
            preview_endpoint="/p",
            value=HOSTILE,
            hint=HOSTILE,
            error=HOSTILE,
            write_label=HOSTILE,
            preview_label=HOSTILE,
            loading=HOSTILE,
        )
    )
    assert "<script>" not in html


def test_the_tabs_still_load_their_panels_once_as_before() -> None:
    html = render(
        tabs(
            Tab(key="a", label="A", content=None),
            LazyTab(key="b", label="B", endpoint="/b"),
            label="x",
            id="t",
        )
    )
    assert 'hx-trigger="pv:show once"' in html


def test_the_editors_are_in_the_namespace_and_their_styles_declared() -> None:
    assert ui.json_editor is json_editor
    assert ui.markdown_editor is markdown_editor
    assert STYLES.stylesheet()


def test_the_live_requests_are_urlencoded_whatever_the_form_around_them_sends() -> None:
    from paive.components import ui

    encoding = 'hx-encoding="application/x-www-form-urlencoded"'
    for control in (
        ui.field("F", name="f", validate_endpoint="/check"),
        ui.select("S", name="s", options=["a"], validate_endpoint="/check"),
        ui.text_area("T", name="t", validate_endpoint="/check"),
        ui.markdown_editor("M", name="m", preview_endpoint="/p"),
        ui.segmented("V", name="v", options=["a"], action=Action(endpoint="/v", method="post")),
    ):
        assert encoding in render(control)
    inside = render(
        ui.form(ui.field("F", name="f", validate_endpoint="/check"), endpoint="/x", multipart=True)
    )
    assert 'enctype="multipart/form-data"' in inside
    assert inside.count(encoding) == 1
    assert "hx-encoding" not in render(ui.field("F", name="f"))


def test_the_markdown_editor_has_one_real_label_for_its_text_area() -> None:
    html = render(markdown_editor("Body", name="body", preview_endpoint="/p", required=True))
    assert html.index("Body") < html.index('role="tablist"')
    assert html.startswith("<div")
    assert 'aria-label="Body"' in html
    # exactly one label, the one above the tabs, pointing at the text area
    assert html.count("<label") == 1
    assert '<label for="pv-body"' in html[: html.index('role="tablist"')]
    assert '<textarea id="pv-body"' in html
    assert 'for="pv-body"' in html and html.count('for="pv-body"') == 1
    # nothing hides a label of either panel: the preview may hold the labels of task list items
    assert "tabpanel" not in _editors.STYLES.stylesheet()
    assert "label" not in _editors.STYLES.stylesheet()


def test_a_task_list_label_of_the_preview_is_not_hidden() -> None:
    from paive.components._layout import VISUALLY_HIDDEN

    preview = render(ui.markdown("- [ ] x"))
    assert "<label" in preview
    editor = render(markdown_editor("Body", name="body", preview_endpoint="/p"))
    # the only styles which could hide it: no rule of the editor reaches a label in a panel
    assert VISUALLY_HIDDEN.name not in editor
    assert VISUALLY_HIDDEN.name not in preview
    assert all(
        "label" not in rule.suffix for style in _editors.STYLES.styles for rule in style.rules
    )


def test_the_client_script_drops_the_message_of_the_server_on_the_first_edit() -> None:
    script = client_source()
    assert "dropServerError(area)" in script
    assert "`${area.id}${ERROR_SUFFIX}`" in script


def test_the_json_editor_sits_on_the_page_ground_in_the_mono_of_the_code() -> None:
    html = render(json_editor("Payload", name="payload"))
    assert editors._CODE_SURFACE.name in html
    css = editors._CODE_SURFACE.css.replace(": ", ":")
    assert css.count("background:var(--pv-bg)") == 2
    assert ":hover" in css


def test_the_markdown_editor_stands_on_the_second_surface_and_its_text_on_the_page_ground() -> None:
    css = editors._MARKDOWN_BOX.css.replace(": ", ":")
    assert "background:var(--pv-surface-2);border-radius:var(--pv-radius)" in css
    assert "textarea{font-family:var(--pv-mono);font-size:0.8125rem;" in css
    assert "textarea:hover{background:var(--pv-bg)}" in css
    html = render(markdown_editor("Body", name="body", preview_endpoint="/preview"))
    assert editors._MARKDOWN_BOX.name in html
