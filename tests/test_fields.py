import re
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta, timezone
from enum import IntEnum
from zoneinfo import ZoneInfo

import pytest
from haiway import ValidationError, ctx

from paive import FieldMessage, Formats, ui
from paive.components import SLIDER_OUTPUT, STYLES, Action, Option, OptionGroup, Target
from paive.components import _fields as fields
from paive.components import _inputs as inputs
from paive.components._base import STATE_MOTION, TEXT_STYLES
from paive.components._editors import json_editor, markdown_editor
from paive.components._fields import (
    _FIELD_AUTOGROW,
    _SLIDER,
    _SWITCH,
    checkbox,
    checkbox_group,
    date_field,
    datetime_field,
    field,
    field_id,
    field_target,
    file_field,
    hidden,
    month_field,
    number_field,
    password_field,
    radio_group,
    select,
    slider,
    switch,
    text_area,
    time_field,
    week_field,
)
from paive.components._forms import error_summary
from paive.components._inputs import segmented
from paive.formatting import number
from paive.markup import MarkupError, Node, Style, render
from paive.texts import Texts
from tests._helpers import contrast, scheme_values, styles_of

HOSTILE = '"><script>alert(1)</script>'


def test_the_types_of_a_field_and_what_they_take() -> None:
    for type_ in ("text", "password", "email", "search", "url", "tel"):
        html = render(
            field("F", name="f", type=type_, min_length=2, max_length=9, pattern="[a-z]+")
        )
        assert f'type="{type_}"' in html
        assert 'minlength="2"' in html
        assert 'maxlength="9"' in html
        assert 'pattern="[a-z]+"' in html


def test_a_field_takes_no_range_and_no_step() -> None:
    # numbers and dates have fields of their own: a type checker refuses these, at run time they
    # are a TypeError of the call
    for given in ({"min": "1"}, {"max": "1"}, {"step": 1}):
        with pytest.raises(TypeError):
            field("F", name="f", **given)  # pyright: ignore[reportCallIssue, reportArgumentType]

    with pytest.raises(TypeError):
        number_field("N", name="n", pattern="[0-9]+")  # pyright: ignore[reportCallIssue]


def test_a_field_takes_the_other_attributes() -> None:
    html = render(field("F", name="f", input_mode="numeric", readonly=True, disabled=True))
    assert 'inputmode="numeric"' in html
    assert "readonly" in html
    assert "disabled" in html
    bare = render(field("F", name="f"))
    for absent in ("inputmode", "readonly", "disabled", "list=", "hx-", "-field"):
        assert absent not in bare


def test_a_password_field_is_a_password_input_with_a_hidden_toggle() -> None:
    html = render(
        password_field(
            "Password", name="password", autocomplete="new-password", min_length=8, required=True
        )
    )
    control = re.search(r"<input[^>]*>", html)
    button = re.search(r"<button[^>]*>", html)
    assert control is not None
    assert button is not None
    for written in (
        'id="pv-password"',
        'type="password"',
        'autocomplete="new-password"',
        'minlength="8"',
        "required",
        'spellcheck="false"',
        'autocapitalize="off"',
        'autocorrect="off"',
    ):
        assert written in control[0]
    assert "value=" not in control[0]
    for written in (
        'type="button"',
        " hidden",
        'aria-pressed="false"',
        'aria-controls="pv-password"',
        'aria-label="Show Password"',
        'title="Show Password"',
        'data-password-reveal="Hide Password"',
    ):
        assert written in button[0]
    assert "disabled" not in button[0]
    assert html.count("<svg") == 2
    assert html.count('aria-hidden="true"') == 3  # the two icons and the mark of a required one
    assert html.index("<label") < html.index("<input") < html.index("<button")


def test_a_password_field_disabled_with_its_notes_and_an_id() -> None:
    html = render(
        password_field("P", name="p", id=Target(id="key"), disabled=True, hint="Keep it safe")
    )
    assert re.search(r"<input[^>]* disabled", html)
    assert re.search(r"<button[^>]* disabled", html)
    assert 'aria-controls="key"' in html
    assert 'aria-describedby="key-hint"' in html
    assert html.index("</button>") < html.index('id="key-hint"')

    refused = render(password_field("P", name="p", hint="Keep it safe", error="Too short"))
    assert 'aria-invalid="true"' in refused
    assert 'aria-describedby="pv-p-error"' in refused
    assert "Too short" in refused
    assert "Keep it safe" not in refused
    assert refused.index("</button>") < refused.index('id="pv-p-error"')


def test_a_password_field_takes_the_focus_and_a_placeholder_when_asked_to() -> None:
    control = re.search(
        r"<input[^>]*>",
        render(password_field("P", name="p", autofocus=True, placeholder='Your "key"')),
    )
    assert control is not None
    assert " autofocus" in control[0]
    assert 'placeholder="Your &quot;key&quot;"' in control[0]

    plain = render(password_field("P", name="p"))
    assert "autofocus" not in plain
    assert "placeholder" not in plain


def test_the_words_of_a_password_field_are_those_of_the_caller_or_of_texts() -> None:
    html = render(password_field("P", name="p", reveal_label="Look", hide_label="Cover"))
    assert 'aria-label="Look"' in html
    assert 'title="Look"' in html
    assert 'data-password-reveal="Cover"' in html

    for given in ({"reveal_label": " "}, {"hide_label": ""}):
        with pytest.raises(MarkupError, match="button label"):
            password_field("P", name="p", **given)

    with pytest.raises(MarkupError, match="A field label"):
        password_field(" ", name="p")


@pytest.mark.asyncio
async def test_the_texts_of_a_password_field_come_from_the_context() -> None:
    texts = Texts(
        password_field_reveal_label="Pokaż: {label}", password_field_hide_label="Ukryj: {label}"
    )
    async with ctx.scope("test", texts):
        html = render(password_field("Hasło", name="p"))

    assert 'aria-label="Pokaż: Hasło"' in html
    assert 'data-password-reveal="Ukryj: Hasło"' in html


def test_a_password_field_escapes_its_texts() -> None:
    html = render(password_field(HOSTILE, name="p", hint=HOSTILE, hide_label=HOSTILE))
    assert "<script>" not in html


def test_a_field_of_the_password_type_has_no_button() -> None:
    html = render(field("P", name="p", type="password", value="s"))
    assert "<button" not in html
    assert "spellcheck" not in html
    assert 'value="s"' in html


def test_suggestions_are_a_datalist_linked_by_the_control() -> None:
    html = render(field("F", name="f", suggestions=("a", HOSTILE)))
    assert 'list="pv-f-suggestions"' in html
    assert '<datalist id="pv-f-suggestions">' in html
    assert '<option value="a">' in html
    assert "<script>" not in html
    assert "<datalist" not in render(field("F", name="f", suggestions=()))
    with pytest.raises(MarkupError, match="suggestions"):
        field("F", name="f", type="password", suggestions=("a",))


def test_live_validation_asks_on_change_and_replaces_the_field() -> None:
    html = render(field("Email", name="email", type="email", validate_endpoint="check/email"))
    assert '<div id="pv-email-field"' in html
    assert 'hx-post="check/email"' in html
    assert 'hx-trigger="change"' in html
    assert 'hx-target="#pv-email-field"' in html
    assert 'hx-swap="outerHTML"' in html
    assert 'hx-sync="this:replace"' in html
    # the control keeps its id, so the focus is put back
    assert 'id="pv-email"' in html
    assert "keyup" not in html
    assert "delay" not in html
    assert field_target("pv-email") == Target(id="pv-email-field")
    custom = render(field("E", name="e", id="mine", validate_endpoint="x"))
    assert 'id="mine-field"' in custom
    assert 'hx-target="#mine-field"' in custom
    for build in (
        lambda: select("S", name="s", options=("a",), validate_endpoint="x"),
        lambda: text_area("T", name="t", validate_endpoint="x"),
    ):
        rendered = render(build())
        assert 'hx-trigger="change"' in rendered
        assert 'hx-sync="this:replace"' in rendered
        assert "-field" in rendered

    with pytest.raises(MarkupError):
        field("F", name="f", validate_endpoint="javascript:alert(1)")


def test_the_error_of_a_validated_field_is_one_alert_on_the_error_element() -> None:
    html = render(field("F", name="f", validate_endpoint="x", error=HOSTILE))
    assert html.count('role="alert"') == 1
    assert "aria-live" not in html
    assert "<script>" not in html


def test_text_area_takes_its_added_attributes() -> None:
    html = render(
        text_area("T", name="t", min_length=3, placeholder=HOSTILE, readonly=True, disabled=True)
    )
    assert 'minlength="3"' in html
    assert "readonly" in html
    assert "disabled" in html
    assert "<script>" not in html
    plain = render(text_area("T", name="t"))
    assert "minlength" not in plain
    assert _FIELD_AUTOGROW.name not in plain
    assert _FIELD_AUTOGROW.name in render(text_area("T", name="t", autogrow=True))
    assert "field-sizing:content" in _FIELD_AUTOGROW.css.replace(" ", "")


def test_a_text_area_and_a_select_write_autocomplete_and_autofocus_on_their_control() -> None:
    area = render(
        text_area("Address", name="address", autocomplete="street-address", autofocus=True)
    )
    assert 'name="address" rows="4" autocomplete="street-address" autofocus' in area

    chosen = render(
        select(
            "Country", name="country", options=("pl", "de"), autocomplete="country", autofocus=True
        )
    )
    assert '<select id="pv-country" name="country" autocomplete="country" autofocus' in chosen

    for plain in (
        render(text_area("T", name="t")),
        render(select("S", name="s", options=("a",))),
    ):
        assert "autocomplete" not in plain
        assert "autofocus" not in plain


def test_select_takes_options_groups_and_disabled_ones() -> None:
    html = render(
        select(
            "S",
            name="s",
            options=(
                "a",
                Option(value="b", label=HOSTILE, disabled=True),
                OptionGroup(label="Group", options=("c", Option(value="d", label="D"))),
            ),
            value="d",
            disabled=True,
        )
    )
    assert '<option value="a">a</option>' in html
    assert '<option value="b" disabled>' in html
    assert '<optgroup label="Group">' in html
    assert '<option value="d" selected>D</option>' in html
    assert "<script>" not in html
    assert "disabled" in html


def test_select_refuses_what_cannot_be_chosen() -> None:
    options = ("a", Option(value="b", disabled=True))
    with pytest.raises(MarkupError, match="enabled"):
        select("S", name="s", options=options, value="b")

    with pytest.raises(MarkupError):
        select("S", name="s", options=options, value="z")

    with pytest.raises(MarkupError, match="placeholder"):
        select("S", name="s", options=("",))

    with pytest.raises(MarkupError, match="twice"):
        select("S", name="s", options=("a", OptionGroup(label="G", options=("a",))))


def test_an_empty_option_or_group_is_refused_when_it_is_made() -> None:
    with pytest.raises(ValidationError):
        Option(value="")

    with pytest.raises(ValidationError):
        OptionGroup(label="G", options=())

    assert Option(value="a").value == "a"


def test_a_required_select_without_a_value_shows_the_empty_option_first() -> None:
    html = render(select("S", name="s", options=("a", "b"), required=True))
    assert html.index('<option value="" selected>') < html.index('<option value="a"')
    assert "required" in html
    chosen = render(select("S", name="s", options=("a", "b"), required=True, value="b"))
    assert 'value=""' not in chosen
    assert '<option value="b" selected>' in chosen


def test_one_rule_gives_the_id_of_every_control() -> None:
    # derived ids are always selectable, whatever the name is
    assert field_id(None, "user.email") == "pv-user-email"
    assert field_id(None, "a[0]") == "pv-a-0-"
    assert field_id(None, "9") == "pv-9"
    assert field_id("mine", "x") == "mine"
    for build in (
        lambda: field("E", name="user.email", validate_endpoint="check"),
        lambda: markdown_editor("B", name="post.body", preview_endpoint="p"),
        lambda: json_editor("J", name="a.b"),
    ):
        assert 'id="pv-' in render(build())

    # explicit ids are held to the same rule, as a MarkupError
    for bad in ("user.email", "1a", "a b", '"x', ""):
        with pytest.raises(MarkupError):
            field_id(bad, "x")

        with pytest.raises(MarkupError):
            field("F", name="f", id=bad)

        with pytest.raises(MarkupError):
            select("S", name="s", options=("a",), id=bad)

    # the error summary links by the same function, for every kind of field
    assert 'id="pv-terms"' in render(checkbox("T", name="terms"))
    assert 'id="pv-terms"' in render(switch("T", name="terms"))
    assert 'href="#pv-terms"' in render(
        error_summary(FieldMessage(field="terms", message="Accept"))
    )
    assert 'href="#pv-user-email"' in render(
        error_summary(FieldMessage(field="user.email", message="Bad"))
    )
    assert 'href="#mine"' in render(
        error_summary(FieldMessage(field="x", message="Bad"), ids={"x": "mine"})
    )


def test_only_the_error_of_a_live_field_is_an_alert() -> None:
    for html in (
        render(field("F", name="f", error="e")),
        render(select("S", name="s", options=("a",), error="e")),
        render(text_area("T", name="t", error="e")),
        render(checkbox("C", name="c", error="e")),
        render(checkbox_group("G", name="g", options=("a",), error="e")),
        render(json_editor("J", name="j", error="e")),
    ):
        assert 'role="alert"' not in html
        assert "-error" in html

    for html in (
        render(field("F", name="f", validate_endpoint="v", error="e")),
        render(select("S", name="s", options=("a",), validate_endpoint="v", error="e")),
        render(text_area("T", name="t", validate_endpoint="v", error="e")),
    ):
        assert html.count('role="alert"') == 1


def test_the_error_suffix_is_the_one_client_js_reads() -> None:
    assert fields.ERROR_SUFFIX == "-error"
    assert f'id="pv-f{fields.ERROR_SUFFIX}"' in render(field("F", name="f", error="e"))


def test_a_choice_target_is_at_least_24_pixels() -> None:
    for style in (fields.CHECKBOX, fields._RADIO, fields._SWITCH, fields._CHOICE, fields._SLIDER):  # pyright: ignore[reportPrivateUsage]
        assert "max(1.5rem, 24px)" in style.css


def test_a_checkbox_group_is_a_fieldset_of_checkboxes_with_ids_of_their_own() -> None:
    html = render(
        checkbox_group(
            "Tags",
            name="tag",
            options=("a", Option(value="b", label="B", disabled=True)),
            values=("a",),
            required=True,
            hint="Pick",
            error=HOSTILE,
        )
    )
    assert '<fieldset id="pv-tag" aria-describedby="pv-tag-error"' in html
    assert 'id="pv-tag-hint"' not in html
    assert "<legend>Tags<span" in html
    assert 'aria-hidden="true"' in html
    assert 'id="pv-tag-0"' in html
    assert 'id="pv-tag-1"' in html
    assert 'value="a" checked' in html
    assert html.count("checked") == 1
    assert "disabled" in html
    # HTML cannot require "at least one"
    assert " required" not in html
    assert 'id="pv-tag-error"' in html
    assert 'role="alert"' not in html
    assert "<script>" not in html
    assert 'id="mine-0"' in render(checkbox_group("T", name="t", options=("a",), id="mine"))


def test_a_group_takes_a_layout_and_refuses_misuse() -> None:
    stack = render(checkbox_group("T", name="t", options=("a",)))
    inline = render(checkbox_group("T", name="t", options=("a",), layout="inline"))
    assert stack != inline
    with pytest.raises(MarkupError, match="layout"):
        checkbox_group("T", name="t", options=("a",), layout="grid")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="at least one"):
        checkbox_group("T", name="t", options=())

    with pytest.raises(MarkupError, match="not one of"):
        checkbox_group("T", name="t", options=("a",), values=("z",))

    with pytest.raises(MarkupError, match="collection"):
        checkbox_group("T", name="t", options=("ab",), values="ab")

    with pytest.raises(MarkupError):
        radio_group("T", name="t", options=("a",), value="z")

    with pytest.raises(MarkupError):
        radio_group("T", name="t", options=("a", "a"))

    with pytest.raises(MarkupError):
        checkbox_group("T", name="t", options=("a",), id='a"b')


def test_a_radio_group_is_native_about_required() -> None:
    html = render(
        radio_group("Size", name="size", options=("s", "m"), value="m", required=True, hint="h")
    )
    assert 'type="radio"' in html
    assert html.count("required") == 2
    assert 'value="m" checked' in html
    assert html.count("checked") == 1
    assert 'aria-describedby="pv-size-hint"' in html
    assert "required" not in render(radio_group("Size", name="size", options=("s",)))
    assert "checked" not in render(radio_group("Size", name="size", options=("s",)))


def test_a_switch_is_a_checkbox_with_its_role() -> None:
    html = render(switch("Alerts", name="alerts", checked=True, hint="h", error=HOSTILE))
    assert 'type="checkbox"' in html
    assert 'role="switch"' in html
    assert "checked" in html
    assert 'id="pv-alerts"' in html
    assert 'aria-describedby="pv-alerts-error"' in html
    assert "<script>" not in html
    assert "disabled" in render(switch("A", name="a", disabled=True))
    css = _SWITCH.css
    assert "appearance:none" in css.replace(" ", "")
    assert "forced-colors" in css
    assert "url(" not in css


def test_a_checkbox_and_a_switch_can_be_required_and_disabled() -> None:
    html = render(checkbox("Agree", name="agree", required=True, disabled=True))
    assert " required" in html
    assert " disabled" in html
    assert ">*</span>" in html
    plain = render(checkbox("Agree", name="agree"))
    assert "required" not in plain
    assert "disabled" not in plain
    assert "*" not in plain
    html = render(switch("On", name="on", required=True))
    assert " required" in html
    assert "*</span>" in html
    assert "required" not in render(switch("On", name="on"))


def test_a_switch_with_an_action_asks_the_server_as_it_changes() -> None:
    html = render(
        switch(
            "Alerts",
            name="alerts",
            action=Action(endpoint="alerts", method="put", target="#status"),
        )
    )
    assert 'hx-put="alerts"' in html
    assert 'hx-trigger="change"' in html
    assert 'hx-target="#status"' in html
    # an older answer is stale
    assert 'hx-sync="this:replace"' in html
    # the action's own trigger is kept
    own = render(switch("A", name="a", action=Action(endpoint="a", method="post", trigger="click")))
    assert 'hx-trigger="click"' in own
    assert "hx-" not in render(switch("A", name="a"))


def test_a_switch_with_a_get_action_sends_itself_alone() -> None:
    html = render(switch("Alerts", name="alerts", action=Action(endpoint="alerts", method="get")))
    assert 'hx-get="alerts"' in html
    assert 'hx-trigger="change"' in html
    assert 'hx-sync="this:replace"' in html
    # the switch sends its own value as any control does, the form around it is no part of a GET
    assert "hx-include" not in html
    assert "hx-post" in render(
        switch("Alerts", name="alerts", action=Action(endpoint="alerts", method="post"))
    )


def test_the_step_of_a_number_field_is_a_number_above_zero_or_any_as_for_a_slider() -> None:
    assert 'step="0.5"' in render(number_field("N", name="n", step=0.5))
    assert 'step="any"' in render(number_field("N", name="n", step="any"))
    for step in (0, -1, float("inf"), float("nan")):
        with pytest.raises(MarkupError, match="step"):
            number_field("N", name="n", step=step)

    # a type checker refuses these; at run time they are a MarkupError too, not a TypeError
    for step in ("1", True):
        with pytest.raises(MarkupError, match="step"):
            number_field("N", name="n", step=step)  # pyright: ignore[reportArgumentType]


def test_a_step_may_be_a_subclass_of_a_number() -> None:
    class Quarter(float):
        pass

    class Two(IntEnum):
        TWO = 2

    assert 'step="0.25"' in render(number_field("N", name="n", step=Quarter(0.25)))
    assert 'step="2"' in render(slider("V", name="v", min=0, max=10, step=Two.TWO))


def test_a_slider_shows_its_value_in_an_output() -> None:
    html = render(slider("Volume", name="vol", min=0, max=10, step=2, value=4, hint="h"))
    assert 'type="range"' in html
    assert 'min="0" max="10" step="2" value="4"' in html
    assert '<output id="pv-vol-output" for="pv-vol"' in html
    assert ">4</output>" in html
    assert f'data-{SLIDER_OUTPUT}="pv-vol-output"' in html
    assert 'aria-describedby="pv-vol-hint"' in html
    # the middle of the range, on a step, as the browser puts it
    assert 'value="6"' in render(slider("V", name="v", min=0, max=10, step=2))
    assert 'value="5"' in render(slider("V", name="v", min=0, max=10))
    assert 'value="0.5"' in render(slider("V", name="v", min=0, max=1, step="any"))


def test_a_slider_refuses_an_impossible_range() -> None:
    for given in (
        {"min": 5, "max": 1},
        {"min": 0, "max": 1, "step": 0},
        {"min": 0, "max": 1, "step": -1},
        {"min": 0, "max": float("inf")},
        {"min": 0, "max": 1, "value": 2},
    ):
        with pytest.raises(MarkupError):
            slider("V", name="v", **given)  # pyright: ignore[reportArgumentType]


def test_a_file_field_lists_what_it_accepts() -> None:
    html = render(
        file_field(
            "File", name="doc", accept=(".pdf", "image/*"), multiple=True, required=True, hint="h"
        )
    )
    assert 'type="file"' in html
    assert 'accept=".pdf,image/*"' in html
    assert "multiple" in html
    assert "required" in html
    assert 'aria-describedby="pv-doc-hint"' in html
    assert "accept" not in render(file_field("File", name="doc"))
    with pytest.raises(MarkupError, match="list"):
        file_field("F", name="f", accept=".pdf")

    for bad in (HOSTILE, "pdf", "image/", ".p df"):
        with pytest.raises(MarkupError):
            file_field("F", name="f", accept=(bad,))


def test_hidden_sends_a_value_and_escapes_it() -> None:
    assert render(hidden(name="a", value="b")) == '<input type="hidden" name="a" value="b">'
    html = render(hidden(name="a", value=HOSTILE))
    assert "<script>" not in html


def test_every_style_of_the_fields_is_declared() -> None:
    declared = {style.name for style in STYLES.styles}
    assert {_SWITCH.name, _FIELD_AUTOGROW.name, _SLIDER.name} <= declared
    assert {style.name for style in fields.STYLES.styles} <= declared


def test_a_select_placeholder_is_the_text_of_its_empty_option() -> None:
    from paive.components import ui

    plain = render(ui.select("S", name="s", options=["a"]))
    assert '<option value="" selected></option>' in plain
    worded = render(ui.select("S", name="s", options=["a"], placeholder="Choose"))
    assert '<option value="" selected>Choose</option>' in worded
    chosen = render(ui.select("S", name="s", options=["a"], value="a", placeholder="Choose"))
    assert '<option value="">Choose</option>' in chosen


def test_an_empty_value_is_no_choice_for_a_select_and_a_radio_group() -> None:
    # a refused form echoes "" for a control left at its placeholder
    assert render(select("S", name="s", options=("a",), value="")) == render(
        select("S", name="s", options=("a",))
    )
    assert render(radio_group("R", name="r", options=("a",), value="")) == render(
        radio_group("R", name="r", options=("a",))
    )
    assert render(segmented("S", name="s", options=("a",), value="")) == render(
        segmented("S", name="s", options=("a",))
    )
    assert fields.chosen_value("") is None
    assert fields.chosen_value("a") == "a"
    assert fields.chosen_value(None) is None


def test_a_group_refuses_a_selected_value_whose_option_is_disabled() -> None:
    # a browser does not submit a disabled control, so the value would be lost on save
    off = (Option(value="a", disabled=True), "b")
    with pytest.raises(MarkupError, match="enabled options"):
        checkbox_group("G", name="g", options=off, values=("a",))

    with pytest.raises(MarkupError, match="enabled options"):
        radio_group("G", name="g", options=off, value="a")

    assert 'value="b" checked' in render(radio_group("G", name="g", options=off, value="b"))


@pytest.mark.asyncio
async def test_a_required_checkbox_group_says_so_to_assistive_technology() -> None:
    html = render(checkbox_group("Tags", name="tag", options=("a",), required=True))
    assert '<span class="' in html.split("<legend>")[1].split("</legend>")[0]
    assert " (required)</span>" in html
    assert "(required)" not in render(checkbox_group("Tags", name="tag", options=("a",)))
    async with ctx.scope("test", Texts(checkbox_group_required_text="wymagane")):
        said = render(checkbox_group("Tags", name="tag", options=("a",), required=True))
    assert " (wymagane)</span>" in said
    given = render(
        checkbox_group("Tags", name="tag", options=("a",), required=True, required_text="nötig")
    )
    assert " (nötig)</span>" in given
    # the radios have the native ``required``, which is announced: nothing is doubled
    assert "(required)" not in render(radio_group("R", name="r", options=("a",), required=True))


def test_the_inputs_of_a_group_with_an_error_are_invalid() -> None:
    assert (
        render(checkbox_group("G", name="g", options=("a", "b"), error="e")).count(
            'aria-invalid="true"'
        )
        == 2
    )
    assert (
        render(radio_group("G", name="g", options=("a", "b"), error="e")).count(
            'aria-invalid="true"'
        )
        == 2
    )
    assert "aria-invalid" not in render(radio_group("G", name="g", options=("a",)))


def test_select_placeholder_none_is_the_empty_first_option_as_before() -> None:
    plain = render(select("S", name="s", options=("a",)))
    assert render(select("S", name="s", options=("a",), placeholder=None)) == plain
    assert '<option value="" selected></option>' in plain
    assert '<option value="" selected>Pick</option>' in render(
        select("S", name="s", options=("a",), placeholder="Pick")
    )


def test_a_date_field_is_a_date_input_with_the_values_written() -> None:
    html = render(
        date_field(
            "Due",
            name="due",
            value=date(2026, 1, 31),
            min=date(2026, 1, 1),
            max=datetime(2026, 12, 31, 23, 59),
            step=7,
            hint="h",
            error="e",
            required=True,
        )
    )
    assert 'type="date"' in html
    assert 'value="2026-01-31"' in html
    assert 'min="2026-01-01"' in html
    assert 'max="2026-12-31"' in html
    assert 'step="7"' in html
    assert html == render(
        fields.labelled_input(
            "Due",
            name="due",
            type="date",
            value="2026-01-31",
            min="2026-01-01",
            max="2026-12-31",
            step=7,
            hint="h",
            error="e",
            required=True,
        )
    )
    bare = render(date_field("Due", name="due"))
    for absent in ("value=", "min=", "max=", "step="):
        assert absent not in bare


def test_a_value_outside_the_range_is_written_as_it_is() -> None:
    html = render(date_field("D", name="d", value=date(2030, 1, 1), max=date(2026, 1, 1)))
    assert 'value="2030-01-01"' in html


def test_a_time_field_writes_seconds_only_when_they_matter() -> None:
    html = render(time_field("T", name="t", value=time(9, 5), min=time(8), max=time(18, 30)))
    assert 'type="time"' in html
    assert 'value="09:05"' in html
    assert 'min="08:00"' in html
    assert 'max="18:30"' in html
    assert "step=" not in html

    assert 'value="09:05:07"' in render(time_field("T", name="t", value=time(9, 5, 7)))
    # one of them has seconds: all are written alike
    html = render(time_field("T", name="t", value=time(9, 5), max=time(18, 30, 1)))
    assert 'value="09:05:00"' in html
    assert 'max="18:30:01"' in html

    # a step below a minute asks for seconds, one of a minute or more does not
    html = render(time_field("T", name="t", value=time(9, 5), step=30))
    assert 'value="09:05:00"' in html
    assert 'step="30"' in html
    assert 'value="09:05"' in render(time_field("T", name="t", value=time(9, 5), step=300.0))
    assert 'step="0.5"' in render(time_field("T", name="t", step=0.5))
    # a zone and the fractions of a second are dropped
    html = render(time_field("T", name="t", value=time(9, 5, tzinfo=timezone(timedelta(hours=2)))))
    assert 'value="09:05"' in html
    assert 'value="09:05"' in render(time_field("T", name="t", value=time(9, 5, 0, 900)))


def inputs_of(html: str, /) -> Sequence[Mapping[str, str]]:
    """The attributes of the inputs of a field, in their order."""
    return [
        dict(re.findall(r'([a-z-]+)(?:="([^"]*)")?', tag))
        for tag in re.findall(r"<input ([^>]*)>", html)
    ]


@pytest.mark.asyncio
async def test_a_datetime_field_writes_the_wall_clock_of_the_time_zone_of_the_formats() -> None:
    naive = datetime(2026, 1, 31, 8, 5)
    aware = datetime(2026, 7, 1, 8, 5, tzinfo=UTC)
    offset = datetime(2026, 1, 31, 12, 0, tzinfo=timezone(timedelta(hours=-5)))
    day, clock = inputs_of(
        render(datetime_field("At", name="at", value=naive, min=offset, max=aware))
    )
    assert (day["type"], day["name"], day["value"]) == ("date", "at-date", "2026-01-31")
    assert (clock["type"], clock["name"], clock["value"]) == ("time", "at-time", "08:05")
    assert (day["min"], day["max"]) == ("2026-01-31", "2026-07-01")

    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo")):
        day, clock = inputs_of(
            render(datetime_field("At", name="at", value=offset, min=naive, max=offset, step=1))
        )
        # an offset is converted: 12:00 at UTC-5 is 17:00 UTC, 02:00 of the next day in Tokyo
        assert (day["value"], clock["value"]) == ("2026-02-01", "02:00:00")
        assert (day["min"], day["max"]) == ("2026-01-31", "2026-02-01")
        assert clock["step"] == "1"

    _, clock = inputs_of(
        render(datetime_field("At", name="at", value=datetime(2026, 1, 31, 8, 5, 9)))
    )
    assert clock["value"] == "08:05:09"


def test_a_datetime_field_is_a_group_of_two_named_inputs() -> None:
    html = render(
        datetime_field(
            "Start",
            name="run.start",
            required=True,
            autofocus=True,
            autocomplete="off",
            hint="In UTC",
        )
    )
    assert '<label id="pv-run-start-label" for="pv-run-start-date"' in html
    assert (
        '<div id="pv-run-start" role="group" aria-labelledby="pv-run-start-label" '
        'aria-describedby="pv-run-start-hint" data-datetime=""'
    ) in html
    day, clock = inputs_of(html)
    assert (day["id"], day["aria-label"]) == ("pv-run-start-date", "Start: date")
    assert (clock["id"], clock["aria-label"]) == ("pv-run-start-time", "Start: time")
    assert (day["name"], clock["name"]) == ("run.start-date", "run.start-time")
    assert "autofocus" in day
    assert "autofocus" not in clock
    for part in (day, clock):
        assert "required" in part
        assert part["autocomplete"] == "off"
        assert "aria-invalid" not in part
        assert "value" not in part

    for flag in ("readonly", "disabled"):
        assert all(flag in part for part in inputs_of(render(field_with(flag))))


def field_with(flag: str, /) -> Node:
    return datetime_field("At", name="at", readonly=flag == "readonly", disabled=flag == "disabled")


def test_a_datetime_field_shows_what_was_sent_and_marks_the_half_which_is_missing() -> None:
    def shown(sent: Mapping[str, str | Sequence[str]]) -> Sequence[tuple[str | None, bool]]:
        html = render(datetime_field("At", name="at", value=sent, error="Wrong"))
        return [(part.get("value"), "aria-invalid" in part) for part in inputs_of(html)]

    both = [("2026-01-31", True), ("08:05", True)]
    assert shown({"at-date": "2026-01-31", "at-time": "08:05"}) == both
    assert shown({"at-date": ["2026-01-31"], "at-time": ["", "08:05"]}) == both
    assert shown({"at": "2026-01-31T08:05"}) == both
    assert shown({"at": "2026-01-31T10:05+02:00"}) == both
    assert shown({"at-date": "2026-01-31", "at-time": ""}) == [("2026-01-31", False), (None, True)]
    assert shown({"at-time": "08:05"}) == [(None, True), ("08:05", False)]
    # cleared, whatever is beside it under the name of the field
    assert shown({"at": "2026-01-31T08:05", "at-date": "", "at-time": " "}) == [
        (None, True),
        (None, True),
    ]
    assert shown({"other-date": "2026-01-31"}) == [(None, True), (None, True)]
    # an invalid one is described by the error: the link of an error summary leads to it
    html = render(datetime_field("At", name="at", value={"at-time": "08:05"}, error="Wrong"))
    assert [part.get("aria-describedby") for part in inputs_of(html)] == ["pv-at-error", None]
    # no input can hold these
    assert shown({"at": "yesterday"}) == [(None, True), (None, True)]
    assert shown({"at-date": "31.01.2026", "at-time": "08:05"}) == [(None, True), ("08:05", False)]


@pytest.mark.asyncio
async def test_the_time_is_limited_only_where_both_bounds_are_on_one_day() -> None:
    def limits(low: datetime | None, high: datetime | None) -> Sequence[Sequence[str | None]]:
        html = render(datetime_field("At", name="at", min=low, max=high))
        return [(part.get("min"), part.get("max")) for part in inputs_of(html)]

    nine, five = datetime(2026, 1, 1, 9), datetime(2026, 1, 1, 17, 30)
    assert limits(nine, five) == [("2026-01-01", "2026-01-01"), ("09:00", "17:30")]
    assert limits(nine, datetime(2026, 1, 2, 17)) == [("2026-01-01", "2026-01-02"), (None, None)]
    assert limits(nine, None) == [("2026-01-01", None), (None, None)]
    assert limits(None, five) == [(None, "2026-01-01"), (None, None)]
    # one day in UTC is two in Honolulu
    async with ctx.scope("test", Formats(time_zone="Pacific/Honolulu")):
        assert limits(nine, five) == [("2025-12-31", "2026-01-01"), (None, None)]


@pytest.mark.parametrize(
    ("step", "low", "written"),
    [
        (900, None, (None, "900")),
        (0.5, None, (None, "0.5")),
        # whole days step the date, and leave the time of the first one
        (86_400, None, ("1", "86400")),
        (604_800, None, ("7", "86400")),
        # 7 hours after 7 hours reach every hour of a day, on one day or another
        (25_200, None, (None, "3600")),
        # quarters of an hour from 08:10 are no quarters from midnight
        (900, datetime(2026, 1, 1, 8, 10), (None, "300")),
        (900, datetime(2026, 1, 1, 8, 15), (None, "900")),
        (86_400, datetime(2026, 1, 1, 6), ("1", "21600")),
    ],
)
def test_the_step_of_a_moment_is_split_between_the_date_and_the_time(
    step: float, low: datetime | None, written: tuple[str | None, str | None]
) -> None:
    day, clock = inputs_of(render(datetime_field("At", name="at", step=step, min=low)))
    assert (day.get("step"), clock.get("step")) == written


def test_the_steps_of_a_time_without_limits_are_counted_from_midnight() -> None:
    def base(
        step: float | None, value: datetime | None = None, low: datetime | None = None
    ) -> Sequence[str | None]:
        _, clock = inputs_of(
            render(datetime_field("At", name="at", step=step, value=value, min=low))
        )
        return clock.get("min"), clock.get("max")

    off = datetime(2026, 3, 1, 8, 7)
    # the browser would count them from 08:07, and refuse 08:15
    assert base(900, off, datetime(2026, 1, 1)) == ("00:00", None)
    assert base(900, off) == ("00:00", None)
    assert base(1, off) == ("00:00:00", None)
    # no whole seconds, no step, and whole days, of which only midnight would be left
    for step in (0.5, None, 86_400):
        assert base(step, off) == (None, None)


def test_the_time_steps_from_its_own_min_where_it_has_one() -> None:
    html = render(
        datetime_field(
            "At",
            name="at",
            step=1800,
            min=datetime(2026, 1, 1, 8, 10),
            max=datetime(2026, 1, 1, 9, 40),
        )
    )
    _, clock = inputs_of(html)
    assert (clock["min"], clock["max"], clock["step"]) == ("08:10", "09:40", "1800")


def test_a_datetime_field_is_checked_live_as_one() -> None:
    html = render(datetime_field("At", name="at", validate_endpoint="check/at", error="Wrong"))
    assert html.startswith('<div id="pv-at-field"')
    assert html.count("hx-post") == 1
    group = re.search(r'<div id="pv-at" [^>]*>', html)
    assert group is not None
    assert 'hx-post="check/at" hx-target="#pv-at-field"' in group[0]
    assert 'hx-trigger="pv:edit-left"' in group[0]
    assert 'role="alert"' in html


def test_a_datetime_field_with_a_calendar() -> None:
    html = render(datetime_field("At", name="at", picker="calendar"))
    assert 'data-calendar="pv-at-date"' in html
    assert 'aria-label="Choose At"' in html
    plain = render(datetime_field("At", name="at"))
    assert plain == render(datetime_field("At", name="at", picker="native"))
    assert "data-calendar" not in plain
    with pytest.raises(MarkupError, match="picker"):
        datetime_field("At", name="at", picker="other")  # pyright: ignore[reportArgumentType]


def test_the_typed_fields_refuse_a_range_turned_around_and_a_step_below_one() -> None:
    with pytest.raises(MarkupError, match="min"):
        date_field("D", name="d", min=date(2026, 2, 1), max=date(2026, 1, 1))

    with pytest.raises(MarkupError, match="min"):
        datetime_field(
            "A",
            name="a",
            min=datetime(2026, 1, 1, 12, tzinfo=UTC),
            max=datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2))),
        )

    # moments of different kinds are compared as moments
    datetime_field("A", name="a", min=datetime(2026, 1, 1), max=datetime(2026, 1, 2, tzinfo=UTC))
    # a time with a zone and one without are accepted too
    time_field("T", name="t", min=time(9), max=time(10, tzinfo=UTC))


@pytest.mark.asyncio
async def test_a_datetime_range_at_the_ends_of_the_calendar_is_compared_and_written() -> None:
    # in UTC the first is in the year 0 and the last in the year 10000, which no datetime holds
    first = datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=14)))
    last = datetime(9999, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=-14)))
    html = render(datetime_field("At", name="at", min=first, max=datetime(2026, 1, 1)))
    # a bound past an end of the calendar on the wall clock is not written
    assert "min=" not in html
    assert 'max="2026-01-01"' in html
    html = render(datetime_field("At", name="at", min=datetime(2026, 1, 1), max=last))
    assert 'min="2026-01-01"' in html
    assert "max=" not in html
    assert "min=" not in render(datetime_field("At", name="at", min=first, max=last))

    with pytest.raises(MarkupError, match="min"):
        datetime_field("At", name="at", min=last, max=first)

    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo")):
        # 20:00 UTC on the last day is 05:00 of the year 10000 in Tokyo
        html = render(datetime_field("At", name="at", max=datetime(9999, 12, 31, 20, 0)))
        assert "max=" not in html
        html = render(datetime_field("At", name="at", max=datetime(9999, 12, 31, 14, 59)))
        assert 'max="9999-12-31"' in html


def test_a_time_field_takes_a_range_over_midnight() -> None:
    html = render(time_field("T", name="t", min=time(22), max=time(6)))
    assert 'min="22:00"' in html
    assert 'max="06:00"' in html


@pytest.mark.asyncio
async def test_a_datetime_range_is_compared_as_moments_not_as_wall_clocks() -> None:
    # the clocks of Warsaw go back at 01:00 UTC on 2026-10-25: 00:45Z is 02:45 and 01:15Z is 02:15
    first = datetime(2026, 10, 25, 0, 45, tzinfo=UTC)
    last = datetime(2026, 10, 25, 1, 15, tzinfo=UTC)
    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        html = render(datetime_field("At", name="at", min=first, max=last))
        # one day, and no limits of the time, whose wall clocks are the other way round
        assert html.count('min="2026-10-25" max="2026-10-25"') == 1
        assert html.count("min=") == 1

        with pytest.raises(MarkupError, match="min"):
            datetime_field("At", name="at", min=last, max=first)


@pytest.mark.asyncio
async def test_a_date_field_writes_the_date_on_the_wall_clock_of_the_time_zone() -> None:
    late = datetime(2026, 3, 1, 23, 30, tzinfo=UTC)
    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        html = render(date_field("D", name="d", value=late, min=late, max=late))
        assert 'value="2026-03-02"' in html
        assert 'min="2026-03-02"' in html
        assert 'max="2026-03-02"' in html
        # a datetime without a time zone is UTC
        assert 'value="2026-03-02"' in render(
            date_field("D", name="d", value=datetime(2026, 3, 1, 23, 30))
        )
        # an offset is converted: 00:30 at UTC+3 is 21:30 UTC of the day before, 22:30 in Warsaw
        zoned = datetime(2026, 3, 2, 0, 30, tzinfo=timezone(timedelta(hours=3)))
        assert 'value="2026-03-01"' in render(date_field("D", name="d", value=zoned))
        # a date is written as it is
        assert 'value="2026-03-01"' in render(date_field("D", name="d", value=date(2026, 3, 1)))

    assert 'value="2026-03-01"' in render(date_field("D", name="d", value=late))

    for step in (0, -1, 1.5, True, float("nan")):
        with pytest.raises(MarkupError, match="step"):
            date_field("D", name="d", step=step)  # pyright: ignore[reportArgumentType]

    for step in (0, -1, float("inf"), float("nan"), True):
        with pytest.raises(MarkupError, match="step"):
            time_field("T", name="t", step=step)

        with pytest.raises(MarkupError, match="step"):
            datetime_field("A", name="a", step=step)


def test_a_typed_field_takes_the_attributes_of_a_field() -> None:
    html = render(
        date_field(
            "D",
            name="d",
            id="mine",
            autocomplete="bday",
            autofocus=True,
            readonly=True,
            disabled=True,
            validate_endpoint="check/d",
        )
    )
    assert 'id="mine"' in html
    assert 'autocomplete="bday"' in html
    assert "autofocus" in html
    assert "readonly" in html
    assert "disabled" in html
    assert 'hx-post="check/d"' in html or "hx-" in html
    assert 'id="mine-field"' in html
    assert 'id="pv-d"' in render(date_field("D", name="d"))
    assert 'id="pv-t"' in render(time_field("T", name="t"))
    assert 'id="pv-a"' in render(datetime_field("A", name="a"))

    with pytest.raises(MarkupError):
        date_field("D", name="d", id="1a")

    with pytest.raises(MarkupError):
        time_field("", name="t")


def test_the_typed_fields_are_in_the_namespace() -> None:
    assert ui.date_field is date_field
    assert ui.time_field is time_field
    assert ui.datetime_field is datetime_field
    assert ui.number_field is number_field
    assert ui.month_field is month_field
    assert ui.week_field is week_field


def test_a_number_field_writes_its_numbers_plain() -> None:
    html = render(
        number_field("N", name="n", value=0.5, min=-2, max=1e6, step="any", placeholder="0")
    )
    assert 'type="number"' in html
    assert 'value="0.5"' in html
    assert 'min="-2"' in html
    # no exponent, no trailing zeros
    assert 'max="1000000"' in html
    assert 'step="any"' in html
    assert 'placeholder="0"' in html
    assert 'value="3"' in render(number_field("N", name="n", value=3.0))
    assert 'value="0.00001"' in render(number_field("N", name="n", value=1e-5))
    bare = render(number_field("N", name="n"))
    for absent in ("value=", "min=", "max=", "step="):
        assert absent not in bare

    # a value outside the range is written as it is, an equal min and max are a range of one
    assert 'value="9"' in render(number_field("N", name="n", value=9, min=1, max=1))


def test_a_number_field_writes_its_numbers_without_rounding() -> None:
    def written(**numbers: float) -> str:
        return render(number_field("N", name="n", **numbers))

    assert 'value="0.00000000001"' in written(value=1e-11)
    assert 'min="-0.00000000001"' in written(min=-1e-11)
    assert 'value="1.23456789012345"' in written(value=1.23456789012345)
    assert 'value="0.1"' in written(value=0.1)
    assert 'max="100000000000000000000"' in written(max=1e20)
    assert 'value="0"' in written(value=-0.0)
    assert 'value="-0"' not in written(value=-0.0)
    assert 'value="12"' in written(value=12)
    assert 'step="0.00000000001"' in written(step=1e-11)
    assert 'step="0.5"' in written(step=0.5)


def test_a_number_field_refuses_a_range_turned_around_and_what_is_no_finite_number() -> None:
    with pytest.raises(MarkupError, match="min"):
        number_field("N", name="n", min=2, max=1.5)

    for given in (
        {"value": float("nan")},
        {"min": float("-inf")},
        {"max": float("inf")},
        {"value": True},
        {"min": "1"},
    ):
        with pytest.raises(MarkupError, match="finite"):
            number_field("N", name="n", **given)  # pyright: ignore[reportArgumentType]


def test_a_month_field_writes_the_month_of_its_dates() -> None:
    html = render(
        month_field(
            "M",
            name="m",
            value=date(2026, 3, 31),
            min=date(2026, 1, 15),
            max=datetime(2026, 12, 31, 12, 0),
            step=3,
        )
    )
    assert 'type="month"' in html
    assert 'value="2026-03"' in html
    assert 'min="2026-01"' in html
    assert 'max="2026-12"' in html
    assert 'step="3"' in html
    # the year has four digits at least, as the browser reads it
    assert 'value="0001-01"' in render(month_field("M", name="m", value=date(1, 1, 1)))
    assert 'value="9999-12"' in render(month_field("M", name="m", value=date(9999, 12, 31)))
    bare = render(month_field("M", name="m"))
    for absent in ("value=", "min=", "max=", "step="):
        assert absent not in bare

    # two days of one month are no range turned around, two months are
    month_field("M", name="m", min=date(2026, 3, 31), max=date(2026, 3, 1))
    with pytest.raises(MarkupError, match="min"):
        month_field("M", name="m", min=date(2026, 4, 1), max=date(2026, 3, 31))

    for step in (0, -1, 1.5, True, float("nan")):
        with pytest.raises(MarkupError, match="whole number of months"):
            month_field("M", name="m", step=step)  # pyright: ignore[reportArgumentType]


def test_a_week_field_writes_the_iso_week_of_its_dates() -> None:
    html = render(
        week_field(
            "W",
            name="w",
            value=date(2026, 3, 4),
            min=date(2026, 1, 1),
            max=date(2027, 1, 4),
            step=2,
        )
    )
    assert 'type="week"' in html
    assert 'value="2026-W10"' in html
    assert 'min="2026-W01"' in html
    assert 'max="2027-W01"' in html
    assert 'step="2"' in html
    # the year is the ISO one: the last days of 2026 and the first of 2027 are its 53rd week, and
    # the 29th of December 2025 is the first week of 2026
    for day in (date(2026, 12, 28), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 3)):
        assert 'value="2026-W53"' in render(week_field("W", name="w", value=day))

    assert 'value="2026-W01"' in render(week_field("W", name="w", value=date(2025, 12, 29)))
    # the ends of the calendar
    assert 'value="0001-W01"' in render(week_field("W", name="w", value=date(1, 1, 1)))
    assert 'value="9999-W52"' in render(week_field("W", name="w", value=date(9999, 12, 31)))
    bare = render(week_field("W", name="w"))
    for absent in ("value=", "min=", "max=", "step="):
        assert absent not in bare

    # two days of one week are no range turned around, even across a year
    week_field("W", name="w", min=date(2027, 1, 3), max=date(2026, 12, 28))
    with pytest.raises(MarkupError, match="min"):
        week_field("W", name="w", min=date(2027, 1, 4), max=date(2027, 1, 3))

    for step in (0, -1, 1.5, True, float("nan")):
        with pytest.raises(MarkupError, match="whole number of weeks"):
            week_field("W", name="w", step=step)  # pyright: ignore[reportArgumentType]


@pytest.mark.asyncio
async def test_a_month_and_a_week_field_read_a_datetime_on_the_wall_clock_of_the_zone() -> None:
    # 23:30 UTC on the last day of March 2026 (a Tuesday) is the 1st of April in Warsaw; 23:30 UTC
    # on Sunday the 5th of April is Monday the 6th there, a week later
    month_end = datetime(2026, 3, 31, 23, 30, tzinfo=UTC)
    sunday = datetime(2026, 4, 5, 23, 30)
    assert 'value="2026-03"' in render(month_field("M", name="m", value=month_end))
    assert 'value="2026-W14"' in render(week_field("W", name="w", value=sunday))
    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        assert 'value="2026-04"' in render(month_field("M", name="m", value=month_end))
        assert 'value="2026-W15"' in render(week_field("W", name="w", value=sunday))
        with pytest.raises(MarkupError, match="min"):
            month_field("M", name="m", min=month_end, max=date(2026, 3, 31))


def test_the_new_fields_take_the_attributes_and_the_ids_of_a_field() -> None:
    for build, name in ((number_field, "n"), (month_field, "m"), (week_field, "w")):
        html = render(
            build(
                "L",
                name=name,
                id="mine",
                required=True,
                autocomplete="off",
                autofocus=True,
                hint="h",
                error="e",
                readonly=True,
                disabled=True,
                validate_endpoint="check",
            )
        )
        assert 'id="mine"' in html
        assert 'id="mine-field"' in html
        assert 'hx-post="check"' in html
        assert 'aria-describedby="mine-error"' in html
        assert 'aria-invalid="true"' in html
        for present in ("required", 'autocomplete="off"', "autofocus", "readonly", "disabled"):
            assert present in html

        assert f'id="pv-{name}"' in render(build("L", name=name))
        with pytest.raises(MarkupError):
            build("L", name=name, id="1a")

        with pytest.raises(MarkupError):
            build("", name=name)


@pytest.mark.asyncio
async def test_the_folds_of_one_zone_are_compared_as_moments() -> None:
    zone = ZoneInfo("Europe/Warsaw")
    first = datetime(2026, 10, 25, 2, 45, tzinfo=zone, fold=0)  # 00:45 UTC
    last = datetime(2026, 10, 25, 2, 15, tzinfo=zone, fold=1)  # 01:15 UTC
    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        html = render(datetime_field("At", name="at", min=first, max=last))
        # one day, and no limits of the time, whose wall clocks are the other way round
        assert html.count('min="2026-10-25" max="2026-10-25"') == 1
        assert html.count("min=") == 1

        with pytest.raises(MarkupError, match="min"):
            datetime_field("At", name="at", min=last, max=first)


def _rule(style: Style, suffix: str, /) -> str:
    # the declarations of the rule of ``style`` whose selector ends the class with ``suffix``
    return style.css.split(f".{style.name}{suffix}{{", 1)[1].split("}", 1)[0].replace(": ", ":")


def test_every_font_size_of_the_fields_is_one_of_the_text_styles() -> None:
    sizes = {str(declarations["font-size"]) for declarations in TEXT_STYLES.values()}
    for module in (fields, inputs):
        for style in styles_of(module):
            for size in re.findall(r"font-size: ?([^;}]+)", style.css):
                assert size in sizes, (module.__name__, style.name, size)


def test_an_error_replaces_the_hint_and_is_the_only_note_the_control_is_described_by() -> None:
    both = render(field("Name", name="n", hint="Pick one", error="Taken"))
    assert 'id="pv-n-hint"' not in both
    assert "Pick one" not in both
    assert 'aria-describedby="pv-n-error"' in both
    assert 'id="pv-n-error"' in both
    hinted = render(field("Name", name="n", hint="Pick one"))
    assert 'id="pv-n-hint"' in hinted
    assert 'aria-describedby="pv-n-hint"' in hinted
    assert fields.hint_id("n", hint="Pick one", error="Taken") is None
    assert fields.hint_id("n", hint="Pick one", error=None) == "n-hint"
    assert fields.hint_id("n", hint="Pick one", error="") == "n-hint"
    assert fields.hint_id("n", hint=None, error=None) is None
    assert fields.described("n", hint="h", error="e") == "n-error"
    assert fields.described("n", hint="h", error=None) == "n-hint"


def test_a_field_box_is_a_borderless_fill_of_two_rem() -> None:
    css = fields.FIELD_INPUT.css.replace(": ", ":")
    assert "font-size:0.875rem;line-height:calc(16 / 14)" in css
    assert "background-color:var(--pv-surface-2)" in css
    # the edge is transparent, for the forced-colors mode to draw, and the padding takes it in
    assert "border:1px solid transparent" in css
    assert "padding:calc(0.5rem - 1px) calc(0.75rem - 1px)" in css
    assert _rule(fields.FIELD_INPUT, ":is(input, select)") == "height:2rem"
    # a file input has a style of its own, so the box has no rule for it
    assert "[type=file]" not in css
    assert _rule(fields.FIELD_INPUT, "::placeholder") == "color:var(--pv-muted);opacity:1"
    assert _rule(fields.FIELD_INPUT, ":hover") == "background-color:var(--pv-fill-hover)"
    assert _rule(fields.FIELD_INPUT, "[readonly]") == "background-color:var(--pv-fill-subtle)"
    assert _rule(fields.FIELD_INPUT, ":disabled") == (
        "color:var(--pv-text-disabled);background-color:var(--pv-fill-disabled);cursor:not-allowed;"
        # Chromium fades a disabled select by a rule of its own
        "opacity:1"
    )
    assert f"transition:{fields.FIELD_TRANSITION}" in css
    assert "border-radius:var(--pv-radius)" in css


def test_the_focus_and_the_error_of_a_field_box_are_a_bar_at_its_bottom() -> None:
    style = fields.FIELD_INPUT
    # the bars are a background layer of 2px at the very bottom, edge to edge: the corners of the
    # box clip them. The focus one is above the error one; a state sets how wide each is
    css = style.css
    assert "background-position:50% 100%" in css
    assert "background-repeat:no-repeat" in css
    assert "background-size:var(--bar-focus) 2px, var(--bar-error) 2px" in css
    assert "--bar-focus:0%;--bar-error:0%" in css
    assert css.index("linear-gradient(var(--pv-focus),") < css.index("var(--pv-focus-danger)")
    assert _rule(style, '[aria-invalid="true"]') == "--bar-error:100%"
    # no ring: an outline which only the forced-colors mode draws, as it drops the bar. It grows
    # from the centre in 200ms, and hides in 50ms; both are 0s under reduced motion
    assert _rule(style, ":focus-visible") == (
        "outline:2px solid transparent;outline-offset:-2px;--bar-focus:100%;"
        f"transition:{fields.FIELD_FOCUS_TRANSITION}"
    )
    assert fields.FIELD_FOCUS_TRANSITION.endswith(
        "background-size calc(var(--pv-duration-fast) * 2) cubic-bezier(0, 0, 0.2, 1)"
    )
    assert fields.FIELD_TRANSITION.endswith(
        "background-size calc(var(--pv-duration-fast) / 2) ease-in"
    )
    # the states set the colour, never the shorthand which would drop the bars
    assert "background:" not in css
    # rules of one weight: the later wins - a state over the pointer, the focus over an error
    css = style.css
    hover = css.index(f".{style.name}:hover{{")
    for later in ("[readonly]{", ":disabled{", '[aria-invalid="true"]{'):
        assert hover < css.index(f".{style.name}{later}"), later
    assert css.index(f'.{style.name}[aria-invalid="true"]{{') < css.index(
        f".{style.name}:focus-visible{{"
    )


def test_the_label_hint_and_error_of_a_field_are_small_text() -> None:
    small = "font-size:0.75rem;line-height:calc(16 / 12)"
    label = fields.FIELD_LABEL.css.replace(": ", ":")
    assert small in label
    assert "font-weight:500" in label
    assert "color:var(--pv-muted)" in label
    hint = fields._FIELD_HINT.css.replace(": ", ":")  # pyright: ignore[reportPrivateUsage]
    assert small in hint
    assert "color:var(--pv-muted)" in hint
    error = fields.FIELD_ERROR.css.replace(": ", ":")
    assert small in error
    assert "color:var(--pv-bad-soft-text)" in error
    # the field puts 0.25rem between its label, its box and its notes
    assert "gap:0.25rem" in fields.FIELD.css.replace(": ", ":")
    # the label of a disabled control is as quiet as the control
    assert _rule(fields.FIELD, ":has(> :disabled) :is(label, output)") == (
        "color:var(--pv-text-disabled)"
    )
    boxed = ":has(> div > input:disabled, > div > select:disabled) > label"
    assert _rule(fields.FIELD, boxed) == "color:var(--pv-text-disabled)"


def test_an_error_shows_an_icon_drawn_before_its_text_only_when_it_has_one() -> None:
    icon = _rule(fields.FIELD_ERROR, ":not(:empty)::before")
    assert 'content:""' in icon
    assert "width:1rem;height:1rem" in icon
    assert "currentColor" in icon
    assert "url(" not in icon
    # the icon is no element: the text of the error is all its description says
    html = render(field("F", name="f", error="Wrong"))
    assert '<span id="pv-f-error" class="' in html
    assert ">Wrong</span>" in html
    assert html.count("<svg") == 0


def test_a_select_draws_a_chevron_at_its_end_instead_of_its_own_arrow() -> None:
    html = render(select("S", name="s", options=("a",)))
    box = fields._SELECT_BOX  # pyright: ignore[reportPrivateUsage]
    chevron = fields.SELECT_CHEVRON
    assert f'<div class="{box.name}"><select id="pv-s"' in html
    assert f'</select><span class="{chevron.name}"><svg' in html
    assert _rule(box, " > select") == "appearance:none;padding-inline-end:2.25rem"
    assert _rule(box, ":has(> select:disabled) > span") == "color:var(--pv-text-disabled)"
    css = chevron.css.replace(": ", ":")
    assert "color:var(--pv-icon)" in css
    assert "pointer-events:none" in css
    assert "inset-inline-end:0.75rem" in css


def test_a_text_area_is_at_least_five_rem_high_and_resized_up_and_down() -> None:
    area = fields._TEXT_AREA  # pyright: ignore[reportPrivateUsage]
    assert area.name in render(text_area("T", name="t"))
    assert area.css.replace(": ", ":").endswith("{min-height:5rem;resize:vertical}")
    css = fields.FIELD_MONOSPACE.css.replace(": ", ":")
    assert "font-family:var(--pv-mono);font-size:0.8125rem;line-height:calc(20 / 13)" in css


def test_a_checkbox_draws_its_box_check_and_mixed_mark_without_images() -> None:
    style = fields.CHECKBOX
    css = style.css.replace(": ", ":")
    assert "appearance:none" in css
    assert "url(" not in css
    assert style.name in render(checkbox("C", name="c"))
    box = _rule(style, "::before")
    assert "inset:calc(50% - 0.5rem)" in box
    assert "border:1px solid var(--mark-edge)" in box
    assert "border-radius:calc(var(--pv-radius-sm) / 2)" in box
    assert f"transition:{STATE_MOTION}" in box
    assert _rule(style, ":checked::before") == (
        "border-color:var(--mark-fill);background:var(--mark-fill)"
    )
    check = _rule(style, ":checked::after")
    assert 'content:""' in check
    assert "background:var(--mark-check)" in check
    assert "clip-path:polygon(" in check
    # mixed: the edge of the mark and a 0.5rem square, over a check
    assert css.index(":checked::after{") < css.index(":indeterminate::after{")
    mixed = _rule(style, ":indeterminate::after")
    assert (
        "inset:calc(50% - 0.25rem);border-radius:calc(var(--pv-radius-sm) / 2);"
        "background:var(--mark-fill)"
    ) in mixed
    assert "clip-path:none" in mixed
    assert "border-color:var(--mark-fill)" in _rule(style, ":indeterminate::before")


@pytest.mark.parametrize("style", [fields.CHECKBOX, fields._RADIO, fields._SWITCH])  # pyright: ignore[reportPrivateUsage]
def test_a_mark_is_stronger_under_the_pointer_and_pressed_and_quiet_disabled(style: Style) -> None:
    css = style.css.replace(": ", ":")
    assert "--mark-rest:var(--pv-border-strong)" in css
    # the accent itself in the light scheme, the readable accent in the dark one
    assert "--mark-on:light-dark(var(--pv-accent), var(--pv-accent-fg))" in css
    assert "--mark-on-hover:light-dark(var(--pv-accent-hover), " in css
    # the ring is the one around the drawn box: the input draws none of its own
    assert "outline:none" in _rule(style, "")
    hover = _rule(style, ":hover:not(:disabled)")
    assert "--mark-edge:color-mix(in srgb, var(--mark-rest), var(--mark-strong) 48%)" in hover
    assert "--mark-fill:var(--mark-on-hover)" in hover
    pressed = _rule(style, ":active:not(:disabled)")
    assert "73%" in pressed
    assert "--mark-fill:var(--mark-on-pressed)" in pressed
    assert "--mark-edge:var(--mark-off)" in _rule(style, ":disabled")
    assert "cursor:not-allowed" in _rule(style, ":disabled")
    # the ring goes around the drawn box or track, 2px from it
    assert _rule(style, ":focus-visible::before") == (
        "outline:2px solid var(--mark-focus);outline-offset:2px"
    )
    forced = css.split("@media (forced-colors:active)", 1)[1]
    for declaration in (
        "forced-color-adjust:none",
        "--mark-rest:ButtonText",
        "--mark-on:Highlight",
        "--mark-ground:Canvas",
        "--mark-focus:Highlight",
        "--mark-off:GrayText",
    ):
        assert declaration in forced, declaration


def test_a_radio_is_a_circle_with_a_dot_and_a_group_draws_its_own_kind() -> None:
    radio = fields._RADIO  # pyright: ignore[reportPrivateUsage]
    assert "border-radius:50%" in _rule(radio, "::before")
    assert _rule(radio, ":checked::before") == "border-color:var(--mark-fill)"
    assert _rule(radio, ":checked::after") == (
        'content:"";border-radius:50%;background:var(--mark-fill)'
    )
    assert "inset:calc(50% - 0.25rem)" in _rule(radio, "::after")
    radios = render(radio_group("R", name="r", options=("a", "b")))
    assert radios.count(radio.name) == 2
    assert fields.CHECKBOX.name not in radios
    boxes = render(checkbox_group("C", name="c", options=("a", "b")))
    assert boxes.count(fields.CHECKBOX.name) == 2
    assert radio.name not in boxes


def test_a_choice_row_is_label_text_with_its_mark_lined_up() -> None:
    choice = fields._CHOICE  # pyright: ignore[reportPrivateUsage]
    css = choice.css.replace(": ", ":")
    assert "font-size:0.875rem;line-height:calc(16 / 14)" in css
    assert "gap:0.5rem" in css
    assert "color:var(--pv-text)" in css
    # the 24px input of a checkbox or a radio takes the room around its 16px mark in
    assert _rule(choice, " > input:not([role=switch])") == "margin:0 -0.25rem"
    assert "color:var(--pv-text-disabled)" in _rule(choice, ":has(> input:disabled)")
    # the text of a checkbox is the row's, not a field label
    assert fields.FIELD_LABEL.name not in render(checkbox("C", name="c"))


def test_a_switch_is_a_track_with_a_thumb_which_moves_to_its_end() -> None:
    style = fields._SWITCH  # pyright: ignore[reportPrivateUsage]
    css = style.css.replace(": ", ":")
    assert "width:2.5rem" in css
    track = _rule(style, "::before")
    assert "inset:calc(50% - 0.625rem) 0" in track
    assert "border-radius:var(--pv-radius-full)" in track
    assert "background:var(--mark-ground)" in track
    thumb = _rule(style, "::after")
    assert "width:0.875rem;height:0.875rem" in thumb
    assert "inset-inline-start:0.1875rem" in thumb
    assert "background:var(--mark-edge)" in thumb
    assert (
        f"transition:{STATE_MOTION}, inset-inline-start var(--pv-duration-fast) var(--pv-ease)"
        in thumb
    )
    assert _rule(style, ":checked::after") == (
        "inset-inline-start:calc(100% - 1.0625rem);background:var(--mark-check)"
    )
    assert "background:var(--mark-fill)" in _rule(style, ":checked::before")
    # the duration tokens are 0s under reduced motion, so the switch has no rule for it
    assert "prefers-reduced-motion" not in css
    assert "--switch-motion" not in css


def test_a_group_has_a_small_legend_and_its_error_under_its_rows() -> None:
    group = fields._GROUP  # pyright: ignore[reportPrivateUsage]
    legend = _rule(group, " > legend")
    assert "font-size:0.75rem;line-height:calc(16 / 12);font-weight:500" in legend
    assert "color:var(--pv-muted)" in legend
    assert "margin-bottom:0.5rem" in legend
    assert _rule(group, ' > legend + [id$="-hint"]') == "margin:-0.375rem 0 -0.5rem"
    assert _rule(group, f' > [id$="{fields.ERROR_SUFFIX}"]') == "margin-top:-0.75rem"
    assert "gap:0.25rem" in fields._CHOICES_STACK.css.replace(": ", ":")  # pyright: ignore[reportPrivateUsage]
    html = render(checkbox_group("C", name="c", options=("a",), hint="Pick"))
    assert html.index('id="pv-c-hint"') < html.index('id="pv-c-0"')
    assert 'aria-describedby="pv-c-hint"' in html
    html = render(checkbox_group("C", name="c", options=("a",), error="Wrong"))
    assert html.index('id="pv-c-0"') < html.index('id="pv-c-error"')
    assert 'aria-describedby="pv-c-error"' in html


@pytest.mark.parametrize("style", [fields.CHECKBOX, fields._RADIO, fields._SWITCH])  # pyright: ignore[reportPrivateUsage]
def test_an_invalid_mark_has_the_edge_of_an_error_which_forced_colors_replace(style: Style) -> None:
    css = style.css.replace(": ", ":")
    assert _rule(style, '[aria-invalid="true"]') == "--mark-rest:var(--mark-invalid)"
    assert "--mark-invalid:var(--pv-bad)" in css
    assert "--mark-invalid:ButtonText" in css.split("@media (forced-colors:active)", 1)[1]


def test_a_slider_draws_its_track_fill_and_thumb_by_the_parts_of_a_range() -> None:
    style = fields._SLIDER  # pyright: ignore[reportPrivateUsage]
    css = style.css.replace(": ", ":")
    assert "appearance:none" in css
    track = _rule(style, "::-webkit-slider-runnable-track")
    assert "height:0.25rem;border-radius:calc(var(--pv-radius-sm) / 2)" in track
    # filled up to the place of the thumb the client script keeps, with no fill without it
    assert "var(--slider-fill) calc(var(--slider-value, 0) * 100%), var(--slider-track) 0" in track
    # from the start of the track: the script sets --slider-to to left on a right-to-left page
    assert "linear-gradient(to var(--slider-to, right), var(--slider-fill)" in track
    assert "background:var(--slider-track)" in _rule(style, "::-moz-range-track")
    assert "background:var(--slider-fill)" in _rule(style, "::-moz-range-progress")
    for thumb in ("::-webkit-slider-thumb", "::-moz-range-thumb"):
        declarations = _rule(style, thumb)
        assert "width:1.25rem;height:1.25rem" in declarations
        assert "border:5px solid var(--slider-ring)" in declarations
        assert "background:var(--slider-thumb)" in declarations
        assert "box-shadow:var(--slider-shadow)" in declarations
    assert "--slider-ring:light-dark(var(--pv-accent), var(--pv-accent-fg))" in css
    assert "--slider-track:var(--pv-border)" in css
    hover = _rule(style, ":hover:not(:disabled)")
    assert "--slider-shadow:0 0 0 4px var(--slider-halo)" in hover
    assert "--slider-halo:color-mix(in srgb, var(--pv-accent) 12%, transparent)" in css
    assert _rule(style, ":focus-visible") == (
        "outline:none;--slider-shadow:0 0 0 2px var(--slider-thumb), 0 0 0 4px var(--slider-focus)"
    )
    assert "--slider-ring:var(--slider-off)" in _rule(style, ":disabled")
    forced = css.split("@media (forced-colors:active)", 1)[1]
    assert "forced-color-adjust:none" in forced
    assert "--slider-focus:Highlight" in forced


def test_the_value_of_a_slider_is_code_beside_its_label() -> None:
    html = render(slider("Level", name="level", min=0, max=1, step=0.1, value=0.7))
    label = fields._SLIDER_LABEL  # pyright: ignore[reportPrivateUsage]
    value = fields._SLIDER_VALUE  # pyright: ignore[reportPrivateUsage]
    assert f'<label for="pv-level" class="{label.name}">Level</label>' in html
    assert "font-weight:500" in label.css.replace(": ", ":")
    css = value.css.replace(": ", ":")
    assert "font-family:var(--pv-mono);font-size:0.8125rem" in css
    assert "font-variant-numeric:tabular-nums" in css


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_colours_of_the_fields_are_readable(scheme: int) -> None:
    colors = scheme_values(scheme)
    # the text and the placeholder of a field box under the pointer
    for text in ("--pv-text", "--pv-muted"):
        assert contrast(colors[text], colors["--pv-border"]) >= 4.5, text
    # a mark at 3:1 against the surface it is drawn on, and the check against the mark
    assert contrast(colors["--pv-border-strong"], colors["--pv-surface"]) >= 3
    mark = colors[("--pv-accent", "--pv-accent-fg")[scheme]]
    assert contrast(mark, colors["--pv-surface"]) >= 3
    assert contrast(mark, colors["--pv-bg"]) >= 3


def test_an_input_of_a_moment_has_an_icon_and_the_focus_of_a_field() -> None:
    drawn = {
        kind: render(ui.field("When", name="when", type=kind)).count("<svg")
        for kind in ("date", "datetime-local", "month", "week", "time", "text")
    }
    assert drawn == {"date": 1, "datetime-local": 1, "month": 1, "week": 1, "time": 1, "text": 0}
    # WebKit says no ":focus-visible" of these inputs
    css = STYLES.stylesheet()
    assert re.search(
        r':is\(\[type="date"\],\s?\[type="time"\],\s?\[type="datetime-local"\]\):focus\{'
        r"[^}]*--bar-focus:100%",
        css,
    )


@pytest.mark.parametrize("control", [field, text_area])
def test_a_counter_stands_under_its_control_and_describes_it(control: type) -> None:
    html = render(control("Bio", name="bio", value="Hi", counter=1200, hint="Short"))
    assert 'aria-describedby="pv-bio-hint pv-bio-count"' in html
    assert 'data-counter="pv-bio-count"' in html
    assert f">2 / {number(1200)}</span>" in html
    assert 'data-counter-limit="1200"' in html
    assert 'data-counter-left="Characters left: {count}"' in html
    assert "maxlength" not in html
    assert "data-counter-passed" not in html
    # nothing is said of a page which was only opened
    assert re.search(r'<span role="status" data-counter-status="" class="[^"]+"></span>', html)
    assert "counter" not in render(control("Bio", name="bio"))


def test_a_counter_which_is_passed_is_marked() -> None:
    over = render(text_area("Bio", name="bio", value="a\nb\U0001f600", counter=4))
    assert ">5 / 4</span>" in over
    assert "data-counter-passed" in over
    full = render(text_area("Bio", name="bio", value="a\nbc", counter=4))
    assert "data-counter-passed" not in full
    for limit in (0, -1):
        with pytest.raises(MarkupError):
            field("Bio", name="bio", counter=limit)


@pytest.mark.asyncio
async def test_a_counter_is_worded_and_formatted_by_the_context() -> None:
    texts = Texts(
        field_counter_text="{count} z {limit}",
        field_counter_left_text="Zostało: {count}",
        field_counter_over_text="Za dużo: {count}",
    )
    async with ctx.scope("test", texts, Formats(group_mark=" ")):
        html = render(field("Bio", name="bio", counter=1200))

    assert ">0 z 1 200</span>" in html
    assert 'data-counter-mark=" "' in html
    assert 'data-counter-left="Zostało: {count}"' in html
    assert 'data-counter-over="Za dużo: {count}"' in html
    for name in ("field_counter_text", "field_counter_left_text", "field_counter_over_text"):
        with pytest.raises(ValidationError, match=name):
            Texts(**{name: "{limit}"})


def test_the_ends_of_a_slider_describe_it() -> None:
    def ends(**given: str | bool | None) -> str:
        return render(slider("T", name="t", min=0, max=2, **given))  # pyright: ignore[reportArgumentType]

    html = ends(min_label="Precise", max_label="Creative", hint="h")
    assert 'aria-describedby="pv-t-ends pv-t-hint"' in html
    assert re.search(
        r'<div id="pv-t-ends" class="[^"]+"><span>Precise</span> <span>Creative</span></div>', html
    )
    # one end alone keeps its place
    assert "<span></span> <span>Creative</span>" in ends(max_label="Creative")
    assert "-ends" not in ends()
    with pytest.raises(MarkupError):
        ends(min_label=" ")
