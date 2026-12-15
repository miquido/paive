import re
from collections.abc import Sequence

import pytest
from haiway import State, ValidationError, ctx

from paive import Texts, bind_form, ui
from paive.components import Option, OptionGroup, Suggestions
from paive.components._base import TEXT_STYLES
from paive.components._fields import _SET_MONO
from paive.markup import MarkupError, render
from tests._browser import sent_by

HOSTILE = '"><script>alert(1)</script>'
SCOPES: Sequence[str | Option] = (
    Option(value="read", description="See the code"),
    "write",
    Option(value="admin", disabled=True),
)


def head_of(html: str, /) -> str:
    # the head box: the one checkbox without a name
    found = re.search(r"<input type=\"checkbox\"(?![^>]*name=)[^>]*>", html)
    assert found is not None
    return found.group(0)


def count_of(html: str, /) -> str:
    found = re.search(r"<span data-checkbox-set-count=\"[^\"]*\"[^>]*>([^<]*)</span>", html)
    assert found is not None
    return found.group(1)


class Scoped(State):
    scopes: Sequence[str] = ("read",)


def test_a_checkbox_set_is_a_fieldset_named_by_its_legend_with_a_head_box_and_a_count() -> None:
    html = render(ui.checkbox_set("Scopes", name="scopes", options=SCOPES, values=["read"]))
    assert html.startswith(
        '<fieldset id="pv-scopes" aria-labelledby="pv-scopes-legend" data-checkbox-set=""'
    )
    # the legend holds the head box, which would be a part of a name taken from it
    assert '<span id="pv-scopes-legend"' in html
    assert ">Scopes</span>" in html
    head = head_of(html)
    assert "hidden" in head
    assert 'aria-label="Select all"' in head
    assert "data-checkbox-set-all" in head
    assert " checked" not in head
    # a disabled option counts in neither number
    assert count_of(html) == "1 of 2"
    assert 'data-checkbox-set-count="{checked} of {total}"' in html
    assert [f'id="pv-scopes-{index}"' in html for index in range(3)] == [True] * 3
    assert 'value="read" checked' in html
    assert 'value="admin" disabled' in html
    assert '<input type="hidden" name="pv-lists" value="scopes">' in html


def test_the_head_box_is_checked_when_every_enabled_option_is_and_disabled_without_one() -> None:
    every = render(ui.checkbox_set("S", name="s", options=SCOPES, values=["read", "write"]))
    assert " checked" in head_of(every)
    assert count_of(every) == "2 of 2"
    # a value given twice is checked once
    twice = render(ui.checkbox_set("S", name="s", options=SCOPES, values=["read", "read"]))
    assert count_of(twice) == "1 of 2"
    assert " checked" not in head_of(twice)
    none = render(ui.checkbox_set("S", name="s", options=SCOPES))
    assert " checked" not in head_of(none)
    assert count_of(none) == "0 of 2"
    off = render(ui.checkbox_set("S", name="s", options=[Option(value="a", disabled=True)]))
    assert "disabled" in head_of(off)
    assert " checked" not in head_of(off)
    assert count_of(off) == "0 of 0"


def test_a_disabled_set_disables_its_fieldset_and_its_head_box_which_the_fieldset_does_not() -> (
    None
):
    html = render(
        ui.checkbox_set("S", name="s", options=SCOPES, values=["read", "write"], disabled=True)
    )
    # the fieldset disables the options and the hidden input, so nothing is sent; a control in its
    # legend it leaves enabled
    assert re.match(r"<fieldset [^>]*\bdisabled\b", html)
    assert "disabled" in head_of(html)
    assert " checked" in head_of(html)
    assert count_of(html) == "2 of 2"


def test_bind_form_reads_a_set_with_none_checked_as_an_empty_list() -> None:
    none = render(ui.checkbox_set("S", name="scopes", options=SCOPES))
    sent = sent_by(none)
    # the head box has no name, so it sends nothing
    assert sent == {"pv-lists": ["scopes"]}
    assert bind_form(Scoped, sent) == Scoped(scopes=())
    some = render(ui.checkbox_set("S", name="scopes", options=SCOPES, values=["write", "read"]))
    assert bind_form(Scoped, sent_by(some)) == Scoped(scopes=("read", "write"))
    # without the set in the form, the default
    assert bind_form(Scoped, {}) == Scoped()


def test_a_set_takes_its_id_hint_error_and_writes_the_labels_mono() -> None:
    html = render(
        ui.checkbox_set(
            "S", name="s", options=SCOPES, id="mine", hint="Pick", error=HOSTILE, mono=True
        )
    )
    assert '<fieldset id="mine" aria-labelledby="mine-legend"' in html
    assert 'aria-describedby="mine-hint mine-error"' in html
    assert html.index('id="mine-hint"') < html.index('id="mine-0"') < html.index('id="mine-error"')
    assert html.count('aria-invalid="true"') == 3
    assert "<script>" not in html
    mono = _SET_MONO.name
    assert html.count(f'class="{mono}"') == 3
    assert mono not in render(ui.checkbox_set("S", name="s", options=SCOPES))
    assert TEXT_STYLES["code-small"]["font-family"] == "var(--pv-mono)"
    assert "var(--pv-mono)" in _SET_MONO.css


def test_a_set_refuses_misuse() -> None:
    with pytest.raises(MarkupError, match="at least one"):
        ui.checkbox_set("S", name="s", options=())

    with pytest.raises(MarkupError, match="not one of the options"):
        ui.checkbox_set("S", name="s", options=SCOPES, values=["z"])

    with pytest.raises(MarkupError, match="enabled options"):
        ui.checkbox_set("S", name="s", options=SCOPES, values=["admin"])

    with pytest.raises(MarkupError, match="collection"):
        ui.checkbox_set("S", name="s", options=["ab"], values="ab")

    with pytest.raises(MarkupError, match="given twice"):
        ui.checkbox_set("S", name="s", options=["a", "a"])

    for blank in ("", " "):
        with pytest.raises(MarkupError):
            ui.checkbox_set("S", name="s", options=SCOPES, all_label=blank)

        with pytest.raises(MarkupError):
            ui.checkbox_set("S", name="s", options=SCOPES, count_text=blank)

    for template in ("{total}", "{checked} {nope}", "{checked:>2}", "{{checked}} {checked}"):
        with pytest.raises(MarkupError):
            ui.checkbox_set("S", name="s", options=SCOPES, count_text=template)


@pytest.mark.asyncio
async def test_the_words_of_a_set_come_from_the_call_then_the_texts() -> None:
    texts = Texts(
        checkbox_set_all_label="Zaznacz wszystkie", checkbox_set_count_text="{checked}/{total}"
    )
    async with ctx.scope("test", texts):
        html = render(ui.checkbox_set("S", name="s", options=SCOPES, values=["read"]))
        assert 'aria-label="Zaznacz wszystkie"' in head_of(html)
        assert count_of(html) == "1/2"
        given = render(
            ui.checkbox_set(
                "S",
                name="s",
                options=SCOPES,
                values=["read"],
                all_label="All scopes",
                count_text="{{{checked}}} chosen",
            )
        )
        assert 'aria-label="All scopes"' in head_of(given)
        # the server formats the template, the script gets it with the literal braces made single
        # around the placeholder it fills - which gives the same text
        assert count_of(given) == "{1} chosen"
        assert 'data-checkbox-set-count="{{checked}} chosen"' in given

    with pytest.raises(ValidationError, match="checkbox_set_count_text"):
        Texts(checkbox_set_count_text="{total}")

    with pytest.raises(ValidationError, match="checkbox_set_all_label"):
        Texts(checkbox_set_all_label=" ")


# -- the description of an option


def test_a_group_shows_the_description_of_an_option_under_its_label_and_describes_it() -> None:
    options = [Option(value="a", label="A", description="The first"), "b"]
    for html in (
        render(ui.checkbox_group("G", name="g", options=options)),
        render(ui.radio_group("G", name="g", options=options)),
        render(ui.checkbox_set("G", name="g", options=options)),
    ):
        assert 'aria-labelledby="pv-g-0-label" aria-describedby="pv-g-0-description"' in html
        assert '<span id="pv-g-0-label"' in html
        assert ">A</span>" in html
        assert '<span id="pv-g-0-description"' in html
        assert ">The first</span>" in html
        # an option without one is named by its row, as before
        second = html[html.index('id="pv-g-1"') :]
        assert "aria-labelledby" not in second[: second.index(">")]

    plain = render(ui.checkbox_group("G", name="g", options=["a"]))
    assert "aria-labelledby" not in plain
    assert "aria-describedby" not in plain


def test_a_control_which_cannot_show_a_description_refuses_an_option_with_one() -> None:
    described = Option(value="a", description="The first")
    refused = (
        lambda: ui.select("S", name="s", options=[described]),
        lambda: ui.select("S", name="s", options=[OptionGroup(label="G", options=[described])]),
        lambda: ui.combobox("C", name="c", options=[described]),
        lambda: ui.combobox("C", name="c", options=["b"], value=described, custom=True),
        lambda: ui.multi_select("M", name="m", options=[described]),
        lambda: ui.multi_select("M", name="m", values=[described], custom=True),
        lambda: ui.multi_select(
            "M", name="m", values=[described], suggestions=Suggestions(endpoint="/s")
        ),
        lambda: ui.suggested(described),
        lambda: ui.segmented("S", name="s", options=[described]),
    )
    for call in refused:
        with pytest.raises(MarkupError, match="description"):
            call()

    assert render(ui.select("S", name="s", options=[Option(value="a")]))


def test_a_description_is_not_blank() -> None:
    for blank in ("", " "):
        with pytest.raises(ValidationError):
            Option(value="a", description=blank)

    assert Option(value="a").description is None
