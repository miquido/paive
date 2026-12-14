import re
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from enum import StrEnum
from typing import Annotated

import pytest
from haiway import Alias, Sensitive, State

from paive import FormErrors, bind_form, form_values, ui
from paive.components import FieldText
from paive.markup import htmx, render
from tests._browser import sent_by


class Colour(StrEnum):
    RED = "red"
    BLUE = "blue"


class Listed(State):
    name: str = "Ann"
    tags: Sequence[str] = ("a", "b")
    colours: Sequence[Colour] = (Colour.RED,)
    teams: Sequence[str] = ("dev",)
    seen: AbstractSet[str] = frozenset({"x"})
    codes: Annotated[Sequence[str], Sensitive] = ()


class NoSecret(State):
    # ``Listed`` without the secret list, which no control can show
    name: str = "Ann"
    tags: Sequence[str] = ("a", "b")
    colours: Sequence[Colour] = (Colour.RED,)
    teams: Sequence[str] = ("dev",)
    seen: AbstractSet[str] = frozenset({"x"})


WORDS: Mapping[str, str | FieldText] = {
    "name": "Name",
    "tags": "Tags",
    "colours": "Colours",
    "teams": FieldText(label="Teams", options=["dev", "ops"]),
    "seen": "Seen",
}


def markers_of(html: str, /) -> Sequence[str]:
    # the values of the hidden inputs which send the keys of the lists
    return re.findall(r'<input type="hidden" name="pv-lists" value="([^"]*)">', html)


def shown_form(value: NoSecret | Mapping[str, str | Sequence[str]] | None, /) -> str:
    return render(htmx.form(*ui.fields_of(NoSecret, labels=WORDS, value=value).values()))


def test_a_list_sent_empty_with_its_key_binds_empty_over_a_non_empty_default() -> None:
    sent = {"pv-lists": ["tags", "colours", "teams", "seen"], "tags": ["", " "]}

    assert bind_form(Listed, sent) == Listed(
        tags=(), colours=(), teams=(), seen=frozenset(), codes=()
    )
    # a set is an empty set
    read = bind_form(Listed, {"pv-lists": "seen"})
    assert isinstance(read, Listed)
    assert read.seen == frozenset()
    assert read.tags == ("a", "b")


def test_a_list_without_its_key_is_not_in_the_form_and_takes_its_default() -> None:
    assert bind_form(Listed, {}) == Listed()
    assert bind_form(Listed, {"tags": ""}) == Listed()
    assert bind_form(Listed, {"pv-lists": ["", " "]}) == Listed()


def test_keys_which_name_no_list_are_ignored() -> None:
    sent = {"pv-lists": ["nope", "name", "tags.x", "Tags"], "name": ""}

    # ``name`` is a single text: a key of a list says nothing of it, so it keeps its default
    assert bind_form(Listed, sent) == Listed()


def test_a_list_without_a_default_sent_empty_with_its_key_is_still_missing() -> None:
    class Needed(State):
        words: Sequence[str]
        colours: Sequence[Colour]

    assert bind_form(Needed, {"pv-lists": ["words", "colours"]}) == FormErrors(
        fields={"words": "Enter a value", "colours": "Choose an option"}
    )


def test_a_verifier_of_a_list_sees_the_empty_list() -> None:
    from haiway import Verifier

    def some(value: Sequence[str]) -> Sequence[str]:
        if not value:
            raise ValueError("none")

        return value

    class Verified(State):
        tags: Annotated[Sequence[str], Verifier(some)] = ("a",)

    assert isinstance(bind_form(Verified, {"pv-lists": "tags"}), FormErrors)
    assert bind_form(Verified, {}) == Verified()


def test_an_optional_list_sent_empty_with_its_key_is_empty_not_none() -> None:
    class Maybe(State):
        tags: Sequence[str] | None = None

    assert bind_form(Maybe, {"pv-lists": "tags"}) == Maybe(tags=())
    assert bind_form(Maybe, {}) == Maybe(tags=None)


def test_a_field_sent_under_the_key_of_the_lists_is_refused_in_every_direction() -> None:
    class Clashing(State):
        tags: Annotated[Sequence[str], Alias("pv-lists")] = ()

    with pytest.raises(TypeError, match="pv-lists") as bound:
        bind_form(Clashing, {})

    with pytest.raises(TypeError, match="pv-lists") as shown:
        form_values(Clashing.__new__(Clashing))

    with pytest.raises(TypeError, match="pv-lists") as built:
        ui.fields_of(Clashing, labels={"tags": "Tags"})

    assert str(bound.value) == str(shown.value) == str(built.value)


def test_form_values_write_the_key_of_every_list_but_a_secret_in_the_order_of_the_fields() -> None:
    assert form_values(Listed())["pv-lists"] == ("tags", "colours", "teams", "seen")

    class Single(State):
        name: str

    assert form_values(Single(name="A")) == {"name": ("A",)}


@pytest.mark.parametrize(
    "state",
    [
        Listed(tags=(), colours=(), teams=(), seen=frozenset()),
        Listed(tags=("z", "y", "z"), colours=(Colour.BLUE,), teams=("ops",), seen=frozenset({"q"})),
        Listed(),
    ],
)
def test_form_values_round_trip_empty_and_filled_lists(state: Listed) -> None:
    assert bind_form(Listed, form_values(state)) == state


def test_each_list_control_writes_the_key_of_its_list_once() -> None:
    assert markers_of(render(ui.value_list("Tags", name="tags", id="mine"))) == ["tags"]
    assert markers_of(render(ui.value_list("Tags", name="tags", values=["a", "b"]))) == ["tags"]
    group = ui.checkbox_group("Teams", name="address.teams", options=["dev"], id="g")
    assert markers_of(render(group)) == ["address.teams"]
    # a radio group holds one value, never a list
    assert markers_of(render(ui.radio_group("Team", name="team", options=["dev"]))) == []


def test_the_key_of_a_value_list_is_outside_its_rows_and_its_template() -> None:
    html = render(ui.value_list("Tags", name="tags", values=["a"]))
    rows = html[html.index("<ul") : html.index("</ul>")]
    template = html[html.index("<template") : html.index("</template>")]

    assert "pv-lists" not in rows
    assert "pv-lists" not in template
    assert len(markers_of(html)) == 1


def test_fields_of_writes_the_keys_form_values_write_with_a_prefix_or_without() -> None:
    state = NoSecret(tags=("b",), colours=(), teams=(), seen=frozenset())
    for prefix in (None, "f"):
        html = render(
            htmx.form(*ui.fields_of(NoSecret, labels=WORDS, value=state, prefix=prefix).values())
        )

        assert markers_of(html) == list(form_values(state)["pv-lists"])


def test_a_form_whose_lists_were_shown_empty_binds_them_empty() -> None:
    # a value list with no rows left, groups of checkboxes with none checked
    emptied = NoSecret(tags=(), colours=(), teams=(), seen=frozenset())
    sent = sent_by(shown_form(emptied))

    assert "tags" not in {key for key, texts in sent.items() if any(text.strip() for text in texts)}
    assert bind_form(NoSecret, sent) == emptied
    # the defaults shown are sent as they are
    assert bind_form(NoSecret, sent_by(shown_form(None))) == NoSecret()


def test_a_refused_form_shows_a_list_sent_empty_as_empty_not_as_its_defaults() -> None:
    class Required(State):
        name: str
        tags: Sequence[str] = ("a", "b")

    sent = {"name": "", "tags": [""], "pv-lists": "tags"}
    refused = bind_form(Required, sent)
    assert refused == FormErrors(fields={"name": "Enter a value"})

    html = render(ui.fields_of(Required, labels={"name": "N", "tags": "T"}, value=sent)["tags"])
    rows = html[: html.index("<template")]
    assert re.findall(r'value="([^"]*)"', rows) == []
    assert markers_of(html) == ["tags"]
    # without a value the defaults are shown
    shown = render(ui.fields_of(Required, labels={"name": "N", "tags": "T"})["tags"])
    assert re.findall(r'value="([^"]*)"', shown[: shown.index("<template")]) == ["a", "b"]


# -- lists of nested States


class Phones(State):
    phones: Sequence[str] = ("112",)
    label: str | None = None


class Card(State):
    main: Phones
    home: Phones = Phones(phones=("1", "2"))
    work: Phones | None = None


ALL_PHONES: Sequence[str] = ("main.phones", "home.phones", "work.phones")


def test_a_list_of_a_nested_state_is_named_by_its_dotted_key() -> None:
    sent = {"pv-lists": ALL_PHONES}

    # the list of a nested State without a default, and the one below a default instance, cleared;
    # an optional nested State whose only key sent is that of its list is still blank
    assert bind_form(Card, sent) == Card(main=Phones(phones=()), home=Phones(phones=()), work=None)
    # without the keys of the lists, the defaults
    assert bind_form(Card, {}) == Card(main=Phones(), home=Phones(phones=("1", "2")))


def test_an_optional_nested_state_filled_in_part_has_its_list_cleared() -> None:
    sent = {"pv-lists": ALL_PHONES, "work.label": "Desk", "work.phones": ["", " "]}

    read = bind_form(Card, sent)
    assert isinstance(read, Card)
    assert read.work == Phones(phones=(), label="Desk")


@pytest.mark.parametrize(
    "state",
    [
        Card(main=Phones(phones=()), home=Phones(phones=()), work=Phones(phones=(), label="w")),
        Card(main=Phones(phones=("9",)), home=Phones(phones=("8", "7")), work=None),
        Card(main=Phones(phones=()), work=Phones(phones=("5",))),
    ],
)
def test_form_values_round_trip_nested_lists(state: Card) -> None:
    values = form_values(state)

    # the key of a list inside a nested field which holds ``None`` is written too, as its control is
    # in the form all the same
    assert values["pv-lists"] == ALL_PHONES
    assert bind_form(Card, values) == state


class SecretCodes(State):
    codes: Annotated[Sequence[str], Sensitive] = ("k",)


def test_a_secret_list_named_under_the_key_keeps_its_default() -> None:
    # no form shows a secret, so none sends its key: naming it there clears nothing
    assert bind_form(SecretCodes, {"pv-lists": "codes"}) == SecretCodes()
