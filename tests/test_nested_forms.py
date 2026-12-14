from collections.abc import Mapping, Sequence
from typing import Annotated

import pytest
from haiway import Alias, Sensitive, State, Verifier

from paive import Bounds, Control, FieldError, FormErrors, Length, bind_form, form_values, ui
from paive.markup import MarkupError, render


class Address(State):
    street: str
    city: str
    note: str | None = None


class Person(State):
    name: str
    address: Address
    billing: Address | None = None


def test_a_nested_state_is_bound_from_dotted_keys() -> None:
    sent = {"name": "Ann", "address.street": "Main 1", "address.city": "Oslo", "street": "x"}

    assert bind_form(Person, sent) == Person(
        name="Ann", address=Address(street="Main 1", city="Oslo")
    )


class Geo(State):
    lat: float
    lon: float


class Place(State):
    label: str
    geo: Geo | None = None


class Trip(State):
    title: str
    start: Place


def test_a_state_nested_two_levels_is_bound() -> None:
    sent = {"title": "T", "start.label": "Home", "start.geo.lat": "1.5", "start.geo.lon": "2"}

    assert bind_form(Trip, sent) == Trip(
        title="T", start=Place(label="Home", geo=Geo(lat=1.5, lon=2.0))
    )
    assert bind_form(Trip, {"title": "T", "start.label": "Home"}) == Trip(
        title="T", start=Place(label="Home")
    )
    assert bind_form(Trip, {"title": "T", "start.label": "H", "start.geo.lat": "1"}) == FormErrors(
        fields={"start.geo.lon": "Enter a value"}
    )


HOME = Address(street="Home 1", city="Bergen")


class Defaulted(State):
    name: str
    home: Address = HOME
    billing: Address | None = None


def test_a_nested_state_with_a_default_left_blank_is_its_default() -> None:
    blank = {"name": "Ann", "home.street": " ", "home.city": "", "billing.note": ["", " "]}

    assert bind_form(Defaulted, blank) == Defaulted(name="Ann", home=HOME, billing=None)
    assert bind_form(Person, {"name": "A", "address.street": "s", "address.city": "c"}) == Person(
        name="A", address=Address(street="s", city="c"), billing=None
    )


def test_a_nested_state_with_a_default_filled_in_part_lacks_its_required_fields() -> None:
    assert bind_form(Defaulted, {"name": "Ann", "billing.note": "n"}) == FormErrors(
        fields={"billing.street": "Enter a value", "billing.city": "Enter a value"}
    )
    # a nested default is not a source of the fields left out: they are read from the form alone
    assert bind_form(Defaulted, {"name": "Ann", "home.street": "New 2"}) == FormErrors(
        fields={"home.city": "Enter a value"}
    )


class Unsure(State):
    address: Address | None


def test_a_nested_state_without_a_default_left_blank_lacks_its_required_fields() -> None:
    assert bind_form(Person, {"address.note": " "}) == FormErrors(
        fields={
            "name": "Enter a value",
            "address.street": "Enter a value",
            "address.city": "Enter a value",
        }
    )
    assert bind_form(Unsure, {}) == FormErrors(
        fields={"address.street": "Enter a value", "address.city": "Enter a value"}
    )


def _refuse_bad(value: str) -> str:
    if value == "bad":
        raise FieldError("Not that street")

    return value


class Strict(State):
    street: Annotated[str, Verifier(_refuse_bad)]
    code: Annotated[str, Length(max=3)]
    floor: Annotated[int, Bounds(min=0, max=9)]
    flat: int


class Building(State):
    age: int
    site: Strict
    other: Strict | None = None


def test_the_errors_of_nested_fields_are_collected_with_the_others_in_order() -> None:
    sent = {
        "age": "old",
        "site.street": "bad",
        "site.code": "ABCD",
        "site.floor": "12",
        "site.flat": "x",
        "other.street": "ok",
    }

    refused = bind_form(Building, sent)

    assert isinstance(refused, FormErrors)
    assert list(refused.fields.items()) == [
        ("age", "Enter a whole number"),
        ("site.street", "Not that street"),
        ("site.code", "Characters: at most 3"),
        ("site.floor", "Enter a value of at most 9"),
        ("site.flat", "Enter a whole number"),
        ("other.code", "Enter a value"),
        ("other.floor", "Enter a value"),
        ("other.flat", "Enter a value"),
    ]


class Span(State):
    low: int
    high: int

    def __init__(self, *, low: int, high: int) -> None:
        if low > high:
            raise FieldError("Above the high end", field="low")

        if low == high:
            raise FieldError("An empty span")

        if low < 0:
            raise FieldError("Nowhere", field="nope")

        super().__init__(low=low, high=high)


class Aliased(State):
    low: Annotated[int, Alias("from")]
    high: int

    def __init__(self, *, low: int, high: int) -> None:
        if low > high:
            raise FieldError("Above", field="from")

        super().__init__(low=low, high=high)


class Ranges(State):
    name: str
    span: Span
    aliased: Annotated[Aliased | None, Alias("al")] = None


def test_a_field_error_of_a_nested_init_belongs_to_its_dotted_field() -> None:
    assert bind_form(Ranges, {"name": "n", "span.low": "3", "span.high": "1"}) == FormErrors(
        fields={"span.low": "Above the high end"}
    )
    # by the key of the field in the nested ``State``, an alias
    assert bind_form(
        Ranges, {"name": "n", "span.low": "1", "span.high": "2", "al.from": "5", "al.high": "1"}
    ) == FormErrors(fields={"al.from": "Above"})


def test_a_field_error_of_a_nested_init_naming_no_field_is_one_of_the_form() -> None:
    assert bind_form(Ranges, {"name": "n", "span.low": "1", "span.high": "1"}) == FormErrors(
        fields={}, form="An empty span"
    )
    assert bind_form(Ranges, {"name": "n", "span.low": "-2", "span.high": "1"}) == FormErrors(
        fields={}, form="Nowhere"
    )


def test_the_failure_of_a_nested_init_is_collected_with_the_failed_fields() -> None:
    assert bind_form(Ranges, {"span.low": "1", "span.high": "1"}) == FormErrors(
        fields={"name": "Enter a value"}, form="An empty span"
    )
    assert bind_form(Ranges, {"span.low": "3", "span.high": "1"}) == FormErrors(
        fields={"name": "Enter a value", "span.low": "Above the high end"}
    )


class Moving(State):
    home: Address
    away: Address

    def __init__(self, *, home: Address, away: Address) -> None:
        if home == away:
            raise FieldError("Move somewhere else", field="away.street")

        if home.city == away.city:
            raise FieldError("Another city", field="away")

        super().__init__(home=home, away=away)


def test_a_field_error_of_the_outer_init_belongs_to_a_dotted_field_or_to_the_form() -> None:
    same = {"home.street": "s", "home.city": "c", "away.street": "s", "away.city": "c"}
    near = {**same, "away.street": "t"}

    assert bind_form(Moving, same) == FormErrors(fields={"away.street": "Move somewhere else"})
    # a nested field itself is no field of the form
    assert bind_form(Moving, near) == FormErrors(fields={}, form="Another city")


def _refuse_nowhere(value: Address) -> Address:
    if value.city == "nowhere":
        raise FieldError("No such place")

    return value


class Checked(State):
    address: Annotated[Address, Verifier(_refuse_nowhere)]


def test_a_failure_of_a_verifier_of_a_nested_field_is_one_of_the_form() -> None:
    sent = {"address.street": "s", "address.city": "nowhere"}

    assert bind_form(Checked, sent) == FormErrors(fields={}, form="No such place")


class Box(State):
    zip_code: Annotated[str, Alias("zip")]
    city: str = "Oslo"


class Mail(State):
    box: Annotated[Box, Alias("pobox")]


def test_the_keys_of_nested_fields_are_their_aliases() -> None:
    assert bind_form(Mail, {"pobox.zip": "0150"}) == Mail(box=Box(zip_code="0150"))
    assert bind_form(Mail, {"box.zip_code": "0150"}) == FormErrors(
        fields={"pobox.zip": "Enter a value"}
    )
    assert form_values(Mail(box=Box(zip_code="1"))) == {
        "pobox.zip": ("1",),
        "pobox.city": ("Oslo",),
    }


def test_messages_name_a_nested_field_by_its_dotted_name_or_key() -> None:
    by_name = bind_form(Mail, {}, messages={"box.zip_code": "Zip?"})
    by_key = bind_form(Mail, {}, messages={"pobox.zip": "Zip!"})

    assert by_name == FormErrors(fields={"pobox.zip": "Zip?"})
    assert by_key == FormErrors(fields={"pobox.zip": "Zip!"})
    with pytest.raises(TypeError, match="box"):
        bind_form(Mail, {}, messages={"box": "No"})

    with pytest.raises(TypeError, match="twice"):
        bind_form(Mail, {}, messages={"box.zip_code": "a", "pobox.zip": "b"})


def test_strip_reaches_nested_texts() -> None:
    sent = {"name": "Ann", "address.street": "  Main 1 ", "address.city": " Oslo"}

    assert bind_form(Person, sent, strip=True) == Person(
        name="Ann", address=Address(street="Main 1", city="Oslo")
    )
    assert bind_form(Person, sent) == Person(
        name="Ann", address=Address(street="  Main 1 ", city=" Oslo")
    )


class Prefs(State):
    news: bool = False
    topic: str | None = None


class Subscriber(State):
    prefs: Prefs | None = None


def test_an_unchecked_checkbox_leaves_an_optional_nested_state_blank() -> None:
    assert bind_form(Subscriber, {}) == Subscriber(prefs=None)
    assert bind_form(Subscriber, {"prefs.news": "true"}) == Subscriber(prefs=Prefs(news=True))
    assert bind_form(Subscriber, {"prefs.topic": "t"}) == Subscriber(
        prefs=Prefs(news=False, topic="t")
    )


class Node(State):
    label: str
    child: Node | None = None


class Tree(State):
    root: Node


class Forest(State):
    tree: Tree


class Level0(State):
    leaf: str


class Level1(State):
    inner: Level0


class Level2(State):
    inner: Level1


class Level3(State):
    inner: Level2


class Level4(State):
    inner: Level3


class Level5(State):
    inner: Level4


class Level6(State):
    inner: Level5


class Level7(State):
    inner: Level6


class Level8(State):
    inner: Level7


class Level9(State):
    inner: Level8


def test_a_state_which_holds_itself_is_refused() -> None:
    for kind in (Node, Tree, Forest):
        with pytest.raises(TypeError, match=r"Node\.child holds a Node inside itself"):
            bind_form(kind, {})


def test_states_nested_eight_deep_are_bound_and_deeper_refused() -> None:
    deepest = "inner." * 8 + "leaf"

    bound = bind_form(Level8, {deepest: "x"})

    assert isinstance(bound, Level8)
    assert form_values(bound) == {deepest: ("x",)}
    with pytest.raises(TypeError, match="more than 8 deep"):
        bind_form(Level9, {})


class Listed(State):
    addresses: Sequence[Address] = ()


class Either(State):
    address: Address | str


class Secret(State):
    address: Annotated[Address, Sensitive]


class Limited(State):
    address: Annotated[Address, Length(max=3)]


class Bounded(State):
    address: Annotated[Address, Bounds(max=3)]


class Shaped(State):
    address: Annotated[Address, Control(lines=2)]


class Clashing(State):
    street: Annotated[str, Alias("address.street")]
    address: Address


@pytest.mark.parametrize(
    ("kind", "why"),
    [
        (Listed, "sequence or a set of a State"),
        (Either, "a State or another type"),
        (Secret, "marked Sensitive"),
        (Limited, "marked with Length"),
        (Bounded, "marked with Bounds"),
        (Shaped, "marked with Control"),
        (Clashing, "same key: address.street"),
    ],
)
def test_a_nested_state_a_form_cannot_hold_is_refused_in_every_direction(
    kind: type[State], why: str
) -> None:
    with pytest.raises(TypeError, match=why):
        bind_form(kind, {})

    with pytest.raises(TypeError, match=why):
        ui.fields_of(kind, labels={})


@pytest.mark.parametrize(
    "state",
    [
        Person(name="Ann", address=Address(street="s", city="c", note="n")),
        Person(name="Ann", address=Address(street="s", city="c"), billing=None),
        Person(name="A", address=HOME, billing=Address(street="b", city="d")),
        Defaulted(name="Ann"),
        Defaulted(name="Ann", home=Address(street="x", city="y")),
        Trip(title="t", start=Place(label="l", geo=Geo(lat=0.5, lon=-1.0))),
        Subscriber(prefs=Prefs(news=True)),
    ],
)
def test_a_nested_state_round_trips_through_form_values(state: State) -> None:
    assert bind_form(type(state), form_values(state)) == state


def test_a_nested_state_writes_dotted_keys_and_none_writes_nothing() -> None:
    state = Person(name="Ann", address=Address(street="s", city="c"))

    assert form_values(state) == {
        "name": ("Ann",),
        "address.street": ("s",),
        "address.city": ("c",),
    }


def test_a_nested_state_which_sends_nothing_reads_back_as_its_default() -> None:
    # an exception of the round trip: nothing of the nested state reaches the form
    blank = Subscriber(prefs=Prefs())

    assert form_values(blank) == {}
    assert bind_form(Subscriber, form_values(blank)) == Subscriber(prefs=None)


PERSON_LABELS: Mapping[str, str] = {
    "name": "Name",
    "address.street": "Street",
    "address.city": "City",
    "address.note": "Note",
    "billing.street": "Billing street",
    "billing.city": "Billing city",
    "billing.note": "Billing note",
}


def test_the_controls_of_a_nested_state_are_flat_and_dotted() -> None:
    fields = ui.fields_of(Person, labels=PERSON_LABELS)
    street = render(fields["address.street"])

    assert list(fields) == list(PERSON_LABELS)
    assert 'name="address.street"' in street
    assert 'id="pv-address-street"' in street
    assert 'for="pv-address-street"' in street
    assert ">Street<" in street


def test_a_field_of_a_nested_state_which_may_be_left_blank_is_not_required() -> None:
    fields = ui.fields_of(Person, labels=PERSON_LABELS)
    person = {name: render(node) for name, node in fields.items()}
    unsure = {
        name: render(node)
        for name, node in ui.fields_of(
            Unsure, labels={"address.street": "S", "address.city": "C", "address.note": "N"}
        ).items()
    }

    assert " required" in person["address.street"]
    assert " required" not in person["address.note"]
    assert " required" not in person["billing.street"]
    assert " required" not in person["billing.city"]
    # without a default, ``Address | None`` is bound as ``Address`` is: left blank it is refused
    assert " required" in unsure["address.street"]


def test_the_labels_name_a_nested_field_by_its_dotted_name_or_key_and_never_the_group() -> None:
    fields = ui.fields_of(Mail, labels={"pobox.zip": "Zip", "box.city": "City"})

    assert 'id="pv-pobox-zip"' in render(fields["box.zip_code"])
    assert ">City<" in render(fields["box.city"])
    with pytest.raises(TypeError, match="box"):
        ui.fields_of(Mail, labels={"box": "Box", "pobox.zip": "Zip", "box.city": "City"})

    with pytest.raises(TypeError, match="lack"):
        ui.fields_of(Mail, labels={"pobox.zip": "Zip"})


def test_the_errors_of_nested_fields_are_shown_and_linked_by_the_summary() -> None:
    refused = bind_form(Person, {"name": "Ann", "address.street": "s"})
    assert isinstance(refused, FormErrors)
    assert refused.fields == {"address.city": "Enter a value"}

    html = render(ui.model_form(Person, endpoint="/p", labels=PERSON_LABELS, errors=refused))
    own = render(
        ui.model_form(Person, endpoint="/p", labels=PERSON_LABELS, errors=refused, id="who")
    )

    assert 'href="#pv-address-city"' in html
    assert 'id="pv-address-city-error"' in html
    assert 'href="#who-address-city"' in own
    assert 'id="who-address-city"' in own
    assert 'href="#pv-address-city"' in render(ui.error_summary(*refused.messages))


def test_errors_given_by_dotted_name_reach_their_control() -> None:
    fields = ui.fields_of(Person, labels=PERSON_LABELS, errors={"billing.city": "Which city?"})

    assert ">Which city?<" in render(fields["billing.city"])


def test_autofocus_names_a_nested_field() -> None:
    labels = {"pobox.zip": "Zip", "box.city": "City"}
    fields = ui.fields_of(Mail, labels=labels, autofocus="box.city")

    assert "autofocus" in render(fields["box.city"])
    assert "autofocus" not in render(fields["box.zip_code"])


def test_the_controls_of_a_nested_state_show_a_submission_an_instance_and_the_defaults() -> None:
    sent = {"name": "Ann", "billing.city": "Typed", "address.street": ["a", "b"]}
    typed = ui.fields_of(Person, labels=PERSON_LABELS, value=sent)
    shown = ui.fields_of(
        Person,
        labels=PERSON_LABELS,
        value=Person(name="A", address=Address(street="S1", city="C1")),
    )
    defaults = {
        name: render(node)
        for name, node in ui.fields_of(
            Defaulted,
            labels={
                "name": "N",
                **{
                    f"{group}.{field}": "x"
                    for group in ("home", "billing")
                    for field in ("street", "city", "note")
                },
            },
        ).items()
    }

    assert 'value="Typed"' in render(typed["billing.city"])
    assert 'value="b"' in render(typed["address.street"])
    assert 'value="S1"' in render(shown["address.street"])
    assert "value=" not in render(shown["billing.street"])
    # the defaults of a nested default, and nothing of a nested ``None``
    assert 'value="Home 1"' in defaults["home.street"]
    assert 'value="Bergen"' in defaults["home.city"]
    assert "value=" not in defaults["home.note"]
    assert "value=" not in defaults["billing.street"]


def test_controls_of_nested_fields_which_write_the_same_id_are_refused() -> None:
    class Dashed(State):
        address_street: Annotated[str, Alias("address-street")]
        address: Address

    labels = {"address_street": "A", **{f"address.{f}": f for f in ("street", "city", "note")}}
    with pytest.raises(MarkupError, match="pv-address-street"):
        ui.fields_of(Dashed, labels=labels)


class Journey(State):
    place: Place = Place(label="Home", geo=Geo(lat=1.0, lon=2.0))


def test_a_field_nested_two_levels_takes_its_default_and_requirement_from_the_outer_one() -> None:
    trip_labels = {"title": "T", "start.label": "L", "start.geo.lat": "A", "start.geo.lon": "O"}
    trip = {name: render(node) for name, node in ui.fields_of(Trip, labels=trip_labels).items()}
    journey = {
        name: render(node)
        for name, node in ui.fields_of(
            Journey, labels={"place.label": "L", "place.geo.lat": "A", "place.geo.lon": "O"}
        ).items()
    }

    assert 'id="pv-start-geo-lat"' in trip["start.geo.lat"]
    assert " required" in trip["start.label"]
    assert " required" not in trip["start.geo.lat"]
    assert "value=" not in trip["start.geo.lat"]
    assert " required" not in journey["place.label"]
    assert 'value="Home"' in journey["place.label"]
    assert 'value="1.0"' in journey["place.geo.lat"]
