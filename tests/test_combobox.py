import re
from collections.abc import Sequence

import pytest
from haiway import State, ValidationError, ctx

from paive import FormErrors, Texts, bind_form, ui
from paive._hooks import OPTION_ACTIVE, OPTION_EMPTY
from paive.components import (
    COMBOBOX,
    STYLES,
    Option,
    OptionGroup,
    Suggestions,
    Target,
    _drop_zone,
    _editing,
    _editors,
)
from paive.components import _combobox as combobox
from paive.components._base import ANCHORED_PANEL, TEXT_STYLES
from paive.components._fields import FIELD_FOCUS_TRANSITION, FIELD_INPUT
from paive.markup import MarkupError, Style, render
from tests._client import client_source
from tests._helpers import styles_of

HOSTILE = '"><script>alert(1)</script>'


def test_a_combobox_is_a_select_with_a_widget_which_stands_in_for_it() -> None:
    html = render(ui.combobox("Assignee", name="assignee", options=["Ada", "Grace"], value="Ada"))
    assert f'data-{COMBOBOX}="select"' in html
    # the native control is the one which owns the value and is sent
    assert '<select id="pv-assignee" name="assignee"' in html
    assert '<option value="Ada" selected>Ada</option>' in html
    assert '<option value="Grace">Grace</option>' in html
    assert '<label for="pv-assignee" id="pv-assignee-label"' in html
    # the widget is hidden: without script the native control is what there is
    assert '<div hidden data-combobox-part="widget">' in html
    # its input is a combobox with a listbox, none of it true until the script is there
    assert 'id="pv-assignee-input" type="text" value="Ada" role="combobox"' in html
    assert 'aria-expanded="false" aria-controls="pv-assignee-list" aria-autocomplete="list"' in html
    assert 'id="pv-assignee-list" role="listbox" popover="manual"' in html
    assert 'aria-labelledby="pv-assignee-label"' in html
    assert 'role="status"' in html
    # the filter is never sent
    widget = html[html.index("<div hidden") :]
    assert "name=" not in widget
    assert "aria-multiselectable" not in html


def test_a_combobox_without_a_value_has_the_empty_option_selected() -> None:
    html = render(ui.combobox("A", name="a", options=["x"], placeholder="Anyone"))
    assert '<option value="" selected>Anyone</option>' in html
    assert 'placeholder="Anyone"' in html
    chosen = render(ui.combobox("A", name="a", options=["x"], value="x"))
    assert '<option value="" selected>' not in chosen


def test_an_empty_value_is_no_value_so_a_refused_form_can_echo_what_it_was_sent() -> None:
    # a form sent with nothing chosen holds ""; it is no value, also where a value outside the
    # options would be refused (or, for a custom one, written)
    for extra in ({}, {"custom": True}, {"suggestions": Suggestions(endpoint="/s")}):
        echoed = render(ui.combobox("A", name="a", options=["x"], value="", **extra))  # pyright: ignore[reportArgumentType]
        assert echoed == render(ui.combobox("A", name="a", options=["x"], **extra))  # pyright: ignore[reportArgumentType]

    html = render(ui.combobox("A", name="a", options=["x"], value=""))
    assert '<option value="" selected></option>' in html
    assert "selected>x" not in html


def test_a_combobox_takes_option_groups_and_disabled_options() -> None:
    html = render(
        ui.combobox(
            "A",
            name="a",
            options=[
                Option(value="x", label="Ex", disabled=True),
                OptionGroup(label="Group", options=["y", Option(value="z", label="Zed")]),
            ],
        )
    )
    assert '<option value="x" disabled>Ex</option>' in html
    assert '<optgroup label="Group"><option value="y">y</option>' in html
    assert '<option value="z">Zed</option></optgroup>' in html


def test_a_custom_combobox_is_an_input_with_a_datalist() -> None:
    html = render(
        ui.combobox("Tag", name="tag", options=["a", Option(value="b", label="B")], custom=True)
    )
    assert f'data-{COMBOBOX}="input"' in html
    assert f'data-{COMBOBOX}-custom=""' in html
    assert '<input id="pv-tag" name="tag" type="text"' in html
    assert 'list="pv-tag-options"' in html
    assert (
        '<datalist id="pv-tag-options"><option value="a"></option><option value="b">B</option>'
        in html
    )
    assert "<select" not in html
    assert 'hidden=""' not in html
    # the script adds the attributes of a combobox: none is written which would be false
    assert 'role="combobox"' not in html
    assert 'id="pv-tag-list" role="listbox"' in html
    assert 'value="q"' in render(ui.combobox("T", name="t", custom=True, value="q"))


def test_a_custom_combobox_writes_the_value_and_the_label_the_script_shows() -> None:
    options = [Option(value="usr_42", label="Ada"), "plain"]
    # a value of an option: sent as it is without script, the label is what the script shows
    html = render(ui.combobox("O", name="o", options=options, custom=True, value="usr_42"))
    assert 'value="usr_42"' in html
    assert f'data-{COMBOBOX}-label="Ada"' in html
    # an Option of its own carries its label too
    html = render(
        ui.combobox("O", name="o", custom=True, value=Option(value="usr_7", label="Grace"))
    )
    assert 'value="usr_7"' in html
    assert f'data-{COMBOBOX}-label="Grace"' in html
    # no label of another text, or a free text: the value is shown
    for value in ("plain", "free text"):
        html = render(ui.combobox("O", name="o", options=options, custom=True, value=value))
        assert f'value="{value}"' in html
        assert f"data-{COMBOBOX}-label" not in html
    assert f"data-{COMBOBOX}-label" not in render(ui.combobox("O", name="o", custom=True))
    assert 'name="o"' in html


def test_the_label_of_a_chosen_option_is_shown_by_every_mode() -> None:
    options = [Option(value="usr_42", label="Ada")]
    html = render(ui.combobox("O", name="o", options=options, value="usr_42"))
    assert 'id="pv-o-input" type="text" value="Ada"' in html
    assert '<option value="usr_42" selected>Ada</option>' in html
    # a value which only the server knows of
    html = render(
        ui.combobox(
            "O",
            name="o",
            suggestions=Suggestions(endpoint="/s"),
            value=Option(value="usr_7", label="Grace"),
        )
    )
    assert 'id="pv-o-input" type="text" value="Grace"' in html
    assert '<option value="usr_7" selected>Grace</option>' in html
    html = render(ui.suggested(Option(value="usr_7", label="Grace"), "plain"))
    assert '<li role="option" data-value="usr_7">Grace</li>' in html
    assert '<li role="option" data-value="plain">plain</li>' in html


def test_a_multi_select_is_a_select_multiple_with_chips_and_a_template() -> None:
    html = render(
        ui.multi_select("Labels", name="labels", options=["a", "b", "c"], values=["a", "c"])
    )
    assert f'data-{COMBOBOX}="multiple"' in html
    assert '<select id="pv-labels" name="labels" multiple' in html
    assert '<option value="a" selected>a</option>' in html
    assert '<option value="b">b</option>' in html
    assert '<option value="" ' not in html  # no empty option: nothing to choose "nothing" with
    assert 'aria-multiselectable="true"' in html
    assert 'data-combobox-part="chips"' in html
    assert '<template data-combobox-part="chip">' in html
    assert 'aria-label="Remove {label}"' in html
    assert f'data-{COMBOBOX}-added="{{label}} added"' in html
    assert f'data-{COMBOBOX}-removed="{{label}} removed"' in html


def test_a_multi_select_shows_a_placeholder_in_its_text_input() -> None:
    html = render(ui.multi_select("L", name="l", options=["a"], placeholder="Pick labels"))
    assert 'placeholder="Pick labels"' in html
    assert "placeholder" not in render(ui.multi_select("L", name="l", options=["a"]))


def test_what_is_chosen_beyond_the_options_is_added_as_selected_options() -> None:
    html = render(
        ui.multi_select(
            "L",
            name="l",
            options=["a"],
            values=["a", Option(value="x", label="Ex"), "y"],
            custom=True,
        )
    )
    assert '<option value="x" selected>Ex</option><option value="y" selected>y</option>' in html
    single = render(
        ui.combobox(
            "C",
            name="c",
            options=["a"],
            value=Option(value="x", label="Ex"),
            suggestions=Suggestions(endpoint="/s"),
        )
    )
    assert '<option value="x" selected>Ex</option>' in single
    # the text input shows the label of what is chosen
    assert 'type="text" value="Ex" role="combobox"' in single
    # an option which is listed keeps its own label
    listed = render(ui.combobox("C", name="c", options=[Option(value="a", label="A")], value="a"))
    assert 'value="A"' in listed


def test_a_value_which_is_none_of_the_options_is_an_error_unless_it_may_be() -> None:
    with pytest.raises(MarkupError, match="custom=True or suggestions"):
        ui.combobox("C", name="c", options=["a"], value="x")

    with pytest.raises(MarkupError, match="custom=True or suggestions"):
        ui.multi_select("M", name="m", options=["a"], values=["a", "x"])

    with pytest.raises(MarkupError, match="custom=True or suggestions"):
        ui.combobox("C", name="c", options=["a"], value=Option(value="x", label="Ex"))

    assert ui.combobox("C", name="c", options=["a"], value="x", custom=True)
    assert ui.multi_select("M", name="m", values=["x"], suggestions=Suggestions(endpoint="/s"))


def test_the_values_are_checked_like_those_of_a_select() -> None:
    with pytest.raises(MarkupError, match="enabled options"):
        ui.combobox("C", name="c", options=[Option(value="a", disabled=True)], value="a")

    # a value given twice is chosen once, the first counting - the repeats do not raise
    twice = render(
        ui.multi_select(
            "M", name="m", options=["a", "b"], values=["a", Option(value="a"), "b", "a"]
        )
    )
    assert twice.count("selected") == 2
    assert twice == render(ui.multi_select("M", name="m", options=["a", "b"], values=["a", "b"]))
    outside = render(
        ui.multi_select(
            "M",
            name="m",
            values=[Option(value="x", label="First"), Option(value="x", label="Second")],
            custom=True,
        )
    )
    assert outside.count('value="x"') == 1
    assert "First" in outside
    assert "Second" not in outside

    with pytest.raises(MarkupError, match="one of them is given twice"):
        ui.combobox("C", name="c", options=["a", "a"])

    with pytest.raises(MarkupError, match="not one text"):
        ui.multi_select("M", name="m", options=["a"], values="a")  # pyright: ignore[reportArgumentType]

    with pytest.raises(ValidationError):
        ui.multi_select("M", name="m", values=[Option(value="")])

    with pytest.raises(MarkupError):
        ui.combobox("C", name="c", options=[""])


def test_required_writes_the_mark_and_aria_required_and_never_the_native_attribute() -> None:
    for html in (
        render(ui.combobox("C", name="c", options=["a"], required=True)),
        render(ui.multi_select("M", name="m", options=["a"], required=True)),
        render(ui.combobox("C", name="c", options=["a"], required=True, custom=True)),
    ):
        # a hidden control which is required would stop the form without a word
        assert "required" not in html.replace("aria-required", "")
        assert 'aria-required="true"' in html
        assert 'aria-hidden="true"' in html  # the mark


def test_hint_and_error_describe_both_controls_and_mark_them_invalid() -> None:
    html = render(ui.combobox("C", name="c", options=["a"], hint="H", error="E"))
    # the error replaces the hint
    assert html.count('aria-describedby="pv-c-error"') == 2
    assert html.count('aria-invalid="true"') == 2
    assert 'id="pv-c-hint"' not in html
    assert 'id="pv-c-error"' in html
    hinted = render(ui.combobox("C", name="c", options=["a"], hint="H"))
    assert hinted.count('aria-describedby="pv-c-hint"') == 2
    assert 'id="pv-c-hint"' in hinted


def test_the_id_is_the_one_of_every_field() -> None:
    assert 'id="pv-user-name"' in render(ui.combobox("C", name="user.name"))
    assert 'id="mine"' in render(ui.combobox("C", name="c", id=Target(id="mine")))
    assert 'id="mine-list"' in render(ui.multi_select("C", name="c", id="mine"))
    with pytest.raises(MarkupError):
        ui.combobox("C", name="c", id="a b")


def test_suggestions_ask_the_endpoint_from_the_text_input_once_the_typing_pauses() -> None:
    html = render(
        ui.combobox(
            "C", name="c", options=["a"], suggestions=Suggestions(endpoint="/people", delay=0.5)
        )
    )
    widget = html[html.index("<input id=") :]
    assert 'hx-get="/people"' in widget
    assert 'hx-target="#pv-c-list"' in widget
    assert 'hx-trigger="input changed delay:500ms"' in widget
    assert 'hx-sync="this:replace"' in widget
    # the select does not ask: it is the value, not the text
    assert "hx-get" not in html[: html.index("<input id=")]
    nodelay = render(
        ui.multi_select("M", name="m", suggestions=Suggestions(endpoint="/p", delay=0))
    )
    assert 'hx-trigger="input changed"' in nodelay
    assert "hx-get" not in render(ui.combobox("C", name="c"))


def test_the_delay_of_suggestions_is_between_zero_and_five_seconds() -> None:
    assert Suggestions(endpoint="/s").delay == 0.3
    assert Suggestions(endpoint="/s", delay=5).delay == 5
    for delay in (-1, 5.001, True):
        with pytest.raises(ValidationError):
            Suggestions(endpoint="/s", delay=delay)


def test_a_custom_combobox_asks_the_server_in_one_way() -> None:
    with pytest.raises(MarkupError, match="validate_endpoint or suggestions"):
        ui.combobox(
            "C",
            name="c",
            custom=True,
            validate_endpoint="/v",
            suggestions=Suggestions(endpoint="/s"),
        )

    html = render(ui.combobox("C", name="c", custom=True, suggestions=Suggestions(endpoint="/s")))
    assert 'hx-get="/s"' in html
    assert html.count("<input") == 1


def test_a_combobox_validates_live_by_the_native_control() -> None:
    html = render(ui.combobox("C", name="c", options=["a"], validate_endpoint="/check"))
    assert 'id="pv-c-field"' in html
    assert html.count('hx-post="/check"') == 1
    assert html.index('hx-post="/check"') < html.index("<div hidden")
    custom = render(ui.combobox("C", name="c", custom=True, validate_endpoint="/check"))
    assert custom.count('hx-post="/check"') == 1
    assert 'hx-trigger="change"' in custom


def test_the_texts_come_from_texts_and_a_text_given_wins() -> None:
    html = render(ui.multi_select("M", name="m", options=["a"]))
    assert 'data-combobox-empty="No results"' in html
    assert 'aria-label="Remove {label}"' in html
    given = render(
        ui.multi_select(
            "M",
            name="m",
            empty="Nic",
            remove_label="Usuń",
            added_text="Dodano {label}",
            removed_text="Usunięto",
        )
    )
    assert 'data-combobox-empty="Nic"' in given
    # a text without a place for the label is followed by it
    assert 'aria-label="Usuń {label}"' in given
    assert f'data-{COMBOBOX}-added="Dodano {{label}}"' in given
    assert f'data-{COMBOBOX}-removed="Usunięto {{label}}"' in given
    assert 'data-combobox-empty="Nic"' in render(ui.combobox("C", name="c", empty="Nic"))


@pytest.mark.asyncio
async def test_the_context_words_every_text() -> None:
    texts = Texts(
        combobox_empty="C0",
        multi_select_empty="M0",
        suggested_empty="S0",
        multi_select_remove_label="R {label}",
        multi_select_added_text="+ {label}",
        multi_select_removed_text="- {label}",
    )
    async with ctx.scope("test", texts):
        assert 'data-combobox-empty="C0"' in render(ui.combobox("C", name="c"))
        multi = render(ui.multi_select("M", name="m"))
        assert 'data-combobox-empty="M0"' in multi
        assert 'aria-label="R {label}"' in multi
        assert f'data-{COMBOBOX}-added="+ {{label}}"' in multi
        assert f'data-{COMBOBOX}-removed="- {{label}}"' in multi
        assert render(ui.suggested()) == says("S0")


def test_a_text_which_cannot_be_filled_is_refused() -> None:
    for field in (
        "multi_select_remove_label",
        "multi_select_added_text",
        "multi_select_removed_text",
    ):
        for template in ("{other}", "{label!r}", "{label:>3}", " "):
            with pytest.raises(ValidationError, match=field):
                Texts(**{field: template})

    for field in ("combobox_empty", "multi_select_empty", "suggested_empty"):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: " "})

    for given in (
        {"remove_label": "{other}"},
        {"added_text": "{x}"},
        {"removed_text": "{label[0]}"},
    ):
        with pytest.raises(MarkupError):
            ui.multi_select("M", name="m", **given)

    for given in ({"empty": " "}, {"remove_label": " "}):
        with pytest.raises(MarkupError):
            ui.multi_select("M", name="m", **given)

    with pytest.raises(MarkupError):
        ui.combobox("C", name="c", empty="")


def test_suggested_is_the_options_of_the_list() -> None:
    html = render(ui.suggested("a", Option(value="b", label="B"), Option(value="c", disabled=True)))
    assert html == (
        '<li role="option" data-value="a">a</li>'
        '<li role="option" data-value="b">B</li>'
        '<li role="option" aria-disabled="true" data-value="c">c</li>'
    )


def says(text: str, /) -> str:
    return f'<li role="option" aria-disabled="true" data-empty="">{text}</li>'


def test_suggested_says_when_there_is_nothing_to_offer() -> None:
    assert render(ui.suggested()) == says("No results")
    assert render(ui.suggested(empty="None found")) == says("None found")
    with pytest.raises(MarkupError):
        ui.suggested(empty=" ")


def test_suggested_refuses_what_a_list_cannot_hold_and_escapes_the_rest() -> None:
    with pytest.raises(MarkupError):
        ui.suggested("a", "a")

    with pytest.raises(MarkupError):
        ui.suggested("")

    html = render(ui.suggested(Option(value=HOSTILE, label=HOSTILE)))
    assert "<script>" not in html
    assert "<script>" not in render(ui.combobox("C", name="c", options=[HOSTILE], value=HOSTILE))
    assert "<script>" not in render(
        ui.multi_select(HOSTILE, name="m", values=[HOSTILE], custom=True)
    )


class Choice(State):
    labels: Sequence[str] = ()
    assignee: str


def test_a_multi_select_sends_a_key_which_repeats_and_bind_form_reads_it() -> None:
    # what a select multiple sends: one pair for each chosen option, in the order of the options
    sent = {"labels": ["a", "my own", "c"], "assignee": "Ada"}
    assert bind_form(Choice, sent) == Choice(labels=("a", "my own", "c"), assignee="Ada")
    assert bind_form(Choice, {"assignee": "Ada"}) == Choice(assignee="Ada")
    assert bind_form(Choice, {"labels": "a", "assignee": "Ada"}) == Choice(
        labels=("a",), assignee="Ada"
    )
    # nothing chosen sends nothing, and the field which is needed says so
    assert isinstance(bind_form(Choice, {"labels": ["a"], "assignee": ""}), FormErrors)


def test_the_client_script_keeps_the_focus_in_the_text_and_closes_on_escape() -> None:
    script = client_source()
    for key in ("ArrowDown", "ArrowUp", "Enter", "Escape", "Backspace"):
        assert f'"{key}"' in script, key

    assert "aria-activedescendant" in script
    assert "event.preventDefault()" in script
    assert "afterReset.push" in script
    assert "htmx:config:request" in script


def test_every_style_of_the_combobox_is_declared() -> None:
    declared = {style.name for style in STYLES.styles}
    assert {style.name for style in combobox.STYLES.styles} <= declared


def _rule(style: Style, suffix: str, /) -> str:
    # the declarations of the rule of ``style`` whose selector ends the class with ``suffix``
    return style.css.split(f".{style.name}{suffix}{{", 1)[1].split("}", 1)[0].replace(": ", ":")


def test_the_options_of_a_multi_select_have_the_box_of_a_checkbox() -> None:
    boxed = combobox._CHECKLIST
    assert boxed.name in render(ui.multi_select("M", name="m", options=["a"]))
    # the list of a combobox has none
    assert boxed.name not in render(ui.combobox("C", name="c", options=["a"]))
    box = _rule(boxed, f" [role=option]:not([data-{OPTION_EMPTY}])::before")
    assert "width:1rem;height:1rem" in box
    assert "border:1px solid var(--mark-edge)" in box
    assert "background:var(--mark-fill)" in _rule(
        boxed, ' [role=option][aria-selected="true"]::before'
    )
    assert "clip-path:polygon(" in _rule(boxed, ' [role=option][aria-selected="true"]::after')


def test_every_font_size_of_the_combobox_drop_zone_and_editors_is_a_text_style() -> None:
    sizes = {str(declarations["font-size"]) for declarations in TEXT_STYLES.values()}
    for module in (combobox, _drop_zone, _editors, _editing):
        for style in styles_of(module):
            for size in re.findall(r"font-size: ?([^;}]+)", style.css):
                assert size in sizes, (module.__name__, style.name, size)


def test_the_box_of_a_multi_select_is_the_box_of_a_field_with_its_bar() -> None:
    box = combobox._BOX
    assert "opacity" not in box.css
    # a bar of 2px at the bottom for the focus inside it, as a field has - and for an error, which
    # the focus replaces; the outline is transparent for the forced-colors mode
    focus = _rule(box, ":focus-within")
    assert "--bar-focus:100%" in focus
    assert f"transition:{FIELD_FOCUS_TRANSITION}" in focus
    assert "outline:2px solid transparent" in focus
    assert "--bar-error:100%" in _rule(box, ':not(:focus-within):has(> input[aria-invalid="true"])')
    # the quiet look of a disabled field
    disabled = _rule(box, ":has(> input:disabled)")
    assert "color:var(--pv-text-disabled)" in disabled
    assert "background-color:var(--pv-bg)" in disabled
    assert "cursor:not-allowed" in disabled
    # the fill, the radius and the hover are the field's
    assert "background-color:var(--pv-surface-2)" in FIELD_INPUT.css.replace(": ", ":")
    assert "min-height:2rem" in _rule(box, "")
    html = render(ui.multi_select("Tags", name="tags", options=["a"]))
    assert f"{FIELD_INPUT.name} {box.name}" in html


def test_a_chip_is_a_small_tag_on_the_field_with_a_remove_hit_area_of_24_pixels() -> None:
    chip = _rule(combobox._CHIP, "")
    # one line is 1.5rem high; a longer text wraps, and the chip grows with it
    assert "min-height:1.5rem" in chip
    assert "padding:0.25rem 0.25rem 0.25rem 0.5rem" in chip
    assert "overflow-wrap:anywhere" in _rule(combobox._CHIP, " > span")
    assert "border-radius:var(--pv-radius-sm)" in chip
    assert "background:var(--pv-surface)" in chip
    assert "font-size:0.75rem;line-height:calc(16 / 12)" in chip
    remove = combobox._CHIP_REMOVE
    assert "min-width:24px;min-height:24px" in _rule(remove, "")
    assert "width:0.75rem;height:0.75rem" in _rule(remove, " > svg")
    assert "background:var(--pv-fill-ghost-hover)" in _rule(remove, ":hover")
    assert "background:var(--pv-fill-ghost-pressed)" in _rule(remove, ":active")
    assert "outline:2px solid var(--pv-focus);outline-offset:-2px" in _rule(
        remove, ":focus-visible"
    )
    assert "color:var(--pv-text-disabled)" in _rule(remove, ":disabled")


def test_the_list_of_options_is_a_menu_with_options_of_two_rem() -> None:
    box = combobox._LISTBOX
    assert "padding:0.25rem" in _rule(box, "")
    assert "font-size:0.875rem;line-height:calc(16 / 14)" in _rule(box, "")
    # the panel is the surface with a 1px edge and the medium radius
    panel = ANCHORED_PANEL.css.replace(": ", ":")
    assert "background:var(--pv-surface)" in panel
    assert "border:1px solid var(--pv-border)" in panel
    assert "border-radius:var(--pv-radius-md)" in panel
    option = _rule(box, " [role=option]")
    assert "min-height:2rem" in option
    assert "padding:0 0.5rem" in option
    assert "border-radius:var(--pv-radius-sm)" in option
    assert "margin-bottom:2px" in _rule(box, " [role=option]:not(:last-child)")
    # an option which is filtered out stays out, whatever its display
    assert "display:none" in _rule(box, " [role=option][hidden]")
    selected = _rule(box, ' [role=option][aria-selected="true"]')
    assert "background:var(--pv-accent-soft)" in selected
    assert "font-weight:500" in selected
    assert "background:var(--pv-fill-ghost-hover)" in _rule(box, " [role=option]:hover")
    active = _rule(box, f" [role=option][data-{OPTION_ACTIVE}]")
    assert "background:var(--pv-fill-ghost-hover)" in active
    assert "outline:2px solid var(--pv-focus)" in active
    disabled = _rule(box, ' [role=option][aria-disabled="true"]')
    assert "color:var(--pv-text-disabled)" in disabled
    assert "background:transparent" in disabled
    empty = _rule(box, f" [role=option][data-{OPTION_EMPTY}]")
    assert "font-size:0.875rem;line-height:calc(20 / 14)" in empty
    assert "color:var(--pv-muted)" in empty


def test_the_list_of_options_fades_in_and_out_as_a_popover() -> None:
    html = render(ui.combobox("C", name="c", options=["a"]))
    assert ANCHORED_PANEL.name in html
    assert ":popover-open{opacity:1" in ANCHORED_PANEL.css.replace(": ", ":")
