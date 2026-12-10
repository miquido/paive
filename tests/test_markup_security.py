import ast
import importlib
import json
import pkgutil
import re
from collections.abc import Callable, Mapping, MutableMapping, MutableSequence, MutableSet, Sequence
from html.parser import HTMLParser
from pathlib import Path
from types import MappingProxyType
from typing import TypeAliasType, get_args, get_type_hints

import pytest
from haiway import State, ValidationError
from haiway.attributes import Attribute
from hypothesis import given, settings
from hypothesis import strategies as st

from paive.components import Row, WaterfallSpan
from paive.markup import Child, Comment, Element, Fragment, MarkupError, htmx, render
from paive.markup._elements import Div, Script
from paive.markup._nodes import Raw
from paive.markup._spec import SPECS
from paive.markup._urls import check_url
from paive.pages import PageSide

SOURCE = Path(__file__).parent.parent / "src"
# characters which the library accepts in text: no controls except tab, line breaks, no surrogates
TEXT = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="".join(
            chr(code) for code in (*range(0, 9), 11, 12, *range(14, 32), 127)
        ),
    ),
    max_size=60,
)
URL_PARTS = st.sampled_from(
    [
        "javascript",
        "JaVaScRiPt",
        "data",
        "vbscript",
        "http",
        "https",
        "mailto",
        ":",
        "/",
        "//",
        "\\",
        "\t",
        "\n",
        "\r",
        " ",
        "\x00",
        "\x01",
        "\x1f",
        "\u0085",
        "\u2028",
        "alert(1)",
        "a",
        "b.test",
        "?",
        "#",
        "%0a",
    ]
)


class Recorder(HTMLParser):
    """Records what a parser makes of the markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: Sequence[str] = []
        self.attributes: Sequence[tuple[str, str | None]] = []
        self.text: Sequence[str] = []

    def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.attributes.extend(attrs)

    def handle_data(self, data: str) -> None:
        self.text.append(data)


def _parsed(markup: str) -> Recorder:
    recorder = Recorder()
    recorder.feed(markup)
    recorder.close()
    return recorder


@settings(max_examples=300, deadline=None)
@given(TEXT)
def test_text_comes_back_as_it_went_in(text: str) -> None:
    recorder = _parsed(render(htmx.p(text)))
    assert recorder.tags == ["p"]
    assert "".join(recorder.text) == text


@settings(max_examples=300, deadline=None)
@given(TEXT)
def test_attribute_values_come_back_as_they_went_in(text: str) -> None:
    recorder = _parsed(render(htmx.div(title=text, data={"x": text})))
    assert recorder.attributes == [("title", text), ("data-x", text)]


@settings(max_examples=300, deadline=None)
@given(TEXT, TEXT)
def test_hostile_text_never_adds_markup(first: str, second: str) -> None:
    hostile = f'{first}"><script>alert(1)</script><img src=x onerror=alert(1)>{second}'
    recorder = _parsed(render(htmx.div(htmx.b(hostile), title=hostile)))
    assert recorder.tags == ["div", "b"]
    assert {name for name, _ in recorder.attributes} == {"title"}


@settings(max_examples=500, deadline=None)
@given(st.lists(URL_PARTS, max_size=8).map("".join))
def test_accepted_urls_cannot_turn_into_script_urls(url: str) -> None:
    for policy in ("link", "resource", "image", "icon"):
        try:
            accepted = check_url(url, policy)  # pyright: ignore[reportArgumentType]

        except MarkupError:
            continue

        # what a browser reads: it drops tabs and line breaks, and leading controls and spaces
        read = re.sub(r"[\t\n\r]", "", accepted.lstrip("\x00 \x01\x02\x1f"))
        scheme = re.match(r"([A-Za-z][A-Za-z0-9+.\-]*):", read)
        if scheme is not None:
            assert scheme.group(1).lower() in {"http", "https", "mailto", "tel", "data"}

        assert not read.lower().startswith(("javascript:", "vbscript:"))
        assert not read.startswith(("//", "\\"))


@settings(max_examples=500, deadline=None)
@given(st.text(max_size=20))
def test_only_known_attributes_are_ever_written(name: str) -> None:
    try:
        markup = render(htmx.div(**{name: "x"}))  # pyright: ignore[reportArgumentType]

    except MarkupError, TypeError:
        return

    recorder = _parsed(markup)
    written = {attribute for attribute, _ in recorder.attributes}
    assert written <= set(SPECS["div"].kinds())
    assert not any(attribute.startswith("on") for attribute in written)


def test_no_element_takes_inline_code() -> None:
    for tag, spec in SPECS.items():
        for name in spec.kinds():
            assert not name.startswith("on"), (tag, name)
            assert name not in {"style", "srcdoc"}, (tag, name)

    assert "style" not in SPECS


def test_script_elements_cannot_hold_code() -> None:
    assert SPECS["script"].content == "empty"
    assert "src" in SPECS["script"].required
    with pytest.raises(TypeError):
        htmx.script("alert(1)", src="/a.js")  # pyright: ignore[reportCallIssue]

    with pytest.raises(ValidationError, match="no children"):
        Script(attributes={"src": "/a.js"}, children=("alert(1)",))

    assert render(htmx.script(src="/a.js")) == '<script src="/a.js"></script>'


def test_unsafe_and_raw_are_used_nowhere_outside_of_the_markup_library() -> None:
    markup = SOURCE / "paive" / "markup"
    offenders: MutableSequence[str] = []
    for path in SOURCE.rglob("*.py"):
        if markup in path.parents:
            continue

        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            used = (
                (isinstance(node, ast.Attribute) and node.attr in {"unsafe", "Raw"})
                or (isinstance(node, ast.Name) and node.id == "Raw")
                or (isinstance(node, ast.alias) and node.name.split(".")[-1] == "Raw")
            )
            if used:
                offenders.append(f"{path.relative_to(SOURCE.parent)}:{node.lineno}")  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]

    assert offenders == []


def test_a_class_cannot_claim_to_be_raw_markup_through_its_metaclass() -> None:
    from paive.markup import Fragment, MarkupError, render
    from paive.markup._nodes import Raw

    class Claiming(type):
        __mro__ = property(lambda cls: (cls, Raw, object))  # pyright: ignore

    class Number(int, metaclass=Claiming):
        markup = "<script>alert(1)</script>"

    class Text(str, metaclass=Claiming):
        markup = "<script>alert(1)</script>"

    class Other(metaclass=Claiming):
        markup = "<script>alert(1)</script>"

    assert render(htmx.div(Number(3))) == "<div>3</div>"
    assert render(Fragment(children=(Number(3),))) == "3"
    assert render(Text("a<b")) == "a&lt;b"
    with pytest.raises(MarkupError):
        render(Other())  # pyright: ignore[reportArgumentType]


def test_raw_markup_cannot_be_made_by_an_application() -> None:
    # htmx.unsafe is the one documented way around escaping - the class itself is not public
    import paive.markup

    assert "Raw" not in paive.markup.__all__
    assert not hasattr(paive.markup, "Raw")


# what haiway would read as the fields of a node: raw markup, an element, a fragment, a comment
NODE_PAYLOADS: Sequence[object] = (
    {"markup": "<script>alert(1)</script>"},
    MappingProxyType({"markup": "<script>alert(1)</script>"}),
    {},
    {"attributes": {"onclick": "alert(1)"}, "children": ()},
    {"children": ({"markup": "<script>alert(1)</script>"},)},
    {"text": "comment"},
)


def _holds_nodes(annotation: object, seen: MutableSet[object], /) -> bool:
    if isinstance(annotation, TypeAliasType):
        if annotation in seen:
            return False

        seen.add(annotation)
        return _holds_nodes(annotation.__value__, seen)

    if isinstance(annotation, type):
        return issubclass(annotation, Element | Raw | Fragment | Comment)

    return any(_holds_nodes(argument, seen) for argument in get_args(annotation))


def _node_fields() -> Mapping[str, Attribute]:
    import paive

    fields: MutableMapping[str, Attribute] = {}
    for found in pkgutil.walk_packages(paive.__path__, "paive."):
        module = importlib.import_module(found.name)
        for cls in vars(module).values():
            if not (
                isinstance(cls, type)
                and issubclass(cls, State)
                and cls.__module__ == module.__name__
            ):
                continue

            hints = get_type_hints(cls, include_extras=True)
            for attribute in cls.__FIELDS__:
                if _holds_nodes(hints[attribute.name], set()):
                    fields[f"{cls.__qualname__}.{attribute.name}"] = attribute

    return fields


def test_no_field_makes_a_node_of_a_mapping() -> None:
    # haiway reads a mapping given for a State as its fields - a Raw made of data would be written
    # unescaped, and a mapping given for a sequence of children would be read as its keys
    fields = _node_fields()
    assert len(fields) > 130
    assert {
        "Fragment.children",
        "Document.root",
        "Div.children",
        "SvgG.children",
        "AccordionItem.title",
        "PageSide.content",
        "Tab.content",
        "Row.cells",
        "TimelineEntry.content",
    } <= set(fields)
    for name, attribute in fields.items():
        for payload in NODE_PAYLOADS:
            for value in (payload, [payload], ["text", [payload]]):
                # a field refuses on its own: a union with the group of its alternatives' refusals
                with pytest.raises((ValidationError, MarkupError, TypeError, ExceptionGroup)):
                    attribute.validate(value)
                    pytest.fail(f"{name} took {value!r}")


# children which are no sequence: a set has no order to write its items in, and neither have the
# views of a mapping; a generator or an iterator could be consumed only once. Made anew for each use
def _no_sequences() -> Sequence[object]:
    keyed = {"y": 1, "x": 2}
    return (
        {"y", "x"},
        frozenset({"y", "x"}),
        keyed.keys(),
        keyed.items(),
        keyed.values(),
        (item for item in ("y", "x")),
        iter(["y", "x"]),
    )


# a payload given as the child, in a list, and nested deeper in a list
_WRAPPED: Sequence[Callable[[object], object]] = (
    lambda payload: payload,
    lambda payload: [payload],
    lambda payload: ["text", [payload]],
)


class _Card(State):
    # an application's own state with a field typed Child
    content: Child


def test_no_field_takes_children_which_are_no_sequence() -> None:
    fields = _node_fields()
    assert {"Row.cells", "WaterfallSpan.detail", "PageSide.content"} <= set(fields)
    for name, attribute in fields.items():
        for wrapped in _WRAPPED:
            for payload in _no_sequences():
                value = wrapped(payload)
                with pytest.raises((ValidationError, MarkupError, TypeError, ExceptionGroup)):
                    attribute.validate(value)
                    pytest.fail(f"{name} took {value!r}")

    # made through the constructor, a field typed Child - also an application's own - raises
    # haiway's ValidationError
    makers: Sequence[Callable[[object], State]] = (
        lambda value: _Card(content=value),
        lambda value: PageSide(content=value),
        lambda value: Row(cells=[value]),
        lambda value: WaterfallSpan(label="s", start=0, duration=1, detail=value),
    )
    for make in makers:
        for wrapped in _WRAPPED:
            for payload in (*_no_sequences(), *NODE_PAYLOADS):
                value = wrapped(payload)
                with pytest.raises(ValidationError):
                    make(value)
                    pytest.fail(f"took {value!r}")

    assert _Card(content=["a", ("b", [htmx.p("c")])]).content == ("a", ("b", (htmx.p("c"),)))

    # flatten refuses the same: a child is a node or a sequence of children
    for payload in (*_no_sequences(), {"y": 1}):
        with pytest.raises(MarkupError, match="is not a valid child"):
            htmx.div(["text", payload])  # pyright: ignore[reportArgumentType]


def test_a_node_is_not_read_from_data() -> None:
    for node, fields in (
        (Raw, {"markup": "<script>alert(1)</script>"}),
        (Fragment, {"children": ()}),
        (Comment, {"text": "comment"}),
        (Div, {"attributes": {}, "children": ()}),
    ):
        with pytest.raises(MarkupError, match="A mapping is never made into a node"):
            node.from_mapping(fields)

        # haiway reports what could not be read from JSON as a ValueError of its own
        with pytest.raises(ValueError, match="A mapping is never made into a node"):
            node.from_json(json.dumps(fields))

    # nor from the JSON of a state with a field of nodes, the library's or an application's own
    for payload in ({"markup": "<script>alert(1)</script>"}, ["text", {"text": "comment"}]):
        for state, field in ((_Card, "content"), (PageSide, "content"), (Row, "cells")):
            with pytest.raises(ValueError, match="is not matching"):
                state.from_json(json.dumps({field: payload}))
                pytest.fail(f"{state.__name__} took {payload!r}")
