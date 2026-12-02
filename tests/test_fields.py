from enum import IntEnum
from typing import get_args

import pytest
from haiway import ValidationError, ctx

from paive.components import SLIDER_OUTPUT, STYLES, Action, Option, OptionGroup, Target
from paive.components import _fields as fields
from paive.components._editors import json_editor, markdown_editor
from paive.components._fields import (
    _FIELD_AUTOGROW,
    _SLIDER,
    _SWITCH,
    checkbox,
    checkbox_group,
    field,
    field_id,
    field_target,
    file_field,
    hidden,
    radio_group,
    select,
    slider,
    switch,
    text_area,
)
from paive.components._forms import error_summary
from paive.components._inputs import segmented
from paive.markup import MarkupError, render
from paive.texts import Texts
from tests._client import client_source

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

    html = render(field("F", name="f", type="number", min=1, max=9.5, step="any"))
    assert 'min="1"' in html
    assert 'max="9.5"' in html
    assert 'step="any"' in html
    for type_ in ("date", "time", "datetime-local", "month", "week"):
        assert 'min="2026-01-01"' in render(field("F", name="f", type=type_, min="2026-01-01"))


def test_a_field_refuses_what_its_type_ignores() -> None:
    for type_ in ("text", "password", "email", "search", "url", "tel"):
        for given in ({"min": 1}, {"max": 1}, {"step": 1}):
            with pytest.raises(MarkupError):
                field("F", name="f", type=type_, **given)  # pyright: ignore[reportArgumentType]

    for type_ in ("number", "date", "time", "datetime-local", "month", "week"):
        for given in ({"pattern": "a"}, {"min_length": 1}, {"max_length": 1}):
            with pytest.raises(MarkupError):
                field("F", name="f", type=type_, **given)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="dates"):
        field("F", name="f", type="date", min=0)

    with pytest.raises(MarkupError, match="Unknown field type"):
        field("F", name="f", type="color")  # pyright: ignore[reportArgumentType]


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


def test_the_allowed_values_are_read_from_the_literals() -> None:
    assert set(fields._TEXT_TYPES) == set(get_args(fields.TextType.__value__))  # pyright: ignore[reportPrivateUsage]
    assert set(fields._RANGED_TYPES) == set(get_args(fields.RangedType.__value__))  # pyright: ignore[reportPrivateUsage]
    assert "password" not in fields._SUGGESTED_TYPES  # pyright: ignore[reportPrivateUsage]
    assert "text" in fields._SUGGESTED_TYPES  # pyright: ignore[reportPrivateUsage]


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
    assert 'href="#pv-terms"' in render(error_summary({"terms": "Accept"}))
    assert 'href="#pv-user-email"' in render(error_summary({"user.email": "Bad"}))
    assert 'href="#mine"' in render(error_summary({"x": "Bad"}, ids={"x": "mine"}))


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
    script = client_source()
    assert f"{fields.ERROR_SUFFIX}`" in script or f'{fields.ERROR_SUFFIX}"' in script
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


def test_the_step_of_a_field_is_a_number_above_zero_or_any_as_for_a_slider() -> None:
    assert 'step="0.5"' in render(field("N", name="n", type="number", step=0.5))
    assert 'step="any"' in render(field("N", name="n", type="number", step="any"))
    for step in (0, -1, float("inf"), float("nan")):
        with pytest.raises(MarkupError, match="step"):
            field("N", name="n", type="number", step=step)

    # a type checker refuses these; at run time they are a MarkupError too, not a TypeError
    for step in ("1", True):
        with pytest.raises(MarkupError, match="step"):
            field("N", name="n", type="number", step=step)  # pyright: ignore[reportArgumentType]


def test_a_step_may_be_a_subclass_of_a_number() -> None:
    class Quarter(float):
        pass

    class Two(IntEnum):
        TWO = 2

    assert 'step="0.25"' in render(field("N", name="n", type="number", step=Quarter(0.25)))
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


def test_the_slider_hook_is_the_one_client_js_reads() -> None:
    assert f'"data-{SLIDER_OUTPUT}"' in client_source()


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
