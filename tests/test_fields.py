from datetime import UTC, date, datetime, time, timedelta, timezone
from enum import IntEnum
from zoneinfo import ZoneInfo

import pytest
from haiway import ValidationError, ctx

from paive import FieldMessage, Formats, ui
from paive.components import SLIDER_OUTPUT, STYLES, Action, Option, OptionGroup, Target
from paive.components import _fields as fields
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
from paive.markup import MarkupError, render
from paive.texts import Texts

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
    for style in (fields._CHOICE_INPUT, fields._CHOICE, fields._SLIDER):  # pyright: ignore[reportPrivateUsage]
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
    assert '<fieldset id="pv-tag" aria-describedby="pv-tag-hint pv-tag-error"' in html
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
    assert 'aria-describedby="pv-alerts-hint pv-alerts-error"' in html
    assert "<script>" not in html
    assert "disabled" in render(switch("A", name="a", disabled=True))
    css = _SWITCH.css
    assert "appearance:none" in css.replace(" ", "")
    assert "prefers-reduced-motion" in css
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


@pytest.mark.asyncio
async def test_a_datetime_field_writes_the_wall_clock_of_the_time_zone_of_the_formats() -> None:
    naive = datetime(2026, 1, 31, 8, 5)
    aware = datetime(2026, 7, 1, 8, 5, tzinfo=UTC)
    offset = datetime(2026, 1, 31, 12, 0, tzinfo=timezone(timedelta(hours=-5)))
    html = render(datetime_field("At", name="at", value=naive, min=offset, max=aware))
    assert 'type="datetime-local"' in html
    assert 'value="2026-01-31T08:05"' in html
    assert 'max="2026-07-01T08:05"' in html
    assert 'min="2026-01-31T17:00"' in html

    async with ctx.scope("test", Formats(time_zone="Europe/Warsaw")):
        html = render(datetime_field("At", name="at", value=naive, min=offset, max=aware))
        assert 'value="2026-01-31T09:05"' in html
        # summer time is two hours
        assert 'max="2026-07-01T10:05"' in html
        # an offset is converted: 12:00 at UTC-5 is 17:00 UTC, 18:00 in Warsaw
        assert 'min="2026-01-31T18:00"' in html
        html = render(datetime_field("At", name="at", value=offset, step=1))
        assert 'value="2026-01-31T18:00:00"' in html
        assert 'step="1"' in html

    assert 'value="2026-01-31T08:05:09"' in render(
        datetime_field("At", name="at", value=datetime(2026, 1, 31, 8, 5, 9))
    )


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
    assert 'max="2026-01-01T00:00"' in html
    html = render(datetime_field("At", name="at", min=datetime(2026, 1, 1), max=last))
    assert 'min="2026-01-01T00:00"' in html
    assert "max=" not in html
    assert "min=" not in render(datetime_field("At", name="at", min=first, max=last))

    with pytest.raises(MarkupError, match="min"):
        datetime_field("At", name="at", min=last, max=first)

    async with ctx.scope("test", Formats(time_zone="Asia/Tokyo")):
        # 20:00 UTC on the last day is 05:00 of the year 10000 in Tokyo
        html = render(datetime_field("At", name="at", max=datetime(9999, 12, 31, 20, 0)))
        assert "max=" not in html
        html = render(datetime_field("At", name="at", max=datetime(9999, 12, 31, 14, 59)))
        assert 'max="9999-12-31T23:59"' in html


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
        assert 'min="2026-10-25T02:45"' in html
        assert 'max="2026-10-25T02:15"' in html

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
        assert 'aria-describedby="mine-hint mine-error"' in html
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
        assert 'min="2026-10-25T02:45"' in html
        assert 'max="2026-10-25T02:15"' in html

        with pytest.raises(MarkupError, match="min"):
            datetime_field("At", name="at", min=last, max=first)
