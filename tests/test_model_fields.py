import re
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from datetime import UTC, date, datetime, time
from enum import Enum, IntEnum, StrEnum
from typing import Annotated, Literal
from uuid import UUID

import pytest
from haiway import Alias, Sensitive, State, ValidationError, ctx

from paive import FieldMessage, FormErrors, Length, Texts, bind_form, ui, view
from paive.components import FieldText, Option, OptionGroup
from paive.markup import MarkupError, Node, render
from tests._browser import sent_by

HOSTILE = '"><script>alert(1)</script>'


class Colour(StrEnum):
    RED = "red"
    BLUE = "blue"


class Rank(IntEnum):
    LOW = 1
    HIGH = 2


class Planet(Enum):
    EARTH = 3
    MARS = 4


class Kinds(State):
    title: str
    count: int = 1
    ratio: float = 0.5
    active: bool = False
    day: date | None = None
    clock: time = time(8, 5)
    moment: datetime = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    ident: UUID | None = None
    colour: Colour = Colour.RED
    rank: Rank = Rank.LOW
    planet: Planet | None = None
    level: Literal["low", "high"] = "low"
    colours: Sequence[Colour] = ()
    ranks: AbstractSet[Literal[1, 2]] = frozenset()


def labels(kind: type[State], /, **given: str | FieldText) -> Mapping[str, str | FieldText]:
    return {
        **{attribute.name: attribute.name.capitalize() for attribute in kind.__FIELDS__},
        **given,
    }


def html_of(kind: type[State], /, **arguments: object) -> Mapping[str, str]:
    fields = ui.fields_of(kind, labels=labels(kind), **arguments)  # pyright: ignore[reportArgumentType]
    return {name: render(node) for name, node in fields.items()}


def test_one_control_for_each_field_in_the_order_of_the_state() -> None:
    fields = ui.fields_of(Kinds, labels=labels(Kinds))

    assert list(fields) == [attribute.name for attribute in Kinds.__FIELDS__]


def test_the_controls_follow_the_types_of_the_fields() -> None:
    html = html_of(Kinds)

    assert 'type="text" required' in html["title"]
    assert 'type="number"' in html["count"]
    assert 'step="1"' in html["count"]
    assert 'step="any"' in html["ratio"]
    assert 'type="checkbox"' in html["active"]
    assert "required" not in html["active"]
    assert 'type="date"' in html["day"]
    assert "required" not in html["day"]
    assert 'type="time"' in html["clock"]
    assert 'name="moment-date" type="date"' in html["moment"]
    assert 'name="moment-time" type="time"' in html["moment"]
    assert 'type="text"' in html["ident"]
    assert "<select" in html["colour"]
    assert "<select" in html["rank"]
    assert "<select" in html["planet"]
    assert "<select" in html["level"]
    assert html["colours"].startswith("<fieldset")
    assert html["ranks"].startswith("<fieldset")


def test_what_has_a_default_is_not_required() -> None:
    html = html_of(Kinds)

    assert "required" in html["title"]
    assert all("required" not in text for name, text in html.items() if name != "title")


def test_the_defaults_fill_the_controls() -> None:
    html = html_of(Kinds)

    assert 'value="1"' in html["count"]
    assert 'value="0.5"' in html["ratio"]
    assert 'value="08:05"' in html["clock"]
    assert 'value="2026-01-31"' in html["moment"]
    assert 'value="08:05"' in html["moment"]
    assert '<option value="red" selected>' in html["colour"]
    assert '<option value="1" selected>' in html["rank"]
    assert '<option value="low" selected>' in html["level"]
    assert "value=" not in html["title"]


def test_an_instance_fills_the_controls_from_form_values() -> None:
    value = Kinds(
        title=HOSTILE,
        active=True,
        day=date(2026, 3, 4),
        clock=time(9, 30, 15),
        planet=Planet.MARS,
        colours=(Colour.BLUE,),
        ranks=frozenset({2}),
    )

    html = html_of(Kinds, value=value)

    assert HOSTILE not in html["title"]
    assert "&lt;script&gt;" in html["title"]
    assert "checked" in html["active"]
    assert 'value="2026-03-04"' in html["day"]
    assert 'value="09:30:15"' in html["clock"]
    assert 'step="1"' in html["clock"]
    assert '<option value="4" selected>' in html["planet"]
    assert 'value="blue" checked' in html["colours"]
    assert 'value="2" checked' in html["ranks"]
    assert 'value="1" checked' not in html["ranks"]


def test_a_submission_is_shown_as_it_was_typed() -> None:
    sent = {
        "title": "  typed ",
        "count": "not a number",
        "active": "true",
        "colour": "blue",
        "level": "high",
        "colours": ["red", "blue"],
        "ranks": "1",
    }

    html = html_of(Kinds, value=sent)

    assert 'value="  typed "' in html["title"]
    assert 'value="not a number"' in html["count"]
    assert "checked" in html["active"]
    assert '<option value="blue" selected>' in html["colour"]
    assert '<option value="high" selected>' in html["level"]
    assert html["colours"].count("checked") == 2
    assert 'value="1" checked' in html["ranks"]


def test_a_submission_shows_the_last_value_of_a_scalar_sent_twice() -> None:
    html = html_of(Kinds, value={"title": ["first", "last", " "]})

    assert 'value="last"' in html["title"]


def test_what_a_submission_holds_which_is_no_choice_is_dropped() -> None:
    html = html_of(
        Kinds,
        value={"colour": "green", "level": "x", "colours": ["red", "green"], "ranks": ["9"]},
    )

    assert "selected" not in html["colour"].replace('value="" selected', "")
    assert "selected" not in html["level"].replace('value="" selected', "")
    assert html["colours"].count("checked") == 1
    assert "checked" not in html["ranks"]


def test_a_value_of_another_state_is_refused() -> None:
    class Other(State):
        title: str

    with pytest.raises(TypeError, match="Other"):
        ui.fields_of(Kinds, labels=labels(Kinds), value=Other(title="x"))  # pyright: ignore[reportArgumentType]


def test_a_blank_checkbox_group_is_a_group_of_options() -> None:
    html = html_of(Kinds)["colours"]

    assert html.count('type="checkbox"') == 2
    assert 'value="red"' in html
    assert 'value="blue"' in html


def test_an_option_of_a_choice_is_the_text_of_its_value() -> None:
    html = html_of(Kinds)

    assert '<option value="3">3</option>' in html["planet"]
    assert '<option value="4">4</option>' in html["planet"]
    assert '<option value="blue">blue</option>' in html["colour"]


def test_a_union_of_choices_is_one_control_with_the_choices_of_each() -> None:
    class Filters(State):
        colour: Colour | Literal["all"] = "all"
        planets: Sequence[Literal["none"] | Planet] = (Planet.MARS,)

    html = html_of(Filters)

    assert re.findall(r'<option value="(\w+)"', html["colour"]) == ["red", "blue", "all"]
    assert '<option value="all" selected>' in html["colour"]
    assert re.findall(r'type="checkbox"[^>]*? value="(\w+)"( checked)?', html["planets"]) == [
        ("none", ""),
        ("3", ""),
        ("4", " checked"),
    ]


def test_an_optional_choice_has_its_empty_option_and_a_required_one_is_chosen() -> None:
    class Pick(State):
        planet: Planet
        mood: Planet | None = None

    html = html_of(Pick)

    assert '<option value="" selected></option>' in html["planet"]
    assert "required" in html["planet"]
    assert "required" not in html["mood"]


def test_the_words_are_given_by_name_or_by_key() -> None:
    class Person(State):
        full_name: Annotated[str, Alias("fullName")]
        age: int = 1

    by_name = ui.fields_of(Person, labels={"full_name": "Name", "age": "Age"})
    by_key = ui.fields_of(Person, labels={"fullName": "Name", "age": "Age"})

    assert list(by_name) == ["full_name", "age"]
    assert render(by_name["full_name"]) == render(by_key["full_name"])
    assert 'name="fullName"' in render(by_name["full_name"])
    assert 'id="pv-fullName"' in render(by_name["full_name"])


def test_a_field_text_words_the_control() -> None:
    fields = ui.fields_of(
        Kinds,
        labels=labels(
            Kinds,
            title=FieldText(label="Title", hint="Short", placeholder="A title"),
            level=FieldText(
                label="Level",
                placeholder="Pick",
                options=[Option(value="low", label="Low"), Option(value="high", label="High")],
            ),
        ),
    )
    title, level = render(fields["title"]), render(fields["level"])

    assert ">Title<" in title
    assert 'placeholder="A title"' in title
    assert ">Short<" in title
    assert 'aria-describedby="pv-title-hint"' in title
    assert '<option value="high">High</option>' in level
    assert ">Pick</option>" in level


def test_options_of_a_str_make_a_select_and_of_a_sequence_a_group() -> None:
    class Tagged(State):
        team: str
        owner: UUID | None = None
        tags: Sequence[str] = ()

    uuid = "12345678-1234-5678-1234-567812345678"
    html = {
        name: render(node)
        for name, node in ui.fields_of(
            Tagged,
            labels={
                "team": FieldText(
                    label="Team", options=["dev", OptionGroup(label="G", options=["ops"])]
                ),
                "owner": FieldText(label="Owner", options=[Option(value=uuid, label="Ann")]),
                "tags": FieldText(label="Tags", options=["a", "b"]),
            },
            value={"team": "ops", "owner": uuid, "tags": ["b"]},
        ).items()
    }

    assert '<optgroup label="G">' in html["team"]
    assert '<option value="ops" selected>' in html["team"]
    assert f'<option value="{uuid}" selected>Ann</option>' in html["owner"]
    assert 'value="b" checked' in html["tags"]


def test_options_which_are_not_the_choices_of_a_literal_or_an_enumeration_are_refused() -> None:
    for words in (["low"], ["low", "high", "extra"], ["low", "other"]):
        with pytest.raises(TypeError, match="level"):
            ui.fields_of(Kinds, labels=labels(Kinds, level=FieldText(label="Level", options=words)))


def test_options_which_word_the_choices_are_kept() -> None:
    fields = ui.fields_of(
        Kinds,
        labels=labels(
            Kinds,
            colour=FieldText(label="Colour", options=[Option(value="blue", label="Blue"), "red"]),
        ),
    )

    html = render(fields["colour"])

    assert html.index("Blue") < html.index(">red<")


def test_a_password_never_holds_a_value() -> None:
    class Login(State):
        user: str
        password: Annotated[str, Sensitive]
        token: Annotated[str | None, Sensitive] = None

    for shown in (Login(user="a", password="s3cret", token="t0ken"), {"password": "s3cret"}, None):
        html = html_of(Login, value=shown)

        assert 'type="password"' in html["password"]
        assert "required" in html["password"]
        assert "required" not in html["token"]
        assert "s3cret" not in "".join(html.values())
        assert "t0ken" not in "".join(html.values())


def test_a_password_of_a_state_has_the_button_which_reveals_it() -> None:
    class Login(State):
        password: Annotated[str, Sensitive, Length(min=8)]

    words = {"password": FieldText(label="Password", placeholder="Secret words")}
    html = render(ui.fields_of(Login, labels=words, autofocus="password")["password"])

    assert 'placeholder="Secret words"' in html
    assert "autofocus" in html
    assert 'minlength="8"' in html
    assert 'spellcheck="false"' in html
    assert 'aria-label="Show Password"' in html
    assert 'data-password-reveal="Hide Password"' in html


def test_a_password_of_a_state_cannot_be_the_root_of_a_view() -> None:
    class Login(State):
        password: Annotated[str, Sensitive]

    @view(name="password-view")
    def password_view() -> Node:
        return ui.fields_of(Login, labels={"password": "Password"})["password"]

    with pytest.raises(MarkupError, match=r"ui\.password_field cannot be the root"):
        password_view()


def test_a_sensitive_field_which_is_no_single_text_is_refused() -> None:
    class Secrets(State):
        numbers: Annotated[Sequence[str], Sensitive] = ()

    class Pin(State):
        pin: Annotated[int, Sensitive] = 1

    class Chosen(State):
        mood: Annotated[Colour, Sensitive] = Colour.RED

    for kind in (Secrets, Pin, Chosen):
        with pytest.raises(TypeError, match="Sensitive"):
            ui.fields_of(kind, labels=labels(kind))


def test_what_no_control_fits_is_refused() -> None:
    class Flags(State):
        flags: Sequence[bool] = ()

    class Nested(State):
        inner: Sequence[Kinds]

    class Mapped(State):
        data: Mapping[str, str]

    class Either(State):
        either: str | int

    for kind in (Flags, Nested, Mapped, Either):
        with pytest.raises(TypeError):
            ui.fields_of(kind, labels=labels(kind))


def test_options_given_to_a_field_which_takes_none_are_refused() -> None:
    class Flag(State):
        flag: bool = False
        ratio: float = 1.0
        day: date | None = None
        many: Sequence[int] = ()

    for name in ("flag", "ratio", "day"):
        with pytest.raises(MarkupError, match=name):
            ui.fields_of(Flag, labels=labels(Flag, **{name: FieldText(label="L", options=["a"])}))

    # a sequence of numbers is a list of values, which takes no options
    with pytest.raises(TypeError, match="many"):
        ui.fields_of(Flag, labels=labels(Flag, many=FieldText(label="L", options=["1"])))


def test_a_placeholder_given_to_a_field_which_shows_none_is_refused() -> None:
    class Many(State):
        flag: bool = False
        day: date | None = None
        colours: Sequence[Colour] = ()

    for name in ("flag", "day", "colours"):
        with pytest.raises(MarkupError, match=name):
            ui.fields_of(Many, labels=labels(Many, **{name: FieldText(label="L", placeholder="x")}))


def test_a_group_takes_no_option_groups() -> None:
    class Tagged(State):
        tags: Sequence[str] = ()

    with pytest.raises(MarkupError, match="tags"):
        ui.fields_of(
            Tagged,
            labels={
                "tags": FieldText(label="Tags", options=[OptionGroup(label="G", options=["a"])])
            },
        )


def test_the_words_have_to_name_every_field_and_no_other() -> None:
    with pytest.raises(TypeError, match="lack the fields: ratio"):
        ui.fields_of(
            Kinds, labels={key: value for key, value in labels(Kinds).items() if key != "ratio"}
        )

    with pytest.raises(TypeError, match="name no field: nope"):
        ui.fields_of(Kinds, labels=labels(Kinds, nope="x"))


def test_the_label_of_a_field_is_an_accessible_name() -> None:
    with pytest.raises(ValidationError):
        FieldText(label=" ")

    with pytest.raises(ValidationError):
        FieldText(label="L", hint="")


def test_the_errors_are_shown_under_their_controls() -> None:
    class Person(State):
        full_name: Annotated[str, Alias("fullName")]
        age: int = 1

    fields = ui.fields_of(
        Person,
        labels={"full_name": "Name", "age": "Age"},
        errors={"fullName": "Enter a name", "age": "A whole number"},
    )
    name, age = render(fields["full_name"]), render(fields["age"])

    assert ">Enter a name<" in name
    assert 'aria-invalid="true"' in name
    assert 'id="pv-fullName-error"' in name
    assert ">A whole number<" in age


def test_an_error_which_names_no_field_is_refused() -> None:
    with pytest.raises(TypeError, match="nope"):
        ui.fields_of(Kinds, labels=labels(Kinds), errors={"nope": "x"})


def test_a_control_of_an_unusual_key_has_an_id_which_can_be_selected() -> None:
    class Dotted(State):
        value: Annotated[str, Alias("user.email")]

    html = render(ui.fields_of(Dotted, labels={"value": "Email"})["value"])

    assert 'id="pv-user-email"' in html
    assert 'name="user.email"' in html


# -- the model form


class Signup(State):
    name: str
    email: str
    age: int = 18
    news: bool = False


SIGNUP = {"name": "Name", "email": "Email", "age": "Age", "news": "News"}


def test_a_model_form_writes_the_fields_and_a_submit_button() -> None:
    html = render(ui.model_form(Signup, endpoint="/signup", labels=SIGNUP, submit_label="Join"))

    assert html.startswith("<form")
    assert 'hx-post="/signup"' in html
    assert "novalidate" in html
    for key in ("name", "email", "age", "news"):
        assert f'name="{key}"' in html

    assert 'type="submit"' in html
    assert ">Join<" in html
    assert "pv-error-summary" not in html


def test_a_model_form_says_save_unless_texts_say_otherwise() -> None:
    form = ui.model_form(Signup, endpoint="/s", labels=SIGNUP)

    assert ">Save<" in render(form)
    assert Texts().model_form_submit_label == "Save"


@pytest.mark.asyncio
async def test_a_model_form_takes_the_submit_text_of_the_context() -> None:
    async with ctx.scope("test", Texts(model_form_submit_label="Zapisz")):
        html = render(ui.model_form(Signup, endpoint="/s", labels=SIGNUP))

    assert ">Zapisz<" in html


def test_a_model_form_has_a_label_a_method_and_more_actions() -> None:
    html = render(
        ui.model_form(
            Signup,
            endpoint="/signup",
            labels=SIGNUP,
            method="put",
            label="Sign up",
            actions=ui.button("Cancel"),
        )
    )

    assert 'aria-label="Sign up"' in html
    assert 'hx-put="/signup"' in html
    assert html.index("Cancel") > html.index("Save")


def test_a_refused_model_form_shows_the_errors_the_summary_and_what_was_typed() -> None:
    sent = {"name": "Ann", "email": "", "age": "x"}
    refused = bind_form(Signup, sent)
    assert isinstance(refused, FormErrors)

    html = render(ui.model_form(Signup, endpoint="/s", labels=SIGNUP, value=sent, errors=refused))

    assert 'id="pv-error-summary"' in html
    for key, text in refused.fields.items():
        assert f'href="#pv-{key}"' in html
        assert f">{text}<" in html

    assert html.index("pv-error-summary") < html.index('name="name"')
    assert 'value="Ann"' in html
    assert 'value="x"' in html


def test_the_failure_of_the_form_as_a_whole_is_a_message_above() -> None:
    html = render(
        ui.model_form(
            Signup,
            endpoint="/s",
            labels=SIGNUP,
            errors=FormErrors(fields={}, form="Not now"),
        )
    )

    assert '<p role="alert"' in html
    assert html.index("Not now") < html.index('name="name"')
    assert "pv-error-summary" not in html


def test_the_ids_of_a_model_form_with_an_id_are_its_own() -> None:
    refused = FormErrors(fields={"email": "Enter an email"})

    one = render(ui.model_form(Signup, endpoint="/s", labels=SIGNUP, errors=refused, id="one"))
    two = render(ui.model_form(Signup, endpoint="/s", labels=SIGNUP, errors=refused, id="two"))

    assert '<form id="one"' in one
    assert 'id="one-email"' in one
    assert 'for="one-email"' in one
    assert 'href="#one-email"' in one
    assert 'id="one-error-summary"' in one
    assert 'aria-labelledby="one-error-summary-title"' in one
    assert 'id="pv-' not in one
    assert 'id="pv-' not in two
    assert 'id="two-email"' in two


def test_the_ids_of_a_model_form_without_an_id_are_the_ones_of_the_fields() -> None:
    html = render(
        ui.model_form(
            Signup,
            endpoint="/s",
            labels=SIGNUP,
            errors=FormErrors(fields={"email": "Enter an email"}),
        )
    )

    assert 'id="pv-email"' in html
    assert 'href="#pv-email"' in html
    assert 'id="pv-error-summary"' in html


def test_a_model_form_is_the_root_of_a_view_which_gives_it_its_id() -> None:
    @view(name="signup-form")
    def signup() -> Node:
        return ui.model_form(Signup, endpoint="/s", labels=SIGNUP)

    html = render(signup())

    assert '<form id="signup-form"' in html
    assert 'id="signup-form-email"' in html


def test_an_unusable_id_of_a_model_form_is_refused() -> None:
    with pytest.raises(MarkupError):
        ui.model_form(Signup, endpoint="/s", labels=SIGNUP, id="a b")


def test_a_model_form_of_a_state_which_cannot_be_bound_is_refused() -> None:
    class Nested(State):
        inner: Sequence[Signup]

    with pytest.raises(TypeError):
        ui.model_form(Nested, endpoint="/s", labels={"inner": "I"})


def test_the_error_summary_takes_an_id_of_its_own() -> None:
    plain = render(ui.error_summary(FieldMessage(field="a", message="m")))
    named = render(ui.error_summary(FieldMessage(field="a", message="m"), id="own"))

    assert 'id="pv-error-summary"' in plain
    assert 'aria-labelledby="pv-error-summary-title"' in plain
    assert 'id="own"' in named
    assert 'id="own-title"' in named
    assert 'aria-labelledby="own-title"' in named
    with pytest.raises(MarkupError):
        ui.error_summary(FieldMessage(field="a", message="m"), id="a b")


def test_a_sequence_of_anything_but_texts_and_choices_takes_no_options() -> None:
    class Numbers(State):
        numbers: Sequence[int] = ()

    with pytest.raises(TypeError, match="takes no options"):
        ui.fields_of(Numbers, labels={"numbers": FieldText(label="N", options=["1"])})


def test_a_password_takes_no_options() -> None:
    class Login(State):
        password: Annotated[str, Sensitive]

    with pytest.raises(MarkupError, match="password"):
        ui.fields_of(Login, labels={"password": FieldText(label="P", options=["a"])})


def test_a_value_outside_the_options_of_a_select_is_a_markup_error() -> None:
    class Team(State):
        team: str = "gone"

    with pytest.raises(MarkupError):
        ui.fields_of(Team, labels={"team": FieldText(label="T", options=["dev"])})


def test_controls_which_would_write_the_same_id_are_refused_at_build_time() -> None:
    class Hinted(State):
        name: str = ""
        name_hint: Annotated[str, Alias("name-hint")] = ""

    class Grouped(State):
        tags: Sequence[str] = ()
        tags_0: Annotated[str, Alias("tags-0")] = ""

    # nothing is wrong yet - no hint, no error - and it is refused all the same
    with pytest.raises(MarkupError, match="pv-name-hint"):
        ui.fields_of(Hinted, labels={"name": "N", "name_hint": "H"})

    with pytest.raises(MarkupError, match="pv-tags-0"):
        ui.fields_of(Grouped, labels={"tags": FieldText(label="T", options=["a"]), "tags_0": "Z"})

    with pytest.raises(MarkupError, match="one-name-hint"):
        ui.model_form(Hinted, endpoint="/s", labels={"name": "N", "name_hint": "H"}, id="one")


def test_a_field_which_would_take_the_id_of_the_summary_is_refused() -> None:
    class Summed(State):
        error_summary: Annotated[str, Alias("error-summary")] = ""
        other: str = ""

    words = {"error_summary": "E", "other": "O"}

    with pytest.raises(MarkupError, match="pv-error-summary"):
        ui.model_form(Summed, endpoint="/s", labels=words)

    with pytest.raises(MarkupError, match="one-error-summary"):
        ui.model_form(Summed, endpoint="/s", labels=words, id="one")

    # the controls alone write no summary
    assert "error_summary" in ui.fields_of(Summed, labels=words)


def test_the_error_summary_is_the_root_of_a_view_which_gives_it_its_id() -> None:
    @view(name="summary-view")
    def summary() -> Node:
        return ui.error_summary(FieldMessage(field="a", message="m"))

    html = render(summary())

    assert 'id="summary-view"' in html
    assert 'aria-labelledby="summary-view-title"' in html


@pytest.mark.parametrize(
    ("day", "clock"),
    [("2026-01-31", "08:05"), ("2026-01-31", ""), ("", "08:05:09"), ("", "")],
)
def test_a_refused_form_shows_each_half_of_a_moment_as_it_was_sent(day: str, clock: str) -> None:
    class Run(State):
        at: datetime

    sent = {"at-date": [day], "at-time": [clock]}
    fields = ui.fields_of(Run, labels={"at": "At"}, value=sent)
    assert sent_by(render(fields["at"])) == sent


def test_the_ids_of_the_halves_of_a_moment_are_its_own() -> None:
    class Run(State):
        at: datetime
        day: Annotated[str, Alias("at_date")] = ""

    ui.fields_of(Run, labels={"at": "At", "day": "Day"})

    class Twice(State):
        at: datetime
        day: Annotated[str, Alias("at.time")] = ""

    with pytest.raises(MarkupError, match="writes the id pv-at-time twice"):
        ui.fields_of(Twice, labels={"at": "At", "day": "Day"})
