import re
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import Annotated
from uuid import UUID

import pytest
from haiway import State, ValidationError, ctx

from paive import Control, FieldMessage, Formats, FormErrors, Texts, bind_form, form_values, ui
from paive.components import FieldText
from paive.components._icons import icon
from paive.markup import MarkupError, render

HOSTILE = '"><script>alert(1)</script>'


class Colour(StrEnum):
    RED = "red"
    BLUE = "blue"


def rows_of(html: str, /) -> str:
    # the rows the page shows, without the template of an empty one
    return html[: html.index("<template")]


def template_of(html: str, /) -> str:
    return html[html.index("<template") :]


def inputs_of(html: str, /) -> Sequence[str]:
    # the inputs of the rows: not the hidden one which sends the key of the list
    return re.findall(r'<input (?![^>]*type="hidden")[^>]*>', html)


def test_a_value_list_is_a_fieldset_of_rows_which_share_the_name() -> None:
    html = render(ui.value_list("Tags", name="tags", values=["design", "release", "design"]))
    assert html.startswith('<fieldset id="pv-tags"')
    assert "<legend>Tags</legend>" in html
    assert 'data-value-list="Tags"' in html
    shown = rows_of(html)
    # each value in its own input, in order, a repeated one kept
    assert [re.search(r'value="([^"]*)"', item)[1] for item in inputs_of(shown)] == [  # pyright: ignore[reportOptionalSubscript]
        "design",
        "release",
        "design",
    ]
    assert all('name="tags" type="text"' in item for item in inputs_of(shown))
    # each input and each remove button has a name of its own, by the place of its row
    for number in (1, 2, 3):
        assert f'aria-label="Tags {number}"' in shown
        assert f'aria-label="Remove Tags {number}" title="Remove Tags {number}"' in shown

    # no row has an id: the script makes rows, and no id it could give would be the server's
    assert shown.count(" id=") == 1


def test_the_buttons_work_only_with_the_script_so_they_are_written_hidden() -> None:
    html = render(ui.value_list("Tags", name="tags", values=["a", "b"]))
    shown = rows_of(html)
    assert shown.count('type="button" hidden') == 3
    assert shown.count('data-value-list-part="remove"') == 2
    assert 'hidden data-value-list-part="add"' in shown
    assert ">Add</button>" in shown


def test_the_template_is_an_empty_row_whose_names_the_script_fills() -> None:
    template = template_of(render(ui.value_list("Tags", name="tags", values=["a"])))
    assert template.startswith('<template data-value-list-part="template"><li')
    (empty,) = inputs_of(template)
    assert "value=" not in empty
    assert 'name="tags"' in empty
    assert 'aria-label="{label} {number}"' in empty
    # the remove button of a row the script adds is shown at once
    assert 'aria-label="Remove {label} {number}"' in template
    assert " hidden" not in template.replace("aria-hidden", "")


def test_without_values_there_is_one_empty_row() -> None:
    html = render(ui.value_list("Tags", name="tags"))
    (empty,) = inputs_of(rows_of(html))
    assert "value=" not in empty
    assert 'aria-label="Tags 1"' in empty


def test_the_hint_and_the_error_describe_the_list_and_mark_its_inputs_invalid() -> None:
    html = render(ui.value_list("Tags", name="tags", values=["a"], hint="H", error="E"))
    # the error replaces the hint
    assert '<fieldset id="pv-tags" aria-describedby="pv-tags-error"' in html
    assert '<span id="pv-tags-hint"' not in html
    assert '<span id="pv-tags-error"' in html
    hinted = render(ui.value_list("Tags", name="tags", values=["a"], hint="H"))
    assert '<fieldset id="pv-tags" aria-describedby="pv-tags-hint"' in hinted
    assert '<span id="pv-tags-hint"' in hinted
    assert all('aria-invalid="true"' in item for item in inputs_of(html))
    plain = render(ui.value_list("Tags", name="tags", values=["a"]))
    assert "aria-describedby" not in plain
    assert "aria-invalid" not in plain


def test_a_required_list_writes_the_mark_and_says_it_but_no_input_is_required() -> None:
    html = render(ui.value_list("Tags", name="tags", required=True))
    assert '<span aria-hidden="true"' in html
    assert " (required)</span></legend>" in html
    # HTML cannot require "at least one" value: the server says it
    assert all("required" not in item for item in inputs_of(html))
    assert "(required)" not in render(ui.value_list("Tags", name="tags"))


def test_the_attributes_of_an_input_reach_every_row_and_the_template() -> None:
    html = render(
        ui.value_list(
            "Prices",
            name="prices",
            values=["1", "2"],
            type="number",
            step=0.5,
            placeholder="A price",
            autocomplete="off",
        )
    )
    written = inputs_of(html)
    assert len(written) == 3
    for item in written:
        assert 'type="number"' in item
        assert 'step="0.5"' in item
        assert 'placeholder="A price"' in item
        assert 'autocomplete="off"' in item

    assert 'step="any"' in render(ui.value_list("P", name="p", type="number", step="any"))
    assert 'step="0.0001"' in render(ui.value_list("P", name="p", type="number", step=1e-4))


def test_misuse_is_refused() -> None:
    with pytest.raises(MarkupError, match="not one text"):
        ui.value_list("Tags", name="tags", values="design")

    for step in (0, -1, float("inf"), True, "1"):
        with pytest.raises(MarkupError, match="step"):
            ui.value_list("Tags", name="tags", step=step)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        ui.value_list(" ", name="tags")

    with pytest.raises(MarkupError):
        ui.value_list("Tags", name="tags", id="1a")

    with pytest.raises(MarkupError, match="needs a name"):
        ui.value_list("Tags", name="tags", add_label=" ")


def test_a_step_and_a_placeholder_are_for_the_types_which_take_them() -> None:
    for type_ in ("text", "password", "email", "search", "url", "tel"):
        with pytest.raises(MarkupError, match="takes no step"):
            ui.value_list("L", name="l", type=type_, step=2)  # pyright: ignore[reportArgumentType]

    for type_ in ("date", "time", "datetime-local", "month", "week"):
        with pytest.raises(MarkupError, match="takes no placeholder"):
            ui.value_list("L", name="l", type=type_, placeholder="x")  # pyright: ignore[reportArgumentType]

        assert 'step="2"' in render(ui.value_list("L", name="l", type=type_, step=2))  # pyright: ignore[reportArgumentType]

    assert 'placeholder="x"' in render(ui.value_list("L", name="l", type="number", placeholder="x"))


def test_a_remove_label_given_is_a_template_which_keeps_the_rows_apart() -> None:
    html = render(ui.value_list("Tags", name="tags", values=["a"], remove_label="Drop #{number}"))
    assert 'aria-label="Drop #1"' in html
    assert 'aria-label="Drop #{number}"' in html
    with pytest.raises(MarkupError, match="number"):
        ui.value_list("Tags", name="tags", remove_label="Remove {label}")

    with pytest.raises(MarkupError, match="number"):
        ui.value_list("Tags", name="tags", remove_label="Remove {name} {number}")

    with pytest.raises(MarkupError, match="needs a name"):
        ui.value_list("Tags", name="tags", remove_label="")


@pytest.mark.asyncio
async def test_the_words_are_those_of_the_texts_of_the_context() -> None:
    texts = Texts(
        value_list_add_label="Dodaj",
        value_list_remove_label="Usuń {number}. {label}",
        value_list_item_text="{number}. {label}",
        value_list_required_text="wymagane",
    )
    async with ctx.scope("test", texts):
        html = render(ui.value_list("Tagi", name="tags", values=["a"], required=True))

    assert ">Dodaj</button>" in html
    assert 'aria-label="1. Tagi"' in html
    assert 'aria-label="Usuń 1. Tagi"' in html
    assert 'aria-label="{number}. {label}"' in html
    assert " (wymagane)" in html
    given = render(ui.value_list("T", name="t", add_label="More", remove_label="Drop {number}"))
    assert ">More</button>" in given
    assert 'aria-label="Drop 1"' in given


def test_the_words_given_are_used_over_those_of_the_texts() -> None:
    html = render(
        ui.value_list(
            "Tags",
            name="tags",
            values=["a"],
            required=True,
            required_text="needed",
            item_text="{label}: {number}",
        )
    )
    assert "(needed)" in html
    assert 'aria-label="Tags: 1"' in rows_of(html)
    assert 'aria-label="{label}: {number}"' in template_of(html)


def test_a_required_text_for_a_list_which_is_not_required_is_refused() -> None:
    with pytest.raises(MarkupError, match="required_text is given, but it is shown only with"):
        ui.value_list("Tags", name="tags", required_text="needed")


def test_an_item_text_without_its_number_is_refused() -> None:
    for item_text in ("{label}", "{label} {count} {number}", " "):
        with pytest.raises(MarkupError):
            ui.value_list("Tags", name="tags", item_text=item_text)


def test_a_name_of_a_row_without_its_number_cannot_be_the_text_of_the_context() -> None:
    for field in ("value_list_item_text", "value_list_remove_label"):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: "{label}"})

        with pytest.raises(ValidationError, match=field):
            Texts(**{field: "{label} {count} {number}"})

        with pytest.raises(ValidationError, match=field):
            Texts(**{field: " "})

    for field in ("value_list_add_label", "value_list_required_text"):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: " "})


@pytest.mark.asyncio
async def test_the_server_and_the_script_write_a_name_alike_braces_and_all() -> None:
    # the server formats the text, the script fills the template: "{{" is a brace for both, and a
    # label which holds a placeholder is not filled again
    async with ctx.scope("test", Texts(value_list_item_text="{{{number}}} {label}")):
        html = render(ui.value_list("{number}", name="n", values=["a"]))

    assert 'aria-label="{1} {number}"' in rows_of(html)
    assert 'aria-label="{{number}} {label}"' in template_of(html)
    assert 'data-value-list="{number}"' in html


def test_what_a_user_wrote_is_written_as_text() -> None:
    html = render(ui.value_list(HOSTILE, name="tags", values=[HOSTILE], placeholder=HOSTILE))
    assert "<script>" not in html


def test_an_id_given_names_the_list() -> None:
    html = render(ui.value_list("Tags", name="tags", id="labels"))
    assert html.startswith('<fieldset id="labels"')
    assert render(ui.value_list("Tags", name="tags", id=ui.field_target("x"))).startswith(
        '<fieldset id="x-field"'
    )


# -- read back, and made from a State


class Tagged(State):
    tags: Sequence[str]


def test_the_form_sends_the_key_once_for_each_row_and_bind_form_keeps_the_order() -> None:
    # a blank row is no value; the order and a repeated one are kept
    assert bind_form(Tagged, {"tags": ["b", " ", "a", "b"]}) == Tagged(tags=("b", "a", "b"))
    refused = bind_form(Tagged, {"tags": ["", " "]})
    assert isinstance(refused, FormErrors)
    assert "tags" in refused.fields


class Lists(State):
    words: Sequence[str]
    counts: Sequence[int] = (1, 2)
    ratios: Sequence[float] = ()
    days: Sequence[date] = ()
    clocks: Sequence[time] = ()
    moments: Sequence[datetime] = ()
    keys: Sequence[UUID] = ()
    tags: AbstractSet[str] = frozenset()
    colours: Sequence[Colour] = ()


LABELS = {
    "words": "Words",
    "counts": "Counts",
    "ratios": "Ratios",
    "days": "Days",
    "clocks": "Clocks",
    "moments": "Moments",
    "keys": "Keys",
    "tags": "Tags",
    "colours": "Colours",
}


def test_fields_of_makes_a_sequence_without_options_a_value_list_of_inputs_of_its_kind() -> None:
    fields = {name: render(node) for name, node in ui.fields_of(Lists, labels=LABELS).items()}
    kinds = {
        "words": ('type="text"', None),
        "counts": ('type="number"', 'step="1"'),
        "ratios": ('type="number"', 'step="any"'),
        "days": ('type="date"', None),
        "clocks": ('type="time"', None),
        "moments": ('type="datetime-local"', None),
        "keys": ('type="text"', None),
        "tags": ('type="text"', None),
    }
    for name, (kind, step) in kinds.items():
        html = fields[name]
        assert html.startswith(f'<fieldset id="pv-{name}"'), name
        assert "data-value-list=" in html, name
        assert all(kind in item for item in inputs_of(html)), name
        steps = {re.search(r'step="([^"]*)"', item) is not None for item in inputs_of(html)}
        assert steps == {step is not None}, name
        if step is not None:
            assert all(step in item for item in inputs_of(html)), name

    # a field without a default is required; the defaults are shown
    assert " (required)" in fields["words"]
    assert " (required)" not in fields["counts"]
    assert ['value="1"' in item for item in inputs_of(rows_of(fields["counts"]))] == [True, False]
    # a choice stays a group of checkboxes
    assert 'type="checkbox"' in fields["colours"]
    assert "data-value-list" not in fields["colours"]


@pytest.mark.asyncio
async def test_fields_of_shows_the_values_of_a_state_and_what_was_typed() -> None:
    state = Lists(
        words=("b", "a", "b"),
        clocks=(time(8, 5, 30),),
        moments=(datetime(2026, 1, 31, 7, 5, tzinfo=UTC),),
        tags=frozenset({"z", "y"}),
    )
    async with ctx.scope("zone", Formats(time_zone="Europe/Warsaw")):
        fields = {
            name: render(node)
            for name, node in ui.fields_of(Lists, labels=LABELS, value=state).items()
        }

    def shown(name: str, /) -> Sequence[str]:
        return re.findall(r'value="([^"]*)"', rows_of(fields[name]))

    assert shown("words") == ["b", "a", "b"]
    # a set in the order of its texts, a datetime as the wall clock of the zone of the Formats
    assert shown("tags") == ["y", "z"]
    assert shown("moments") == ["2026-01-31T08:05"]
    # a time with seconds needs the step of a second, in every row
    assert shown("clocks") == ["08:05:30"]
    assert all('step="1"' in item for item in inputs_of(fields["clocks"]))
    sent = {"words": ["x", "", "not a number"], "counts": ["x", "2"]}
    typed = ui.fields_of(Lists, labels=LABELS, value=sent)
    assert re.findall(r'value="([^"]*)"', rows_of(render(typed["counts"]))) == ["x", "2"]
    assert re.findall(r'value="([^"]*)"', rows_of(render(typed["words"]))) == ["x", "not a number"]


@pytest.mark.asyncio
async def test_a_form_of_value_lists_sent_back_binds_to_the_state_it_showed() -> None:
    class Kept(State):
        words: Sequence[str]
        counts: Sequence[int]
        days: Sequence[date]
        moments: Sequence[datetime] = ()
        tags: AbstractSet[str] = frozenset()

    state = Kept(
        words=("b", "a", "b"),
        counts=(3, 1, 3),
        days=(date(2026, 1, 2), date(2025, 12, 31)),
        moments=(datetime(2026, 1, 31, 7, 5, tzinfo=UTC),),
        tags=frozenset({"z", "y"}),
    )
    async with ctx.scope("zone", Formats(time_zone="Europe/Warsaw")):
        assert bind_form(Kept, form_values(state)) == state


def test_a_control_with_autocomplete_reaches_the_inputs_and_one_with_lines_is_refused() -> None:
    class Emails(State):
        emails: Annotated[Sequence[str], Control(autocomplete="email")]

    class Notes(State):
        notes: Annotated[Sequence[str], Control(lines=3)]

    html = render(ui.fields_of(Emails, labels={"emails": "Emails"})["emails"])
    assert all('autocomplete="email"' in item for item in inputs_of(html))
    with pytest.raises(TypeError, match="lines"):
        ui.fields_of(Notes, labels={"notes": "Notes"})


def test_a_value_list_takes_no_autofocus_and_a_list_of_dates_no_placeholder() -> None:
    with pytest.raises(TypeError, match="autofocus"):
        ui.fields_of(Lists, labels=LABELS, autofocus="words")

    with pytest.raises(MarkupError, match="takes no placeholder"):
        ui.fields_of(Lists, labels={**LABELS, "days": FieldText(label="D", placeholder="x")})

    hinted = {**LABELS, "words": FieldText(label="W", placeholder="A word")}
    words = ui.fields_of(Lists, labels=hinted)
    assert all('placeholder="A word"' in item for item in inputs_of(render(words["words"])))


def test_a_refused_model_form_links_its_summary_to_the_list() -> None:
    refused = bind_form(Tagged, {})
    assert isinstance(refused, FormErrors)
    html = render(ui.model_form(Tagged, endpoint="/t", labels={"tags": "Tags"}, errors=refused))
    assert 'href="#pv-tags"' in html
    assert '<fieldset id="pv-tags" aria-describedby="pv-tags-error"' in html
    summary = render(ui.error_summary(FieldMessage(field="tags", message="m")))
    assert 'href="#pv-tags"' in summary


def test_the_remove_button_shows_its_icon_at_the_size_of_an_icon_button() -> None:
    html = render(ui.value_list("Tags", name="tags", values=["a"]))
    small = render(icon("x", size="small"))
    assert small in rows_of(html)
    assert small in template_of(html)
